"""只打包零样本评估所需：480 张测试帧 + 检索结果 + 评估脚本。

不包含任何训练数据、FF++ 视频或 RAG 库。输出约 0.3GB。

输出：F:/VRAG-DFD-train/upload_eval_only.zip
  images/...                         # 仅测试集的 480 张查询图
  datasets/retrieval_results_*.json  # effort / clip k5 / clip k10
  datasets/test.json, _test_manifest.json
  paper_repro/...                    # 评估脚本

用法：
  DRY=1 python tools/upload/make_eval_only_package.py   # 只统计
  python tools/upload/make_eval_only_package.py
"""
import json
import os
import zipfile
from pathlib import Path

ROOT = Path(os.environ.get("TRAIN_ROOT", r"F:/VRAG-DFD-train"))
DS = ROOT / "datasets"
D_IMAGES = Path(r"D:/VRAG-LLM-DFD/data/images")
OUT = ROOT / "upload_eval_only.zip"

RETRIEVAL = [
    "retrieval_results_effort.json",
    "retrieval_results_clip_k5.json",
    "retrieval_results_clip_k10.json",
]
EXTRA = ["test.json", "_test_manifest.json"]


def rel_of(p):
    n = p.replace("\\", "/")
    i = n.find("deepfakes_detection_datasets/")
    return ("images/" + n[i:]) if i >= 0 else n


def source_of(rel):
    """rel 以 images/ 开头；优先 F 盘，其次本机 D 盘 data/images。"""
    p = ROOT / rel
    if p.is_file():
        return p
    p2 = D_IMAGES / rel[len("images/"):] if rel.startswith("images/") else None
    return p2 if p2 and p2.is_file() else None


def collect():
    rels = set()
    for name in RETRIEVAL:
        path = DS / name
        if not path.is_file():
            continue
        data = json.load(open(path, encoding="utf-8"))
        for e in data.get("detailed_results", []):
            rels.add(rel_of(e.get("image_path", "")))
    return sorted(rels)


def main():
    rels = collect()
    resolved = {}
    missing = []
    for r in rels:
        s = source_of(r)
        if s is None:
            missing.append(r)
        else:
            resolved[r] = s
    total = sum(p.stat().st_size for p in resolved.values())
    print(f"unique test images: {len(rels)}")
    print(f"missing           : {len(missing)}")
    print(f"images size       : {total / 2**20:.1f} MB")
    if missing:
        print("missing sample:", missing[:10])
    if os.environ.get("DRY") == "1":
        return

    with zipfile.ZipFile(OUT, "w", allowZip64=True) as zf:
        for r, src in resolved.items():
            zf.write(src, r, compress_type=zipfile.ZIP_STORED)
        for name in RETRIEVAL + EXTRA:
            src = DS / name
            if src.is_file():
                zf.write(src, f"datasets/{name}", compress_type=zipfile.ZIP_DEFLATED)
        pkg = ROOT / "paper_repro"
        for p in pkg.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                zf.write(p, str(p.relative_to(ROOT)), compress_type=zipfile.ZIP_DEFLATED)
    print(f"wrote {OUT} ({OUT.stat().st_size / 2**20:.1f} MB)")


if __name__ == "__main__":
    main()
