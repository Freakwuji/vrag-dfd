"""三段训练数据准备：从 FF++ zip 抽帧 + 剔除测试源 + 重写训练 jsonl。

为什么需要：
- 原仓库三份训练 jsonl 引用的帧只有约 15% 在本机；
- 且 20 个测试源全部混在训练集里（stage1 100%），直接训练+评估会泄漏；
- 本机 D 盘空间不足，训练数据统一放到外接盘 F。

输出根：F:/VRAG-DFD-train
  images/<原相对路径>            # 原分辨率 PNG，按 FF++ 目录结构镜像
  datasets/stage1_train.jsonl    # images 改为相对路径 images/...
  datasets/rag_finetune_data.jsonl
  datasets/rag_grpo_data.jsonl
  datasets/_manifest.json        # zip_member -> 需要的帧，供续跑

用法：
  python prepare_data.py build     # 扫描 jsonl，生成 manifest + 统计
  python prepare_data.py extract   # 抽全量训练帧（可中断续跑）
  python prepare_data.py test      # 抽测试集 480 帧
  python prepare_data.py cap8      # 只抽 cap8 子集 + 测试帧（小盘用）
  python prepare_data.py rewrite   # 重写三份 jsonl 的图片路径
  python prepare_data.py all       # build + extract + rewrite
"""
import io
import json
import multiprocessing as mp
import os
import sys
import time
import zipfile
from pathlib import Path

import av

TRAIN_ROOT = Path(os.environ.get("TRAIN_ROOT", r"F:/VRAG-DFD-train"))
# 注意：manifest 里的 out_dir 已带 "images/" 前缀，所以输出根直接用 TRAIN_ROOT。
OUT_IMAGES = TRAIN_ROOT
OUT_DATASETS = TRAIN_ROOT / "datasets"
MANIFEST = OUT_DATASETS / "_manifest.json"
TEST_MANIFEST = OUT_DATASETS / "_test_manifest.json"
CAP8_MANIFEST = OUT_DATASETS / "_manifest_cap8.json"
CAP8_DATASETS = [
    "stage1_train_cap8.jsonl",
    "rag_finetune_data_cap8.jsonl",
    "rag_grpo_data_cap8.jsonl",
]

SRC_DATASETS = Path(os.environ.get("SRC_DATASETS", r"D:/VRAG-DFD/ms-swift/datasets_jsons"))
DATASETS = ["stage1_train.jsonl", "rag_finetune_data.jsonl", "rag_grpo_data.jsonl"]
TEST_JSON = Path(os.environ.get("TEST_JSON", str(TRAIN_ROOT / "datasets" / "test.json")))
ZIP = Path(os.environ.get("FFPP_ZIP", r"D:/VRAG-LLM-DFD/data/raw/FaceForensics++_C23.zip"))

BS = "\\"
LOG = TRAIN_ROOT / "prepare.log"


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        OUT_DATASETS.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def test_sources():
    data = json.load(open(TEST_JSON, encoding="utf-8"))["test"]
    return {str(v).split("_")[0] for cd in data.values() for v in cd.get("test", {})}


def parse_image(im):
    """解析一条原路径，返回 (zip_member, rel_new, source_id, idx) 或 None。

    rel_new 是相对训练根 F:/VRAG-DFD-train 的路径（images/...）。
    """
    n = im.replace(BS, "/")
    if n.startswith("images/"):
        n = n[len("images/"):]
    p = n.split("/")
    if len(p) < 8 or not p[-1].lower().endswith(".png"):
        return None
    try:
        kind, method, vid, fn = p[2], p[3], p[6], p[7]
        idx = int(fn[:-4])
    except (ValueError, IndexError):
        return None
    prefix = "images/deepfakes_detection_datasets/FaceForensics++"
    if kind == "original_sequences":
        member = f"FaceForensics++_C23/real/{vid}.mp4"
        rel = f"{prefix}/original_sequences/youtube/c23/frames_all/{vid}/{fn}"
        src = vid.split("_")[0]
        return member, rel, src, idx
    if kind == "manipulated_sequences":
        member = f"FaceForensics++_C23/fake/{method}/{vid}.mp4"
        rel = f"{prefix}/manipulated_sequences/{method}/c23/frames/{vid}/{fn}"
        src = vid.split("_")[0]
        return member, rel, src, idx
    return None


def build_manifest():
    skip_src = test_sources()
    log(f"测试源（将从训练集剔除）：{sorted(skip_src)}")
    manifest = {}
    stats_all, stats_keep, drops = {}, {}, {}
    for name in DATASETS:
        total = keep = dropped = bad = 0
        with open(SRC_DATASETS / name, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                total += 1
                r = json.loads(line)
                parsed = [parse_image(im) for im in r.get("images", [])]
                if not parsed or any(x is None for x in parsed):
                    bad += 1
                    continue
                if any(x[2] in skip_src for x in parsed):
                    dropped += 1
                    continue
                keep += 1
                for member, rel, _src, idx in parsed:
                    out_dir, fn = rel.rsplit("/", 1)
                    m = manifest.setdefault(member, {"out_dir": out_dir, "frames": {}})
                    m["frames"][str(idx)] = fn
        stats_all[name], stats_keep[name], drops[name] = total, keep, dropped
        log(f"{name}: total={total} keep={keep} drop_test_source={dropped} parse_bad={bad}")

    total_frames = sum(len(v["frames"]) for v in manifest.values())
    log(f"manifest: videos={len(manifest)} frames={total_frames} "
        f"png≈{total_frames * 0.55 / 1024:.1f}GB")
    OUT_DATASETS.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False)
    return manifest


def _worker_init():
    global _ZIP
    _ZIP = zipfile.ZipFile(ZIP)


def _extract_one(item):
    member, info = item
    out_dir = OUT_IMAGES / info["out_dir"]
    frames = {int(k): v for k, v in info["frames"].items()}
    missing = [fr for fr in frames.values() if not (out_dir / fr).is_file()]
    if not missing:
        return member, 0, None
    try:
        data = _ZIP.read(member)
    except KeyError:
        return member, 0, "MISSING_ZIP"
    try:
        container = av.open(io.BytesIO(data))
        stream = container.streams.video[0]
        out_dir.mkdir(parents=True, exist_ok=True)
        max_idx = max(frames)
        n = saved = 0
        for frame in container.decode(stream):
            fn = frames.get(n)
            if fn is not None:
                target = out_dir / fn
                if not target.is_file():
                    frame.to_image().save(target)
                    saved += 1
            n += 1
            if n > max_idx:
                break
        container.close()
        return member, saved, None
    except Exception as e:  # noqa: BLE001
        try:
            container.close()
        except Exception:  # noqa: BLE001
            pass
        return member, 0, f"{type(e).__name__}: {e}"


def build_test_manifest():
    """为评估集（data/test.json）生成抽帧清单，写到同一 images/ 树。"""
    data = json.load(open(TEST_JSON, encoding="utf-8"))["test"]
    manifest = {}
    n = 0
    for _cat, cd in data.items():
        for _vid, vi in cd.get("test", {}).items():
            for im in vi.get("frames", []):
                pr = parse_image(im)
                if not pr:
                    continue
                member, rel, _src, idx = pr
                out_dir, fn = rel.rsplit("/", 1)
                m = manifest.setdefault(member, {"out_dir": out_dir, "frames": {}})
                m["frames"][str(idx)] = fn
                n += 1
    OUT_DATASETS.mkdir(parents=True, exist_ok=True)
    with open(TEST_MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False)
    log(f"test manifest: videos={len(manifest)} frames={n} -> {TEST_MANIFEST}")
    return manifest


def build_cap8_manifest():
    """只抽 cap8 训练集 + 测试帧需要的图，供 50GB 小盘使用。"""
    manifest = {}
    for name in CAP8_DATASETS:
        path = OUT_DATASETS / name
        if not path.is_file():
            log(f"[skip] {path} 不存在")
            continue
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            for im in json.loads(line).get("images", []):
                pr = parse_image(im)
                if not pr:
                    continue
                member, rel, _src, idx = pr
                out_dir, fn = rel.rsplit("/", 1)
                m = manifest.setdefault(member, {"out_dir": out_dir, "frames": {}})
                m["frames"][str(idx)] = fn

    test_data = json.load(open(TEST_JSON, encoding="utf-8"))["test"]
    for _cat, cd in test_data.items():
        for _vid, vi in cd.get("test", {}).items():
            for im in vi.get("frames", []):
                pr = parse_image(im)
                if not pr:
                    continue
                member, rel, _src, idx = pr
                out_dir, fn = rel.rsplit("/", 1)
                m = manifest.setdefault(member, {"out_dir": out_dir, "frames": {}})
                m["frames"][str(idx)] = fn

    total_frames = sum(len(v["frames"]) for v in manifest.values())
    log(f"cap8 manifest: videos={len(manifest)} frames={total_frames} "
        f"png≈{total_frames * 0.55 / 1024:.1f}GB -> {CAP8_MANIFEST}")
    with open(CAP8_MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False)
    return manifest


def extract(workers=8, limit=None, manifest_path=None):
    manifest_path = manifest_path or MANIFEST
    if not Path(manifest_path).is_file():
        raise SystemExit(f"缺少 manifest：{manifest_path}")
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    items = list(manifest.items())
    if limit:
        items = items[:limit]
    log(f"START extract videos={len(items)} workers={workers}")
    t0 = time.time()
    done = frames = missing = errs = 0
    with mp.Pool(processes=workers, initializer=_worker_init) as pool:
        for member, saved, err in pool.imap_unordered(_extract_one, items, chunksize=2):
            done += 1
            frames += saved
            if err == "MISSING_ZIP":
                missing += 1
                log(f"MISSING {member}")
            elif err:
                errs += 1
                if errs <= 30:
                    log(f"ERR {member}: {err}")
            if done % 100 == 0:
                dt = time.time() - t0
                log(f"PROGRESS videos={done}/{len(items)} new_frames={frames} "
                    f"{done / max(dt, 1e-6) * 60:.1f}vids/min")
    log(f"DONE videos={done} new_frames={frames} missing={missing} errors={errs} "
        f"{time.time() - t0:.1f}s")
    return done, frames


def rewrite():
    """重写三份 jsonl：剔除测试源，图片路径改为相对路径 images/..."""
    skip_src = test_sources()
    for name in DATASETS:
        out_path = OUT_DATASETS / name
        kept = dropped = 0
        with open(SRC_DATASETS / name, encoding="utf-8") as f, \
                open(out_path, "w", encoding="utf-8") as out:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                r = json.loads(line)
                parsed = [parse_image(im) for im in r.get("images", [])]
                if not parsed or any(x is None for x in parsed):
                    continue
                if any(x[2] in skip_src for x in parsed):
                    dropped += 1
                    continue
                r["images"] = [x[1] for x in parsed]
                out.write(json.dumps(r, ensure_ascii=False) + "\n")
                kept += 1
        log(f"rewrite {name}: kept={kept} dropped={dropped} -> {out_path}")


if __name__ == "__main__":
    mp.freeze_support()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    if cmd in ("build", "all"):
        build_manifest()
    if cmd in ("extract", "all"):
        workers = int(sys.argv[2]) if len(sys.argv) > 2 else 8
        extract(workers=workers)
    if cmd == "test":
        workers = int(sys.argv[2]) if len(sys.argv) > 2 else 8
        build_test_manifest()
        extract(workers=workers, manifest_path=TEST_MANIFEST)
    if cmd == "cap8":
        workers = int(sys.argv[2]) if len(sys.argv) > 2 else 8
        build_cap8_manifest()
        extract(workers=workers, manifest_path=CAP8_MANIFEST)
    if cmd in ("rewrite", "all"):
        rewrite()
