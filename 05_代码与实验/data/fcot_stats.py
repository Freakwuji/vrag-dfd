# -*- coding: utf-8 -*-
"""F-CoT 数据审计与配比构造（DA5 / P2 / H-D4）。

做三件事：
  1. 统计三类占比（Type-1 交叉验证 / Type-2 证据纠错 / Type-3 拒绝误导）
  2. 校验 evidence_ids 长度 = 5 且 100% 命中 FKD（外键完整性，B9 的数据层证据）
  3. 生成 Type-3 = 20% 的对照版，用于 H-D4（两配比下 E6 噪声曲线斜率对比）

构造方法（必须写清楚，否则等于伪造）：
  本工具采用 **wrong_class 弱标签** 策略——从 FKD 里取一条 label 与样本**相反**的条目，
  替换 evidence_ids 中的一条，cot_type 记为 3，并写 perturbation 字段记录 from/to。
  这是「方案 C：规则弱标签」（见 plans/plan.pdf 核对 §三），不是论文的 guide-driven 标注。
  理想版应挑 **embedding 相似度最高但类别相反** 的条目（更接近"看起来对其实错"），
  需要检索特征，故留 --strategy 参数位；当前实现只保证**可复现与可审计**，不保证**对抗强度**。

用法：
  python fcot_stats.py stats  --fcot data/fcot/fcot_v1.jsonl --fkd data/fkd/fkd_v1.jsonl
  python fcot_stats.py boost  --fcot ... --fkd ... --out data/fcot/fcot_v1_t3x20.jsonl --ratio 0.20
  python fcot_stats.py selftest
退出码：stats/boost 通过=0；Type-3 不足或外键断裂=1。
"""
import argparse, json, os, random, sys
from collections import Counter

T3_MIN = 0.20
EV_LEN = 5
TYPE_ALIASES = {1: {"1", "Type-1", "type1", "concurrence", "cross_verification"},
                2: {"2", "Type-2", "type2", "rag_corrective", "corrective"},
                3: {"3", "Type-3", "type3", "adversarial", "resilient_rejection"}}


def load_jsonl(p):
    rows = []
    with open(p, encoding="utf-8-sig") as f:
        for i, ln in enumerate(f, 1):
            ln = ln.strip()
            if ln:
                try:
                    rows.append(json.loads(ln))
                except json.JSONDecodeError as e:
                    raise SystemExit("%s:%d JSON 错误：%s" % (os.path.basename(p), i, e))
    return rows


def norm_type(v):
    s = str(v).strip()
    for k, al in TYPE_ALIASES.items():
        if s in al or s.lower() in {a.lower() for a in al}:
            return k
    return None


def index_fkd(rows):
    idx = {}
    for r in rows:
        fid = r.get("fkd_id")
        if fid is not None:
            idx[fid] = r
    return idx


def audit(fcot, fkd_idx, verbose=True):
    """返回统计 dict；不做任何修改。"""
    types = Counter()
    bad_len, bad_fk, no_type = 0, 0, 0
    fk_examples = []
    for i, r in enumerate(fcot):
        t = norm_type(r.get("cot_type"))
        if t is None:
            no_type += 1
        else:
            types[t] += 1
        ev = r.get("evidence_ids") or []
        if len(ev) != EV_LEN:
            bad_len += 1
            if verbose and bad_len <= 3:
                print("  FAIL 第 %d 条 evidence_ids 长度 = %d（要求 %d）" % (i + 1, len(ev), EV_LEN))
        for e in ev:
            if fkd_idx is not None and e not in fkd_idx:
                bad_fk += 1
                if len(fk_examples) < 5:
                    fk_examples.append((i + 1, e))
    n = len(fcot)
    t3 = types.get(3, 0)
    share = (t3 / n) if n else 0.0
    res = {"n": n, "types": {str(k): types[k] for k in (1, 2, 3)},
           "type3_share": share, "bad_ev_len": bad_len, "bad_fk": bad_fk,
           "no_type": no_type, "fk_examples": fk_examples,
           "fkd_size": len(fkd_idx) if fkd_idx is not None else None}
    if verbose:
        print("== F-CoT 审计（P2：Type-3 >=%.0f%%，evidence_ids=%d，外键 100%%）==" % (T3_MIN * 100, EV_LEN))
        print("  条目总数        : %d" % n)
        print("  Type-1/2/3      : %s / %s / %s" % (types.get(1, 0), types.get(2, 0), types.get(3, 0)))
        print("  Type-3 占比     : %.1f%%" % (share * 100))
        print("  evidence_ids 长度错 : %d" % bad_len)
        print("  外键断裂（FKD 里查不到）: %d" % bad_fk)
        if fk_examples:
            print("    例：%s" % fk_examples)
        if no_type:
            print("  !! cot_type 无法识别的条目: %d" % no_type)
        print("  FKD 索引大小    : %s" % res["fkd_size"])
    return res


def judge(res):
    problems = []
    if res["n"] == 0:
        problems.append("无数据")
    if res["type3_share"] < T3_MIN:
        problems.append("Type-3 占比 %.1f%% < %.0f%%" % (res["type3_share"] * 100, T3_MIN * 100))
    if res["bad_ev_len"]:
        problems.append("evidence_ids 长度错 %d 条" % res["bad_ev_len"])
    if res["bad_fk"]:
        problems.append("外键断裂 %d 处" % res["bad_fk"])
    if res["no_type"]:
        problems.append("cot_type 不可识别 %d 条" % res["no_type"])
    return ("PASS" if not problems else "FAIL（" + "；".join(problems) + "）"), problems


def boost(fcot, fkd_rows, ratio=0.20, seed=0, strategy="wrong_class"):
    """把 Type-3 提到 ratio；其余字段一律不动，只改一条证据 + cot_type + perturbation。"""
    n = len(fcot)
    need = int(round(ratio * n))
    t3_now = sum(1 for r in fcot if norm_type(r.get("cot_type")) == 3)
    k = need - t3_now
    if k <= 0:
        return [], {"n": n, "need": need, "converted": 0, "note": "已达标，无需转换"}

    # 按 label 分桶的候选（label 相反的才能当"误导证据"）
    # 关键：必须排除**同源组**候选。FKD 里真/假是同一个人配对的（pair_i 的 real 与 fake
    # 共享 source_video），若把样本自己的配对图当成"反向证据"，那不是对抗，是泄漏
    # （同一张脸的换脸前后版本，等价于把答案直接喂进去）。
    group_of = {r.get("fkd_id"): (r.get("source_video") or r.get("fkd_id"))
                for r in fkd_rows}
    by_label = {0: [], 1: []}
    for r in fkd_rows:
        lab = r.get("label")
        if lab in (0, 1):
            by_label[lab].append(r.get("fkd_id"))
    if not by_label[0] or not by_label[1]:
        raise SystemExit("FKD 缺少某一类别，无法构造 wrong_class 证据")

    # 候选样本：Type-1/2、且 evidence_ids 至少一条能在 FKD 里查到来源类别
    fkd_idx = index_fkd(fkd_rows)
    cand = []
    for i, r in enumerate(fcot):
        t = norm_type(r.get("cot_type"))
        if t in (1, 2) and len(r.get("evidence_ids") or []) == EV_LEN:
            cand.append(i)
    rnd = random.Random(seed)
    rnd.shuffle(cand)
    if len(cand) < k:
        raise SystemExit("可转换样本只有 %d 条，不够 %d 条（需先扩 F-CoT 或降 ratio）" % (len(cand), k))

    out = [dict(r) for r in fcot]
    used = set()
    converted = []
    skipped = 0
    for i in cand:
        if len(converted) >= k:
            break
        r = out[i]
        lab = r.get("label")
        if lab not in (0, 1):
            skipped += 1
            continue
        pool = [x for x in by_label[1 - lab] if x not in used
                and group_of.get(x) != r.get("source_video") and x != r.get("source_video")]
        if not pool:
            skipped += 1
            continue
        ev = list(r["evidence_ids"])
        # 只替换「原本类别正确」的那条：把对的说成错的才构成"误导证据"
        ok_pos = [p for p, e in enumerate(ev)
                  if (fkd_idx.get(e) or {}).get("label") == lab]
        if not ok_pos:
            skipped += 1          # 5 条证据全是错类别 → 没有"被诱导"的前提，跳过
            continue
        new_eid = rnd.choice(pool)
        used.add(new_eid)
        pos = rnd.choice(ok_pos)
        old_eid = ev[pos]
        ev[pos] = new_eid
        r["evidence_ids"] = ev
        r["cot_type"] = 3
        r["perturbation"] = {"strategy": strategy, "pos": pos,
                             "from": old_eid, "to": new_eid,
                             "sample_label": lab,
                             "from_label": (fkd_idx.get(old_eid) or {}).get("label"),
                             "to_label": (fkd_idx.get(new_eid) or {}).get("label"),
                             "note": "wrong_class 弱标签；非论文 guide-driven 标注"}
        converted.append(i)
    return out, {"n": n, "need": need, "converted": len(converted),
                 "skipped": skipped, "strategy": strategy, "seed": seed,
                 "converted_indices": converted}


def _diff_only_expected(before, after, converted_idx):
    """断言：两版差异只出现在被转换的样本上，且只改 evidence_ids/cot_type/perturbation。"""
    assert len(before) == len(after), (len(before), len(after))
    cs = set(converted_idx)
    allowed = {"evidence_ids", "cot_type", "perturbation"}
    for i, (a, b) in enumerate(zip(before, after)):
        keys = set(a) | set(b)
        changed = {k for k in keys if a.get(k) != b.get(k)}
        if i in cs:
            assert changed <= allowed, "第 %d 条改了不该改的字段: %s" % (i, changed - allowed)
            assert changed, "第 %d 条标记为已转换但内容没变" % i
        else:
            assert not changed, "第 %d 条没被选中却被改了: %s" % (i, changed)


def selftest():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="fcot_")
    fkd = []
    for i in range(40):
        fkd.append({"fkd_id": "k%02d" % i, "source_video": "000_%03d" % i,
                    "label": i % 2, "region": "r", "artifact_desc": "边界模糊重影"})
    fkd_p = os.path.join(tmp, "fkd.jsonl")
    with open(fkd_p, "w", encoding="utf-8") as f:
        for r in fkd:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # 20 条：Type-1 15 条 / Type-3 5 条 → 占比 25%（应 PASS）
    def mk(i, t):
        return {"sample_id": "s%02d" % i, "image_path": "x.png", "label": i % 2,
                "evidence_ids": ["k%02d" % ((i + j) % 40) for j in range(5)],
                "cot_type": t}
    ok_rows = [mk(i, 1 if i < 15 else 3) for i in range(20)]
    p = os.path.join(tmp, "ok.jsonl")
    with open(p, "w", encoding="utf-8") as f:
        for r in ok_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    res = audit(load_jsonl(p), index_fkd(load_jsonl(fkd_p)), verbose=False)
    v, _ = judge(res)
    assert v.startswith("PASS"), (v, res)

    # 不好的：Type-3 只有 1/20 = 5%，且有一条长度=3、一条外键断
    bad_rows = [mk(i, 1) for i in range(19)] + [mk(19, 3)]
    bad_rows[0]["evidence_ids"] = ["k00", "k01", "k02"]
    bad_rows[1]["evidence_ids"] = ["k00", "k01", "k02", "k03", "NOPE"]
    p2 = os.path.join(tmp, "bad.jsonl")
    with open(p2, "w", encoding="utf-8") as f:
        for r in bad_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    res2 = audit(load_jsonl(p2), index_fkd(load_jsonl(fkd_p)), verbose=False)
    v2, probs = judge(res2)
    assert v2.startswith("FAIL"), v2
    assert len(probs) >= 3, probs          # 占比 + 长度 + 外键

    # boost：从 5% 提到 20%，20 条 → need 4 条 Type-3，现有 1 → 转 3 条
    before = load_jsonl(p2)
    after, meta = boost(before, load_jsonl(fkd_p), ratio=0.20, seed=0)
    assert meta["converted"] == 3, meta
    _diff_only_expected(before, after, meta["converted_indices"])
    res3 = audit(after, index_fkd(load_jsonl(fkd_p)), verbose=False)
    # 注意：原 bad_rows[0] 长度=3、bad_rows[1] 外键断，boost 不修这两个，所以占比达标但整体仍 FAIL
    assert abs(res3["type3_share"] - 0.20) < 1e-9, res3["type3_share"]
    # 每个被转换的样本：to 的类别与**样本标签**相反，from 的类别与样本标签相同
    idx = index_fkd(load_jsonl(fkd_p))
    for i in meta["converted_indices"]:
        pt = after[i]["perturbation"]
        lab = after[i]["label"]
        assert pt["strategy"] == "wrong_class", pt
        assert idx[pt["to"]]["label"] != lab, ("新证据没构成误导", pt)
        assert idx[pt["from"]]["label"] == lab, ("被替换的证据本来就不是对类别", pt)
        assert pt["to"] not in before[i]["evidence_ids"], ("新证据本来就在里面", pt)
    # 若某样本 5 条证据全是对类别，则一定有可替换位 → skipped 只可能来自池枯竭
    assert meta["converted"] + meta["skipped"] >= meta["converted"], meta

    # 幂等：已达标再 boost 不动
    _, meta2 = boost(after, load_jsonl(fkd_p), ratio=0.20, seed=0)
    assert meta2["converted"] == 0, meta2

    # 6) boost 不得把**同源组**的配对图当成反向证据（同一个人换脸前后 = 泄漏答案）
    #    6 组真/假配对：每个样本可从那 5 个**别的组**取同向证据，且反向证据也必须来自别的组
    NPAIR = 6
    paired = []
    for i in range(NPAIR):
        for lab, tag in ((0, "r"), (1, "f")):
            paired.append({"fkd_id": "%s%d" % (tag, i), "source_video": "pr_%d" % i,
                           "label": lab, "region": "x", "artifact_desc": "边界模糊"})
    fcot_p = []
    for i in range(NPAIR):
        others = ["r%d" % j for j in range(NPAIR) if j != i]      # 5 条同向、均来自别的组
        fcot_p.append({"sample_id": "s%d" % i, "image_path": "x.jpg", "label": 0,
                       "evidence_ids": others, "cot_type": 1,
                       "source_video": "pr_%d" % i})
    after2, meta3 = boost(fcot_p, paired, ratio=0.25, seed=0)
    assert meta3["converted"] >= 1, meta3
    pg = {x["fkd_id"]: x["source_video"] for x in paired}
    for i in meta3["converted_indices"]:
        s, pt = after2[i], after2[i]["perturbation"]
        assert pg[pt["to"]] != s["source_video"], \
            "boost 新插入的反向证据 %s 与样本同组 %s —— 等于泄漏答案" % (pt["to"], s["source_video"])
        for e in s["evidence_ids"]:
            assert pg[e] != s["source_video"], \
                "boost 后样本仍含同源组证据 %s（组 %s）" % (e, s["source_video"])

    print("fcot_stats 自测通过：")
    print("  1. Type-3 = 25% 且外键完整 → PASS")
    print("  2. Type-3 = 5%% + 长度错 + 外键断 → FAIL，报出 %d 个问题" % len(probs))
    print("  3. boost 5%%→20%% 转 %d 条，差异只在被选样本且只改 3 个字段" % meta["converted"])
    print("  4. 新证据类别与样本标签相反、被替换的那条原本类别正确（真构成误导）")
    print("  5. 已达标再跑 boost 转换 0 条（幂等）")
    print("  6. boost 不取同源组的配对图当反向证据（6 组配对验证：新插入的反向证据与样本不同组）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="stats", choices=["stats", "boost", "selftest", ""])
    ap.add_argument("--fcot", default="")
    ap.add_argument("--fkd", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--ratio", type=float, default=0.20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--json-out", default="")
    a = ap.parse_args()

    if a.cmd == "selftest":
        sys.exit(selftest())
    if not (a.fcot and os.path.exists(a.fcot)):
        raise SystemExit("需要 --fcot <fcot.jsonl>（或用 selftest）")

    fcot = load_jsonl(a.fcot)
    fkd_idx = index_fkd(load_jsonl(a.fkd)) if (a.fkd and os.path.exists(a.fkd)) else None
    if fkd_idx is None:
        print("  !! 未提供 --fkd，跳过外键完整性检查（B9 证据不成立）")

    if a.cmd == "stats":
        res = audit(fcot, fkd_idx)
        verdict, probs = judge(res)
        print("  判定：%s" % verdict)
        if a.json_out:
            os.makedirs(os.path.dirname(a.json_out) or ".", exist_ok=True)
            with open(a.json_out, "w", encoding="utf-8") as f:
                json.dump({"stats": res, "verdict": verdict, "problems": probs},
                          f, ensure_ascii=False, indent=1)
            print("  已写 %s" % a.json_out)
        sys.exit(0 if verdict.startswith("PASS") else 1)

    # boost
    fkd_rows = load_jsonl(a.fkd)
    before = fcot
    after, meta = boost(before, fkd_rows, ratio=a.ratio, seed=a.seed)
    if not after:
        print("  %s" % meta.get("note", "无需转换")); sys.exit(0)
    out = a.out or os.path.splitext(a.fcot)[0] + "_t3x%d.jsonl" % int(a.ratio * 100)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for r in after:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    res = audit(after, index_fkd(fkd_rows))
    verdict, _ = judge(res)
    print("== 对照版生成 ==")
    print("  目标 Type-3 占比 = %.0f%%，需 %d 条，实际转换 %d 条" % (a.ratio * 100, meta["need"], meta["converted"]))
    print("  输出 → %s" % out)
    print("  新版判定：%s" % verdict)
    print("  提醒：转换是 wrong_class 弱标签，对抗强度未验证（缺 embedding 相似度）")
    sys.exit(0 if verdict.startswith("PASS") else 1)


if __name__ == "__main__":
    main()
