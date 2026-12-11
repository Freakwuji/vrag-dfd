"""P2 实现：FKD 标注审计（标签一致性 / 源级泄漏 / 近重复）。

检查项：
  1. 每数据集 real/fake 数量与源数；
  2. source_id 唯一性、同一 source_id 是否跨 split（禁止）；
  3. image_path 重复（近重复）；
  4. label 与 is_real 字段是否一致（labels.label_to_real_fake）；
  5. 标注源与测试源（FF++ test + 外部 test manifest）的交集（必须为 0）。

用法：
  python deepfake_RAG/fkd/audit_labels.py \
    --annotations annotations/annotations_ffpp_df40.json \
    --image-root . \
    --out annotations/audit_ffpp_df40
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_DEEPFK = _HERE.parent
_ROOT = _DEEPFK.parent

sys.path.insert(0, str(_DEEPFK))
from labels import label_to_real_fake  # noqa: E402


def load_ffpp_test_sources(test_json: Path) -> set:
    if not test_json.is_file():
        return set()
    data = json.load(open(test_json, encoding="utf-8"))
    srcs = set()

    def collect(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if isinstance(v, dict) and isinstance(v.get("frames"), list):
                    srcs.add(str(k).split("_")[0])
                collect(v)
    collect(data)
    return srcs


def load_external_test_sources(root: Path) -> dict:
    """读 data/external/manifests/*_test_manifest.csv，返回 {dataset: set(source_id)}。"""
    out = {}
    man_dir = root / "data" / "external" / "manifests"
    if not man_dir.is_dir():
        return out
    for csvf in sorted(man_dir.glob("*_test_manifest.csv")):
        ds = csvf.stem.replace("_test_manifest", "")
        srcs = set()
        try:
            with open(csvf, encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    vid = row.get("video_id") or row.get("source_id") or ""
                    if vid:
                        srcs.add(vid)
        except Exception as e:
            print(f"[warn] 读取 {csvf} 失败: {e}", flush=True)
        out[ds] = srcs
    return out


def main():
    ap = argparse.ArgumentParser(description="FKD 标注审计（P2）")
    ap.add_argument("--annotations", required=True)
    ap.add_argument("--image-root", default=".")
    ap.add_argument("--out", required=True)
    ap.add_argument("--test-json", default=str(_ROOT / "data" / "test.json"))
    ap.add_argument("--sample-per-dataset", type=int, default=200)
    args = ap.parse_args()

    with open(args.annotations, encoding="utf-8") as f:
        items = json.load(f)

    per_dataset = defaultdict(lambda: {"n": 0, "real": 0, "fake": 0, "sources": set()})
    source_split = defaultdict(set)
    path_counter = defaultdict(int)
    label_is_real_mismatch = 0

    for it in items:
        label = it.get("label", "")
        ds = it.get("source_dataset", "unknown")
        sid = it.get("source_id", "") or it.get("video_id", "")
        real = label_to_real_fake(label) == "Real"
        st = it.get("split", "train")

        d = per_dataset[ds]
        d["n"] += 1
        d["real" if real else "fake"] += 1
        if sid:
            d["sources"].add(sid)
            source_split[sid].add(st)

        path_counter[it.get("image_path", "")] += 1

        if "is_real" in it and it["is_real"] is not None:
            if bool(it["is_real"]) != real:
                label_is_real_mismatch += 1

    # 检查 1：跨 split 的 source_id
    cross_split = [s for s, sts in source_split.items() if len(sts) > 1]

    # 检查 2：重复 image_path
    dup_paths = {p: c for p, c in path_counter.items() if c > 1}

    # 检查 3：与测试源交集
    ffpp_test = load_ffpp_test_sources(Path(args.test_json))
    ext_test = load_external_test_sources(_ROOT)
    kb_sources = {it.get("source_id", "") or it.get("video_id", "") for it in items}
    ffpp_overlap = sorted(s for s in kb_sources if s in ffpp_test)
    ext_overlap = {}
    for ds, srcs in ext_test.items():
        ov = sorted(s for s in kb_sources if s in srcs)
        if ov:
            ext_overlap[ds] = ov

    # 检查 4：抽检 label vs is_real 一致性（已在上面累计）

    audit = {
        "total": len(items),
        "per_dataset": {
            ds: {"n": d["n"], "real": d["real"], "fake": d["fake"], "n_sources": len(d["sources"])}
            for ds, d in sorted(per_dataset.items())
        },
        "cross_split_sources": cross_split,
        "duplicate_image_paths": dup_paths,
        "label_vs_is_real_mismatch": label_is_real_mismatch,
        "ffpp_test_source_overlap": ffpp_overlap,
        "external_test_source_overlap": ext_overlap,
    }

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "audit.json", "w", encoding="utf-8") as f:
        json.dump(audit, f, ensure_ascii=False, indent=2)

    # markdown 报告
    lines = [
        "# FKD 标注审计报告",
        "",
        f"- 总条目：{audit['total']}",
        f"- 跨 split 源：{len(cross_split)}",
        f"- 重复 image_path 组：{len(dup_paths)}",
        f"- label vs is_real 不一致：{label_is_real_mismatch}",
        f"- FF++ 测试源交集：{len(ffpp_overlap)}",
        "",
        "## 每数据集",
        "",
        "| dataset | n | real | fake | sources |",
        "|---|---|---|---|---|",
    ]
    for ds, d in sorted(audit["per_dataset"].items()):
        lines.append(f"| {ds} | {d['n']} | {d['real']} | {d['fake']} | {d['n_sources']} |")
    lines += [
        "",
        "## 源级泄漏检查",
        "",
    ]
    if cross_split:
        lines.append("**FAIL**：以下 source_id 跨多个 split：" + ", ".join(cross_split))
    else:
        lines.append("**PASS**：无跨 split source_id。")
    if ffpp_overlap:
        lines.append("**FAIL**：与 FF++ 测试源重叠：" + ", ".join(ffpp_overlap))
    else:
        lines.append("**PASS**：与 FF++ 测试源交集为 0。")
    for ds, ov in ext_overlap.items():
        lines.append(f"**FAIL**：与外部测试集 {ds} 重叠：" + ", ".join(ov))
    if not ext_overlap:
        lines.append("**PASS**：与外部测试集（如有 manifest）交集为 0。")

    with open(out / "audit_report.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"审计完成 -> {out}", flush=True)
    print(json.dumps({k: v for k, v in audit.items() if k != "per_dataset"}, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
