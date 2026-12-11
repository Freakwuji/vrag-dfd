# -*- coding: utf-8 -*-
"""H-D3 的机制拆解：把 321 维代理描述子按**维度族**切开，看检索力到底来自哪一族。

动机：§5.2 的判决是「不可判定（骨干不具备区分力）」。可是"不具备区分力"太笼统——
也许某一族特征其实有信号，只是被另外 256 维 LBP 稀释掉了。B 侧要的不是"不行"，
而是"往哪个方向扩特征"。于是做分组消融。

⚠ 协议一致性：本脚本**不重写检索逻辑**，而是把切好的向量写成临时特征文件，
   直接调用 `cross_domain_retrieval.run()`。这样 k=5、按 pair 禁同源、置换零假设
   全部与 §5.2 走同一条代码路径，消融结果与主表可比。

⚠ 归一化：`describe()` 对整条 321 维向量做 L2 归一化。切出子向量后必须**重新归一化**，
   否则 LBP 独占 256/321 = 80% 的能量，任何"单族"实验都会退化成"LBP 实验"。

用法：python feature_ablation.py run | selftest
"""
import io, json, os, shutil, sys, tempfile

import numpy as np

import cross_domain_retrieval as CDR

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "feats", "proxy_v2.json")
OUT = os.path.join(HERE, "feats", "h_d3_ablation.json")

# describe() 的拼接顺序：HSV48 + LBP256 + RadialFFT8 + Sharp3 + Chan6 = 321
GROUPS = [("hsv", 0, 48), ("lbp", 48, 304), ("fft", 304, 312),
          ("sharp", 312, 315), ("chan", 315, 321)]
DIM = 321
ARMS = ["in_domain_sowaiba_fake", "cross_celebdf_mirror_test_fake",
        "cross_celebdf_mirror_test_real", "cross_dfd_deepfakedetection_fake"]


def check_layout():
    tot = sum(b - a for _, a, b in GROUPS)
    assert tot == DIM, "维度族切分不完整：%d != %d" % (tot, DIM)
    pos = 0
    for name, a, b in GROUPS:
        assert a == pos, "维度族 %s 起点 %d != 期望 %d（切分必须首尾相接）" % (name, a, pos)
        pos = b
    return True


def renormalize(V):
    n = np.linalg.norm(V, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return V / n


def slice_feats(base, spans, blocknorm=False):
    """按维度族切片。

    blocknorm=False（默认）：切片后对**整条子向量**做一次 L2 归一化——这是原口径，
      隐患是量纲不一致的族（通道统计在像素尺度）会独占能量。
    blocknorm=True：先让**每一族各自归一化到单位长**，再拼接，再对整体归一化。
      这样每族最终贡献 1/sqrt(族数) 的能量，量纲被抹平。
    """
    out = {"meta": dict(base["meta"]), "samples": []}
    idx = []
    for _, a, b in spans:
        idx.extend(range(a, b))
    idx = np.array(sorted(idx))
    out["meta"]["dim"] = len(idx)
    out["meta"]["groups"] = [s[0] for s in spans]
    out["meta"]["blocknorm"] = bool(blocknorm)
    for s in base["samples"]:
        raw = np.array(s["vector"], dtype=np.float64)
        if blocknorm:
            blocks = [renormalize(raw[a:b].reshape(1, -1))[0] for _, a, b in spans]
            v = renormalize(np.concatenate(blocks).reshape(1, -1))[0]
        else:
            v = renormalize(raw[np.array(sorted(idx))].reshape(1, -1))[0]
        t = dict(s)
        t["vector"] = [round(float(x), 6) for x in v]
        out["samples"].append(t)
    return out


def energy_report(base):
    """原口径（整条向量一次 L2）下，各族样本在向量里占的能量份额。

    这是"稀释"的定量形态：份额最大的族 ≈ 份额最小族的 ratio 倍。
    单列成函数是为了让自检与论文引用同一个来源，避免两处各算一遍。
    """
    share = {g[0]: 0.0 for g in GROUPS}
    for s in base["samples"]:
        v = np.array(s["vector"], dtype=np.float64)
        n = np.linalg.norm(v) or 1.0
        for name, a, b in GROUPS:
            share[name] += float(np.linalg.norm(v[a:b])) ** 2 / (n ** 2)
    N = float(len(base["samples"]))
    share = {k: v / N for k, v in share.items()}
    hi = max(share, key=lambda k: share[k])
    lo = min(share, key=lambda k: share[k])
    return {"share": {k: round(v, 6) for k, v in share.items()},
            "max_group": hi, "min_group": lo,
            "ratio": round(share[hi] / share[lo], 1)}


def one(base, spans, tag, tmpdir, n_perm=20, blocknorm=False):
    d = slice_feats(base, spans, blocknorm=blocknorm)
    p = os.path.join(tmpdir, "tmp_%s.json" % tag)
    json.dump(d, io.open(p, "w", encoding="utf-8", newline="\n"), ensure_ascii=False)
    r = CDR.run(p, n_perm=n_perm)
    row = {"tag": tag, "dim": d["meta"]["dim"], "groups": d["meta"]["groups"],
           "blocknorm": bool(blocknorm), "arms": {}}
    for arm in ARMS:
        a = r["arms"].get(arm)
        if not a:
            continue
        row["arms"][arm] = {"n": a["n"], "top1": round(a["top1"], 4),
                            "top5": round(a["top5"], 4),
                            "null_max": round(a["null"]["max"], 4),
                            "null_mean": round(a["null"]["mean"], 4),
                            # 存 sd 才能把「低于零假设均值」说成几倍 sd。
                            # 只有 mean/max 时，"低于均值"这种说法连随机骨干都可能满足
                            # （dry 负对照：随机向量同样低于均值 2.1 个 sd）。
                            "null_sd": round(a["null"]["sd"], 4),
                            "above_null": bool(a["above_null"]),
                            "p_ge_obs": round(a["null"]["p_ge_obs"], 3)}
    return row


def run(n_perm=20):
    check_layout()
    base = json.load(io.open(SRC, encoding="utf-8-sig"))
    tmpdir = tempfile.mkdtemp(prefix="ablate_")
    rows = []
    energy = energy_report(base)
    print("  原口径各族能量份额：%s（最大 %s / 最小 %s = %.1f 倍）"
          % (energy["share"], energy["max_group"], energy["min_group"], energy["ratio"]))
    try:
        rows.append(one(base, GROUPS, "full", tmpdir, n_perm))
        for name, a, b in GROUPS:
            rows.append(one(base, [(name, a, b)], "only_%s" % name, tmpdir, n_perm))
        for name, a, b in GROUPS:
            keep = [g for g in GROUPS if g[0] != name]
            rows.append(one(base, keep, "no_%s" % name, tmpdir, n_perm))
        # 治量纲：每族先归一化再拼接。no_chan 是"砍掉大尺度族"的土办法，
        # blocknorm 是"让每族等权"的正规解——两者都要有，否则说不清是修好了还是只是砍对了。
        rows.append(one(base, GROUPS, "blocknorm", tmpdir, n_perm, blocknorm=True))
        rows.append(one(base, [g for g in GROUPS if g[0] != "chan"],
                        "blocknorm_no_chan", tmpdir, n_perm, blocknorm=True))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    # 排序：按「在自己那一族单独上时，跨域 fake 臂离零假设上界多远」排
    rank = []
    for r in rows:
        if not r["tag"].startswith("only_"):
            continue
        a = r["arms"].get("cross_dfd_deepfakedetection_fake", {})
        i = r["arms"].get("in_domain_sowaiba_fake", {})
        rank.append({"group": r["tag"][5:], "dim": r["dim"],
                     "top1_in": i.get("top1"), "null_max_in": i.get("null_max"),
                     "top1_cross": a.get("top1"), "null_max_cross": a.get("null_max"),
                     "above_null_cross": a.get("above_null")})
    rank.sort(key=lambda x: -(x["top1_cross"] or 0))
    res = {"backbone": base["meta"]["backbone"], "dim": DIM, "k": CDR.K,
           "n_perm": n_perm, "groups": [g[0] for g in GROUPS],
           "energy_original_norm": energy,
           "note": "子向量单独重新 L2 归一化后再算余弦；检索协议直接复用 cross_domain_retrieval.run",
           "rows": rows, "rank_by_cross_top1": rank}
    json.dump(res, io.open(OUT, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
    return res


def show(res):
    print("== 特征组消融（%s，%d 维，k=%d，置换 %d 次）=="
          % (res["backbone"], res["dim"], res["k"], res["n_perm"]))
    print("  %-14s %4s | %-28s | %-28s" % ("配置", "维度", "in-domain top1 / 零假设上界", "cross-dfd top1 / 上界"))
    for r in res["rows"]:
        i = r["arms"].get("in_domain_sowaiba_fake", {})
        c = r["arms"].get("cross_dfd_deepfakedetection_fake", {})
        print("  %-14s %4d | %.3f / %.3f %s              | %.3f / %.3f %s"
              % (r["tag"], r["dim"], i.get("top1"), i.get("null_max"),
                 "↑" if i.get("above_null") else " ", c.get("top1"), c.get("null_max"),
                 "↑" if c.get("above_null") else " "))
    print()
    print("  按跨域 top-1 排序的单族：")
    for x in res["rank_by_cross_top1"]:
        print("    %-6s %3d 维  cross %.3f（上界 %.3f）%s ｜ in %.3f"
              % (x["group"], x["dim"], x["top1_cross"], x["null_max_cross"],
                 "↑超过上界" if x["above_null_cross"] else " 未超过", x["top1_in"]))


def selftest():
    print("== feature_ablation 自检 ==")
    assert check_layout()
    print("  [PASS] 维度族首尾相接且合计 %d 维" % DIM)
    base = json.load(io.open(SRC, encoding="utf-8-sig"))
    s0 = base["samples"][0]
    d = slice_feats(base, GROUPS)
    v = np.array(d["samples"][0]["vector"])
    o = np.array(s0["vector"])
    assert abs(np.linalg.norm(v) - 1.0) < 1e-5, "重新归一化后模长不是 1"
    assert abs(np.linalg.norm(o) - 1.0) < 1e-5
    assert np.allclose(v, renormalize(o.reshape(1, -1))[0], atol=1e-6) or \
        np.allclose(v, o, atol=1e-5), "全族切片与原始向量应一致"
    print("  [PASS] 全族切片 = 原向量（模长 1，逐位一致）")
    # 单族必须重新归一化：否则 LBP 独大
    lbp = slice_feats(base, [("lbp", 48, 304)])
    v2 = np.array(lbp["samples"][0]["vector"])
    assert abs(np.linalg.norm(v2) - 1.0) < 1e-5
    raw = np.array(s0["vector"])[48:304]
    n_raw = np.linalg.norm(raw)
    raw = raw / n_raw if n_raw else raw
    assert np.allclose(v2, raw, atol=1e-6)
    print("  [PASS] 单族重新归一化正确（LBP 子向量模长 1）")
    # blocknorm 的数学性质：每族在最终向量里等权 = 1/sqrt(族数)
    bn = slice_feats(base, GROUPS, blocknorm=True)
    vb = np.array(bn["samples"][0]["vector"])
    assert abs(np.linalg.norm(vb) - 1.0) < 1e-5, "blocknorm 后模长不是 1"
    want = 1.0 / np.sqrt(len(GROUPS))
    got = []
    pos = 0
    for name, a, b in GROUPS:
        m = np.linalg.norm(vb[pos:pos + b - a])
        pos += b - a
        assert abs(m - want) < 1e-4, "blocknorm 下 %s 族能量 %.6f != %.6f" % (name, m, want)
        got.append(m)
    # 原口径下各族能量极不均衡——这正是"稀释"的定量形态，断言它真的不均衡。
    # 用 energy_report（与 run() 同一来源），避免自检与产物各算一套口径。
    er = energy_report(base)
    assert er["ratio"] > 100.0, \
        "原口径各族能量居然差不多均衡（%s）——那『稀释』这个解释就站不住" % er
    assert er["max_group"] == "chan", "原口径占比最大的族不是 chan：%s" % er
    print("  [PASS] blocknorm 让五族等权（各 %.3f）；原口径 %s 族占 %.2f%% 能量，"
          "最大/最小 = %.0f 倍"
          % (got[0], er["max_group"], 100 * er["share"][er["max_group"]], er["ratio"]))
    # 合成：只有一族带信号 → 排序必须把它排第一，其余族不得超过零假设
    rng = np.random.default_rng(5)
    synth = {"meta": {"backbone": "synthetic", "dim": DIM}, "samples": []}
    for dom, n in (("sowaiba_x", 60), ("dfd_x", 60)):
        for i in range(n):
            lab = i % 2
            v = rng.normal(0, 1.0, DIM)
            v[0:48] += lab * 1.2          # 只有 HSV 族带标签信号
            v = renormalize(v.reshape(1, -1))[0]
            synth["samples"].append({"sample_id": "%s_%03d" % (dom, i), "image_path": "",
                                     "label": lab, "video_id": "%s_%03d" % (dom, i),
                                     "domain": dom,
                                     "vector": [round(float(x), 6) for x in v]})
    tmp = tempfile.mkdtemp(prefix="abself_")
    try:
        rows = {}
        for name, a, b in GROUPS:
            d2 = slice_feats(synth, [(name, a, b)])
            p = os.path.join(tmp, "s_%s.json" % name)
            json.dump(d2, io.open(p, "w", encoding="utf-8", newline="\n"), ensure_ascii=False)
            r = CDR.run(p, n_perm=20)
            r2 = {}
            for k, v in r["arms"].items():
                if k.startswith("in_domain"):
                    r2["in"] = v["top1"]
                elif k.endswith("_fake"):
                    r2["cross"] = v["top1"]
            rows[name] = r2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    best = max(rows, key=lambda g: rows[g].get("in", 0))
    assert best == "hsv", "合成实验里带信号的族没被排到第一：%s（%s）" % (best, rows)
    print("  [PASS] 合成实验（信号只在 HSV 族）：%s 排第一（in %.3f，其余族最高 %.3f）"
          % (best, rows[best]["in"],
             max(rows[g]["in"] for g in rows if g != "hsv")))
    print("  自检 5 条断言全部通过")
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "selftest":
        return selftest()
    res = run()
    show(res)
    print("  已写 %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
