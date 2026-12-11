"""用文本解析 <verdict> 重算 eval.py 输出的指标（修复 token 级解析的空格/分词问题）。

用法：python reparse_rag_text.py <in.jsonl> <out.jsonl>
"""
import json
import re
import sys

inp, out = sys.argv[1], sys.argv[2]
rx = re.compile(r"<\s*verdict\s*>\s*(real|fake)", re.I)

recs = [json.loads(l) for l in open(inp, encoding="utf-8") if l.strip()]
valid = 0
loops = 0
for r in recs:
    text = r.get("model_output", "") or ""
    # 重复退化（贪心解码循环）不计入：标 LOOP，y_pred 取 0.5
    if len(re.findall(r"fake", text, re.I)) > 20:
        v = "LOOP"
        loops += 1
    else:
        m = rx.search(text)
        v = m.group(1).upper() if m else "PARSE_ERROR"
    r["verdict"] = v
    r["y_pred"] = 1.0 if v == "FAKE" else (0.0 if v == "REAL" else 0.5)
    if v != "PARSE_ERROR":
        valid += 1

with open(out, "w", encoding="utf-8") as f:
    for r in recs:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"reparsed {len(recs)}, valid {valid} -> {out}")
