"""P3 实现：检索 reranker（top-50 -> top-k）。

train：读 retrieval_eval.py 输出的 top50.jsonl（每行 query + candidates），构造
query–candidate 对，按 config.features 算特征，目标 = candidate.label == query.true_label，
按源切 train/val，训练 sklearn 模型并做「只用标签 / 只用相似度 / 完整特征」消融。

score：读 top50.jsonl，用训练好的模型给每个 candidate 打 rerank_score，按分排序，
截断到 output_top_k，输出带 rerank_score / rank_before / rank_after 的结果。

注意：config 模板里的 `annotation_cosine`（query 无 annotation）与 `candidate_effort_prob`
（FKD 只存特征不存 prob）在运行时不可得，会降级为常量并告警；`source_distance` 用
same_source/same_dataset 的 0/1 近似。
"""
import argparse
import json
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
from labels import label_to_real_fake  # noqa: E402


def _similarity_entropy(sims):
    s = np.asarray(sims, dtype=float)
    if s.size == 0:
        return 0.0
    s = s - s.max()
    e = np.exp(s)
    p = e / e.sum()
    p = p[p > 0]
    return float(-(p * np.log(p)).sum())


def source_key(query):
    vid = (query.get("video_id") or "")
    if not vid:
        return "src:" + str(query.get("query_image", ""))
    # DF40 source_id 已含前缀；FF++ video_id 形如 X_Y
    sid = query.get("source_id") or (vid.split("_")[0] if "_" in vid else vid)
    return str(sid)


def build_features(query, candidates, feature_names, degraded):
    """返回 (X, y)。X: [n_cand, n_feat]，y: candidate label 是否等于 query true_label。"""
    sims = [c.get("similarity", 0.0) for c in candidates]
    top1 = sims[0] if sims else 0.0
    entropy = _similarity_entropy(sims)
    q_true = query.get("true_label", "")
    q_ds = query.get("source_dataset", "")
    q_src = source_key(query)

    X, y = [], []
    for i, c in enumerate(candidates):
        row = []
        for name in feature_names:
            if name == "similarity":
                v = float(c.get("similarity", 0.0))
            elif name == "rank":
                v = float(c.get("rank", i + 1))
            elif name == "top1_gap":
                v = float(c.get("similarity", 0.0)) - top1
            elif name == "similarity_entropy":
                v = entropy
            elif name == "candidate_is_real":
                v = 1.0 if label_to_real_fake(c.get("label", "")) == "Real" else 0.0
            elif name == "candidate_effort_prob":
                v = float(c.get("effort_prob", 0.5))
                degraded["candidate_effort_prob"] = True
            elif name == "annotation_cosine":
                v = float(c.get("annotation_cosine", 0.0))
                degraded["annotation_cosine"] = True
            elif name == "source_distance":
                cs = c.get("source_dataset", "")
                cv = c.get("video_id", "")
                csrc = str(c.get("source_id") or (cv.split("_")[0] if "_" in cv else cv))
                v = 1.0 if csrc == q_src else 0.0
                if cs and q_ds:
                    v = 1.0 if cs == q_ds else v
            else:
                v = 0.0
            row.append(v)
        X.append(row)
        y.append(1.0 if c.get("label", "") == q_true else 0.0)
    return np.asarray(X, dtype=float), np.asarray(y, dtype=float)


def make_model(kind):
    if kind in ("hist_gradient_boosting", "hgb", "hist"):
        return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, random_state=42)
    if kind in ("logistic", "logreg", "lr"):
        return LogisticRegression(max_iter=500)
    return HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, random_state=42)


def split_by_source(records, seed=42):
    rng = np.random.default_rng(seed)
    by = defaultdict(list)
    for r in records:
        by[source_key(r)].append(r)
    keys = list(by.keys())
    rng.shuffle(keys)
    n_val = max(1, int(len(keys) * 0.2))
    val_keys = set(keys[:n_val])
    tr, va = [], []
    for k, rs in by.items():
        (va if k in val_keys else tr).extend(rs)
    return tr, va


def cmd_train(args):
    cfg = json.load(open(args.config, encoding="utf-8"))
    features = cfg.get("features", [])
    model_kind = cfg.get("model", "hist_gradient_boosting")
    top_n = int(cfg.get("candidate_top_n", 50))

    queries = [json.loads(l) for l in open(args.train, encoding="utf-8") if l.strip()]

    degraded = {}
    records = []
    for q in queries:
        cands = q.get("candidates", [])[:top_n]
        if not cands:
            continue
        X, y = build_features(q, cands, features, degraded)
        for i in range(len(cands)):
            records.append({"X": X[i], "y": y[i], "src": source_key(q)})

    tr, va = split_by_source(records)
    if not tr or not va:
        # 源太少时退化为随机切
        rng = np.random.default_rng(42)
        idx = rng.permutation(len(records))
        nv = max(1, int(len(records) * 0.2))
        tr = [records[i] for i in idx[nv:]]
        va = [records[i] for i in idx[:nv]]

    X_tr = np.vstack([r["X"] for r in tr])
    y_tr = np.array([r["y"] for r in tr])
    X_va = np.vstack([r["X"] for r in va])
    y_va = np.array([r["y"] for r in va])

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # 完整特征
    model = make_model(model_kind)
    model.fit(X_tr, y_tr)
    p_va = model.predict_proba(X_va)[:, 1]
    full_ap = float(average_precision_score(y_va, p_va))
    full_auc = float(roc_auc_score(y_va, p_va)) if len(set(y_va)) > 1 else 0.5

    # 消融：只用 similarity（第 0 个特征，若存在）
    ablation = {"full": {"ap": full_ap, "auc": full_auc}}
    if "similarity" in features:
        j = features.index("similarity")
        m = make_model(model_kind)
        m.fit(X_tr[:, j:j + 1], y_tr)
        ap = float(average_precision_score(y_va, m.predict_proba(X_va[:, j:j + 1])[:, 1]))
        ablation["similarity_only"] = {"ap": ap}
    if "candidate_is_real" in features:
        j = features.index("candidate_is_real")
        m = make_model(model_kind)
        m.fit(X_tr[:, j:j + 1], y_tr)
        ap = float(average_precision_score(y_va, m.predict_proba(X_va[:, j:j + 1])[:, 1]))
        ablation["label_only"] = {"ap": ap}

    # 保存
    with open(out / "model.pkl", "wb") as f:
        pickle.dump(model, f)
    meta = {
        "feature_names": features,
        "model": model_kind,
        "top_n": top_n,
        "val": {"n": len(va), "ap": full_ap, "auc": full_auc},
        "ablation": ablation,
        "degraded_features": {k: "constant fallback" for k in degraded},
        "config": cfg,
    }
    with open(out / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"reranker 训练完成 -> {out}", flush=True)
    print(f"val: AP={full_ap:.4f} AUC={full_auc:.4f}", flush=True)
    print("消融:", json.dumps(ablation, ensure_ascii=False, indent=2), flush=True)
    if degraded:
        print("降级特征（不可得，置常量）:", sorted(degraded), flush=True)


def cmd_score(args):
    out = Path(args.out)
    meta = json.load(open(Path(args.model) / "meta.json", encoding="utf-8"))
    features = meta["feature_names"]
    top_n = int(meta.get("top_n", 50))
    output_k = int(meta.get("config", {}).get("output_top_k", 5))
    with open(Path(args.model) / "model.pkl", "rb") as f:
        model = pickle.load(f)

    queries = [json.loads(l) for l in open(args.input, encoding="utf-8") if l.strip()]
    degraded = {}
    out_rows = []
    for q in queries:
        cands = q.get("candidates", [])[:top_n]
        if not cands:
            continue
        X, _ = build_features(q, cands, features, degraded)
        scores = model.predict_proba(X)[:, 1]
        order = np.argsort(-scores)
        reranked = []
        for new_rank, idx in enumerate(order, 1):
            c = cands[int(idx)]
            c = dict(c)
            c["rerank_score"] = float(scores[int(idx)])
            c["rank_before"] = c.get("rank", int(idx) + 1)
            c["rank_after"] = new_rank
            reranked.append(c)
        out_rows.append({
            "query_image": q.get("query_image", ""),
            "true_label": q.get("true_label", ""),
            "top_k_results": reranked[:output_k],
            "top50_reranked": reranked,
        })

    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for r in out_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"reranker 打分完成：{len(out_rows)} 条 -> {out}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="检索 reranker（P3）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_train = sub.add_parser("train")
    p_train.add_argument("--train", required=True)
    p_train.add_argument("--config", default="configs/reranker_rr-v1.example.json")
    p_train.add_argument("--out", required=True)
    p_train.set_defaults(func=cmd_train)

    p_score = sub.add_parser("score")
    p_score.add_argument("--input", required=True)
    p_score.add_argument("--model", required=True)
    p_score.add_argument("--out", required=True)
    p_score.set_defaults(func=cmd_score)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
