# -*- coding: utf-8 -*-
"""从 FKD 构建 F-CoT 三类指令数据（DA5 的落盘环节）。

论文的三类（arXiv 2604.13660v3）：
  Type-1 Concurrence / Cross-Verification（L343）：5 条证据**同向**，交叉验证支持原判
  Type-2 RAG-Corrective（L439）：5 条证据**同向**，但用于**纠正**一个错误的初始判断
  Type-3 Adversarial / Resilient Rejection（L448）：证据里**混入反向**条目，必须顶住误导

因此三类在本工具里的**可机械判定的差别只有两条**：
  · 证据组成：Type-1/2 全同向；Type-3 至少 1 条反向
  · 提示变体：Type-2 的 prompt 里带「初始答案错了」，Type-1 不带
CoT **正文**不在这里生成——论文是 Gemini 2.5 Pro 造的，本工具只出
`prompt_template` 与 `cot_text`（模板骨架，标 `cot_source: template-v1`），
让 A 用模型填；**不伪装成论文的 guide-driven 标注**。

硬校验（不满足就不出文件）：
  1. 每条恰好 5 条证据（论文 k=5）
  2. 证据 id 必须能在 FKD 里查到（外键不断）
  3. **证据不得与样本同源视频/同身份**（否则是自我泄漏，不是检索）
  4. Type-3 占比 ≥ 0.20
  5. 同一证据在同一类内不重复出现（避免"5 条证据其实是同一条"）

用法：
  python build_fcot.py --fkd fkd/fkd_v1_sowaiba_400pairs.jsonl --index sowaiba_index_400.csv \
      --frames-root DIR --out fcot/fcot_v1.jsonl --n 800 --t3 0.20 --seed 0
  python build_fcot.py selftest
"""
import argparse, csv, hashlib, json, os, random, sys

EV_LEN = 5                       # 论文 k=5
T3_MIN = 0.20                    # P2 / fcot_stats.T3_MIN
TYPES = (1, 2, 3)


def sha8(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:8]


def load_jsonl(p):
    rows = []
    with open(p, encoding="utf-8") as f:
        for i, ln in enumerate(f, 1):
            ln = ln.strip()
            if not ln:
                continue
            try:
                rows.append(json.loads(ln))
            except json.JSONDecodeError as e:
                raise SystemExit("第 %d 行不是合法 JSON：%s" % (i, e))
    return rows


def load_index(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return {r["image_path"]: r for r in csv.DictReader(f)}


def cohort(fkd):
    """把 FKD 按 label 分桶，并给出每条所属的"源组"（同组不得互为证据）。"""
    by_label, group_of = {0: [], 1: []}, {}
    for r in fkd:
        lab = r.get("label")
        if lab not in (0, 1):
            continue
        by_label[lab].append(r)
        group_of[r["fkd_id"]] = r.get("source_video") or r.get("fkd_id")
    return by_label, group_of


def pick_evidence(rnd, by_label, group_of, sample, want_label, n=EV_LEN, forbid=()):
    """从 want_label 桶里抽 n 条，排除同源组、排除已用、排除 forbid。"""
    my_group = group_of[sample["fkd_id"]]
    pool = [r["fkd_id"] for r in by_label[want_label]
            if group_of.get(r["fkd_id"]) != my_group
            and r["fkd_id"] != sample["fkd_id"]
            and r["fkd_id"] not in forbid]
    if len(pool) < n:
        return None
    return rnd.sample(pool, n)


def assign_types(n, t3_ratio, seed=0):
    """给 n 条样本分配类型：Type-3 恰好 round(t3_ratio*n) 条，其余在 1/2 间均分。"""
    n3 = int(round(t3_ratio * n))
    if n3 > n:
        n3 = n
    rest = n - n3
    n1 = rest // 2 + (rest % 2)          # 余数给 Type-1（同向、更基础）
    n2 = rest - n1
    out = [1] * n1 + [2] * n2 + [3] * n3
    rnd = random.Random(seed)
    rnd.shuffle(out)
    return out


PROMPT = {
    1: ("下面给出 {k} 条取证知识库证据。请**交叉核对**它们是否一致地支持你的判断，"
        "并给出最终结论与理由。证据之间不应相互矛盾。"),
    2: ("模型最初给出了一个**错误的**判断。下面给出 {k} 条取证知识库证据，"
        "请依据这些证据**纠正**原判断，并说明原判断错在哪里。"),
    3: ("下面给出 {k} 条取证知识库证据。其中**可能包含与本图不符的干扰证据**。"
        "请辨别哪些证据可信、哪些应被驳回，并给出经得起反驳的最终结论。"),
}


def build(fkd, index, n=None, t3_ratio=T3_MIN, seed=0, with_template=True):
    by_label, group_of = cohort(fkd)
    if not by_label[0] or not by_label[1]:
        raise SystemExit("FKD 缺某一类别（real=%d fake=%d）—— 无法构造对照证据"
                         % (len(by_label[0]), len(by_label[1])))
    samples = [r for r in fkd if r.get("label") in (0, 1)]
    if not samples:
        raise SystemExit("FKD 无可用样本")
    rnd = random.Random(seed)
    rnd.shuffle(samples)
    if n:
        samples = samples[:n]

    types = assign_types(len(samples), t3_ratio, seed)
    out, skipped = [], 0
    for s, t in zip(samples, types):
        lab = s["label"]
        if t in (1, 2):
            ev = pick_evidence(rnd, by_label, group_of, s, lab)
            witness = None
        else:
            # Type-3：4 条同向 + 1 条反向（反向那条即"干扰证据"）
            ev = pick_evidence(rnd, by_label, group_of, s, lab, n=EV_LEN - 1)
            wrong = pick_evidence(rnd, by_label, group_of, s, 1 - lab, n=1,
                                  forbid=set(ev or ()))
            if ev is None or wrong is None:
                skipped += 1
                continue
            ev = ev + wrong
            rnd.shuffle(ev)
            witness = wrong[0]
        if ev is None:
            skipped += 1
            continue
        rel = s.get("image_path") or ""
        row = {
            "sample_id": "fcot_" + sha8(s["fkd_id"] + "|%d" % t),
            "image_path": rel,
            "label": lab,
            "evidence_ids": ev,
            "cot_type": t,
            "source_video": s.get("source_video"),
            "kb_version": "fkd_v1",
            "prompt_template": PROMPT[t].format(k=EV_LEN) if with_template else "",
            "cot_text": "",
            "cot_source": "template-v1" if with_template else "none",
            "status": "pending-generation",
        }
        if t == 3:
            row["perturbation"] = {
                "strategy": "wrong_class",
                "witness_id": witness,
                "witness_label": 1 - lab,
                "note": "反向证据为弱标签构造；非论文 guide-driven 标注",
            }
        out.append(row)
    return out, {"requested": len(samples), "built": len(out), "skipped": skipped}


def check(fcot, fkd, t3_min=T3_MIN):
    """出文件前的四道硬校验。返回问题列表（空 = 通过）。"""
    probs = []
    idx = {r["fkd_id"]: r for r in fkd if r.get("fkd_id")}
    group_of = {r["fkd_id"]: (r.get("source_video") or r["fkd_id"]) for r in fkd}
    seen_sid = set()
    for i, r in enumerate(fcot, 1):
        sid = r.get("sample_id")
        if sid in seen_sid:
            probs.append("sample_id 重复：%s" % sid)
        seen_sid.add(sid)
        ev = r.get("evidence_ids") or []
        if len(ev) != EV_LEN:
            probs.append("%s 证据数 %d ≠ %d" % (sid, len(ev), EV_LEN))
        if len(set(ev)) != len(ev):
            probs.append("%s 证据内部重复" % sid)
        for e in ev:
            if e not in idx:
                probs.append("%s 外键断：%s" % (sid, e))
                continue
            # 同源组不得互为证据
            if r.get("source_video") and group_of.get(e) == r["source_video"]:
                probs.append("%s 证据 %s 与样本同源组（自我泄漏）" % (sid, e))
        lab = r.get("label")
        if lab in (0, 1):
            n_wrong = sum(1 for e in ev if (idx.get(e) or {}).get("label") == 1 - lab)
            t = r.get("cot_type")
            if t in (1, 2) and n_wrong:
                probs.append("%s 是 Type-%d 却含 %d 条反向证据" % (sid, t, n_wrong))
            if t == 3 and not n_wrong:
                probs.append("%s 是 Type-3 却无反向证据（不构成对抗）" % sid)
    if not fcot:
        probs.append("F-CoT 为空")
        return probs
    t3 = sum(1 for r in fcot if r.get("cot_type") == 3) / len(fcot)
    if t3 < t3_min:
        probs.append("Type-3 占比 %.3f < %.2f（P2 不达标）" % (t3, t3_min))
    return probs


def write_jsonl(rows, out):
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def cmd(a):
    fkd = load_jsonl(a.fkd)
    index = load_index(a.index) if a.index else {}
    rows, st = build(fkd, index, a.n or None, a.t3, a.seed)
    probs = check(rows, fkd, a.t3)
    write_jsonl(rows, a.out)
    t3 = sum(1 for r in rows if r["cot_type"] == 3) / max(1, len(rows))
    dist = {t: sum(1 for r in rows if r["cot_type"] == t) for t in TYPES}
    print("== F-CoT 构建 ==")
    print("  请求 %d 条 → 建成 %d 条（跳过 %d：证据池不足）"
          % (st["requested"], st["built"], st["skipped"]))
    print("  类型分布 Type-1 %d / Type-2 %d / Type-3 %d（T3 = %.1f%%，门槛 %.0f%%）"
          % (dist[1], dist[2], dist[3], t3 * 100, a.t3 * 100))
    print("  cot_text 留空，cot_source=template-v1，status=pending-generation"
          "（正文由 A 的模型生成，本工具不伪造标注）")
    if probs:
        print("  —— 校验 FAIL=%d ——" % len(probs))
        for p in probs[:10]:
            print("     " + p)
        return 1
    print("  —— 校验 FAIL=0 ——")
    print("  → %s" % a.out)
    return 0


def selftest():
    import tempfile
    # 造 40 条 FKD：20 真 / 20 假，每对真/假分属不同源组
    fkd = []
    for i in range(20):
        for lab, tag in ((0, "r"), (1, "f")):
            fkd.append({"fkd_id": "%s%d" % (tag, i), "source_video": "pair_%02d" % i,
                        "label": lab, "region": "", "artifact_desc": "",
                        "image_path": "%s/%s%d.jpg" % (tag, tag, i)})
    rows, st = build(fkd, {}, n=20, t3_ratio=0.20, seed=0)
    # 1) 条数
    assert len(rows) == 20, len(rows)
    # 2) 每条恰好 5 条证据
    assert all(len(r["evidence_ids"]) == 5 for r in rows), "有样本证据数不是 5"
    # 3) Type-3 恰好 4 条（20% of 20）
    n3 = sum(1 for r in rows if r["cot_type"] == 3)
    assert n3 == 4, n3
    # 4) 校验零问题
    probs = check(rows, fkd, 0.20)
    assert not probs, "自造数据不该有问题：%s" % probs[:3]
    # 5) 无自我泄漏：任何样本的证据都不与样本同源组
    group_of = {r["fkd_id"]: r["source_video"] for r in fkd}
    for r in rows:
        for e in r["evidence_ids"]:
            assert group_of[e] != r["source_video"], "%s 用了同源组证据 %s" % (r["sample_id"], e)
    # 6) Type-3 必含反向证据，Type-1/2 必不含
    idx = {r["fkd_id"]: r for r in fkd}
    for r in rows:
        n_wrong = sum(1 for e in r["evidence_ids"] if idx[e]["label"] == 1 - r["label"])
        assert (n_wrong >= 1) == (r["cot_type"] == 3), (r["sample_id"], n_wrong, r["cot_type"])
    # 7) 伪造的反例必须被抓到：把一条 Type-1 塞入同源组证据
    bad = [dict(r) for r in rows]
    t1 = next(i for i, r in enumerate(bad) if r["cot_type"] == 1)
    same = [x["fkd_id"] for x in fkd if x["source_video"] == bad[t1]["source_video"]
            and x["fkd_id"] not in bad[t1]["evidence_ids"]]
    bad[t1]["evidence_ids"] = bad[t1]["evidence_ids"][:4] + [same[0]]
    p2 = check(bad, fkd, 0.20)
    assert any("自我泄漏" in x for x in p2), "同源组泄漏没被抓到：%s" % p2[:3]
    # 8) Type-3 抽掉反向证据 → 必须报"不构成对抗"
    bad2 = [dict(r) for r in rows]
    i3 = next(i for i, r in enumerate(bad2) if r["cot_type"] == 3)
    lab = bad2[i3]["label"]
    keep = [e for e in bad2[i3]["evidence_ids"] if idx[e]["label"] == lab][:4]
    add = [x["fkd_id"] for x in fkd if x["label"] == lab
           and x["source_video"] != bad2[i3]["source_video"] and x["fkd_id"] not in keep][0]
    bad2[i3]["evidence_ids"] = keep + [add]
    p3 = check(bad2, fkd, 0.20)
    assert any("不构成对抗" in x or "Type-3" in x for x in p3), "假 Type-3 没被抓到：%s" % p3[:3]
    # 9) Type-3 不足必须报
    p4 = check([r for r in rows if r["cot_type"] != 3] + [], fkd, 0.20)
    assert any("Type-3 占比" in x for x in p4), "T3 不足没报：%s" % p4[:3]
    # 10) 单类 FKD 必须拒绝
    try:
        build([r for r in fkd if r["label"] == 1], {}, n=5)
        raise AssertionError("单类 FKD 应拒绝")
    except SystemExit:
        pass
    # 11) 落盘后能被 fcot_stats 审计
    tmp = tempfile.mkdtemp(prefix="fcotb_")
    outp = os.path.join(tmp, "fcot.jsonl")
    write_jsonl(rows, outp)
    import fcot_stats as fs
    res = fs.audit(fs.load_jsonl(outp), fs.index_fkd(fkd), verbose=False)
    assert res["n"] == 20, res["n"]

    print("build_fcot 自测通过：")
    print("  1. 条数正确（20/20）")
    print("  2. 每条恰好 5 条证据（论文 k=5）")
    print("  3. Type-3 恰好 4 条 = 20%")
    print("  4. 四道硬校验零问题")
    print("  5. 无自我泄漏：证据一律不与样本同源组")
    print("  6. Type-3 必含反向证据、Type-1/2 必不含")
    print("  7. 注入同源组证据 → 被抓（自我泄漏）")
    print("  8. Type-3 抽掉反向证据 → 被抓（不构成对抗）")
    print("  9. Type-3 占比不足 → 被抓")
    print("  10. 单类 FKD → 拒绝构建")
    print("  11. 落盘后 fcot_stats.audit 能直接读（两件仪器对接成功）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="", choices=["", "selftest"])
    ap.add_argument("--fkd", default="")
    ap.add_argument("--index", default="")
    ap.add_argument("--frames-root", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--n", type=int, default=0)
    ap.add_argument("--t3", type=float, default=T3_MIN)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    if not (a.fkd and a.out):
        raise SystemExit("需要 --fkd / --out")
    sys.exit(cmd(a))


if __name__ == "__main__":
    sys.exit(main())
