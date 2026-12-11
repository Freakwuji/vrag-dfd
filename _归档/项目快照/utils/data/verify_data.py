"""校验重写后的训练数据：样本数、测试源是否清零、图片是否存在、标签分布。

用法：
  python utils/data/verify_data.py            # 本机 F 盘
  TRAIN_ROOT=/root/autodl-tmp/VRAG-DFD-train python utils/data/verify_data.py
"""
import json
import os
import random
from collections import Counter
from pathlib import Path

TRAIN_ROOT = Path(os.environ.get("TRAIN_ROOT", r"F:/VRAG-DFD-train"))
DATASETS = TRAIN_ROOT / "datasets"
TEST_JSON = Path(os.environ.get("TEST_JSON", str(TRAIN_ROOT / "datasets" / "test.json")))
BS = "\\"


def test_sources():
    data = json.load(open(TEST_JSON, encoding="utf-8"))["test"]
    return {str(v).split("_")[0] for cd in data.values() for v in cd.get("test", {})}


def source_of(im):
    p = im.replace(BS, "/").split("/")
    # images/deepfakes_detection_datasets/FaceForensics++/.../<vid>/<frame>
    return p[-2].split("_")[0] if len(p) >= 2 else ""


def main():
    skip = test_sources()
    default_names = [
        "stage1_train.jsonl", "rag_finetune_data.jsonl", "rag_grpo_data.jsonl",
        "stage1_train_cap8.jsonl", "rag_finetune_data_cap8.jsonl", "rag_grpo_data_cap8.jsonl",
        "stage1_train_cap4.jsonl", "rag_finetune_data_cap4.jsonl", "rag_grpo_data_cap4.jsonl",
    ]
    env_names = os.environ.get("DATASETS", "")
    names = [n.strip() for n in env_names.split(",") if n.strip()] if env_names else default_names
    for name in names:
        path = DATASETS / name
        if not path.is_file():
            continue
        recs = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
        labels = Counter()
        overlap = 0
        missing = 0
        checked = 0
        random.seed(0)
        for r in recs:
            ims = r.get("images", [])
            if ims and source_of(ims[0]) in skip:
                overlap += 1
            # 标签：original_sequences -> Real，其余 Fake
            labels["Real" if "/original_sequences/" in (ims[0] if ims else "") else "Fake"] += 1
        sample = random.sample(recs, min(200, len(recs)))
        for r in sample:
            for im in r.get("images", []):
                full = TRAIN_ROOT / im
                checked += 1
                if not full.is_file():
                    missing += 1
        print(f"{name}: records={len(recs)} labels={dict(labels)} "
              f"test_source_overlap={overlap} sample_missing={missing}/{checked}")
    print("OK")


if __name__ == "__main__":
    main()
