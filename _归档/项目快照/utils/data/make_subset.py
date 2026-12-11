"""按「每视频均匀限帧」缩减训练集，保持类别与方法平衡。

原理：FF++ 同一视频的相邻帧高度冗余。每个视频默认 32 帧，均匀抽 cap 帧即可
覆盖整段时间线，同时保持 Real/DF/FS/F2F/NT 的比例不变。

输入：datasets/*.jsonl（prepare_data.py rewrite 的产物，images 为相对路径）
输出：datasets/*_cap{N}.jsonl

用法：
  python utils/data/make_subset.py --cap 8
  python utils/data/make_subset.py --stage1-cap 8 --stage2-cap 8 --stage3-cap 8
"""
import argparse
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(os.environ.get("TRAIN_ROOT", r"F:/VRAG-DFD-train"))
DATASETS = ROOT / "datasets"
NAMES = {
    "stage1": "stage1_train.jsonl",
    "stage2": "rag_finetune_data.jsonl",
    "stage3": "rag_grpo_data.jsonl",
}


def video_key(im):
    return im.replace("\\", "/").rsplit("/", 1)[0]


def frame_idx(im):
    name = im.replace("\\", "/").rsplit("/", 1)[-1]
    try:
        return int(name.rsplit(".", 1)[0])
    except ValueError:
        return 0


def class_of(im):
    if "/original_sequences/" in im:
        return "Real"
    for m in ("Deepfakes", "FaceSwap", "Face2Face", "NeuralTextures"):
        if f"/{m}/" in im:
            return m
    return "Other"


def evenly_spaced(items, cap):
    items = sorted(items, key=lambda r: frame_idx(r["images"][0]))
    n = len(items)
    if n <= cap:
        return items
    return [items[int(i * n / cap)] for i in range(cap)]


def subset_one(name, cap):
    src = DATASETS / name
    if not src.is_file():
        print(f"[SKIP] {src} 不存在")
        return
    groups = defaultdict(list)
    for line in open(src, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        ims = r.get("images", [])
        if ims:
            groups[video_key(ims[0])].append(r)

    kept = []
    for recs in groups.values():
        kept.extend(evenly_spaced(recs, cap))
    kept.sort(key=lambda r: r.get("id", 0))

    out = DATASETS / f"{src.stem}_cap{cap}.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for r in kept:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    dist = Counter(class_of(r["images"][0]) for r in kept)
    total = sum(dist.values())
    print(f"{name} -> {out.name}: {total} 条 (原 {sum(len(v) for v in groups.values())}, "
          f"videos={len(groups)}, cap={cap})")
    print(f"  类别: {dict(dist)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=int, default=None, help="统一 cap（每视频帧数）")
    ap.add_argument("--stage1-cap", type=int, default=None)
    ap.add_argument("--stage2-cap", type=int, default=None)
    ap.add_argument("--stage3-cap", type=int, default=None)
    args = ap.parse_args()
    caps = {
        "stage1": args.stage1_cap if args.stage1_cap is not None else args.cap,
        "stage2": args.stage2_cap if args.stage2_cap is not None else args.cap,
        "stage3": args.stage3_cap if args.stage3_cap is not None else args.cap,
    }
    for stage, name in NAMES.items():
        cap = caps[stage]
        if cap:
            subset_one(name, cap)
