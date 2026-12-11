"""按 Real:Fake = 1:1 下采样生成平衡子集（修 Stage1 多数类坍缩）。

用法：python make_balanced_subset.py <in.jsonl> <out.jsonl> [seed]
"""
import json
import random
import sys

inp, out = sys.argv[1], sys.argv[2]
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 0

recs = [json.loads(l) for l in open(inp, encoding="utf-8") if l.strip()]


def is_real(r):
    ims = r.get("images", [])
    return bool(ims) and "/original_sequences/" in ims[0]


real = [r for r in recs if is_real(r)]
fake = [r for r in recs if not is_real(r)]
n = min(len(real), len(fake))
random.Random(seed).shuffle(real)
random.Random(seed + 1).shuffle(fake)
sel = real[:n] + fake[:n]
sel.sort(key=lambda r: r.get("id", 0))

with open(out, "w", encoding="utf-8") as f:
    for r in sel:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

print(f"real={len(real)} fake={len(fake)} -> balanced={len(sel)} ({out})")
