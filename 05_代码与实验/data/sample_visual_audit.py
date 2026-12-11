# -*- coding: utf-8 -*-
"""FKD 目视抽检的抽样步骤：跨视频分层，固定种子，输出待审清单。"""
import io
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import json
import os
import random
import sys

DATA = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(DATA, "..", ".."))
DS = PATHS.datasets("sowaiba")
RUN = os.path.join(ROOT, "_agent", "runs", "2026-12-10-FKD目视抽检")
os.makedirs(RUN, exist_ok=True)
FKD = os.path.join(DATA, "fkd", "fkd_v1_sowaiba_400pairs_annotated.jsonl")
N_PER = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 12
rng = random.Random(20261210)

rows = [json.loads(l) for l in io.open(FKD, encoding="utf-8-sig") if l.strip()]


def strat(pool, k):
    """按 source_video 分组轮转抽样：k 张尽量铺开在不同视频上，避免全部来自同一支。"""
    byg = {}
    for r in pool:
        byg.setdefault(r["source_video"], []).append(r)
    keys = sorted(byg)
    rng.shuffle(keys)
    out, i = [], 0
    seen = set()
    while len(out) < k and len(seen) < len(pool):
        key = keys[i % len(keys)]
        i += 1
        cand = [x for x in byg[key] if x["fkd_id"] not in seen]
        if not cand:
            continue
        pick = rng.choice(cand)
        seen.add(pick["fkd_id"])
        out.append(pick)
    return out


samp = strat([r for r in rows if r["label"] == 1], N_PER) + strat([r for r in rows if r["label"] == 0], N_PER)
assert len(samp) == 2 * N_PER
out = []
for r in samp:
    p = os.path.join(DS, r["image_path"].replace("/", os.sep))
    out.append({"fkd_id": r["fkd_id"], "label": int(r["label"]), "source_video": r["source_video"],
                "path": p, "exists": os.path.exists(p)})
missing = [o["fkd_id"] for o in out if not o["exists"]]
OUTNAME = "sample.jsonl" if N_PER == 12 else "sample_n%d.jsonl" % (2 * N_PER)
with io.open(os.path.join(RUN, OUTNAME), "w", encoding="utf-8", newline="\n") as f:
    f.write("".join(json.dumps(o, ensure_ascii=False) + "\n" for o in out))
print("写到", OUTNAME)
print("抽样 %d 张（fake %d / real %d）｜缺图 %d ｜涉及视频 %d 支"
      % (len(out), sum(1 for o in out if o["label"] == 1), sum(1 for o in out if o["label"] == 0),
         len(missing), len(set(o["source_video"] for o in out))))
for o in out:
    print(o["fkd_id"], o["label"], o["path"])