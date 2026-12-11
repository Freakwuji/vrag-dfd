# -*- coding: utf-8 -*-
"""H-D3（跨域检索退化）的可判定实验：**同一任务、只换查询来源**。

为什么不用 `retrieval_eval.evaluate`：
  它做的是**组内**检索（查询池 = 同域样本），对 H-D3 没用。
  而 DFD 那 1000 帧**全是 fake**，若按"同域 top-1 标签命中"算，DFD 组的
  命中率恒真（检索到任何 fake 都算对）—— 这种退化指标不能进论文。

本工具的做法：
  · **知识库固定为 Sowaiba 800 条**（400 真 / 400 假，跨 400 个 pair）
  · 查询分两路，**任务完全相同**（在 KB 里找**标签相同**的证据）：
      - 同域查询：Sowaiba 的 400 张 fake（排除同 pair，避免查到自己或自己的配对图）
      - 跨域查询：DFD 的 1000 张 fake（另一种换脸方法 + 另一个数据源）
  · 指标：top-1 / top-5 检索到的证据标签 == 查询标签 的比例
  · **H-D3 判据**：drop = 同域 − 跨域；预注册门槛 ≥10 pt

必须声明的两处混淆（写报告时要写）：
  1. 跨域那一臂同时变了 **方法**（inswapper_128 → DeepFakeDetection）和
     **数据源/压缩**（静态配对图 → 视频抽帧），所以 Δ 不能归因给"方法"单一因素
  2. 骨干是 **classical-proxy**，不是论文的 CLIP-LoRA / Effort（权重不可得，见
     `retrieval_features.py` 文件头）；Δ 的**方向**可参考，**绝对值**不可与论文比

用法：
  python cross_domain_retrieval.py run --feats feats/proxy_v1.json
  python cross_domain_retrieval.py selftest
"""
import argparse, json, os, sys
from collections import defaultdict

import numpy as np

DROP_MIN = 0.10          # H-D3 预注册门槛：top-1 掉 ≥10 pt
K = 5


def l2(m):
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return m / n


def topk_in_kb(Q, q_meta, KB, kb_meta, k=K, forbid_same_pair=True):
    """对每个查询返回 KB 里余弦 top-k 的下标；forbid_same_pair 时排除同 pair 的 KB 条目。"""
    Qn, Kn = l2(Q), l2(KB)
    S = Qn @ Kn.T                                   # (nq, nkb)
    out = []
    for i in range(S.shape[0]):
        row = S[i].copy()
        if forbid_same_pair:
            qv = q_meta[i].get("video_id")
            if qv:
                mask = np.array([m.get("video_id") == qv for m in kb_meta])
                row[mask] = -np.inf                 # 排除同 pair（含自己与自己的配对图）
        if not np.isfinite(row).any():
            out.append([])
            continue
        idx = np.argpartition(-row, min(k, len(row) - 1))[:k]
        idx = idx[np.argsort(-row[idx])]
        out.append([int(j) for j in idx if np.isfinite(row[j])])
    return out


def hits(nn, kb_meta, labels, k=K):
    """top-1 / top-k 的证据标签与查询标签一致的比例。"""
    n = len(nn)
    if n == 0:
        return {"n": 0, "top1": None, "top%d" % k: None}
    h1 = hk = 0
    for i, idxs in enumerate(nn):
        if not idxs:
            continue
        labs = [kb_meta[j]["label"] for j in idxs]
        if labs and labs[0] == labels[i]:
            h1 += 1
        if any(l == labels[i] for l in labs):
            hk += 1
    return {"n": n, "top1": h1 / n, "top%d" % k: hk / n}


def null_control(Q, q_meta, KB, kb_meta, labels, k=K, n_perm=20, seed=0, forbid_same_pair=True):
    """置换零假设：打乱 KB 标签后重算 top-1，得到"该指标在无信息时的分布"。

    为什么必须有这一步：
      平衡 KB 上随机猜 top-1 的期望就是 0.5。实测同域 0.535、跨域 0.710，
      两个数**都可能只是随机水平或数据集分布差异**。不做零假设就宣布
      "跨域退化/不退化"，等于把噪音当结论（硬约束 #4）。
    """
    rng = np.random.default_rng(seed)
    labs = np.array([m["label"] for m in kb_meta])
    vals = []
    for _ in range(n_perm):
        pm = [dict(m) for m in kb_meta]
        perm = rng.permutation(labs)
        for i, m in enumerate(pm):
            m["label"] = int(perm[i])
        nn = topk_in_kb(Q, q_meta, KB, pm, k=k, forbid_same_pair=forbid_same_pair)
        vals.append(hits(nn, pm, labels, k=k)["top1"])
    vals = np.array(vals, dtype=np.float64)
    return {"n_perm": n_perm, "mean": float(vals.mean()), "sd": float(vals.std()),
            "min": float(vals.min()), "max": float(vals.max()),
            "p_ge_obs": None, "vals": vals}


def _backbone_confound(bb):
    """混淆条目必须说清**这次用的到底是什么骨干**。

    原来这里写死「骨干是 classical-proxy」——换成 CLIP 特征跑同一脚本时，
    这行会继续宣称自己是手工描述子，等于报告在替仪器撒谎。
    """
    if not bb:
        return "骨干未知（feats 的 meta.backbone 缺失），不许据此比较骨干"
    if bb == "dry-synthetic":
        return "**本次是伪嵌入负对照（backbone=dry-synthetic），禁止引用为任何实验结论**"
    if bb.startswith("openai/clip"):
        return "骨干是 %s（通用视觉语义骨干，仍不是论文用的 DFD 检测器 embedding / Effort）" % bb
    return "骨干是 %s（非论文用的 DFD 检测器 embedding / Effort）" % bb


def run(feats, k=K, n_perm=20, seed=0):
    with open(feats, encoding="utf-8-sig") as f:
        d = json.load(f)
    meta, samples = d["meta"], d["samples"]
    kb = [s for s in samples if s["domain"].startswith("sowaiba")]
    q_in = [s for s in samples if s["domain"].startswith("sowaiba")]
    q_out = [s for s in samples if not s["domain"].startswith("sowaiba")]
    if not kb or not q_out:
        raise SystemExit("需要 KB（sowaiba）与跨域查询（dfd）两路都有样本")
    KB = np.array([s["vector"] for s in kb], dtype=np.float32)
    kb_meta = [{"video_id": s["video_id"], "label": int(s["label"])} for s in kb]

    res = {"backbone": meta.get("backbone"), "dim": meta.get("dim"), "k": k,
           "kb": {"n": len(kb), "n_real": sum(1 for s in kb if s["label"] == 0),
                  "n_fake": sum(1 for s in kb if s["label"] == 1)},
           "arms": {}}

    # 跨域臂按 domain 各自成臂：混成一条会在两个目标域标签分布不同时相互污染
    doms = sorted({s["domain"] for s in q_out})
    ARMS = [("in_domain_sowaiba_fake", [s for s in q_in if s["label"] == 1])]
    for d in doms:
        ARMS.append(("cross_%s_fake" % d, [s for s in q_out if s["domain"] == d and s["label"] == 1]))
        if any(s["label"] == 0 for s in q_out if s["domain"] == d):
            ARMS.append(("cross_%s_real" % d, [s for s in q_out if s["domain"] == d and s["label"] == 0]))

    for arm, qs in ARMS:
        if not qs:
            continue
        Q = np.array([s["vector"] for s in qs], dtype=np.float32)
        q_meta = [{"video_id": s["video_id"]} for s in qs]
        labels = [int(s["label"]) for s in qs]
        nn = topk_in_kb(Q, q_meta, KB, kb_meta, k=k, forbid_same_pair=True)
        r = hits(nn, kb_meta, labels, k=k)
        r["empty_query"] = sum(1 for x in nn if not x)
        # 置换零假设
        nc = null_control(Q, q_meta, KB, kb_meta, labels, k=k, n_perm=n_perm, seed=seed)
        obs = r["top1"]
        nv = nc.pop("vals")
        nc["p_ge_obs"] = float((nv >= obs - 1e-12).mean())
        r["null"] = nc
        r["above_null"] = bool(obs > nc["max"])
        res["arms"][arm] = r

    a = res["arms"].get("in_domain_sowaiba_fake", {})
    cross_fake = {k: v for k, v in res["arms"].items() if k.startswith("cross_") and k.endswith("_fake")}
    b = cross_fake.get("cross_dfd_deepfakedetection_fake") or (list(cross_fake.values())[0] if cross_fake else {})
    if a and b:
        drop = (a["top1"] - b["top1"]) * 100.0
        # 判决要求两臂都先"显著高于零假设"，否则 Δ 无意义
        informative = a["above_null"] and b["above_null"]
        res["h_d3"] = {
            "top1_in": a["top1"], "top1_cross": b["top1"], "drop_pt": drop,
            "threshold_pt": DROP_MIN * 100.0,
            "top5_in": a["top%d" % k], "top5_cross": b["top%d" % k],
            "top5_saturated": (a["top%d" % k] >= 0.999 and b["top%d" % k] >= 0.999),
            "null_in_max": a["null"]["max"], "null_cross_max": b["null"]["max"],
            "both_above_null": informative,
            "verdict": (
                "不可判定：骨干在该任务上不具备区分力（至少一臂未超过置换零假设上界）"
                if not informative else
                ("成立：跨域退化 ≥ 门槛" if drop >= DROP_MIN * 100
                 else "不成立：跨域退化 < 门槛")),
            "confounds": ["方法变了（inswapper_128 → 目标域方法）",
                          "数据源/压缩变了（静态配对图 → 视频抽帧/不同后处理）",
                          _backbone_confound(meta.get("backbone"))],
            "per_arm": {k: {"top1": v["top1"], "above_null": v["above_null"],
                            "null_max": v["null"]["max"],
                            "drop_pt_vs_in_domain": (a["top1"] - v["top1"]) * 100.0}
                        for k, v in cross_fake.items()},
        }
    return res


def report(r):
    print("== H-D3 跨域检索退化（同一任务、只换查询来源）==")
    print("  骨干 %s ｜ 维度 %d ｜ k=%d ｜ KB %d 条（real %d / fake %d）"
          % (r["backbone"], r["dim"], r["k"], r["kb"]["n"],
             r["kb"]["n_real"], r["kb"]["n_fake"]))
    print("  %-26s %6s %8s %8s %9s %9s %s"
          % ("查询臂", "n", "top1", "top%d" % r["k"], "零假设max", "p(≥obs)", "超零假设"))
    for arm, v in r["arms"].items():
        nc = v["null"]
        print("  %-26s %6d %8.4f %8.4f %9.4f %9.3f %s"
              % (arm, v["n"], v["top1"], v["top%d" % r["k"]],
                 nc["max"], nc["p_ge_obs"], "是" if v["above_null"] else "**否**"))
        print("      空查询 %d ｜ 零假设 %d 次置换：mean %.4f sd %.4f"
              % (v.get("empty_query", 0), nc["n_perm"], nc["mean"], nc["sd"]))
    h = r.get("h_d3")
    if h:
        print("  Δ top-1（同域 − 跨域）= %+.2f pt（门槛 %.0f pt）"
              % (h["drop_pt"], h["threshold_pt"]))
        if h["top5_saturated"]:
            print("  ⚠ 两臂 top-5 均已饱和（%.3f / %.3f）⇒ k=5 上该指标没有区分力"
                  % (h["top5_in"], h["top5_cross"]))
        print("  判决：%s" % h["verdict"])
        print("  必须与结论同时写出的混淆：")
        for c in h["confounds"]:
            print("    · " + c)
    print("  口径：知识库固定为 Sowaiba；同域最相似者一律排除同 pair"
          "（否则会检索到自己的配对图＝泄漏答案）")


def selftest():
    """用一个**答案已知**的合成场景验证 top-k 与 drop 的计算。"""
    # KB：两个簇。簇 A 全 fake，簇 B 全 real。每簇 10 条，pair 名互不相同
    dim = 8
    rng = np.random.default_rng(0)

    def blob(center, n):
        v = center + rng.normal(0, 0.05, (n, dim))
        return v

    cA = np.zeros(dim); cA[0] = 1.0
    cB = np.zeros(dim); cB[1] = 1.0
    KB = np.vstack([blob(cA, 10), blob(cB, 10)]).astype(np.float32)
    kb_meta = [{"video_id": "a%d" % i, "label": 1} for i in range(10)] + \
              [{"video_id": "b%d" % i, "label": 0} for i in range(10)]

    # 同域 fake 查询：落在簇 A 附近 → top-1 应命中 fake
    Q_in = blob(cA, 5).astype(np.float32)
    qm_in = [{"video_id": "q%d" % i} for i in range(5)]
    nn = topk_in_kb(Q_in, qm_in, KB, kb_meta, k=3)
    h = hits(nn, kb_meta, [1] * 5, k=3)
    assert h["top1"] == 1.0, ("同域应全中", h)
    assert h["top3"] == 1.0, h

    # 跨域查询：落在簇 B 附近但**标签声称 fake** → top-1 全错
    Q_out = blob(cB, 5).astype(np.float32)
    qm_out = [{"video_id": "z%d" % i} for i in range(5)]
    nn2 = topk_in_kb(Q_out, qm_out, KB, kb_meta, k=3)
    h2 = hits(nn2, kb_meta, [1] * 5, k=3)
    assert h2["top1"] == 0.0, ("跨域应全错", h2)

    # 1) drop 计算：1.0 − 0.0 = 100 pt ≥ 10 pt ⇒ 成立
    drop = (h["top1"] - h2["top1"]) * 100
    assert abs(drop - 100.0) < 1e-9 and drop >= DROP_MIN * 100, drop

    # 2) 排除同 pair 生效：查询与某 KB 条目同 pair 且几乎同向量时，不得把它排第一
    Q_same = KB[:1] + rng.normal(0, 1e-4, (1, dim)).astype(np.float32)
    nn3 = topk_in_kb(Q_same, [{"video_id": "a0"}], KB, kb_meta, k=3, forbid_same_pair=True)
    assert 0 not in nn3[0], "同 pair 条目没被排除"
    nn4 = topk_in_kb(Q_same, [{"video_id": "a0"}], KB, kb_meta, k=3, forbid_same_pair=False)
    assert nn4[0][0] == 0, "不排除时应命中自己"

    # 3) 空查询计数：KB 只有同 pair 一条时，排除后必为空
    KB1 = KB[:1]
    nn5 = topk_in_kb(KB1, [{"video_id": "a0"}], KB1, kb_meta[:1], k=3, forbid_same_pair=True)
    assert nn5 == [[]], nn5

    # 4) top-k 单调：top-k ≥ top-1
    assert h["top3"] >= h["top1"] and h2["top3"] >= h2["top1"]

    # 5) 端到端读盘跑通（用合成 feats.json）
    import tempfile
    tmp = tempfile.mkdtemp(prefix="cdr_")
    p = os.path.join(tmp, "f.json")
    samples = []
    for i in range(10):
        samples.append({"sample_id": "a%d" % i, "label": 1, "video_id": "a%d" % i,
                        "domain": "sowaiba_inswapper", "vector": list(map(float, KB[i]))})
    for i in range(10, 20):
        samples.append({"sample_id": "b%d" % i, "label": 0, "video_id": "b%d" % i,
                        "domain": "sowaiba_inswapper", "vector": list(map(float, KB[i]))})
    for i in range(5):
        samples.append({"sample_id": "z%d" % i, "label": 1, "video_id": "z%d" % i,
                        "domain": "dfd_deepfakedetection",
                        "vector": list(map(float, cB + rng.normal(0, 0.05, dim)))})
    json.dump({"meta": {"backbone": "classical-proxy", "dim": dim}, "samples": samples},
              open(p, "w", encoding="utf-8"))
    r = run(p, k=3)
    assert "h_d3" in r, r.keys()
    assert r["arms"]["in_domain_sowaiba_fake"]["n"] == 10
    assert r["arms"]["cross_dfd_deepfakedetection_fake"]["n"] == 5
    assert abs(r["h_d3"]["drop_pt"] - 100.0) < 1e-6, r["h_d3"]["drop_pt"]

    # 6) 混淆条目必须如实报告这次用的骨干：dry 必须标「禁止引用」，未知不许冒充 CLIP，
    #    写死成 classical-proxy 那种"报告替仪器撒谎"的情况必须被抓到
    assert "禁止引用" in _backbone_confound("dry-synthetic"), _backbone_confound("dry-synthetic")
    assert "openai/clip" in _backbone_confound("openai/clip-vit-base-patch32")
    assert "未知" in _backbone_confound(None)
    assert any("classical-proxy" in c for c in r["h_d3"]["confounds"]), r["h_d3"]["confounds"]

    print("cross_domain_retrieval 自测通过：")
    print("  1. 两簇合成场景：同域 top-1 = 1.0，跨域 top-1 = 0.0，Δ = 100 pt")
    print("  2. 排除同 pair 生效（同 pair 的近乎相同向量不被排第一）")
    print("  3. KB 只有同 pair 一条 → 排除后查询为空并被计数")
    print("  4. top-k 命中率 ≥ top-1（单调）")
    print("  5. 端到端读 feats.json 跑通，h_d3 判决字段齐全")
    print("  6. 混淆条目如实报告骨干（dry 标禁止引用 / 未知不冒充 / 与本次 feats 的 meta 一致）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    ap.add_argument("--feats", default="feats/proxy_v1.json")
    ap.add_argument("--k", type=int, default=K)
    ap.add_argument("--json-out", default="")
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    if not os.path.exists(a.feats):
        raise SystemExit("需要 --feats（先跑 retrieval_features.py build）")
    r = run(a.feats, a.k)
    report(r)
    if a.json_out:
        os.makedirs(os.path.dirname(a.json_out) or ".", exist_ok=True)
        json.dump(r, open(a.json_out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("  已写 %s" % a.json_out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
