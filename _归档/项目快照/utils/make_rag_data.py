"""构建 RFT 混合 SFT 数据：Stage1 视觉 + Stage2 平衡 F-CoT + 冲突 RFT CoT。

输出 datasets/rft_mix_sft.jsonl，每条带 per-sample system message：
  - Stage1：短问答 system + user + assistant("Verdict: ...")
  - Stage2/RFT：VRAG 三段式 system + user + assistant(F-CoT)
"""
import json
import random
import re

D = "datasets"
BON = "/root/autodl-tmp/output/rft_conflict_bon.jsonl"
TAGS = [
    "<Preliminary Visual Analysis>",
    "<RAG Reference Information Analysis>",
    "<Fusion, Reasoning, and Decision>",
    "<verdict>",
]
VERDICT_RE = re.compile(r"<\s*verdict\s*>\s*(real|fake)", re.I)


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def main():
    sys_vrag = open("scripts_run/prompts.txt", encoding="utf-8").read()
    sys_s1 = open("scripts_run/prompts_stage1.txt", encoding="utf-8").read()

    bon = load(BON)
    prompts = load(f"{D}/rft_conflict_prompts.jsonl")
    assert len(bon) == len(prompts), (len(bon), len(prompts))

    rft = []
    for b, p in zip(bon, prompts):
        label = b["label"]
        chosen = None
        for text in b.get("completions", []):
            if not all(t in text for t in TAGS):
                continue
            m = VERDICT_RE.search(text)
            if m and m.group(1).upper() == label:
                chosen = text
                break
        if chosen is None:
            continue
        rft.append({
            "messages": [
                {"role": "system", "content": sys_vrag},
                {"role": "user", "content": p["messages"][0]["content"]},
                {"role": "assistant", "content": chosen},
            ],
            "images": p["images"],
        })

    n_rft = len(rft)
    rft = rft * 2  # 上采样冲突样本

    s1 = load(f"{D}/stage1_train_cap8_bal.jsonl")
    s1_out = [{"messages": [{"role": "system", "content": sys_s1}] + r["messages"],
               "images": r["images"]} for r in s1]

    s2 = load(f"{D}/rag_finetune_data_cap8_bal.jsonl")
    s2_out = [{"messages": [{"role": "system", "content": sys_vrag}] + r["messages"],
               "images": r["images"]} for r in s2]

    mix = s1_out + s2_out + rft
    random.Random(0).shuffle(mix)
    with open(f"{D}/rft_mix_sft.jsonl", "w", encoding="utf-8") as f:
        for r in mix:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"rft_conflict={n_rft} (x2={len(rft)}) stage1={len(s1_out)} "
          f"stage2_bal={len(s2_out)} total={len(mix)}")


if __name__ == "__main__":
    main()
