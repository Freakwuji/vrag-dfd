"""P3 实现：检索评估 harness。

读 FKD（knowledge_base/<version>/）与 query 集，用指定骨干提 query 特征，FAISS 取 top-k，
计算 precision@k / label_acc@k / mAP，并按 category / source_dataset 分组；缓存 query 特征。

额外输出 top50.jsonl（每条 query 的 50 个候选），供 reranker 训练/打分。

用法：
  python scripts_run/retrieval_eval.py \
    --kb knowledge_base/ffpp_df40_effort \
    --queries data/test.json \
    --image-root data/test_frames \
    --backbone effort \
    --model models/clip/ckpt_ffpp_df40.pth \
    --k 3,5,10 \
    --out deepfake_RAG/results/eval-ffpp-df40-effort

CLIP-LoRA（合并版）用 --backbone clip --clip-model models/clip/clip_lora_ffpp_df40_merged。
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

import faiss
import numpy as np

_ROOT = Path(__file__).resolve().parents[1]
_DEEPFK = _ROOT / "deepfake_RAG"
sys.path.insert(0, str(_DEEPFK))
from labels import label_to_real_fake  # noqa: E402
from multimodal_rag import DeepfakeRAGDatabase, FeatureExtractor, resolve_image_path  # noqa: E402


def load_queries(queries_path: str, image_root: str) -> list:
    """返回 [{image_path(abs), true_label, video_id, category, source_dataset}]。"""
    qp = Path(queries_path)
    queries = []
    if qp.suffix == ".jsonl":
        for line in open(qp, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            o = json.loads(line)
            imgs = o.get("images") or o.get("query_image") or []
            if isinstance(imgs, str):
                imgs = [imgs]
            if not imgs:
                continue
            for imp in imgs:
                full = resolve_image_path(image_root, imp)
                queries.append({
                    "image_path": str(full),
                    "true_label": o.get("label", ""),
                    "video_id": o.get("video_id", ""),
                    "category": o.get("category", ""),
                    "source_dataset": o.get("source_dataset", ""),
                })
    else:
        data = json.load(open(qp, encoding="utf-8"))
        tt = data.get("test", data)
        # FF++ 结构：{category: {test: {video_id: {frames, label}}}}
        for cat, cd in tt.items():
            td = cd.get("test", cd) if isinstance(cd, dict) else {}
            for vid, vi in td.items():
                label = vi.get("label", cat) if isinstance(vi, dict) else cat
                frames = vi.get("frames", []) if isinstance(vi, dict) else []
                for fp in frames:
                    full = resolve_image_path(image_root, fp)
                    queries.append({
                        "image_path": str(full),
                        "true_label": label,
                        "video_id": vid,
                        "category": cat,
                        "source_dataset": "ffpp",
                    })
    return queries


def compute_metrics(preds: list, k_list: list) -> dict:
    """preds: [{true_label, topk_labels, topk_sims}] -> per-k 指标。"""
    summ = {}
    for k in k_list:
        p_at_k, lab_acc, ap_list = [], [], []
        for p in preds:
            labels = p["topk_labels"][:k]
            sims = p["topk_sims"][:k]
            tl = p["true_label"]
            # precision@k：exact label match
            p_at_k.append(sum(1 for l in labels if l == tl) / max(len(labels), 1))
            # label_acc@k：多数票 real/fake 是否等于真标签 real/fake
            if labels:
                votes = sum(1 for l in labels if label_to_real_fake(l) == "Fake")
                pred_fake = votes > len(labels) / 2
                true_fake = label_to_real_fake(tl) == "Fake"
                lab_acc.append(1.0 if pred_fake == true_fake else 0.0)
            # AP（以 exact label match 为相关性）
            rel = [1.0 if l == tl else 0.0 for l in labels]
            ap_list.append(average_precision(rel))
        summ[k] = {
            "precision@k": float(np.mean(p_at_k)) if p_at_k else 0.0,
            "label_acc@k": float(np.mean(lab_acc)) if lab_acc else 0.0,
            "mAP": float(np.mean(ap_list)) if ap_list else 0.0,
        }
    return summ


def average_precision(rel: list) -> float:
    n_pos = sum(rel)
    if n_pos == 0:
        return 0.0
    hits, ap = 0, 0.0
    for i, r in enumerate(rel, 1):
        if r:
            hits += 1
            ap += hits / i
    return ap / n_pos


def adaptive_k(sims, labels, policy, min_k=3, max_k=10, tau=0.62, tau_r=0.55, rerank_scores=None):
    """自适应 top-k：返回该 query 实际使用的 k（∈[min_k, max_k]，且 ≤ len(sims)）。"""
    n = len(sims)
    if n == 0:
        return 0
    sims = np.asarray(sims, dtype=float)

    if policy == "similarity_threshold":
        keep = int(np.sum(sims >= tau))
        return max(min_k, min(keep, max_k, n))

    if policy == "elbow":
        order = np.argsort(-sims)
        if n >= 2:
            gaps = sims[order[:-1]] - sims[order[1:]]
            k = int(np.argmax(gaps)) + 1
            return max(min_k, min(k, max_k, n))
        return min(n, max_k)

    if policy == "rerank_threshold":
        if rerank_scores is not None:
            keep = int(np.sum(np.asarray(rerank_scores) >= tau_r))
            return max(min_k, min(keep, max_k, n))
        # 无 rerank_score 时回退到相似度阈值
        keep = int(np.sum(sims >= tau))
        return max(min_k, min(keep, max_k, n))

    if policy == "entropy":
        from collections import Counter
        cnt = Counter(labels[:max_k])
        total = sum(cnt.values())
        if total == 0:
            return min_k
        p = np.array([c / total for c in cnt.values()])
        ent = float(-(p * np.log(p + 1e-9)).sum())
        c_log = np.log(max(len(cnt), 2)) + 1e-9
        k = int(min_k + (ent / c_log) * (max_k - min_k))
        return max(min_k, min(k, max_k, n))

    return min_k


def main():
    ap = argparse.ArgumentParser(description="检索评估 harness（P3）")
    ap.add_argument("--kb", required=True)
    ap.add_argument("--queries", required=True)
    ap.add_argument("--image-root", default="data/test_frames")
    ap.add_argument("--backbone", default="effort", choices=["effort", "clip"])
    ap.add_argument("--model", default="", help="effort 骨干的 ckpt 路径")
    ap.add_argument("--clip-model", default=str(_ROOT / "models" / "clip" / "clip-vit-large-patch14"),
                    help="clip 骨干的模型目录（CLIP-LoRA 合并版）")
    ap.add_argument("--k", default="3,5,10")
    ap.add_argument("--top-n", type=int, default=50, help="reranker 候选数（额外输出 top50）")
    ap.add_argument("--adaptive-config", default="", help="自适应 top-k 配置 JSON（如 configs/adaptive_k_v1.example.json）")
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--batch-size", type=int, default=32)
    args = ap.parse_args()

    k_list = [int(x) for x in args.k.split(",") if x.strip()]
    if not k_list:
        raise SystemExit("--k 不能为空")

    # 加载 FKD
    db = DeepfakeRAGDatabase()
    db.load_database(args.kb)
    print(f"FKD 加载：{db.feature_dim} 维 / {len(db.metadata)} 条", flush=True)

    # 骨干
    model_path = args.model or None
    if args.backbone == "effort" and not model_path:
        # 尝试从 manifest 读 checkpoint
        man = Path(args.kb) / "manifest.json"
        if man.is_file():
            model_path = json.load(open(man, encoding="utf-8")).get("checkpoint", "")
    if args.backbone == "effort" and not model_path:
        raise SystemExit("effort 骨干需 --model（或 kb 目录下有 manifest.json 提供 checkpoint）")

    ext = FeatureExtractor(
        backbone=args.backbone,
        model_path=model_path,
        clip_model=args.clip_model,
        device=args.device,
    )

    queries = load_queries(args.queries, args.image_root)
    valid = [q for q in queries if Path(q["image_path"]).is_file()]
    print(f"query 集：{len(queries)} 条，有效 {len(valid)} 条", flush=True)

    # 特征缓存
    out = Path(args.out)
    feat_dir = out / "features"
    feat_dir.mkdir(parents=True, exist_ok=True)
    cache_feat = feat_dir / "query_feats.npy"
    cache_paths = feat_dir / "query_paths.json"
    if cache_feat.is_file() and cache_paths.is_file():
        qfeats = np.load(cache_feat)
        cached_paths = json.load(open(cache_paths, encoding="utf-8"))
        cur_paths = [q["image_path"] for q in valid]
        if cached_paths == cur_paths:
            print("复用缓存 query 特征", flush=True)
        else:
            qfeats = None
    else:
        qfeats = None

    if qfeats is None:
        qfeats = ext.extract_batch_features([q["image_path"] for q in valid], args.batch_size).numpy().astype("float32")
        np.save(cache_feat, qfeats)
        json.dump([q["image_path"] for q in valid], open(cache_paths, "w", encoding="utf-8"))

    max_k = max(max(k_list), args.top_n)
    qfeats = qfeats / np.linalg.norm(qfeats, axis=1, keepdims=True)
    D, I = db.index.search(qfeats, max_k)

    # 自适应 top-k 配置
    adaptive_cfg = {}
    if args.adaptive_config:
        adaptive_cfg = json.load(open(args.adaptive_config, encoding="utf-8"))
        adaptive_cfg["_policy"] = adaptive_cfg.get("policy", "similarity_threshold")

    per_query = []
    top50 = []
    for qi, q in enumerate(valid):
        sims = D[qi].tolist()
        idxs = I[qi]
        meta_list = [db.metadata[i] for i in idxs]
        labels = [m.get("label", "") for m in meta_list]
        k_used = None
        if adaptive_cfg:
            k_used = adaptive_k(
                sims, labels,
                adaptive_cfg["_policy"],
                int(adaptive_cfg.get("min_k", 3)),
                int(adaptive_cfg.get("max_k", 10)),
                float(adaptive_cfg.get("tau", 0.62)),
                float(adaptive_cfg.get("tau_r", 0.55)),
            )
        per_query.append({
            "query_image": q["image_path"],
            "true_label": q["true_label"],
            "video_id": q["video_id"],
            "category": q["category"],
            "source_dataset": q["source_dataset"],
            "topk_labels": labels,
            "topk_sims": sims,
            "k_used": k_used,
            "top_k_results": [
                {"similarity": s, "label": m.get("label", ""), "video_id": m.get("video_id", ""),
                 "image_path": m.get("image_path", ""), "annotation": m.get("annotation", ""),
                 "source_dataset": m.get("source_dataset", "")}
                for s, m in zip(sims, meta_list)
            ],
        })
        top50.append({
            "query_image": q["image_path"],
            "true_label": q["true_label"],
            "video_id": q["video_id"],
            "category": q["category"],
            "source_dataset": q["source_dataset"],
            "candidates": [
                {"similarity": s, "label": m.get("label", ""), "video_id": m.get("video_id", ""),
                 "image_path": m.get("image_path", ""), "annotation": m.get("annotation", ""),
                 "source_dataset": m.get("source_dataset", ""), "rank": r}
                for r, (s, m) in enumerate(zip(sims, meta_list), 1)
            ],
        })

    summary = {
        "kb": args.kb,
        "backbone": args.backbone,
        "n_queries": len(valid),
        "k_list": k_list,
        "overall": compute_metrics(per_query, k_list),
    }
    # 分组（按 category）
    by_cat = defaultdict(list)
    for p in per_query:
        by_cat[p["category"] or "(unknown)"].append(p)
    summary["by_category"] = {
        g: compute_metrics(ps, k_list) for g, ps in sorted(by_cat.items())
    }

    # 自适应 top-k 统计
    if adaptive_cfg:
        ks = [p["k_used"] for p in per_query if p["k_used"] is not None]
        summary["adaptive"] = {
            "policy": adaptive_cfg["_policy"],
            "n_queries": len(ks),
            "avg_k": float(np.mean(ks)) if ks else 0.0,
            "k_distribution": {str(k): int(ks.count(k)) for k in sorted(set(ks))},
        }

    with open(out / "per_query.jsonl", "w", encoding="utf-8") as f:
        for p in per_query:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with open(out / "top50.jsonl", "w", encoding="utf-8") as f:
        for p in top50:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with open(out / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("=== overall ===", flush=True)
    for k, m in summary["overall"].items():
        print(f"k={k}: precision@{k}={m['precision@k']:.4f} label_acc@{k}={m['label_acc@k']:.4f} mAP={m['mAP']:.4f}", flush=True)
    print(f"输出 -> {out}", flush=True)


if __name__ == "__main__":
    main()
