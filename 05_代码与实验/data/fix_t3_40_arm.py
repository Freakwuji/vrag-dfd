# -*- coding: utf-8 -*-
"""按 cot_type 重建 0.4 臂的提示词，产出修复臂；旧臂原样留档不覆盖。

原则：只改 `prompt_template` 这一个字段。样本集合、标签、证据、类型分布都必须逐条不变——
否则"修复"本身又成了第二个变量。改完用同一个仪器（fcot_h_d4.template_mismatch）复测。
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fcot_h_d4 as H

SRC = "fcot/fcot_v1.jsonl"           # 基线臂：模板与类型 0 条不符，作为模板参照
BAD = "fcot/fcot_v1_t3_40.jsonl"     # 缺陷臂
OUT = "fcot/fcot_v1_t3_40_fix.jsonl"


def main():
    base = H.read_jsonl(SRC)
    bad = H.read_jsonl(BAD)
    ref = {}
    for r in base:
        t = str(r["cot_type"])
        ref.setdefault(t, set()).add(r["prompt_template"])
    for t, s in ref.items():
        assert len(s) == 1, "基线臂 type %s 有多种模板，无法作为参照：%d 种" % (t, len(s))
    ref = {t: next(iter(s)) for t, s in ref.items()}

    out, changed = [], 0
    for r in bad:
        t = str(r["cot_type"])
        tpl = ref[t]
        if r["prompt_template"] != tpl:
            changed += 1
        r2 = dict(r)
        r2["prompt_template"] = tpl
        r2["status"] = "pending-generation"
        r2["kb_version"] = r.get("kb_version", "fkd_v1")
        out.append(r2)

    assert len(out) == len(bad), "条数变了"
    assert [r["sample_id"] for r in out] == [r["sample_id"] for r in bad], "样本顺序/集合变了"
    for a, b in zip(out, bad):
        for k in ("sample_id", "image_path", "label", "evidence_ids", "cot_type", "source_video"):
            assert a[k] == b[k], "字段 %s 被顺手动了：%s" % (k, a["sample_id"])

    with io.open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("已写 %s：%d 条，其中提示词被改写 %d 条" % (OUT, len(out), changed))

    # 复测：用与检查缺陷时**完全相同**的函数，不另写一套
    kb = H.load_kb()
    st, miss = H.conflict_stats(out, kb)
    mm = H.template_mismatch(out)
    mix = {}
    import collections
    c = collections.Counter(str(r["cot_type"]) for r in out)
    for t in sorted(c):
        mix[t] = c[t]
        print("  type %s：n=%d 冲突均值=%.1f 模板不符=%d"
              % (t, c[t], st[t]["mean_conflict"], mm[t]["mismatch"]))
    tot_bad = sum(v["mismatch"] for v in mm.values())
    assert tot_bad == 0, "修完仍有 %d 条不符" % tot_bad
    assert miss == 0, "有证据 id 查不到"
    assert {t: st[t]["mean_conflict"] for t in ("1", "2", "3")} == {"1": 0.0, "2": 0.0, "3": 1.0}, st
    print("复测通过：模板不符 0 条、缺证据 0 条、冲突结构 type1/2=0.0 type3=1.0 与旧臂一致")
    overall = sum(st[t]["n"] * st[t]["mean_conflict"] for t in st) / float(sum(st[t]["n"] for t in st))
    print("冲突剂量 = %.1f 条/实例（应与旧臂 0.4 相同）" % overall)
    assert abs(overall - 0.4) < 1e-9
    return 0


if __name__ == "__main__":
    sys.exit(main())
