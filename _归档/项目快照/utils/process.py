"""把检索结果 JSON 转成论文 eval.py 需要的 JSONL（参数化版 utils/process.py）。

与 utils/process.py 的区别：
- 输入/输出路径由命令行传入；
- 查询图片路径改写为相对路径 images/...，便于在 AutoDL 上直接评估；
- 保留 RAG_verdict / rag_correct / reference / solution 字段。

用法：
  python utils/process.py \
      --input deepfake_RAG/results/effort_k5.json \
      --output datasets/test_eval.jsonl
"""
import argparse
import json
from collections import Counter

REAL_LABELS = {
    "FF-real", "CelebDFv2_real", "CelebDFv1_real", "DFDCP_Real", "DFD_real",
    "DF_real", "FFIW_Real", "WDF_Real", "Real", "real",
}


def to_real_fake(label):
    return "Real" if label in REAL_LABELS else "Fake"


def build_user_content(top_k, style="rag"):
    if style == "stage1":
        return ('<image>\nIs the pictured face real or manipulated? '
                'Answer with only one of: "Verdict: FAKE" or "Verdict: REAL".')
    if style == "stage1_rag":
        items = []
        for i, ref in enumerate(top_k, 1):
            items.append(
                f"[Reference {i}]\n"
                f"- Similarity: {ref.get('similarity', 0.0):.3f}\n"
                f"- Reference annotation: {ref.get('annotation', '')}"
            )
        report = "\n\n".join(items)
        return (
            "<image>\nThe image to be analyzed is shown above.\n\n"
            "========================\n"
            "[Retrieval Report (RAG Context)]\n"
            "========================\n"
            f"{report}\n\n"
            "Based on the image and the retrieval report, determine whether the image "
            "is Real or Fake. Answer with only one of: "
            '"Verdict: FAKE" or "Verdict: REAL".'
        )
    if style == "norag":
        report = "(No retrieval report is available.)"
        tail = ("Based on the visual evidence above (no retrieval report is available), "
                "strictly execute the three-step reasoning process (Preliminary Visual "
                "Analysis -> RAG Reference Information Analysis -> Fusion, Reasoning, "
                "and Decision) and provide the final verdict.")
    else:
        items = []
        for i, ref in enumerate(top_k, 1):
            items.append(
                f"[Reference {i}]\n"
                f"- Similarity: {ref.get('similarity', 0.0):.3f}\n"
                f"- Reference annotation: {ref.get('annotation', '')}"
            )
        report = "\n\n".join(items)
        tail = ("Based on the visual evidence and the retrieval report above, strictly execute "
                "the three-step cross-validation reasoning process (Preliminary Visual Analysis "
                "-> RAG Reference Information Analysis -> Fusion, Reasoning, and Decision) and "
                "provide the final verdict.")
    return (
        "<image>\n"
        "The query image to be analyzed is shown above.\n\n"
        "========================\n"
        "[Retrieval Report (RAG Context)]\n"
        "========================\n"
        f"{report}\n\n"
        "========================\n"
        f"{tail}"
    )


def relative_image(path, prefix):
    norm = path.replace("\\", "/").lstrip("/")
    marker = "deepfakes_detection_datasets/"
    pos = norm.find(marker)
    if pos >= 0:
        return f"{prefix}/{norm[pos:]}"
    return norm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--images-prefix", default="images")
    ap.add_argument("--style", choices=["rag", "norag", "stage1", "stage1_rag"], default="rag",
                    help="rag=带检索报告的三段式；norag=报告置空；stage1=短问答；stage1_rag=检索报告+短问答")
    args = ap.parse_args()

    data = json.load(open(args.input, encoding="utf-8"))
    detailed = data.get("detailed_results", [])
    n = 0
    with open(args.output, "w", encoding="utf-8") as out:
        for entry in detailed:
            top_k = entry.get("top_k_results", [])
            label = to_real_fake(entry.get("true_label", ""))
            refs = [to_real_fake(r.get("label", "")) for r in top_k]
            rag_result = Counter(refs).most_common(1)[0][0] if refs else "Fake"
            rec = {
                "id": n,
                "label": label,
                "messages": [{"role": "user", "content": build_user_content(top_k, args.style)}],
                "RAG_verdict": rag_result,
                "rag_correct": rag_result == label,
                "reference": refs,
                "images": [relative_image(entry.get("image_path", ""), args.images_prefix)],
                "solution": f"<verdict>{label}</verdict>",
            }
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    print(f"eval 数据已写入 {args.output}，共 {n} 条")


if __name__ == "__main__":
    main()
