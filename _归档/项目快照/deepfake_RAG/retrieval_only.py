"""纯检索基线：只用 RAG 检索结果的 kNN 投票判真/假，完全不经过 LLM。

用途：把「检索质量」从「LLM 质量」里剥离出来单独量化。
现在检测逻辑已统一到 retrieval_detector.py（`python deepfake_RAG/demo.py detect`），
本脚本保留为便捷入口：默认输出到 deepfake_RAG/results/detector_output.jsonl，
跑完直接打印帧级/视频级指标。

用法：
  python retrieval_only.py
  python retrieval_only.py --weighting similarity --threshold 0.6
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

import config
import metrics
from retrieval_detector import WEIGHTINGS, detect_from_retrieval


def main():
    ap = argparse.ArgumentParser(description="纯检索基线（等价于 deepfake_RAG/demo.py detect）")
    ap.add_argument("--input", default=config.paths.retrieval_output)
    ap.add_argument("--output", default=config.paths.detector_output)
    ap.add_argument("--threshold", type=float, default=config.detector.threshold)
    ap.add_argument("--weighting", choices=WEIGHTINGS, default=config.detector.weighting)
    args = ap.parse_args()

    n = detect_from_retrieval(args.input, args.output, args.threshold, args.weighting)
    print(f"纯检索基线样本: {n} 条 -> {args.output}\n")

    res = metrics.compute_metrics(args.output)
    print(f"Frame-level AUC : {res['frame_auc']}")
    print(f"Video-level AUC : {res['video_auc']}")
    print(f"Accuracy        : {res['accuracy']}")
    print(f"Valid samples   : {res['valid_samples']}")
    for lbl, p in res["per_class"].items():
        print(f"  {lbl}: acc={p['accuracy']} ({p['correct']}/{p['total']})")


if __name__ == "__main__":
    main()
