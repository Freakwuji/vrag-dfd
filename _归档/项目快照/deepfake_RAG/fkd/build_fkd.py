"""P2 实现：把多个数据集的标注合并成一份版本化建库标注。

职责（不做提特征/建 FAISS，那由 build_db.py 做）：
  1. 生成跨数据集唯一 `source_id`、`source_dataset`、`manipulation_type`、`is_real`、`split`；
  2. 把 `image_path` 重写成项目根相对路径（FF++ → data/images/...，DF40 → data/external/frames/df40/...）；
  3. 按 image_path 去重、排除 FF++ 测试源（源级防泄漏）；
  4. 按 real:fake 目标比例做降采样平衡（1:1 时降到少数类数量）。

用法：
  python deepfake_RAG/fkd/build_fkd.py \
    --inputs annotations/annotations_build.json annotations/annotations_df40.json \
    --out annotations/annotations_ffpp_df40.json \
    --version ffpp_df40 --real-fake 1:1 --domain-balance \
    --train-out annotations/annotations_train_ffpp_df40.json

若无非重叠 DF40 real：合并后 real 只有 FF++ real，fake 会按 1:1 自动降采样到 real 数量，
即「只加 DF40 fake + 降采样 FF++ fake」的回退方案，无需额外开关。
"""
import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_DEEPFK = _HERE.parent
_ROOT = _DEEPFK.parent

sys.path.insert(0, str(_DEEPFK))
from labels import label_to_real_fake  # noqa: E402


def infer_source_dataset(it: dict, label: str) -> str:
    ds = (it.get("source_dataset") or "").strip()
    if ds:
        return ds
    if label.startswith("FF-"):
        return "ffpp"
    if label.startswith("DF40-") or label.startswith("DF40_"):
        return "df40"
    return "other"


def infer_manipulation_type(it: dict, source_dataset: str, label: str) -> str:
    mt = (it.get("manipulation_type") or "").strip()
    if mt:
        return mt
    if source_dataset == "ffpp":
        return label[len("FF-"):] if label.startswith("FF-") else ""
    if source_dataset == "df40":
        return label[len("DF40-"):] if label.startswith("DF40-") else ""
    return ""


def make_source_id(it: dict, source_dataset: str, manipulation_type: str) -> str:
    sid = (it.get("source_id") or "").strip()
    if sid:
        return sid
    vid = (it.get("video_id") or "").strip()
    if source_dataset == "ffpp":
        return vid.split("_")[0] if vid else ""
    return f"{source_dataset}:{manipulation_type}:{vid}"


def rewrite_path(raw: str, source_dataset: str) -> str:
    """把标注路径重写成项目根相对路径，使 `--image_root .` 能解析。"""
    norm = raw.replace("\\", "/").lstrip("/")
    if norm.startswith("data/"):
        return norm
    if source_dataset == "ffpp":
        return "data/images/" + norm
    if source_dataset == "df40":
        return "data/external/frames/df40/" + norm
    return norm


def load_ffpp_test_sources(root: Path) -> set:
    """从 data/test.json 提取 FF++ 测试源编号集合（video_id 的 X_Y -> X）。"""
    test_json = root / "data" / "test.json"
    if not test_json.is_file():
        print(f"[warn] 找不到 {test_json}，跳过测试源排除", flush=True)
        return set()
    data = json.load(open(test_json, encoding="utf-8"))
    srcs = set()
    # test.json 形如 {"test": {category: {"test": {video_id: {frames, label}}}}}
    def collect(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, dict) and isinstance(v.get("frames"), list):
                    srcs.add(str(k).split("_")[0])
                collect(v)
    collect(data)
    return srcs


def parse_ratio(s: str):
    try:
        a, b = s.split(":")
        return int(a), int(b)
    except Exception:
        return 1, 1


def _downsample(items, target, rng):
    """降采样到 target，非 ffpp（DF40 等新增数据）优先保留，优先降采样 ffpp。"""
    if len(items) <= target:
        return items
    primary = [r for r in items if r["source_dataset"] != "ffpp"]
    secondary = [r for r in items if r["source_dataset"] == "ffpp"]
    rng.shuffle(primary)
    rng.shuffle(secondary)
    ordered = primary + secondary
    return ordered[:target]


def main():
    ap = argparse.ArgumentParser(description="合并/平衡/路径重写标注（P2）")
    ap.add_argument("--inputs", nargs="+", required=True)
    ap.add_argument("--out", required=True, help="合并后的标注 JSON 路径")
    ap.add_argument("--train-out", default="", help="训练版标注（排除测试源）输出路径；留空则只写 --out")
    ap.add_argument("--version", default="ffpp_df40")
    ap.add_argument("--real-fake", default="1:1")
    ap.add_argument("--domain-balance", action="store_true", help="每个数据集 real/fake 各自设上限（取全局 min）")
    ap.add_argument("--test-json", default=str(_ROOT / "data" / "test.json"))
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    r_target, f_target = parse_ratio(args.real_fake)

    test_sources = load_ffpp_test_sources(_ROOT)

    records = []
    seen_paths = set()
    for inp in args.inputs:
        with open(inp, encoding="utf-8") as f:
            items = json.load(f)
        for it in items:
            label = (it.get("label") or "").strip()
            ds = infer_source_dataset(it, label)
            mt = infer_manipulation_type(it, ds, label)
            sid = make_source_id(it, ds, mt)
            real = label_to_real_fake(label) == "Real"
            path = rewrite_path(it.get("image_path", ""), ds)
            if not path or path in seen_paths:
                continue
            seen_paths.add(path)
            rec = {
                "image_path": path,
                "original_path": it.get("original_path", ""),
                "label": label,
                "video_id": it.get("video_id", ""),
                "source_id": sid,
                "source_dataset": ds,
                "manipulation_type": mt,
                "annotation": it.get("annotation", ""),
                "annotation_source": it.get("annotation_source", ""),
                "guideline": it.get("guideline", ""),
                "split": it.get("split", "train"),
                "is_real": real,
            }
            records.append(rec)

    # 源级排除 FF++ 测试源（仅对 ffpp 条目；DF40/外部源由 audit_labels 另行核验）
    kept = []
    n_drop = 0
    for r in records:
        if r["source_dataset"] == "ffpp" and r["source_id"] in test_sources:
            n_drop += 1
            continue
        kept.append(r)
    if n_drop:
        print(f"[排除测试源] 丢弃 {n_drop} 条 FF++ 测试源条目", flush=True)
    records = kept

    # real/fake 分组 + 平衡
    reals = [r for r in records if r["is_real"]]
    fakes = [r for r in records if not r["is_real"]]
    print(f"合并后: real={len(reals)} fake={len(fakes)}", flush=True)

    # 目标比例：1:1 时两边都降到 min(reals, fakes)
    n = min(len(reals), len(fakes))
    target_reals = n if r_target == f_target else min(len(reals), round(n * r_target / max(f_target, 1)))
    target_fakes = n if r_target == f_target else min(len(fakes), round(n * f_target / max(r_target, 1)))

    reals = _downsample(reals, target_reals, rng)
    fakes = _downsample(fakes, target_fakes, rng)
    print(f"平衡后({args.real_fake}): real={len(reals)} fake={len(fakes)}", flush=True)

    if args.domain_balance:
        # 每个数据集 real/fake 各自不超全局 min（跨数据集上限）
        cap = min(len(reals), len(fakes))
        def cap_by_ds(items):
            by = defaultdict(list)
            for r in items:
                by[r["source_dataset"]].append(r)
            out = []
            for _, grp in by.items():
                out.extend(grp[:cap])
            return out
        reals = cap_by_ds(reals)
        fakes = cap_by_ds(fakes)
        # 多数据集时 cap 可能让总数超过目标，再降一次保证 1:1
        reals = _downsample(reals, target_reals, rng)
        fakes = _downsample(fakes, target_fakes, rng)
        print(f"domain-balance 后: real={len(reals)} fake={len(fakes)}", flush=True)

    merged = reals + fakes
    rng.shuffle(merged)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    print(f"合并标注已写 {len(merged)} 条 -> {out}", flush=True)

    if args.train_out:
        train = [r for r in merged if r["split"] != "test"]
        t_out = Path(args.train_out)
        t_out.parent.mkdir(parents=True, exist_ok=True)
        with open(t_out, "w", encoding="utf-8") as f:
            json.dump(train, f, ensure_ascii=False, indent=2)
        print(f"训练版标注已写 {len(train)} 条 -> {t_out}", flush=True)

    # 简要统计
    ds_stats = defaultdict(lambda: defaultdict(int))
    for r in merged:
        ds_stats[r["source_dataset"]]["real" if r["is_real"] else "fake"] += 1
    print("来源分布:", {k: dict(v) for k, v in ds_stats.items()}, flush=True)


if __name__ == "__main__":
    main()
