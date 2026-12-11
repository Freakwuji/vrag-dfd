"""指标计算：帧级 AUC、视频级 AUC、Acc（替代原 utils/get_metric.py）。

修复了原脚本的几处问题：
- query_image 取错结构（原为 query_image[0]，本实现按字符串路径解析）；
- y_pred / verdict 缺省时的 KeyError；
- 仅一个类别时的 AUC 退化处理。
"""
import json
from collections import defaultdict

import numpy as np
from sklearn import metrics as skmetrics


def read_jsonl(path: str):
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def video_key(image_path: str) -> str:
    """从图像路径提取视频标识（与原 get_metric.py 的 [-5:-1] 逻辑一致，含兜底）。"""
    parts = image_path.replace("\\", "/").split("/")
    if len(parts) >= 5:
        return "/".join(parts[-5:-1])
    return "/".join(parts[:-1]) if len(parts) > 1 else parts[0]


def _safe_auc(y_true, y_pred) -> float:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if len(y_true) == 0 or len(np.unique(y_true)) < 2:
        return float("nan")
    return float(skmetrics.roc_auc_score(y_true, y_pred))


def _compute_from_records(records) -> dict:
    y_true, y_pred = [], []
    video_scores = defaultdict(lambda: {"label_sum": 0.0, "pred_sum": 0.0, "n": 0})
    per_class = defaultdict(lambda: {"total": 0, "correct": 0})
    valid = 0

    for rec in records:
        label = str(rec.get("label", "")).upper()
        verdict = str(rec.get("verdict", "")).upper()
        y_label = rec.get("y_label", -1)
        y_pred_val = float(rec.get("y_pred", 0.5))
        qi = rec.get("query_image", "")
        if not qi:
            continue

        if verdict in ("FAKE", "REAL") and label in ("FAKE", "REAL"):
            valid += 1
            per_class[label]["total"] += 1
            if verdict == label:
                per_class[label]["correct"] += 1

        y_true.append(y_label)
        y_pred.append(y_pred_val)

        vk = video_key(qi)
        video_scores[vk]["label_sum"] += y_label
        video_scores[vk]["pred_sum"] += y_pred_val
        video_scores[vk]["n"] += 1

    frame_auc = _safe_auc(y_true, y_pred)

    v_label, v_pred = [], []
    for s in video_scores.values():
        if s["n"] > 0:
            v_label.append(s["label_sum"] / s["n"])
            v_pred.append(s["pred_sum"] / s["n"])
    video_auc = _safe_auc(v_label, v_pred)

    overall_acc = (sum(p["correct"] for p in per_class.values()) / valid) if valid else float("nan")
    mean_fake_prob = (sum(y_pred) / len(y_pred)) if y_pred else float("nan")

    result = {
        "frame_auc": frame_auc,
        "video_auc": video_auc,
        "accuracy": overall_acc,
        "valid_samples": valid,
        "total_records": len(records),
        "mean_fake_prob": mean_fake_prob,
        "per_class": {
            lbl: {"accuracy": p["correct"] / p["total"] if p["total"] else float("nan"),
                  "correct": p["correct"], "total": p["total"]}
            for lbl, p in per_class.items()
        },
    }
    return result


def compute_metrics(jsonl_path: str) -> dict:
    return _compute_from_records(read_jsonl(jsonl_path))


def compute_metrics_by_group(jsonl_path: str, group_key: str = "category") -> dict:
    """按 JSONL 中的某个字段分组分别计算指标（如按 category / dataset）。"""
    groups = defaultdict(list)
    for rec in read_jsonl(jsonl_path):
        groups[str(rec.get(group_key, "") or "(unknown)")].append(rec)
    return {g: _compute_from_records(rs) for g, rs in groups.items()}


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("用法: python metrics.py <results.jsonl>")
        sys.exit(1)
    res = compute_metrics(sys.argv[1])
    print(f"Frame-level AUC : {res['frame_auc']}")
    print(f"Video-level AUC : {res['video_auc']}")
    print(f"Accuracy        : {res['accuracy']}")
    print(f"Valid samples   : {res['valid_samples']}")
    for lbl, p in res["per_class"].items():
        print(f"  {lbl}: acc={p['accuracy']} ({p['correct']}/{p['total']})")
