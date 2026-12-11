# -*- coding: utf-8 -*-
"""B9 剩下那一半：把「证据可定位」从散文变成表。

原问题（`docs/review.md` B9）：台账 schema 缺 `evidence_id / fkd_entry_id / prompt_hash`，
判决里说「5 条证据」，但在数据层追不出是哪 5 条、也没记当时用的提示词 —— 即「证据可定位」只成立在嘴上。

现状：`fcot/fcot_v1_t3_40_fix_cot.jsonl` 每行本来就带 `evidence_ids`（5 条）与 `prompt_template`，
只是没人把它们固化成**可查的索引**。本脚本生成 `results/evidence_index.json`：

  sample_id → { evidence_id, evidence_ids, prompt_hash, prompt_template, kb_version, cot_type, status }

其中
  evidence_id = sha256_16(sample_id + kb_version + 排序后的 evidence_ids)   —— 同一组证据恒得同一 id
  prompt_hash = sha256_16(prompt_template)                                —— 同一模板恒得同一 hash

并做两项**可证伪**的核验（不是「我列的都写了」，而是「引用的东西真的存在」）：
  1. 每条 cited `fkd_*` 必须能在 FKD 标注文件里找到 —— 找不到就是悬空引用，计数不为 0 直接退出 1；
  2. 800 行必须都有 5 条证据、都有非空 prompt_template。

用法：`python build_evidence_index.py run`（在 `05_代码与实验/data` 下）
"""
import argparse
import hashlib
import io
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = HERE
COT = os.path.join(DATA, "fcot", "fcot_v1_t3_40_fix_cot.jsonl")
FKD = os.path.join(DATA, "fkd", "fkd_v1_sowaiba_400pairs_annotated.jsonl")
OUT = os.path.join(DATA, "results", "evidence_index.json")


def sha16(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def load(path):
    return [json.loads(l) for l in io.open(path, encoding="utf-8") if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", ""])
    # 允许换输入/输出：负对照要把一条引用改坏后重跑，不能覆盖真索引（第 32 轮踩过：
    # 不给参数时脚本按 HERE 定位，负对照其实跑的还是真文件，于是「负对照没红」）
    ap.add_argument("--cot", default=COT)
    ap.add_argument("--fkd", default=FKD)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()

    cot = load(a.cot)
    fkd = load(a.fkd)
    fkd_ids = {r.get("fkd_id") or r.get("id") for r in fkd}
    fkd_ids.discard(None)

    samples = {}
    dangling = []
    no_ev = []
    no_prompt = []
    n_cit = 0
    types = Counter()
    status_cnt = Counter()

    for r in cot:
        sid = r["sample_id"]
        ev = list(r.get("evidence_ids") or [])
        n_cit += len(ev)
        if len(ev) != 5:
            no_ev.append(sid)
        for e in ev:
            if e not in fkd_ids:
                dangling.append((sid, e))
        pt = (r.get("prompt_template") or "").strip()
        if not pt:
            no_prompt.append(sid)
        types[r.get("cot_type")] += 1
        status_cnt[r.get("status")] += 1
        samples[sid] = {
            "evidence_id": sha16(sid + "|" + str(r.get("kb_version")) + "|" + ",".join(sorted(ev))),
            "evidence_ids": ev,
            "prompt_hash": sha16(pt),
            "prompt_template": pt,
            "kb_version": r.get("kb_version"),
            "cot_type": r.get("cot_type"),
            "status": r.get("status"),
            "cot_source": r.get("cot_source"),
        }

    doc = {
        "schema": "evidence_index/v1",
        "generated_by": "build_evidence_index.py",
        "source": {"cot": "fcot/fcot_v1_t3_40_fix_cot.jsonl", "fkd": "fkd/fkd_v1_sowaiba_400pairs_annotated.jsonl"},
        "n_samples": len(samples),
        "n_citations": n_cit,
        "n_fkd_entries": len(fkd_ids),
        "dangling_citations": len(dangling),
        "samples_without_5_evidence": len(no_ev),
        "samples_without_prompt": len(no_prompt),
        "cot_type_counts": {str(k): v for k, v in sorted(types.items())},
        "status_counts": dict(status_cnt),
        "samples": samples,
    }
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    io.open(a.out, "w", encoding="utf-8", newline="\n").write(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")

    print("== 证据定位索引 ==")
    print("  样本 %d ｜ 引用 %d 条（平均 %.1f）｜ FKD 条目 %d" % (len(samples), n_cit, n_cit / max(1, len(samples)), len(fkd_ids)))
    print("  悬空引用 **%d** ｜ 非 5 条证据的样本 **%d** ｜ 无提示词的样本 **%d**"
          % (len(dangling), len(no_ev), len(no_prompt)))
    print("  cot_type 分布 %s ｜ status %s" % (dict(types), dict(status_cnt)))
    uniq_prompt = len({v["prompt_hash"] for v in samples.values()})
    uniq_ev = len({v["evidence_id"] for v in samples.values()})
    print("  唯一 prompt_hash %d 个 ｜ 唯一 evidence_id %d 个（应 = 样本数）" % (uniq_prompt, uniq_ev))
    print("  → %s" % a.out)
    bad = len(dangling) or len(no_ev) or len(no_prompt) or uniq_ev != len(samples)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
