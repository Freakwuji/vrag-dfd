"""修正 eval_stage1 输出的 label（旧版 make_eval_data 未写 label 字段）。

用法：python fix_stage1_labels.py <pred.jsonl> <eval_ref.jsonl> <out.jsonl>
"""
import json
import re
import sys

pred_path, ref_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
sol = {}
for line in open(ref_path, encoding="utf-8"):
    r = json.loads(line)
    sol[r["id"]] = r.get("solution", "")

recs = [json.loads(l) for l in open(pred_path, encoding="utf-8")]
for r in recs:
    m = re.search(r"<verdict>(.*?)</verdict>", sol.get(r["id"], ""), re.I)
    lab = m.group(1).strip().upper() if m else ""
    r["label"] = "FAKE" if "FAKE" in lab else "REAL"
    r["y_label"] = 1 if "FAKE" in lab else 0

with open(out_path, "w", encoding="utf-8") as f:
    for r in recs:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"fixed {len(recs)} -> {out_path}")
