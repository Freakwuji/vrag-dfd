"""本机 CPU 零样本评估：Qwen2.5-VL-3B 基座 + 预生成检索结果（不训练、不合并 LoRA）。

与 eval.py 的区别：不用 vLLM（本机无 GPU），直接用 transformers 在 CPU 上逐张生成。
输出 jsonl 与 llm_output 同构，可直接用 metrics.py / deepfake_RAG/demo.py evaluate 读。

用法：
  python scripts_run/eval_local_cpu.py --limit 2          # 冒烟，测耗时
  python scripts_run/eval_local_cpu.py                      # 全量 480 张（CPU 很慢）
  python scripts_run/eval_local_cpu.py --retrieval deepfake_RAG/results/effort_k5.json
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deepfake_RAG"))  # metrics
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "utils"))  # process
from process import build_user_content, to_real_fake  # noqa: E402

SYSTEM = """You are a world-class Deepfake Detection expert.
Your task is to perform **"Cross-Validation"** based on "visual evidence" and a "retrieval report" to determine whether an image is `Real` or `Fake`.

You will receive two inputs:
1.  **Query Image**: This is the primary "physical evidence" you need to analyze.
2.  **RAG Context (Retrieval Report)**: This is secondary "reference information" provided by an auxiliary system, containing annotations and similarity scores for the 5 images most similar to the query image.
    * **Warning**: The RAG report may contain **noise** (incorrect retrieval results). You must not blindly trust it; you must use your visual analysis to **verify** it.

**Your Reasoning Steps:**
You must strictly follow these three steps to generate your "Chain-of-Thought":
1.  **[Preliminary Visual Analysis]**: Independently analyze the image to identify potential forgery artifacts or authentic features.
2.  **[RAG Reference Information Analysis]**: Objectively evaluate the RAG report, pointing out which evidence supports your visual judgment and which conflicts with it.
3.  **[Fusion, Reasoning, and Decision]** (Most Critical): **Cross-verify** the information from both sources.
    * If RAG provides high-scoring evidence that can be visually **confirmed**, please **adopt** it (even if it corrects your initial intuition).
    * If RAG provides evidence that **contradicts** visual facts, please identify it as "retrieval noise" and **reject** it.
    * Make a final judgment based on the verified evidence.

Please use the following format to output your analysis report:
<Preliminary Visual Analysis>
...
</Preliminary Visual Analysis>
<RAG Reference Information Analysis>
...
</RAG Reference Information Analysis>
<Fusion, Reasoning, and Decision>
...
</Fusion, Reasoning, and Decision>
<verdict>Real/Fake</verdict>
"""

VERDICT_RE = re.compile(r"<verdict>(.*?)</verdict>", flags=re.IGNORECASE | re.DOTALL)
CONF_RE = re.compile(r"<confidence>\s*([0-9]*\.?[0-9]+)\s*</confidence>", flags=re.IGNORECASE)


def parse_verdict(text):
    m = VERDICT_RE.search(text)
    if m:
        v = m.group(1).strip().upper()
        if "FAKE" in v:
            return "FAKE"
        if "REAL" in v:
            return "REAL"
    return "PARSE_ERROR"


def parse_conf(text):
    m = CONF_RE.search(text)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--retrieval", default="deepfake_RAG/results/effort_k5.json")
    ap.add_argument("--output", default="output/llm_output_zeroshot3b.jsonl")
    ap.add_argument("--model", default=r"models/qwen/Qwen2.5-VL-3B-Instruct")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max_new_tokens", type=int, default=1024)
    args = ap.parse_args()

    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
    from qwen_vl_utils import process_vision_info

    data = json.load(open(args.retrieval, encoding="utf-8"))["detailed_results"]
    if args.limit:
        data = data[: args.limit]
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    print("加载 3B（bfloat16 / CPU）...", flush=True)
    t0 = time.time()
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        args.model, torch_dtype=torch.bfloat16, device_map="cpu"
    )
    model.eval()
    processor = AutoProcessor.from_pretrained(args.model)
    print(f"加载完成 {time.time() - t0:.0f}s", flush=True)

    t_start = time.time()
    with open(out, "w", encoding="utf-8") as f:
        for i, e in enumerate(data):
            t0 = time.time()
            image_path = e.get("image_path", "")
            user = build_user_content(e.get("top_k_results", []), "rag")
            user = user.replace("<image>\n", "", 1)
            messages = [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": [
                    {"type": "image", "image": image_path},
                    {"type": "text", "text": user},
                ]},
            ]
            text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            image_inputs, video_inputs = process_vision_info(messages)
            inputs = processor(text=[text], images=image_inputs, videos=video_inputs,
                               padding=True, return_tensors="pt")
            with torch.no_grad():
                gen = model.generate(**inputs, max_new_tokens=args.max_new_tokens, do_sample=False)
            resp = processor.tokenizer.decode(
                gen[0, inputs["input_ids"].shape[1]:], skip_special_tokens=True
            ).strip()

            verdict = parse_verdict(resp)
            conf = parse_conf(resp)
            true_fake = to_real_fake(e.get("true_label", "")) == "Fake"
            y_label = 1 if true_fake else 0
            y_pred = conf if conf is not None else (1.0 if verdict == "FAKE" else (0.0 if verdict == "REAL" else 0.5))
            rec = {
                "id": i,
                "query_image": image_path,
                "label": "FAKE" if true_fake else "REAL",
                "verdict": verdict,
                "y_label": y_label,
                "y_pred": y_pred,
                "model_output": resp,
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{i+1}/{len(data)}] true={rec['label']} pred={verdict} "
                  f"{time.time()-t0:.1f}s (累计 {(time.time()-t_start)/60:.1f}min)", flush=True)

    import metrics
    r = metrics.compute_metrics(str(out))
    print("\n==== 零样本 3B + RAG ====")
    print(f"Frame-level AUC : {r['frame_auc']}")
    print(f"Video-level AUC : {r['video_auc']}")
    print(f"Accuracy        : {r['accuracy']}")
    print(f"Valid samples   : {r['valid_samples']}")
    for lbl, p in r["per_class"].items():
        print(f"  {lbl}: acc={p['accuracy']} ({p['correct']}/{p['total']})")
    print(f"\n结果: {out}")


if __name__ == "__main__":
    main()
