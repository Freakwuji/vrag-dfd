# -*- coding: utf-8 -*-
"""H-D1（维度难度差异）的数据侧仪器：三类伪造维度在同一骨干、同一协议下的可分难度。

为什么是这个设计：H-D1 问「不同伪造维度的检测难度是否不同」。数据侧能做的、且不掺训练的部分是
**同一套特征的零样本可分性**——用「到 fake 参照集的近邻相似度 − 到 real 参照集的近邻相似度」
作为检测分数，算 AUC。三个维度：

  inswapper  Sowaiba 配对图（400 真 / 400 假，同一 pair 的换脸）
  wavtolip   第三方 celeb-df 镜像里的唇形驱动伪造（6625 帧）
  faceswap   同一镜像里的换脸伪造（1160 帧）

**必须写进结论的混淆**：维度与来源在这里分不开（inswapper 来自 Sowaiba，另两个来自同一镜像）。
所以「维度难」与「来源难」不能互相排除——这正是 H-D3 踩过的坑，不能在这里重复。

协议：
  · 每轮把每类下采样到 n=min(该类帧数, 165) 条，重复 R 轮（不同 seed），消掉类别不平衡的影响；
  · 参照集做 **video 级留一**（同 video_id 的帧不进参照集，否则跨标签视频会泄漏答案）；
  · 零假设：打乱标签后重算（R 轮），p = 打乱后 ≥ 观测的比例；
  · 差异的置信区间用**配对 bootstrap**（同一轮的两个维度相减，再对轮次重采样）。

用法：
  python dim_difficulty.py selftest
  python dim_difficulty.py run --out feats/h_d1_dims.json
"""
import argparse
import csv
import io
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FEATS = os.path.join(HERE, "feats", "proxy_v2.json")
SUBSET = os.path.join(HERE, "splits", "celebdf_subset_v1.csv")
K = 5
PER_CLASS = 165          # = celeb-df 镜像里 real 的总数（最稀缺的一类）
R = 30                   # 重复轮数


# ── 数据装配 ───────────────────────────────────────────────────────────────
def load(method_map=None):
    d = json.load(io.open(FEATS, encoding="utf-8-sig"))
    mm = method_map if method_map is not None else method_of()
    dims = {"inswapper": [], "wavtolip": [], "faceswap": []}
    for s in d["samples"]:
        dom = s["domain"]
        if dom == "sowaiba_inswapper":
            dims["inswapper"].append(s)
        elif dom == "celebdf_mirror_test":
            m = mm.get(os.path.basename(s["image_path"]), "unknown")
            if m in ("wavtolip", "faceswap"):
                dims[m].append(s)
            elif s["label"] == 0:
                # 真样本只有 165 条，两个维度共用同一批 real
                dims["wavtolip"].append(s)
                dims["faceswap"].append(s)
    out = {}
    for k, v in dims.items():
        out[k] = {"X": np.array([s["vector"] for s in v], dtype=np.float32),
                  "y": np.array([int(s["label"]) for s in v], dtype=np.int8),
                  "vid": [s["video_id"] for s in v]}
    return out


def method_of():
    m = {}
    for r in csv.DictReader(io.open(SUBSET, encoding="utf-8")):
        m[os.path.basename(r["image_path"])] = r["method"]
    return m


# ── 分数与 AUC ─────────────────────────────────────────────────────────────
def auc(y, s):
    """Mann–Whitney 形式的 AUC；y=1 为正类。并列取 0.5。"""
    y = np.asarray(y)
    s = np.asarray(s, dtype=np.float64)
    pos, neg = s[y == 1], s[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    order = np.argsort(np.concatenate([pos, neg]), kind="mergesort")
    ranks = np.empty(len(order), dtype=np.float64)
    ranks[order] = np.arange(1, len(order) + 1)
    allv = np.concatenate([pos, neg])
    # 并列名次平均
    _, inv, cnt = np.unique(allv, return_inverse=True, return_counts=True)
    if (cnt > 1).any():
        sums = np.zeros(len(cnt))
        np.add.at(sums, inv, ranks)
        ranks = (sums / cnt)[inv]
    r_pos = ranks[:len(pos)].sum()
    return float((r_pos - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def neigh_score(X, y, vid, k=K):
    """到 fake 参照集与 real 参照集的平均近邻相似度之差（video 级留一）。"""
    Xn = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-12)
    S = Xn @ Xn.T
    vid = np.asarray(vid)
    same_vid = vid[:, None] == vid[None, :]
    np.fill_diagonal(S, -np.inf)          # 自己不算
    S[same_vid] = -np.inf                 # 同 video 不算（跨标签视频会泄漏）
    out = np.full(len(y), np.nan)
    for i in range(len(y)):
        row = S[i]
        f = np.where(y == 1)[0]
        r = np.where(y == 0)[0]
        # 只在自己**不参与**的参照集里算：i 自身已被 -inf 排除，类别自身也不排除（同标签邻居是有信息的）
        sf = np.sort(row[f])[-k:]
        sr = np.sort(row[r])[-k:]
        sf = sf[np.isfinite(sf)]
        sr = sr[np.isfinite(sr)]
        if len(sf) < k or len(sr) < k:
            continue
        out[i] = sf.mean() - sr.mean()
    return out


def one_round(X, y, vid, rng, per_class=PER_CLASS):
    idx = []
    for c in (0, 1):
        pool = np.where(y == c)[0]
        take = min(per_class, len(pool))
        idx.append(rng.choice(pool, size=take, replace=False))
    idx = np.concatenate(idx)
    s = neigh_score(X[idx], y[idx], [vid[i] for i in idx])
    keep = np.isfinite(s)
    if keep.sum() < 0.5 * len(s):
        return float("nan")
    return auc(y[idx][keep], s[keep])


def run(dim_names=("inswapper", "wavtolip", "faceswap"), R_=R, seed=0, data=None):
    data = data or load()
    rng = np.random.default_rng(seed)
    res = {}
    for name in dim_names:
        d = data[name]
        n_fake = int((d["y"] == 1).sum())
        n_real = int((d["y"] == 0).sum())
        obs, null = [], []
        for _ in range(R_):
            obs.append(one_round(d["X"], d["y"], d["vid"], rng))
        for _ in range(R_):
            yp = rng.permutation(d["y"])
            null.append(one_round(d["X"], yp, d["vid"], rng))
        obs = np.array([x for x in obs if np.isfinite(x)])
        null = np.array([x for x in null if np.isfinite(x)])
        res[name] = {"n_fake": n_fake, "n_real": n_real, "_obs": obs,
                     "auc_mean": round(float(obs.mean()), 4),
                     "auc_sd": round(float(obs.std(ddof=1)), 4),
                     "ci_lo": round(float(np.percentile(obs, 2.5)), 4),
                     "ci_hi": round(float(np.percentile(obs, 97.5)), 4),
                     "null_mean": round(float(null.mean()), 4),
                     "null_max": round(float(null.max()), 4),
                     "p_ge_obs": round(float((null >= obs.mean()).mean()), 3),
                     "rounds": int(len(obs))}
        res[name]["above_null"] = bool(obs.mean() > null.max())
    # 维度间差异：两维度的轮次是**独立**抽样（不同 rng），所以用独立 bootstrap 重采样轮次，
    # 而不是配对 bootstrap。给 CI，是因为「0.085 的差」在 R=30 轮下可能只是抽样波动。
    pairs = {}
    order = list(dim_names)
    for i in range(len(order)):
        for j in range(i + 1, len(order)):
            a, b = order[i], order[j]
            va, vb = res[a]["_obs"], res[b]["_obs"]
            d_obs = float(va.mean() - vb.mean())
            brng = np.random.default_rng(12345)
            boot = np.array([brng.choice(va, len(va), replace=True).mean()
                             - brng.choice(vb, len(vb), replace=True).mean()
                             for _ in range(2000)])
            pairs["%s_minus_%s" % (a, b)] = {
                "diff": round(d_obs, 4),
                "ci_lo": round(float(np.percentile(boot, 2.5)), 4),
                "ci_hi": round(float(np.percentile(boot, 97.5)), 4),
                "excludes_zero": bool(np.percentile(boot, 2.5) > 0 or np.percentile(boot, 97.5) < 0)}
    res["_pairs"] = pairs
    res["_protocol"] = {"k": K, "per_class": PER_CLASS, "rounds": R_,
                        "leave_one_video_out": True, "null": "label permutation"}
    return res


# ── 自检 ───────────────────────────────────────────────────────────────────
def _synth(n=400, sep=6.0, seed=0, n_vid=40):
    rng = np.random.default_rng(seed)
    y = np.repeat([0, 1], n // 2)
    X = rng.normal(size=(n, 32)).astype(np.float32)
    X[y == 1] += sep
    vid = ["v%d" % i for i in rng.integers(0, n_vid, size=n)]
    return X, y, vid


def selftest():
    print("== dim_difficulty 自检 ==")
    ok = 0

    # 1) AUC 定义：完美正序 1.0、完美逆序 0.0、全并列 0.5
    assert abs(auc([0, 0, 1, 1], [1, 2, 3, 4]) - 1.0) < 1e-12, "AUC 满分不成立"
    assert abs(auc([0, 0, 1, 1], [4, 3, 2, 1]) - 0.0) < 1e-12, "AUC 零分不成立"
    assert abs(auc([0, 1, 0, 1], [1, 1, 1, 1]) - 0.5) < 1e-12, "并列 AUC 不是 0.5"
    print("  [PASS] AUC 定义（正序 1.0 / 逆序 0.0 / 并列 0.5）")
    ok += 1

    # 2) 可分数据必须高分（正对照）
    X, y, vid = _synth(sep=6.0)
    a = np.nanmean([one_round(X, y, vid, np.random.default_rng(s)) for s in range(5)])
    assert a > 0.95, "可分数据的 AUC 只有 %.3f" % a
    print("  [PASS] 正对照：两类分开时可分度 %.3f > 0.95" % a)
    ok += 1

    # 3) 同分布数据必须无区分力（负对照）且零假设覆盖它
    X0, y0, vid0 = _synth(sep=0.0)
    obs = np.array([one_round(X0, y0, vid0, np.random.default_rng(100 + s)) for s in range(8)])
    null = np.array([one_round(X0, np.random.default_rng(200 + s).permutation(y0), vid0,
                              np.random.default_rng(300 + s)) for s in range(8)])
    assert 0.30 < obs.mean() < 0.70, "同分布数据 AUC 偏到 %.3f" % obs.mean()
    assert obs.mean() <= null.max() + 1e-9, "同分布观测越过了零假设上界（仪器在造效应）"
    print("  [PASS] 负对照：同分布 AUC %.3f，零假设上界 %.3f，未越界"
          % (obs.mean(), null.max()))
    ok += 1

    # 4) video 级留一真的生效：把查询的 video 占满参照集时，分数必须是 nan 而不是偷看答案
    Xs = np.vstack([X[y == 1][:10], X[y == 0][:10]])
    ys = np.array([1] * 10 + [0] * 10)
    vs = ["same"] * 20
    s4 = neigh_score(Xs, ys, vs)
    assert np.all(~np.isfinite(s4)), "同 video 的帧没被排除，留一失效"
    print("  [PASS] video 级留一生效（参照集被同一 video 占满时不产生分数）")
    ok += 1

    # 5) 确定性：同 seed 两次结果一致
    r1 = run(("inswapper",), R_=2, seed=7, data={"inswapper": {"X": X, "y": y, "vid": vid}})
    r2 = run(("inswapper",), R_=2, seed=7, data={"inswapper": {"X": X, "y": y, "vid": vid}})
    assert r1["inswapper"]["auc_mean"] == r2["inswapper"]["auc_mean"], "同 seed 结果不一致"
    print("  [PASS] 同 seed 结果一致（可复现）")
    ok += 1

    print("  自检 %d 条断言全部通过" % ok)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["selftest", "run"])
    ap.add_argument("--out", default=os.path.join(HERE, "feats", "h_d1_dims.json"))
    ap.add_argument("--rounds", type=int, default=R)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    res = run(R_=a.rounds, seed=a.seed)
    doc = {"meta": {"hypothesis": "H-D1 维度难度差异", "backbone": "classical-proxy/blocknorm",
                    "confound": "维度与来源不可分（inswapper=Sowaiba，另两者=同一第三方镜像）"},
           "dims": {k: {kk: vv for kk, vv in v.items() if not kk.startswith("_")}
                    for k, v in res.items() if not k.startswith("_")},
           "pairs": res["_pairs"], "protocol": res["_protocol"]}
    json.dump(doc, io.open(a.out, "w", encoding="utf-8", newline="\n"), ensure_ascii=False)
    for k, v in doc["dims"].items():
        print("  %-10s n=%d/%d  AUC %.4f  95%%CI[%.4f, %.4f]  零假设 max %.4f  p=%.3f  超上界=%s"
              % (k, v["n_fake"], v["n_real"], v["auc_mean"], v["ci_lo"], v["ci_hi"],
                 v["null_max"], v["p_ge_obs"], v["above_null"]))
    for k, v in doc["pairs"].items():
        print("  差 %-24s %+.4f  95%%CI[%+.4f, %+.4f]  排除 0=%s"
              % (k, v["diff"], v["ci_lo"], v["ci_hi"], v["excludes_zero"]))
    print("  已写 %s" % a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
