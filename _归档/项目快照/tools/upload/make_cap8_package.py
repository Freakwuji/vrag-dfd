"""只打包 cap8 子集训练所需的图片 + 测试帧 + 数据/脚本。

输出：F:/VRAG-DFD-train/upload_cap8.zip
  images/...                      # 仅 cap8 三份 jsonl + 三份检索结果引用到的帧
  datasets/*_cap8.jsonl           # 训练数据
  datasets/retrieval_results_*.json, test.json, _test_manifest.json
  paper_repro/...                 # 脚本

用法：
  DRY=1 python tools/upload/make_cap8_package.py   # 只统计
  python tools/upload/make_cap8_package.py         # 生成 zip
"""
import json
import os
import zipfile
from pathlib import Path

ROOT = Path(os.environ.get("TRAIN_ROOT", r"F:/VRAG-DFD-train"))
DS = ROOT / "datasets"
OUT = ROOT / "upload_cap8.zip"

CAP8 = [
    "stage1_train_cap8.jsonl",
    "rag_finetune_data_cap8.jsonl",
    "rag_grpo_data_cap8.jsonl",
]
RETRIEVAL = [
    "retrieval_results_effort.json",
    "retrieval_results_clip_k5.json",
    "retrieval_results_clip_k10.json",
]
EXTRA = ["test.json", "_test_manifest.json", "_manifest.json"]


def rel_from_retrieval(p):
    n = p.replace("\\", "/")
    i = n.find("deepfakes_detection_datasets/")
    return ("images/" + n[i:]) if i >= 0 else n


def collect():
    rels = set()
    for name in CAP8:
        with open(DS / name, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                for im in json.loads(line).get("images", []):
                    if im:
                        rels.add(im.replace("\\", "/"))
    for name in RETRIEVAL:
        p = DS / name
        if not p.is_file():
            continue
        data = json.load(open(p, encoding="utf-8"))
        for e in data.get("detailed_results", []):
            rels.add(rel_from_retrieval(e.get("image_path", "")))
    return sorted(rels)


def main():
    rels = collect()
    missing = [r for r in rels if not (ROOT / r).is_file()]
    total = sum((ROOT / r).stat().st_size for r in rels if (ROOT / r).is_file())
    print(f"unique images: {len(rels)}")
    print(f"missing      : {len(missing)}")
    print(f"images size  : {total / 2**30:.2f} GB")
    if missing:
        print("missing sample:", missing[:10])
    if os.environ.get("DRY") == "1":
        return

    with zipfile.ZipFile(OUT, "w", allowZip64=True) as zf:
        for i, r in enumerate(rels, 1):
            src = ROOT / r
            if src.is_file():
                zf.write(src, r, compress_type=zipfile.ZIP_STORED)
            if i % 2000 == 0:
                print(f"  {i}/{len(rels)} images...", flush=True)
        for name in CAP8 + RETRIEVAL + EXTRA:
            src = DS / name
            if src.is_file():
                zf.write(src, f"datasets/{name}", compress_type=zipfile.ZIP_DEFLATED)
        pkg = ROOT / "paper_repro"
        for p in pkg.rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                zf.write(p, str(p.relative_to(ROOT)), compress_type=zipfile.ZIP_DEFLATED)
    print(f"wrote {OUT} ({OUT.stat().st_size / 2**30:.2f} GB)")


if __name__ == "__main__":
    main()
