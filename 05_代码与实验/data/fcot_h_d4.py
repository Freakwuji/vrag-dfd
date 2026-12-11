# -*- coding: utf-8 -*-
"""H-D4 的数据侧那一半：Type-3 配比改变到底是什么。

H-D4 说「Type-3 占比影响最终性能」。效应量要训练（角色 A 的 E6），但**前提**可以在数据侧
判死：如果两臂除了类型混合之外，样本集合、证据来源、证据与标签的冲突结构完全相同，
那么将来观察到的任何差异都**只能**归因于类型混合；反之如果两臂连样本都不同，
那 E6 的差就没法解释成「配比效应」。这条不先钉死，H-D4 的结论会归错因。

口径写死在这里：
  · 冲突证据 = 证据条目的 label 与该实例 gold label 不同；
  · 平衡知识库（1:1）下随机抽 5 条，冲突条数期望服从 Binomial(5, 0.5)，
    所以「冲突率高」本身不是发现——必须和这个期望比；
  · 两臂比较只比**同类型**与**总体占比**，不比较跨类型（类型语义不同）。
用法：python fcot_h_d4.py selftest | run [--json-out feats/h_d4_ratio.json]
"""
import argparse
import collections
import io
import json
import math
import os
import random
import sys

KB_FILES = ["fkd/fkd_v1_sowaiba_400pairs.jsonl", "fkd/fkd_v1_fake_half.jsonl"]
ARMS = {"t3_20": "fcot/fcot_v1.jsonl", "t3_40": "fcot/fcot_v1_t3_40.jsonl"}
E_PER = 5


def read_jsonl(p):
    return [json.loads(l) for l in io.open(p, encoding="utf-8-sig") if l.strip()]


def load_kb(files=KB_FILES):
    kb = {}
    for f in files:
        if os.path.exists(f):
            for r in read_jsonl(f):
                kb[r["fkd_id"]] = int(r["label"])
    return kb


TEMPLATES = {  # 三类指令各自的提示词前缀（与 fcot_stats.py 的类型定义一致）
    "1": "下面给出 5 条取证知识库证据。请**交叉核对**",
    "2": "模型最初给出了一个**错误的**判断",
    "3": "下面给出 5 条取证知识库证据。其中**可能包含与本图不符的干扰证据",
}


def template_mismatch(rows):
    """cot_type 与 prompt_template 是否配对。

    为什么单独查这一条：配比臂是靠**改 cot_type + 换证据**造出来的，
    如果提示词模板没跟着改，那这一臂根本不是「40% Type-3」，
    而是「40% 的样本带着干扰证据、却只有 50% 的样本被告知可能有干扰证据」——
    训练时模型看到的操作变量就不止一个。这类错误只有断言抓得住，肉眼看不出来。
    """
    tot = collections.Counter()
    bad = collections.Counter()
    for r in rows:
        t = str(r.get("cot_type"))
        tot[t] += 1
        if not str(r.get("prompt_template", "")).startswith(TEMPLATES.get(t, "\x00")):
            bad[t] += 1
    return {t: {"n": tot[t], "mismatch": bad[t],
                "mismatch_rate": bad[t] / float(tot[t])} for t in sorted(tot)}


def conflict_stats(rows, kb):
    """每个实例的冲突证据条数；缺证据 id 的实例单独计数，不当 0 处理。"""
    per_type = collections.defaultdict(list)
    missing = 0
    for r in rows:
        ids = r.get("evidence_ids") or []
        labs = [kb[i] for i in ids if i in kb]
        if len(labs) != len(ids):
            missing += 1
        if not labs:
            continue
        gold = int(r["label"])
        per_type[str(r.get("cot_type"))].append(
            (sum(1 for l in labs if l != gold), len(labs)))
    out = {}
    for t, v in sorted(per_type.items()):
        out[t] = {"n": len(v), "mean_conflict": sum(c for c, _ in v) / float(len(v)),
                  "mean_draws": sum(d for _, d in v) / float(len(v)),
                  "frac_any": sum(1 for c, _ in v if c > 0) / float(len(v)),
                  "frac_all": sum(1 for c, d in v if c == d) / float(len(v))}
    return out, missing


def binom_null(n=E_PER, p=0.5):
    """平衡 KB 随机抽样的期望：冲突条数 ~ Binomial(n, p)。

    知识库 1:1 时「冲突率高」根本不是发现——随机抽也能拿到同样的数。
    所以任何冲突类指标都必须先跟这个期望比。
    """
    return {"n_draw": n, "p_conflict_per_draw": p, "expected_mean": n * p,
            "expected_frac_any": 1.0 - ((1 - p) ** n)}


def compare(arms=ARMS, kb_files=KB_FILES):
    kb = load_kb(kb_files)
    res = {"kb": {"n_entries": len(kb),
                  "n_real": sum(1 for v in kb.values() if v == 0),
                  "n_fake": sum(1 for v in kb.values() if v == 1)},
           "arms": {}, "samples": {}}
    idsets = {}
    used = set()
    raw = {}
    for name, path in arms.items():
        rows = read_jsonl(path)
        raw[name] = rows
        used |= set(e for r in rows for e in (r.get("evidence_ids") or []))
        st, missing = conflict_stats(rows, kb)
        mix = collections.Counter(str(r.get("cot_type")) for r in rows)
        res["arms"][name] = {"n": len(rows), "missing_evidence": missing,
                             "type_mix": {k: {"n": c, "share": c / float(len(rows))}
                                          for k, c in sorted(mix.items())},
                             "conflict_by_type": st,
                             "template_mismatch": template_mismatch(rows)}
        idsets[name] = set(r["sample_id"] for r in rows)
    # 零假设必须按**实际被引用的证据池**算，不能按文件里一共有多少条算：
    # fkd_v1_fake_half.jsonl（1000 条全 fake）根本没被 F-CoT 引用，
    # 把它算进池子会得出"池子 78% 是 fake"，进而让 1:1 的期望变成假基线。
    eff = [kb[i] for i in used if i in kb]
    n_eff = len(eff)
    share_fake = sum(1 for v in eff if v == 1) / float(n_eff) if n_eff else float("nan")
    res["kb_effective"] = {"n_referenced": n_eff, "n_real": sum(1 for v in eff if v == 0),
                           "n_fake": sum(1 for v in eff if v == 1),
                           "share_fake": share_fake,
                           "n_files_on_disk": len(kb)}
    res["null"] = binom_null()
    res["null_pool"] = {"n_draw": E_PER, "p_conflict_per_draw": share_fake,
                        "expected_mean_for_real_query": E_PER * share_fake,
                        "expected_mean_for_fake_query": E_PER * (1.0 - share_fake)}
    a, b = list(arms)
    inter = idsets[a] & idsets[b]
    res["samples"] = {"n_a": len(idsets[a]), "n_b": len(idsets[b]), "n_common": len(inter),
                      "jaccard": len(inter) / float(len(idsets[a] | idsets[b])),
                      "only_a": len(idsets[a] - idsets[b]), "only_b": len(idsets[b] - idsets[a])}
    # 总体冲突率（把类型混合的影响与类型内冲突分开看）
    for name in arms:
        tot = [(t, d["n"], d["mean_conflict"]) for t, d in res["arms"][name]["conflict_by_type"].items()]
        n = sum(x[1] for x in tot)
        res["arms"][name]["mean_conflict_overall"] = (
            sum(x[1] * x[2] for x in tot) / float(n) if n else None)
    res["verdict"] = _verdict(res)
    return res


def _verdict(res):
    s = res["samples"]
    same = s["jaccard"] >= 0.999
    null = res["null"]
    drift = []
    for t in ("1", "2", "3"):
        va = res["arms"]["t3_20"]["conflict_by_type"].get(t)
        vb = res["arms"]["t3_40"]["conflict_by_type"].get(t)
        if va and vb:
            drift.append(abs(va["mean_conflict"] - vb["mean_conflict"]))
    max_drift = max(drift) if drift else None
    out = []
    out.append("两臂样本集合%s（Jaccard=%s）" % ("完全相同" if same else "**不同**", round(s["jaccard"], 4)))
    if max_drift is not None:
        out.append("同类型冲突证据条数最大漂移 %.4f（随机基线：real 查询 %.2f 条 / fake 查询 %.2f 条）"
                   % (max_drift, res["null_pool"]["expected_mean_for_real_query"],
                      res["null_pool"]["expected_mean_for_fake_query"]))
    bad = {k: sum(v["mismatch"] for v in res["arms"][k]["template_mismatch"].values())
           for k in res["arms"]}
    out.append("提示词与类型不符：%s" % "、".join("%s 臂 %d 条" % (k, bad[k]) for k in sorted(bad)))
    out.append("推论：%s" % ("配比唯一改变的是类型混合，E6 若出差异可归因于类型混合"
                             if (same and max_drift is not None and max_drift < 0.02 and not any(bad.values()))
                             else "**两臂不止类型混合不同（见上），E6 的差异不能只归因于配比**"))
    return " ｜ ".join(out)


def selftest():
    print("== fcot_h_d4 自检 ==")
    ok = 0
    rng = random.Random(0)
    # 造一个平衡 KB（200 条 1:1）与两臂：同 40 个样本，只换类型混合
    kb = {}
    for i in range(200):
        kb["k%03d" % i] = i % 2
    assert sum(kb.values()) == 100, "合成 KB 不是 1:1，零假设无意义"

    def mk(n_type, share3, ids):
        rows = []
        for j, sid in enumerate(ids):
            gold = j % 2
            t = "3" if rng.random() < share3 else ("1" if j % 2 else "2")
            rows.append({"sample_id": sid, "label": gold, "cot_type": t,
                         "evidence_ids": [rng.choice(list(kb)) for _ in range(E_PER)]})
        return rows
    ids = ["s%03d" % i for i in range(40)]
    st, miss = conflict_stats(mk(40, 0.2, ids), kb)
    assert miss == 0
    # 正对照：故意让证据全部与 gold 同标签 → 冲突必须为 0
    rows = [{"sample_id": "x", "label": 0, "cot_type": "1",
             "evidence_ids": [k for k, v in kb.items() if v == 0][:E_PER]}]
    st2, _ = conflict_stats(rows, kb)
    assert st2["1"]["mean_conflict"] == 0.0 and st2["1"]["frac_any"] == 0.0, st2
    print("  [PASS] 正对照：证据与标签全一致时冲突数 = 0（指标不会凭空造冲突）")
    ok += 1
    # 负对照：证据全部与 gold 反标签 → 冲突必须 = E_PER
    rows = [{"sample_id": "x", "label": 1, "cot_type": "1",
             "evidence_ids": [k for k, v in kb.items() if v == 0][:E_PER]}]
    st3, _ = conflict_stats(rows, kb)
    assert st3["1"]["mean_conflict"] == float(E_PER), st3
    print("  [PASS] 反向对照：证据与标签全相反时冲突数 = %d" % E_PER)
    ok += 1
    # 零假设：随机抽 5 条，冲突均值必须贴着 Binomial(5,0.5) 的期望 2.5
    big = mk(4000, 0.5, ["s%04d" % i for i in range(4000)])
    st4, _ = conflict_stats(big, kb)
    m = sum(d["n"] * d["mean_conflict"] for d in st4.values()) / float(sum(d["n"] for d in st4.values()))
    assert abs(m - 2.5) < 0.15, "随机抽样冲突均值 %.3f 偏离期望 2.5，指标口径可疑" % m
    print("  [PASS] 零假设：平衡 KB 随机抽 %d 条的冲突均值 %.3f ≈ 期望 2.5" % (E_PER, m))
    ok += 1
    nl = binom_null()
    assert abs(nl["expected_mean"] - 2.5) < 1e-12 and abs(nl["expected_frac_any"] - 0.96875) < 1e-9, nl
    print("  [PASS] 基线公式：期望 2.5 条、至少一条冲突的概率 0.96875")
    ok += 1
    # 缺证据 id 必须被计数，不能悄悄当 0
    rows = [{"sample_id": "x", "label": 0, "cot_type": "1", "evidence_ids": ["不存在"]}]
    _, miss2 = conflict_stats(rows, kb)
    assert miss2 == 1, "缺证据没被计数"
    print("  [PASS] KB 里查不到的证据 id 会被单独计数（不静默当 0）")
    ok += 1
    # 模板/类型配对：干净臂必须 0 不符；故意把一半 type-3 的模板换成 type-1 必须全被抓到
    clean = [{"sample_id": "a", "label": 0, "cot_type": "3", "evidence_ids": [],
              "prompt_template": TEMPLATES["3"] + "……"}]
    assert sum(v["mismatch"] for v in template_mismatch(clean).values()) == 0, "干净臂被判不符"
    mixed = clean + [{"sample_id": "b", "label": 0, "cot_type": "3", "evidence_ids": [],
                      "prompt_template": TEMPLATES["1"] + "……"}]
    mm = template_mismatch(mixed)
    assert mm["3"]["mismatch"] == 1 and abs(mm["3"]["mismatch_rate"] - 0.5) < 1e-9, mm
    print("  [PASS] 模板与类型不符能被抓到（干净臂 0 条，掺一条就报 1 条 / 50%）")
    ok += 1
    print("  自检 %d 条断言全部通过" % ok)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    ap.add_argument("--json-out", default="feats/h_d4_ratio.json")
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    r = compare()
    print("== H-D4 数据侧前提检查 ==")
    ef = r["kb_effective"]
    print("  证据池：盘上 %d 条 ｜ 被 F-CoT 实际引用 %d 条（real %d / fake %d，fake 占 %s）"
          % (ef["n_files_on_disk"], ef["n_referenced"], ef["n_real"], ef["n_fake"],
             round(ef["share_fake"], 4)))
    nl, np_ = r["null"], r["null_pool"]
    print("  基线：随机抽 %d 条 → 平衡假设期望 %.2f 条；按实际池（fake %s）期望 "
          "real 查询 %.2f 条 / fake 查询 %.2f 条"
          % (nl["n_draw"], nl["expected_mean"], round(np_["p_conflict_per_draw"], 3),
             np_["expected_mean_for_real_query"], np_["expected_mean_for_fake_query"]))
    for name, v in r["arms"].items():
        print("  臂 %s：n=%d 缺证据=%d 总体冲突均值=%s"
              % (name, v["n"], v["missing_evidence"], round(v["mean_conflict_overall"], 4)))
        for t, d in v["type_mix"].items():
            cb = v["conflict_by_type"].get(t, {})
            tm = v["template_mismatch"].get(t, {})
            print("      type %s：n=%d 占比=%s 冲突均值=%s 有冲突占比=%s 模板与类型不符=%d"
                  % (t, d["n"], round(d["share"], 4), round(cb.get("mean_conflict", float("nan")), 4),
                     round(cb.get("frac_any", float("nan")), 4), tm.get("mismatch", 0)))
    s = r["samples"]
    print("  样本集合：A %d ｜ B %d ｜ 交集 %d ｜ Jaccard %s ｜ 仅 A %d ｜ 仅 B %d"
          % (s["n_a"], s["n_b"], s["n_common"], s["jaccard"], s["only_a"], s["only_b"]))
    print("  判决：%s" % r["verdict"])
    if a.json_out:
        os.makedirs(os.path.dirname(a.json_out) or ".", exist_ok=True)
        json.dump(r, io.open(a.json_out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("  已写 %s" % a.json_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
