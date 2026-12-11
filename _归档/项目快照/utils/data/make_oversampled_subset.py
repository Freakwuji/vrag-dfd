"""把 Stage2 Effort 数据过采样到 Real:Fake = 1:1（完整 Stage2 用）。

用法：python make_oversampled_subset.py <in.jsonl> <out.jsonl> [seed]
输入 6,719 条（1,279 real + 5,440 fake）→ 10,880 条（5,440 real + 5,440 fake）。
"""
import json
import random
import sys

inp, out = sys.argv[1], sys.argv[2]
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 42

recs = [json.loads(l) for l in open(inp, encoding="utf-8") if l.strip()]


def is_real(r):
    ims = r.get("images", [])
    return bool(ims) and "/original_sequences/" in ims[0]


real = [r for r in recs if is_real(r)]
fake = [r for r in recs if not is_real(r)]
target = len(fake)

rng = random.Random(seed)
base = real * (target // len(real))          # 每条 real 至少重复 4 次
extra = rng.choices(real, k=target - len(base))
sel = fake + base + extra
rng.shuffle(sel)

with open(out, "w", encoding="utf-8") as f:
    for i, r in enumerate(sel):
        rr = dict(r)
        rr["id"] = f"{r.get('id', 'x')}_ov{i:05d}"
        f.write(json.dumps(rr, ensure_ascii=False) + "\n")

print(
    f"real={len(real)} fake={len(fake)} -> real={target} fake={target} "
    f"total={len(sel)} ({out})"
)
