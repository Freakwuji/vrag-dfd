"""只基于 RAG 检索结果的简单检测器（不需要 LLM、不需要额外训练）。

判定思想：对查询图检索 top-k 近邻，近邻里伪造样本（非 Real 标签）越多，
查询图是伪造的概率越大：

    count      : fake_prob = 伪造邻居数 / k
    similarity : fake_prob = Σ相似度(伪造邻居) / Σ相似度(所有邻居)
                 （相似度截断到 >= 0；全为 0 时退回 count）

fake_prob >= threshold 判为 Fake，否则 Real。输出 JSONL 与 llm_output.jsonl
同构，可直接用 `python deepfake_RAG/demo.py evaluate --input <输出>` 计算指标。

用法：
  python deepfake_RAG/demo.py detect                 # 读 deepfake_RAG/results/clip_k5.json
  python deepfake_RAG/demo.py detect --threshold 0.6 --weighting similarity
  python retrieval_detector.py --input deepfake_RAG/results/clip_k5.json
"""
import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from labels import label_to_real_fake

WEIGHTINGS = ("count", "similarity")


@dataclass
class DetectionResult:
    fake_prob: float
    verdict: str      # "REAL" / "FAKE"
    n_fake: int
    k: int


def _is_fake(meta: dict) -> bool:
    return label_to_real_fake(meta.get("label", "")) == "Fake"


def _similarity(meta: dict) -> float:
    try:
        return float(meta.get("similarity", 0.0))
    except (TypeError, ValueError):
        return 0.0


def fake_probability(top_k_results: Sequence[dict], weighting: str = "count") -> float:
    """由 top-k 邻居估计查询图为伪造的概率 ∈ [0, 1]。"""
    if not top_k_results:
        return 0.5  # 无检索结果时保持中立

    flags = [_is_fake(meta) for meta in top_k_results]

    if weighting == "count":
        return sum(flags) / len(flags)

    if weighting == "similarity":
        weights = [max(_similarity(meta), 0.0) for meta in top_k_results]
        total = sum(weights)
        if total <= 0:  # 相似度不可用时退回计数口径
            return sum(flags) / len(flags)
        return sum(w for w, fake in zip(weights, flags) if fake) / total

    raise ValueError(f"未知加权方式: {weighting}（可选 {WEIGHTINGS}）")


class RetrievalDetector:
    """按检索近邻标签投票的简单深度伪造检测器。"""

    def __init__(self, threshold: float = 0.5, weighting: str = "count"):
        if weighting not in WEIGHTINGS:
            raise ValueError(f"未知加权方式: {weighting}（可选 {WEIGHTINGS}）")
        self.threshold = threshold
        self.weighting = weighting

    def detect(self, top_k_results: Sequence[dict]) -> DetectionResult:
        prob = fake_probability(top_k_results, self.weighting)
        n_fake = sum(1 for meta in top_k_results if _is_fake(meta))
        return DetectionResult(
            fake_prob=prob,
            verdict="FAKE" if prob >= self.threshold else "REAL",
            n_fake=n_fake,
            k=len(top_k_results),
        )

    def detect_retrieval_file(self, retrieval_json: str, output_jsonl: str) -> int:
        """把 retrieval_results.json 转成 metrics.compute_metrics 可读的 JSONL。"""
        with open(retrieval_json, "r", encoding="utf-8") as f:
            data = json.load(f)
        detailed: List[dict] = data.get("detailed_results", [])

        out_path = Path(output_jsonl)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        records = []
        for i, entry in enumerate(detailed):
            res = self.detect(entry.get("top_k_results", []))
            true_label = label_to_real_fake(entry.get("true_label", ""))
            records.append(
                {
                    "id": i,
                    "query_image": entry.get("image_path", ""),
                    "label": true_label.upper(),
                    "verdict": res.verdict,
                    "y_label": 0 if true_label == "Real" else 1,
                    "y_pred": res.fake_prob,
                    # 与 llm_output.jsonl 保持同构；本检测器没有文本输出
                    "model_output": "",
                    # 便于排查：伪造票数、近邻总数、原检索器给出的多数标签
                    "n_fake": res.n_fake,
                    "k": res.k,
                    "retrieval_predicted_label": entry.get("predicted_label", ""),
                    # 分组统计用（如按 FF-DF / FF-FS / ... 分类）
                    "category": entry.get("category", ""),
                    "video_id": entry.get("video_id", ""),
                }
            )

        with open(out_path, "w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

        return len(records)


def detect_from_retrieval(
    retrieval_json: str,
    output_jsonl: str,
    threshold: float = 0.5,
    weighting: str = "count",
) -> int:
    """便捷函数：检索结果 JSON -> 检测结果 JSONL，返回样本数。"""
    return RetrievalDetector(threshold=threshold, weighting=weighting).detect_retrieval_file(
        retrieval_json, output_jsonl
    )


def main():
    import config

    ap = argparse.ArgumentParser(description="基于 RAG 检索结果的简单深度伪造检测器")
    ap.add_argument("--input", default=config.paths.retrieval_output,
                    help="检索结果 JSON（含 detailed_results）")
    ap.add_argument("--output", default=config.paths.detector_output,
                    help="输出 JSONL（与 llm_output.jsonl 同构）")
    ap.add_argument("--threshold", type=float, default=config.detector.threshold,
                    help="fake_prob 达到该阈值判为 Fake")
    ap.add_argument("--weighting", choices=WEIGHTINGS, default=config.detector.weighting,
                    help="count=伪造邻居占比；similarity=按相似度加权")
    args = ap.parse_args()

    n = detect_from_retrieval(args.input, args.output, args.threshold, args.weighting)
    print(f"检索检测完成：{n} 条 -> {args.output}")
    print(f"评估: python deepfake_RAG/demo.py evaluate --input {args.output}")


if __name__ == "__main__":
    main()
