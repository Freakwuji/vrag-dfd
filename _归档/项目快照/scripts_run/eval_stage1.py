"""评估 Stage 1（视觉对齐）模型：无 RAG、短问答，输出 Verdict: Real/Fake。

Stage 1 训练的是 "Verdict: REAL/FAKE"，不是三段式 <verdict>，所以不能用 eval.py。
本脚本用 vLLM 生成短答案，解析 Verdict，输出与 get_metric.py 兼容的 jsonl。

用法：
  python scripts_run/eval_stage1.py \
    --model_path /root/merged_stage1 \
    --input_jsonl datasets/test_eval_stage1.jsonl \
    --output_jsonl evaluation/results/eval/stage1/v2_shortqa.jsonl
"""
import argparse
import json
import math
import os
import re

from vllm import LLM, SamplingParams
from transformers import AutoProcessor
from qwen_vl_utils import process_vision_info

DEFAULT_SYSTEM = (
    "You are a world-class Deepfake Detection expert. "
    "Determine whether the given image is Real (authentic photograph) or Fake "
    "(AI-manipulated / deepfake)."
)

VERDICT_RE = re.compile(r"verdict\s*[:\-]\s*(real|fake)", re.IGNORECASE)


def build_user(it):
    c = it["messages"][0]["content"]
    c = c.replace("<image>", "").lstrip("\n")
    return c


def parse_verdict(text):
    m = VERDICT_RE.search(text)
    if m:
        return m.group(1).upper()
    up = text.upper()
    if "FAKE" in up:
        return "FAKE"
    if "REAL" in up:
        return "REAL"
    return "PARSE_ERROR"


def answer_p_fake(out0, tokenizer):
    """从生成的 logprobs 中取 Verdict 后 Real/Fake 的连续 P(Fake)。"""
    try:
        token_ids = list(out0.token_ids)
        lps = out0.logprobs
        pos = None
        for i, tid in enumerate(token_ids):
            tok = tokenizer.decode([tid])
            if re.search(r"real|fake", tok, re.I):
                pos = i
                break
        if pos is None or not lps[pos]:
            return None
        fake_ids, real_ids = set(), set()
        for s in ["Fake", " Fake", "fake", " fake"]:
            ids = tokenizer.encode(s, add_special_tokens=False)
            if len(ids) == 1:
                fake_ids.add(ids[0])
        for s in ["Real", " Real", "real", " real"]:
            ids = tokenizer.encode(s, add_special_tokens=False)
            if len(ids) == 1:
                real_ids.add(ids[0])
        lp_fake = max([lps[pos][i].logprob for i in fake_ids if i in lps[pos]] or [-math.inf])
        lp_real = max([lps[pos][i].logprob for i in real_ids if i in lps[pos]] or [-math.inf])
        if lp_fake > -math.inf and lp_real > -math.inf:
            return math.exp(lp_fake) / (math.exp(lp_fake) + math.exp(lp_real))
    except Exception:  # noqa: BLE001
        return None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model_path", required=True)
    ap.add_argument("--input_jsonl", required=True)
    ap.add_argument("--output_jsonl", required=True)
    ap.add_argument("--system_prompt", default="scripts_run/prompts_stage1.txt")
    ap.add_argument("--max_new_tokens", type=int, default=16)
    ap.add_argument("--batch", type=int, default=16)
    args = ap.parse_args()

    sys_prompt = DEFAULT_SYSTEM
    if os.path.isfile(args.system_prompt):
        sys_prompt = open(args.system_prompt, encoding="utf-8").read()

    llm = LLM(
        model=args.model_path,
        tokenizer=args.model_path,
        dtype="bfloat16",
        max_model_len=8192,
        limit_mm_per_prompt={"image": 1},
    )
    processor = AutoProcessor.from_pretrained(args.model_path)

    items = [json.loads(l) for l in open(args.input_jsonl, encoding="utf-8") if l.strip()]
    requests = []
    for it in items:
        messages = [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": [
                {"type": "image", "image": it["images"][0]},
                {"type": "text", "text": build_user(it)},
            ]},
        ]
        prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        images, _ = process_vision_info(messages)
        requests.append({"prompt": prompt, "multi_modal_data": {"image": images}})

    sp = SamplingParams(max_tokens=args.max_new_tokens, temperature=0.0, logprobs=20)
    outs = llm.generate(requests, sp)

    os.makedirs(os.path.dirname(args.output_jsonl) or ".", exist_ok=True)
    with open(args.output_jsonl, "w", encoding="utf-8") as f:
        for it, out in zip(items, outs):
            text = out.outputs[0].text.strip()
            verdict = parse_verdict(text)
            true_label = str(it.get("label", "")).upper()
            if "FAKE" not in true_label and "REAL" not in true_label:
                m = re.search(r"<verdict>(.*?)</verdict>", str(it.get("solution", "")), re.I)
                true_label = m.group(1).strip().upper() if m else ""
            true_fake = "FAKE" in true_label
            y_label = 1 if true_fake else 0
            p = answer_p_fake(out.outputs[0], processor.tokenizer)
            y_pred = p if p is not None else (
                1.0 if verdict == "FAKE" else (0.0 if verdict == "REAL" else 0.5))
            rec = {
                "id": it.get("id"),
                "query_image": it.get("images", []),
                "label": "FAKE" if true_fake else "REAL",
                "verdict": verdict,
                "y_label": y_label,
                "y_pred": y_pred,
                "model_output": text,
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"完成 {len(items)} 条 -> {args.output_jsonl}")


if __name__ == "__main__":
    main()
