"""用本地 Effort 库重建 Stage2 训练 RAG 报告，使训练/评估使用同一检索系统。

输入：datasets/rag_finetune_data_cap8.jsonl（user 里是作者报告）
输出：datasets/rag_finetune_data_cap8_effort.jsonl（user 里换成本地 Effort top-5）

用法（云端）：
  HF_ENDPOINT=https://hf-mirror.com python utils/data/regen_stage2_rag.py
"""
import json
import sys
from pathlib import Path

ROOT = Path("/root/autodl-tmp/VRAG-DFD-train")
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "deepfake_RAG"))

from multimodal_rag import RAGSystem  # noqa: E402

DB = "/root/autodl-tmp/knowledge_base/ffpp_effort"
CKPT = "/root/autodl-tmp/models/clip/ckpt_best.pth"
SRC = ROOT / "datasets" / "rag_finetune_data_cap8.jsonl"
DST = ROOT / "datasets" / "rag_finetune_data_cap8_effort.jsonl"
K_FETCH = 6


def rel(p):
    n = str(p).replace("\\", "/").lstrip("/")
    return n[len("images/"):] if n.startswith("images/") else n


def build_user(refs):
    items = []
    for i, r in enumerate(refs, 1):
        items.append(
            f"[Reference {i}]\n"
            f"- Similarity: {r.get('similarity', 0.0):.3f}\n"
            f"- Reference annotation: {r.get('annotation', '')}"
        )
    report = "\n\n".join(items)
    return (
        "<image>\n"
        "The query image to be analyzed is shown above.\n\n"
        "========================\n"
        "[Retrieval Report (RAG Context)]\n"
        "========================\n"
        f"{report}\n\n"
        "========================\n"
        "Based on the visual evidence and the retrieval report above, strictly execute "
        "the three-step cross-validation reasoning process (Preliminary Visual Analysis "
        "-> RAG Reference Information Analysis -> Fusion, Reasoning, and Decision) and "
        "provide the final verdict."
    )


def main():
    rag = RAGSystem(backbone="effort", model_path=CKPT, database_dir=DB, device="cuda")
    rows = [json.loads(l) for l in open(SRC, encoding="utf-8") if l.strip()]
    print(f"rows: {len(rows)}", flush=True)

    out = []
    for i, r in enumerate(rows):
        im = r["images"][0]
        qpath = str(ROOT / im)
        qrel = rel(im)
        res = rag.query_similar_images(qpath, k=K_FETCH)
        refs = []
        for x in res["top_k_results"]:
            if rel(x.get("image_path", "")) == qrel:
                continue
            refs.append(x)
            if len(refs) >= 5:
                break
        r2 = dict(r)
        r2["messages"] = [
            {"role": "user", "content": build_user(refs)},
            r["messages"][1],
        ]
        out.append(r2)
        if (i + 1) % 500 == 0:
            print(f"{i + 1}/{len(rows)}", flush=True)

    with open(DST, "w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"done {len(out)} -> {DST}", flush=True)


if __name__ == "__main__":
    main()
