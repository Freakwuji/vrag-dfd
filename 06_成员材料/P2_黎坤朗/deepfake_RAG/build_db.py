"""建库：用指定骨干（effort / clip_lora）对建库集提特征 + 建 FAISS 库 + 写 manifest.json。

与 deepfake_RAG/multimodal_rag.py 共用同一个 FeatureExtractor，保证「建库特征」与
「检索时 query 特征」完全同源。输出：
  faiss_index.bin / metadata.pkl / metadata_readable.json / stats.json / manifest.json

用法：
  # SVD-Effort
  python deepfake_RAG/build_db.py \
    --backbone effort \
    --ckpt models/clip/ckpt_ffpp_df40.pth \
    --annotation annotations/annotations_ffpp_df40.json \
    --image_root . \
    --out knowledge_base/ffpp_df40_effort \
    --manifest-version ffpp_df40_effort

  # CLIP-LoRA（合并后的完整 CLIP 目录）
  python deepfake_RAG/build_db.py \
    --backbone clip_lora \
    --clip_model models/clip/clip_lora_ffpp_df40_merged \
    --annotation annotations/annotations_ffpp_df40.json \
    --image_root . \
    --out knowledge_base/ffpp_df40_clip_lora \
    --manifest-version ffpp_df40_clip_lora
"""
import argparse
import hashlib
import json
import pickle
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import faiss
import numpy as np
import torch

from effort_detector import _CLIP_MODEL as EFFORT_CLIP_BASE
from multimodal_rag import FeatureExtractor, resolve_image_path

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent

# metadata 里写入的字段（build 阶段消费 label/source_dataset/source_id 等）
_META_KEYS = [
    "image_path", "label", "video_id", "annotation",
    "source_dataset", "manipulation_type", "source_id", "original_path",
]


def _md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backbone", default="effort", choices=["effort", "clip_lora"],
                    help="effort=SVDEffortDetector；clip_lora=合并后的 CLIP 视觉塔")
    ap.add_argument("--ckpt", default=str(_ROOT / "models" / "clip" / "ckpt_best.pth"),
                    help="effort 骨干的残差+head 权重")
    ap.add_argument("--clip_model", default=str(_ROOT / "models" / "clip" / "clip-vit-large-patch14"),
                    help="clip_lora 骨干的合并版 CLIP 目录")
    ap.add_argument("--annotation", default=str(_ROOT / "annotations" / "annotations_build.json"))
    ap.add_argument("--image_root", default=".")
    ap.add_argument("--out", default=str(_ROOT / "knowledge_base" / "ffpp_effort"))
    ap.add_argument("--batch_size", type=int, default=32)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--manifest-version", default="", help="manifest.json 的 version 字段")
    args = ap.parse_args()

    if args.backbone == "effort":
        model_path = args.ckpt
        clip_model = EFFORT_CLIP_BASE
        if not Path(args.ckpt).is_file():
            raise SystemExit(f"找不到 effort checkpoint: {args.ckpt}")
    else:  # clip_lora
        model_path = None
        clip_model = args.clip_model
        if not Path(args.clip_model).is_dir():
            raise SystemExit(f"找不到合并版 CLIP 目录: {args.clip_model}")

    print(f"加载骨干: {args.backbone}（clip_model={clip_model}）", flush=True)
    ext = FeatureExtractor(
        backbone="effort" if args.backbone == "effort" else "clip",
        model_path=model_path,
        clip_model=clip_model,
        device=args.device,
    )

    with open(args.annotation, encoding="utf-8") as f:
        data = json.load(f)

    paths, meta = [], []
    for it in data:
        p = resolve_image_path(args.image_root, it.get("image_path", ""))
        if not p.is_file():
            continue
        paths.append(str(p))
        meta.append({k: it.get(k, "") for k in _META_KEYS})

    print(f"有效图像 {len(paths)} 张，开始提特征 ...", flush=True)
    feats = ext.extract_batch_features(paths, args.batch_size).numpy().astype("float32")
    norms = np.linalg.norm(feats, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    feats = feats / norms

    index = faiss.IndexFlatIP(1024)
    index.add(feats)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(out / "faiss_index.bin"))
    with open(out / "metadata.pkl", "wb") as f:
        pickle.dump(meta, f)
    with open(out / "metadata_readable.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    label_stats = defaultdict(int)
    source_stats = defaultdict(int)
    for m in meta:
        label_stats[m["label"]] += 1
        source_stats[m.get("source_dataset", "") or "unknown"] += 1
    stats = {
        "feature_dim": 1024,
        "num_vectors": len(meta),
        "label_stats": dict(label_stats),
        "source_stats": dict(source_stats),
    }
    with open(out / "stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    # manifest.json（P2 → P3 同源校验依据）
    files = {
        "faiss_index": "faiss_index.bin",
        "metadata": "metadata.pkl",
        "metadata_readable": "metadata_readable.json",
        "stats": "stats.json",
    }
    checksum = {name: _md5(out / fn) for name, fn in files.items()}
    manifest = {
        "version": args.manifest_version or out.name,
        "backbone": args.backbone,
        "checkpoint": args.ckpt if args.backbone == "effort" else args.clip_model,
        "clip_base": clip_model,
        "clip_revision": "",  # 本地目录无 revision；用 HF 名时填写 commit hash
        "feature_dim": 1024,
        "num_vectors": len(meta),
        "label_stats": dict(label_stats),
        "source_stats": dict(source_stats),
        "files": files,
        "checksum": checksum,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "notes": f"built with build_db.py --backbone {args.backbone}",
    }
    with open(out / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    print(f"建库完成：{len(meta)} 条 -> {out}", flush=True)
    print("标签分布:", dict(label_stats), flush=True)
    print("来源分布:", dict(source_stats), flush=True)


if __name__ == "__main__":
    main()
