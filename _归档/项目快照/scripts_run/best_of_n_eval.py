"""Best-of-N 推理评估：每个样本生成 N 条 CoT，统计 pass@N 与多数票。

用法：
  python scripts_run/best_of_n_eval.py \
    --model_path /root/merged_stage3_cp400 \
    --input_jsonl datasets/test_eval.jsonl \
    --output_jsonl /root/autodl-tmp/evaluation/results/eval/best_of_n/cp400.jsonl \
    --n 4 --temperature 1.0 --max_tokens 1024
"""
import argparse
import json
import re
from collections import Counter

from vllm import LLM, SamplingParams
from transformers import AutoProcessor
from qwen_vl_utils import process_vision_info

VERDICT_RE = re.compile(r"<\s*verdict\s*>\s*(real|fake)", re.I)


def label_of(it):
    lab = str(it.get("label", "")).upper()
    if "FAKE" in lab:
        return "FAKE"
    if "REAL" in lab:
        return "REAL"
    m = re.search(r"<verdict>(.*?)</verdict>", str(it.get("solution", "")), re.I)
    return m.group(1).strip().upper() if m else "UNKNOWN"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model_path", required=True)
    ap.add_argument("--input_jsonl", required=True)
    ap.add_argument("--output_jsonl", required=True)
    ap.add_argument("--n", type=int, default=4)
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--top_p", type=float, default=0.95)
    ap.add_argument("--max_tokens", type=int, default=1024)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--system_prompt", default="scripts_run/prompts.txt")
    args = ap.parse_args()

    system = open(args.system_prompt, encoding="utf-8").read()
    llm = LLM(
        model=args.model_path,
        tokenizer=args.model_path,
        dtype="bfloat16",
        max_model_len=8192,
        limit_mm_per_prompt={"image": 1},
        max_num_seqs=8,
        gpu_memory_utilization=0.9,
    )
    processor = AutoProcessor.from_pretrained(args.model_path)

    items = [json.loads(l) for l in open(args.input_jsonl, encoding="utf-8") if l.strip()]
    if args.limit:
        items = items[: args.limit]

    requests = []
    for it in items:
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": [
                {"type": "image", "image": it["images"][0]},
                {"type": "text", "text": it["messages"][0]["content"]},
            ]},
        ]
        prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        images, _ = process_vision_info(messages)
        requests.append({"prompt": prompt, "multi_modal_data": {"image": images}})

    sp = SamplingParams(n=args.n, temperature=args.temperature, top_p=args.top_p,
                        max_tokens=args.max_tokens)
    outs = llm.generate(requests, sp)

    pass_n = 0
    maj_correct = 0
    details = []
    for it, out in zip(items, outs):
        gt = label_of(it)
        verdicts, texts = [], []
        for o in out.outputs:
            t = o.text.strip()
            texts.append(t)
            m = VERDICT_RE.search(t)
            verdicts.append(m.group(1).upper() if m else "PARSE_ERROR")
        any_correct = any(v == gt for v in verdicts)
        c = Counter(v for v in verdicts if v != "PARSE_ERROR")
        maj = c.most_common(1)[0][0] if c else "PARSE_ERROR"
        pass_n += any_correct
        maj_correct += (maj == gt)
        details.append({
            "id": it.get("id"), "label": gt, "verdicts": verdicts,
            "majority": maj, "any_correct": any_correct, "completions": texts,
        })

    n = len(items)
    print(f"N={args.n} T={args.temperature} n={n}")
    print(f"pass@{args.n} (any correct): {pass_n / n:.4f} ({pass_n}/{n})")
    print(f"majority-vote acc          : {maj_correct / n:.4f} ({maj_correct}/{n})")

    with open(args.output_jsonl, "w", encoding="utf-8") as f:
        for d in details:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"-> {args.output_jsonl}")


if __name__ == "__main__":
    main()
