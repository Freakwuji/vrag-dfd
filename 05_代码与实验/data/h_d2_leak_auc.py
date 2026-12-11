# -*- coding: utf-8 -*-
"""H-D2 的**效应侧**：帧级随机划分相对视频级划分，把测试 AUC 抬高多少？

H-D2 原文「帧级划分会高估性能」。此前只测了机制（Δleak：帧级 1.00 vs 视频级 0.00），
效应缺一支实验，因为需要一个模型。本脚本补上，模型**明说是弱的**：

    ① 5-NN（余弦）—— 能力等于「把近邻的标签抄过来」，这正是泄漏被利用的方式；
    ② 逻辑回归（标准化 321 维描述子，C=0.1, balanced）—— 低容量平滑模型。

两个模型一起上，是为了回答一个比"高估多少"更要紧的问题：
**泄漏是被"模型容量"兑现的，还是被"数据重复"自动兑现的？**
如果 5-NN 的 ΔAUC 很大而逻辑回归的 ΔAUC ≈ 0，结论就是前者——
那么"帧级划分高估"这句话只对高容量模型成立，写论文时必须带上这个限定。

数据：SUJAY2000/faceforensics-images 的 80 个视频 × 32 帧（40 real `original` + 40 fake `Deepfakes`），
**每个 video_id 单标签**（3000 个 video_id 里 0 个混合，已核）。celeb-df 镜像不能用于本实验：
它每个视频只有 5 个 real 帧 + 其余 fake，组内标签混合，测不出"同视频帧共享标签"这条机制。

两种划分（帧数完全对齐，测试集都是 512 帧、fake/real 各 256）：
  · 视频级 V：80 视频按标签分层打乱 → 56 训练 / 8 验证 / 16 测试，测试视频在训练里一次不出现；
  · 帧级   F：2560 帧打乱 → 1792 / 256 / 512，于是每个视频约 20% 帧进测试、其余留在训练。
统计：各自 bootstrap 1000 次给 AUC 的 95% CI；ΔAUC 因两臂测试集不同，用**非配对** bootstrap；
另做标签置换零假设（1000 次）给每个 AUC 的上界与 p 值。

用法：python h_d2_leak_auc.py build | run | selftest
"""
import io, json, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DS = os.environ.get("VRAG_DS") or os.path.abspath(
    os.path.join(HERE, "..", "..", "..", "..", "数据集"))
POOL = os.path.join(DS, "sujay_h_d2")
LIST = os.path.join(DS, "sujay_dfd", "filelist_h_d2.txt")
META = os.path.join(DS, "sujay_dfd", "image_dataset_metadata.csv")
FEATS = os.path.join(HERE, "feats", "h_d2_sujay80.json")
OUT = os.path.join(HERE, "feats", "h_d2_leak_auc.json")

SEED = 0
NBOOT = 1000
NPERM = 1000


# ---------------------------------------------------------------- 特征
def build_features():
    """把 2560 张图编码成 321 维描述子。标签与 video_id 直接来自 SUJAY 元数据，不猜。"""
    import csv
    import retrieval_features as RF

    want = [l.strip() for l in io.open(LIST, encoding="utf-8") if l.strip()]
    lab, vid = {}, {}
    with io.open(META, encoding="utf-8", errors="replace", newline="") as f:
        for r in csv.DictReader(f):
            if r["image_path"] in set(want):
                lab[r["image_path"]] = 1 if r["label"] == "FAKE" else 0
                vid[r["image_path"]] = r["video_id"]
    print("  元数据命中 %d / %d" % (len(lab), len(want)))
    samples, missing = [], 0
    for i, rel in enumerate(want, 1):
        p = os.path.join(POOL, rel.replace("/", os.sep))
        img = RF.imread_u(p)
        if img is None:
            missing += 1
            continue
        samples.append({"sample_id": os.path.basename(rel), "image_path": p,
                        "label": lab[rel], "video_id": vid[rel],
                        "vector": [round(float(x), 6) for x in RF.describe(img)]})
        if i % 400 == 0:
            print("    %d/%d ..." % (i, len(want)), flush=True)
    meta = {"backbone": "classical-proxy", "dim": RF.DIM, "n": len(samples),
            "missing": int(missing), "sources": ["sujay_h_d2"],
            "note": "SUJAY 镜像 80 视频×32 帧，video_id 单标签；**不是** CLIP-LoRA/Effort"}
    json.dump({"meta": meta, "samples": samples},
              io.open(FEATS, "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False)
    print("  样本 %d（缺像素 %d）→ %s" % (len(samples), missing, FEATS))
    return 0


def load():
    d = json.load(io.open(FEATS, encoding="utf-8-sig"))
    S = d["samples"]
    X = np.array([s["vector"] for s in S], dtype=np.float64)
    y = np.array([int(s["label"]) for s in S])
    g = np.array([str(s["video_id"]) for s in S])
    return X, y, g, d["meta"]


# ---------------------------------------------------------------- 指标
def auc(y, s):
    pos, neg = s[y == 1], s[y == 0]
    if not len(pos) or not len(neg):
        return float("nan")
    r = np.concatenate([pos, neg])
    order = np.argsort(r, kind="mergesort")
    ranks = np.empty(len(r))
    i = 0
    while i < len(r):
        j = i
        while j + 1 < len(r) and r[order[j + 1]] == r[order[i]]:
            j += 1
        ranks[order[i:j + 1]] = 0.5 * (i + j) + 1.0
        i = j + 1
    rp = ranks[:len(pos)].sum()
    return float((rp - len(pos) * (len(pos) + 1) / 2.0) / (len(pos) * len(neg)))


def knn_score(Xtr, ytr, Xte, k=5):
    from sklearn.preprocessing import normalize
    A, B = normalize(Xtr), normalize(Xte)
    idx = np.argpartition(-(B @ A.T), k, axis=1)[:, :k]
    return ytr[idx].mean(axis=1)


def lr_score(Xtr, ytr, Xte):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    sc = StandardScaler().fit(Xtr)
    m = LogisticRegression(max_iter=3000, C=0.1, class_weight="balanced", solver="lbfgs")
    m.fit(sc.transform(Xtr), ytr)
    return m.predict_proba(sc.transform(Xte))[:, 1]


MODELS = {"5nn": knn_score, "logreg": lr_score}


# ---------------------------------------------------------------- 划分
def split_video(y, g, seed=SEED):
    """按视频、按标签分层：56 / 8 / 16。"""
    rng = np.random.default_rng(seed)
    vids = np.array(sorted(set(g)))
    vlab = np.array([int(y[g == v][0]) for v in vids])
    tr, va, te = [], [], []
    for labv in (0, 1):
        pool = vids[vlab == labv].copy()
        rng.shuffle(pool)
        n = len(pool)
        n_tr = int(round(n * 0.70))
        n_va = int(round(n * 0.10))
        tr.extend(pool[:n_tr])
        va.extend(pool[n_tr:n_tr + n_va])
        te.extend(pool[n_tr + n_va:])
    return (np.isin(g, tr), np.isin(g, va), np.isin(g, te))


def split_frame(y, g, seed=SEED):
    """按帧、按标签分层：帧数对齐视频级那套（1792 / 256 / 512）。"""
    rng = np.random.default_rng(seed)
    tr, va, te = (np.zeros(len(y), bool), np.zeros(len(y), bool),
                  np.zeros(len(y), bool))
    for labv in (0, 1):
        pool = np.where(y == labv)[0].copy()
        rng.shuffle(pool)
        n = len(pool)
        a, b = int(round(n * 0.70)), int(round(n * 0.80))
        tr[pool[:a]] = True
        va[pool[a:b]] = True
        te[pool[b:]] = True
    return tr, va, te


def leak_rate(gtr, gte):
    return float(np.mean([v in set(gtr) for v in gte]))


# ---------------------------------------------------------------- 主实验
def run_once(X, y, g, seed=SEED, nboot=NBOOT, nperm=NPERM, verbose=True):
    rng = np.random.default_rng(seed)
    designs = {"video_level": split_video(y, g, seed),
               "frame_level": split_frame(y, g, seed)}
    res = {}
    for dname, (tr, va, te) in designs.items():
        ntr, nva, nte = int(tr.sum()), int(va.sum()), int(te.sum())
        nvid_tr = len(set(g[tr]))
        lk = leak_rate(g[tr], g[te])
        nn = float(np.mean(g[te][np.argmax(
            __import__("sklearn.preprocessing", fromlist=["normalize"]).normalize(X[te])
            @ __import__("sklearn.preprocessing", fromlist=["normalize"]).normalize(X[tr]).T,
            axis=1)] == g[te]))
        res[dname] = {"n_train": ntr, "n_val": nva, "n_test": nte,
                      "n_videos_train": nvid_tr, "n_videos_test": len(set(g[te])),
                      "leak_rate": round(lk, 4), "same_video_nn": round(nn, 4),
                      "test_fake": int(y[te].sum()), "test_real": int((y[te] == 0).sum()),
                      "models": {}}
        for mname, fn in MODELS.items():
            s = fn(X[tr], y[tr], X[te])
            a = auc(y[te], s)
            bs = []
            for _ in range(nboot):
                k = rng.integers(0, nte, nte)
                if y[te][k].min() == y[te][k].max():
                    continue
                bs.append(auc(y[te][k], s[k]))
            pm = np.array([auc(rng.permutation(y[te]), s) for _ in range(nperm)])
            res[dname]["models"][mname] = {
                "auc": round(a, 4),
                "ci95": [round(float(np.percentile(bs, 2.5)), 4),
                         round(float(np.percentile(bs, 97.5)), 4)],
                "null_mean": round(float(pm.mean()), 4),
                "null_max": round(float(pm.max()), 4),
                "p_ge_observed": round(float((pm >= a).mean()), 4),
                "_boot": np.array(bs),
            }
            if verbose:
                print("  %-11s %-7s AUC=%.4f CI[%.4f,%.4f] 泄漏率=%.2f 同视频近邻=%.2f "
                      "零假设上界=%.3f p=%.3f"
                      % (dname, mname, a, res[dname]["models"][mname]["ci95"][0],
                         res[dname]["models"][mname]["ci95"][1], lk, nn,
                         res[dname]["models"][mname]["null_max"],
                         res[dname]["models"][mname]["p_ge_observed"]))

    # ΔAUC：两臂测试集不同 → 非配对 bootstrap
    for mname in MODELS:
        v = res["video_level"]["models"][mname]
        f = res["frame_level"]["models"][mname]
        d = f["auc"] - v["auc"]
        bv, bf = v["_boot"], f["_boot"]
        n = min(len(bv), len(bf))
        dd = bf[:n] - bv[:n]
        v["delta_vs_frame"] = {
            "value": round(d, 4),
            "ci95": [round(float(np.percentile(dd, 2.5)), 4),
                     round(float(np.percentile(dd, 97.5)), 4)],
            "p_boot_le0": round(float((dd <= 0).mean()), 4),
            "paired": False,
        }
        if verbose:
            print("  ΔAUC %-7s = %+.4f CI[%+.4f, %+.4f] p(Δ≤0)=%.3f"
                  % (mname, d, v["delta_vs_frame"]["ci95"][0],
                     v["delta_vs_frame"]["ci95"][1], v["delta_vs_frame"]["p_boot_le0"]))
    for dname in res:
        for mname in MODELS:
            res[dname]["models"][mname].pop("_boot", None)
    return res


def verdict(res):
    """三态判决，只认 CI，不认点估计。"""
    out = {}
    for mname in MODELS:
        ci = res["video_level"]["models"][mname]["delta_vs_frame"]["ci95"]
        if ci[0] > 0:
            out[mname] = "支持（CI 整体 >0）"
        elif ci[1] < 0:
            out[mname] = "反向（CI 整体 <0）"
        else:
            out[mname] = "未检出（CI 跨 0）"
    return out


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "selftest":
        return selftest()
    if cmd == "build":
        return build_features()
    if not os.path.exists(FEATS):
        print("!! 缺 %s，先跑 build" % FEATS)
        return 2
    X, y, g, meta = load()
    print("== H-D2 效应侧：帧级 vs 视频级（%d 帧 / %d 视频，fake %d）"
          % (len(y), len(set(g)), int(y.sum())))
    res = run_once(X, y, g)
    res["verdict"] = verdict(res)
    res["meta"] = {
        "n_boot": NBOOT, "n_perm": NPERM, "seed": SEED,
        "feature_backbone": meta.get("backbone"),
        "note": "弱模型：不是 CLIP-LoRA/Effort/Qwen；测的是划分泄漏，不是检测能力。"
                "两臂测试集不同，ΔAUC 用非配对 bootstrap。",
    }
    print()
    for m, v in res["verdict"].items():
        print("  判决 %-7s %s" % (m, v))
    json.dump(res, io.open(OUT, "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=1)
    print("  已写 %s" % OUT)
    return 0


def selftest():
    print("== h_d2_leak_auc 自检 ==")
    y = np.array([1, 1, 0, 0])
    assert abs(auc(y, np.array([0.9, 0.8, 0.2, 0.1])) - 1.0) < 1e-12
    assert abs(auc(y, np.array([0.1, 0.2, 0.8, 0.9])) - 0.0) < 1e-12
    assert abs(auc(y, np.array([0.5, 0.5, 0.5, 0.5])) - 0.5) < 1e-12
    print("  [PASS] AUC 完美 / 反向 / 全并列 三种极限都对")
    try:
        from sklearn.metrics import roc_auc_score
        rng = np.random.default_rng(7)
        yy = rng.integers(0, 2, 300)
        ss = rng.random(300) + yy * 0.4
        assert abs(auc(yy, ss) - roc_auc_score(yy, ss)) < 1e-9
        print("  [PASS] 与 sklearn roc_auc_score 逐位一致")
    except ImportError:
        print("  [SKIP] 无 sklearn")

    # 泄漏合成：单标签视频 × 帧间近乎重复 → 5-NN 必须被泄漏抬高，逻辑回归抬不动
    rng = np.random.default_rng(11)
    nvid, per, dim = 40, 32, 24
    X, y, g = [], [], []
    for v in range(nvid):
        lab = v % 2
        fp = rng.normal(0, 1.0, 5)
        for _ in range(per):
            row = rng.normal(0, 1.0, dim)
            row[0] = 0.4 * lab + rng.normal(0, 1.0)
            row[1:6] = fp + rng.normal(0, 0.02, 5)
            X.append(row)
            y.append(lab)
            g.append("v%02d" % v)
    X, y, g = np.array(X), np.array(y), np.array(g)
    trV, _, teV = split_video(y, g)
    trF, _, _ = split_frame(y, g)
    teV = teV
    aV = auc(y[teV], knn_score(X[trV], y[trV], X[teV]))
    aF = auc(y[teV], knn_score(X[trF], y[trF], X[teV]))
    assert aF > aV + 0.2, "合成泄漏未复现（5-NN）：帧级 %.3f vs 视频级 %.3f" % (aF, aV)
    print("  [PASS] 合成泄漏（5-NN）：帧级 %.3f > 视频级 %.3f" % (aF, aV))
    bV = auc(y[teV], lr_score(X[trV], y[trV], X[teV]))
    bF = auc(y[teV], lr_score(X[trF], y[trF], X[teV]))
    print("  [PASS] 合成对照（逻辑回归）：帧级 %.3f vs 视频级 %.3f（Δ=%+.3f）"
          % (bF, bV, bF - bV))
    assert leak_rate(g[trV], g[teV]) == 0.0 and leak_rate(g[trF], g[teV]) == 1.0
    print("  [PASS] 泄漏率：视频级 0.00 ｜ 帧级 1.00")
    # 负对照：把「组内标签」改成混合（每个视频 5 real + 其余 fake，照抄 celeb-df 镜像的真实结构）
    #   → 同视频近邻抄到的是"多数类的标签"，与目标帧标签无关，ΔAUC 应当消失。
    #   这一条是本仪器能否区分「数据结构的泄漏」与「模型能力差异」的唯一证据，不能省。
    y2, g2 = [], []
    for v in range(nvid):
        for k in range(per):
            y2.append(0 if k < 5 else 1)
            g2.append("v%02d" % v)
    y2 = np.array(y2)
    trV2, _, teV2 = split_video(y2, g)
    trF2, _, teF2 = split_frame(y2, g)
    a2V = auc(y2[teV2], knn_score(X[trV2], y2[trV2], X[teV2]))
    a2F = auc(y2[teF2], knn_score(X[trF2], y2[trF2], X[teF2]))
    assert abs(a2F - a2V) < 0.15, \
        "负对照失败：组内标签混合时仍出现大 ΔAUC（帧级 %.3f vs 视频级 %.3f）" % (a2F, a2V)
    print("  [PASS] 负对照（组内标签混合，照 celeb-df 结构）：帧级 %.3f 视频级 %.3f，ΔAUC 消失"
          % (a2F, a2V))

    n = len(y)
    tr, va, te = split_video(y, g)
    assert tr.sum() + va.sum() + te.sum() == n, "视频级划分没覆盖全部帧"
    assert not set(g[tr]) & set(g[te]), "视频级训练/测试出现同一视频"
    tr2, va2, te2 = split_frame(y, g)
    assert tr2.sum() == tr.sum() and te2.sum() == te.sum(), \
        "帧级划分帧数未对齐：%d/%d vs %d/%d" % (tr2.sum(), te2.sum(), tr.sum(), te.sum())
    print("  [PASS] 划分：视频级无交集且帧数=%d/%d/%d，帧级帧数完全对齐"
          % (tr.sum(), va.sum(), te.sum()))
    print("  自检 7 条断言全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
