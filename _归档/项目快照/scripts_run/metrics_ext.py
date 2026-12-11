"""P4 实现：扩展指标（Acc / FAKE·REAL 召回 / 帧·视频 AUC / EER / AP / bootstrap 95% CI）。

读评估 JSONL（scripts_run/eval.py 等输出，字段见 interfaces/schemas/eval_record.schema.json），
输出符合 interfaces/schemas/metrics.schema.json 的 metrics.json。

- query_image 可能是 list（如 ["images/..."]），取 [0] 再解析；
- verdict/label 大小写不统一（FAKE/Fake），统一 normalize；
- 视频级：按 video_id 聚合连续分数（默认）或硬标签；
- CI 按 source 重采样（不按帧），避免同视频帧高度相关导致 CI 过窄；
- --score-type auto：y_pred 只有 0/1 时判 hard，否则 continuous。

用法：
  python scripts_run/metrics_ext.py \
    --input evaluation/results/eval/stage2_v2_pilot/effort_raw.jsonl \
    --out evaluation/results/metrics/stage2-v2-pilot/metrics.json \
    --bootstrap 1000 --score-type continuous --group-by category
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve


def norm(s) -> str:
    s = str(s).strip().upper()
    if "FAKE" in s:
        return "FAKE"
    if "REAL" in s:
        return "REAL"
    return s


def parse_query_image(o) -> str:
    qi = o.get("query_image", "")
    if isinstance(qi, (list, tuple)):
        qi = qi[0] if qi else ""
    return str(qi)


def derive_ids(qi: str):
    """从 query_image 路径推导 video_id / source_id / category / source_dataset。

    video_id 用 metrics.py 的 [-5:-1]（含 method 层），避免同源不同伪造方法合并；
    source_id 用倒数第 2 层的 `X_Y -> X`，对应 FF++ 源视频编号。
    """
    parts = qi.replace("\\", "/").split("/")
    video_id = "/".join(parts[-5:-1]) if len(parts) >= 5 else "/".join(parts[:-1])
    source_id = parts[-2].split("_")[0] if len(parts) >= 2 else ""
    # FF++ 路径含 manipulated_sequences/<method>/...；external 含 data/external/test/<dataset>/
    category = ""
    source_dataset = "ffpp"
    if "manipulated_sequences" in parts:
        i = parts.index("manipulated_sequences")
        category = parts[i + 1] if i + 1 < len(parts) else ""
    elif "original_sequences" in parts:
        category = "real"
    elif "external/test" in qi:
        source_dataset = parts[parts.index("test") + 1] if "test" in parts else "ffpp"
        category = source_dataset
    return video_id, source_id, category, source_dataset


def compute_metrics(records, score_type="continuous"):
    """records: list of dict（含 y_label/y_pred/label/verdict/query_image/video_id/source_id...）。"""
    y_true, y_pred = [], []
    per_class = defaultdict(lambda: {"total": 0, "correct": 0})
    video_scores = defaultdict(lambda: {"lab": [], "pred": []})
    valid = 0

    for r in records:
        lab = norm(r.get("label", ""))
        ver = norm(r.get("verdict", ""))
        yl = r.get("y_label", -1)
        yp = float(r.get("y_pred", 0.5))
        vid = r.get("video_id", "") or r.get("_video_id", "")

        if ver in ("FAKE", "REAL") and lab in ("FAKE", "REAL"):
            valid += 1
            per_class[lab]["total"] += 1
            if ver == lab:
                per_class[lab]["correct"] += 1

        if yl in (0, 1):
            y_true.append(int(yl))
            y_pred.append(yp)
            if vid:
                video_scores[vid]["lab"].append(int(yl))
                video_scores[vid]["pred"].append(yp)

    n = len(y_true)
    if n == 0:
        return {"n": 0}

    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)

    # 帧 AUC
    frame_auc = float(roc_auc_score(y_true, y_pred)) if len(np.unique(y_true)) > 1 else float("nan")

    # 视频 AUC：每视频取帧平均分（无论帧分数是硬还是软，视频分数都是连续平均）
    v_lab, v_pred = [], []
    for vid, vs in video_scores.items():
        lab = np.mean(vs["lab"])
        pred = np.mean(vs["pred"])
        v_lab.append(lab)
        v_pred.append(pred)
    v_lab = np.asarray(v_lab)
    v_pred = np.asarray(v_pred)
    video_auc = float(roc_auc_score(v_lab, v_pred)) if len(np.unique(v_lab)) > 1 else float("nan")

    # Acc / 召回
    acc = sum(p["correct"] for p in per_class.values()) / valid if valid else float("nan")
    fake = per_class.get("FAKE", {"total": 0, "correct": 0})
    real = per_class.get("REAL", {"total": 0, "correct": 0})
    fake_recall = fake["correct"] / fake["total"] if fake["total"] else float("nan")
    real_recall = real["correct"] / real["total"] if real["total"] else float("nan")

    # EER
    eer = float("nan")
    if len(np.unique(y_true)) > 1:
        fpr, tpr, _ = roc_curve(y_true, y_pred, pos_label=1)
        fnr = 1.0 - tpr
        idx = np.nanargmin(np.abs(fpr - fnr))
        eer = float((fpr[idx] + fnr[idx]) / 2.0)

    ap = float(average_precision_score(y_true, y_pred))

    return {
        "n": n,
        "frame_auc": frame_auc,
        "video_auc": video_auc,
        "acc": acc,
        "fake_recall": fake_recall,
        "real_recall": real_recall,
        "eer": eer,
        "ap": ap,
    }


def bootstrap_ci(records, score_type, n_boot=1000, seed=42):
    """按 source 重采样算 CI。"""
    rng = np.random.default_rng(seed)
    by_source = defaultdict(list)
    for r in records:
        by_source[r.get("_source_id", "")].append(r)
    sources = list(by_source.keys())
    if len(sources) <= 1:
        return {}
    stat_keys = ["frame_auc", "video_auc", "acc", "eer", "ap"]
    stats = {k: [] for k in stat_keys}
    for _ in range(n_boot):
        picked = rng.choice(sources, size=len(sources), replace=True)
        sample = [r for s in picked for r in by_source[s]]
        m = compute_metrics(sample, score_type)
        for k in stat_keys:
            stats[k].append(m.get(k, float("nan")))
    ci = {}
    for k in stat_keys:
        vals = np.asarray([v for v in stats[k] if v == v], dtype=float)
        if len(vals):
            ci[k] = [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]
    return ci


def main():
    ap = argparse.ArgumentParser(description="EER/AP/bootstrap CI（P4）")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--group-by", default="", help="category / source_dataset / video_id / 空=不分组")
    ap.add_argument("--score-type", default="auto", choices=["auto", "continuous", "hard"])
    args = ap.parse_args()

    records = []
    for line in open(args.input, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        o = json.loads(line)
        qi = parse_query_image(o)
        video_id, source_id, category, source_dataset = derive_ids(qi)
        o["_video_id"] = video_id
        o["_source_id"] = source_id
        o["_category"] = category
        o["_source_dataset"] = source_dataset
        records.append(o)

    # score type 推断
    if args.score_type == "auto":
        vals = {round(float(r.get("y_pred", 0.5)), 6) for r in records}
        score_type = "hard" if vals <= {0.0, 1.0} else "continuous"
    else:
        score_type = args.score_type

    overall = compute_metrics(records, score_type)
    overall["run"] = Path(args.input).stem
    overall["score_type"] = score_type
    overall["group_by"] = args.group_by or ""
    if args.bootstrap > 0:
        overall["ci"] = bootstrap_ci(records, score_type, args.bootstrap)

    if args.group_by:
        groups = defaultdict(list)
        for r in records:
            key = r.get(f"_{args.group_by}", "") or "(unknown)"
            groups[key].append(r)
        overall["groups"] = {
            g: compute_metrics(rs, score_type) for g, rs in sorted(groups.items())
        }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(overall, f, ensure_ascii=False, indent=2)

    print(json.dumps(overall, ensure_ascii=False, indent=2), flush=True)
    print(f"metrics 已写 -> {out}", flush=True)


if __name__ == "__main__":
    main()
