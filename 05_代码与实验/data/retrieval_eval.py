# -*- coding: utf-8 -*-
"""检索骨干评估仪器（DA6 / H-D3 / 硬约束 #15 口径变体检查）。

测什么：
  · top-1 / top-5 检索命中率（同标签视为命中，**排除自身**）
  · 帧级 AUC 与 视频级 AUC（视频级 = 该视频所有帧分数的算术平均）
  · 域内 vs 跨域并排对照 → H-D3 的判决依据

口径必须声明的变体（硬约束 #15）：
  · 相似度 = 余弦；向量先 L2 归一化
  · AUC = Mann-Whitney U，**并列取平均秩**（ties → 0.5 贡献）
  · 视频级分数 = 帧分数**算术平均**（不是最大、不是投票）
  · top-k **排除自身**（否则 top-1 恒为 1.0，属于自欺）
  以上四条写进输出头部，改任何一条都必须改版本号。

数据格式（JSON，便于 fixture；真实数据可先用 numpy 存 npz 再用 --npz）：
  {"dim": 4,
   "samples": [{"sample_id":"s1","vector":[...],"label":1,"video_id":"000_003","domain":"ffpp"}, ...]}

用法：
  python retrieval_eval.py eval --json feats.json
  python retrieval_eval.py eval --json feats.json --json-out results/ret.json
  python retrieval_eval.py selftest
"""
import argparse, json, math, os, sys
from collections import defaultdict

VARIANTS = {
    "similarity": "cosine（L2 归一化后点积）",
    "auc": "Mann-Whitney U，并列取平均秩",
    "video_score": "帧分数算术平均",
    "topk": "排除自身",
}


# ---------- 基础度量 ----------

def l2norm(v):
    s = math.sqrt(sum(x * x for x in v))
    return [x / s for x in v] if s > 0 else list(v)


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))     # 调用前须已归一化


def roc_auc(scores, labels):
    """Mann-Whitney U 形式，并列取平均秩。labels 1=正类。"""
    pairs = sorted(zip(scores, labels), key=lambda t: t[0])
    n = len(pairs)
    n_pos = sum(1 for _, y in pairs if y == 1)
    n_neg = n - n_pos
    if n_pos == 0 or n_neg == 0:
        return None
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1.0          # 1-based 平均秩
        for k in range(i, j + 1):
            ranks[k] = avg
        i = j + 1
    r_pos = sum(ranks[k] for k in range(n) if pairs[k][1] == 1)
    return (r_pos - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)


def topk_hits(vectors, labels, gallery_idx, query_idx, k):
    """对每个 query，在 gallery 里按余弦排序，看前 k 里有没有同标签（排除自身）。"""
    hit1 = hitk = 0
    n = 0
    for q in query_idx:
        qv, ql = vectors[q], labels[q]
        scored = []
        for g in gallery_idx:
            if g == q:
                continue
            scored.append((cosine(qv, vectors[g]), g))
        if not scored:
            continue
        scored.sort(key=lambda t: (-t[0], t[1]))
        n += 1
        if labels[scored[0][1]] == ql:
            hit1 += 1
        if any(labels[g] == ql for _, g in scored[:k]):
            hitk += 1
    return (hit1 / n if n else None), (hitk / n if n else None), n


# ---------- 主评估 ----------

def evaluate(samples, k=5, group_key="domain"):
    if not samples:
        raise SystemExit("没有样本")
    dim = len(samples[0]["vector"])
    for i, s in enumerate(samples):
        if len(s["vector"]) != dim:
            raise SystemExit("第 %d 条向量维度 %d != %d" % (i, len(s["vector"]), dim))
    vectors = [l2norm(s["vector"]) for s in samples]
    labels = [int(s["label"]) for s in samples]
    vids = [s.get("video_id") for s in samples]
    domains = [s.get(group_key) or "all" for s in samples]

    all_idx = list(range(len(samples)))
    out = {"n": len(samples), "dim": dim, "variants": VARIANTS,
           "k": k, "groups": {}}

    h1, hk, nq = topk_hits(vectors, labels, all_idx, all_idx, k)
    knn = _knn_score(vectors, labels, all_idx, k=10)
    out["overall"] = {"top1": h1, "top%d" % k: hk, "n_query": nq,
                      "frame_auc_knn": roc_auc(knn, labels)}

    by_dom = defaultdict(list)
    for i, d in enumerate(domains):
        by_dom[d].append(i)
    for d, idx in sorted(by_dom.items()):
        dh1, dhk, dnq = topk_hits(vectors, labels, idx, idx, k)
        out["groups"][d] = {"n": len(idx), "top1": dh1, "top%d" % k: dhk, "n_query": dnq}

    out["video"] = _video_level(knn, labels, vids, all_idx)
    out["h_d3"] = _compare_domains(out["groups"], k)
    return out


def _knn_score(vectors, labels, idx, k=10):
    """帧分数 = kNN(k) 中同标签占比（0..1）。纯几何，不依赖模型概率，可跨臂比较。"""
    kk = min(k, max(1, len(idx) - 1))
    scores = []
    for q in idx:
        scored = sorted(((cosine(vectors[q], vectors[g]), g) for g in idx if g != q),
                        key=lambda t: -t[0])[:kk]
        scores.append(sum(1 for _, g in scored if labels[g] == labels[q]) / kk)
    return scores


def _video_level(scores, labels, vids, idx):
    """视频级分数 = 该视频所有帧分数的**算术平均**；视频标签取其帧标签。"""
    if any(vids[i] is None for i in idx):
        return {"note": "缺 video_id，跳过视频级"}
    per = defaultdict(list)
    ylab = {}
    for pos, i in enumerate(idx):
        per[vids[i]].append(scores[pos])
        ylab[vids[i]] = labels[i]
    vs = [sum(per[v]) / len(per[v]) for v in sorted(per)]
    vl = [ylab[v] for v in sorted(per)]
    return {"n_videos": len(vs), "video_auc": roc_auc(vs, vl),
            "frame_auc_knn": roc_auc(scores, [labels[i] for i in idx]),
            "video_score": VARIANTS["video_score"]}


def _compare_domains(groups, k):
    """H-D3：跨域检索是否退化。同时给"排序对"的有符号差与"最差 vs 最好"的退化量。"""
    if len(groups) < 2:
        return {"note": "少于两个域，H-D3 无法判决"}
    ks = list(groups)
    a, b = groups[ks[0]], groups[ks[1]]
    d1 = None if (a["top1"] is None or b["top1"] is None) else a["top1"] - b["top1"]
    dk = None if (a["top%d" % k] is None or b["top%d" % k] is None) else a["top%d" % k] - b["top%d" % k]

    valid = [(name, g["top1"]) for name, g in groups.items() if g["top1"] is not None]
    if len(valid) >= 2:
        valid.sort(key=lambda t: t[1])
        degrade = valid[0][1] - valid[-1][1]        # <=0：最差减最好
        worst, best = valid[0][0], valid[-1][0]
    else:
        degrade, worst, best = None, None, None

    return {"pair": [ks[0], ks[1]], "delta_top1": d1, "delta_top%d" % k: dk,
            "degradation_top1": degrade, "worst": worst, "best": best,
            "verdict": ("退化 %.1f pt（%s vs %s）>=10pt，H-D3 成立"
                        % (-degrade * 100, worst, best) if (degrade is not None and abs(degrade) >= 0.10)
                        else "退化 <10pt 或样本不足，H-D3 未成立")}


def report(out):
    print("== 检索骨干评估（%s）==" % out["variants"]["topk"])
    print("  样本 %d，维度 %d，k=%d" % (out["n"], out["dim"], out["k"]))
    print("  口径：相似度=%s；AUC=%s；视频级=%s"
          % (out["variants"]["similarity"], out["variants"]["auc"], out["variants"]["video_score"]))
    o = out["overall"]
    print("  [整体] top-1=%.3f  top-%d=%.3f  帧级AUC(kNN)=%.3f  (n_query=%d)"
          % (o["top1"], out["k"], o["top%d" % out["k"]],
             o["frame_auc_knn"] if o["frame_auc_knn"] is not None else float("nan"), o["n_query"]))
    v = out.get("video") or {}
    if "video_auc" in v:
        print("  [视频级] AUC=%.3f（n_videos=%d）"
              % (v["video_auc"] if v["video_auc"] is not None else float("nan"), v["n_videos"]))
    print("  [分域]")
    for d, g in out["groups"].items():
        print("    %-12s n=%4d  top-1=%.3f  top-%d=%.3f"
              % (d, g["n"], g["top1"] if g["top1"] is not None else float("nan"),
                 out["k"], g["top%d" % out["k"]] if g["top%d" % out["k"]] is not None else float("nan")))
    h = out["h_d3"]
    if "degradation_top1" in h:
        print("  [H-D3] 最差=%s  最好=%s  退化=%.1f pt  → %s"
              % (h["worst"], h["best"], -(h["degradation_top1"] or 0.0) * 100, h["verdict"]))
    else:
        print("  [H-D3] %s" % h.get("note"))


# ---------- 自测 ----------

def selftest():
    # 1) AUC 已知答案
    assert abs(roc_auc([1, 2, 3, 4], [0, 0, 1, 1]) - 1.0) < 1e-9
    assert abs(roc_auc([4, 3, 2, 1], [0, 0, 1, 1]) - 0.0) < 1e-9
    assert abs(roc_auc([1, 1, 1, 1], [0, 1, 0, 1]) - 0.5) < 1e-9      # 全并列
    # 已知：分数 1,2,3,4 标签 1,0,1,0 → 正类秩 1,3；U=(4-6/2)/(2*2)=0.25
    assert abs(roc_auc([1, 2, 3, 4], [1, 0, 1, 0]) - 0.25) < 1e-9

    # 2) top-k 已知答案：两个簇，query 应命中同簇
    S = [
        {"sample_id": "a1", "vector": [1, 0], "label": 1, "video_id": "v1", "domain": "in"},
        {"sample_id": "a2", "vector": [0.9, 0.1], "label": 1, "video_id": "v1", "domain": "in"},
        {"sample_id": "b1", "vector": [0, 1], "label": 0, "video_id": "v2", "domain": "in"},
        {"sample_id": "b2", "vector": [0.1, 0.9], "label": 0, "video_id": "v2", "domain": "in"},
    ]
    vectors = [l2norm(s["vector"]) for s in S]
    labels = [s["label"] for s in S]
    idx = list(range(4))
    h1, h5, nq = topk_hits(vectors, labels, idx, idx, 1)
    assert h1 == 1.0 and nq == 4, (h1, nq)
    # 排除自身断言：只有 1 个样本时无 gallery → 不计入
    _, _, nq1 = topk_hits(vectors[:1], labels[:1], [0], [0], 1)
    assert nq1 == 0, nq1

    # 3) 完全打乱 → top-1 应掉下来
    Sh = [
        {"sample_id": "x1", "vector": [1, 0], "label": 1, "video_id": "v1", "domain": "in"},
        {"sample_id": "x2", "vector": [0.99, 0.01], "label": 0, "video_id": "v2", "domain": "in"},
        {"sample_id": "x3", "vector": [0.98, 0.02], "label": 1, "video_id": "v3", "domain": "in"},
        {"sample_id": "x4", "vector": [0.97, 0.03], "label": 0, "video_id": "v4", "domain": "in"},
    ]
    v2 = [l2norm(s["vector"]) for s in Sh]
    l2 = [s["label"] for s in Sh]
    h1b, _, _ = topk_hits(v2, l2, list(range(4)), list(range(4)), 1)
    assert h1b == 0.0, h1b

    # 4) 端到端：域内好、跨域差 → H-D3 应被判"成立"
    rows = []
    for i in range(20):
        base = 1.0 if i % 2 == 0 else -1.0
        rows.append({"sample_id": "in%d" % i, "vector": [base, 0.05 * (i % 3)],
                     "label": i % 2, "video_id": "v%02d" % i, "domain": "ffpp"})
    for i in range(20):                      # 跨域：同一 label 的向量互相远离
        ang = i * 0.31
        rows.append({"sample_id": "cd%d" % i,
                     "vector": [math.cos(ang), math.sin(ang)],
                     "label": i % 2, "video_id": "w%02d" % i, "domain": "cdf"})
    out = evaluate(rows, k=5)
    assert out["groups"]["ffpp"]["top1"] == 1.0, out["groups"]["ffpp"]
    assert out["groups"]["cdf"]["top1"] < 1.0, out["groups"]["cdf"]
    h = out["h_d3"]
    assert "degradation_top1" in h, h
    assert h["degradation_top1"] < -0.5, h          # 最差显著低于最好
    assert h["worst"] == "cdf" and h["best"] == "ffpp", h
    assert "H-D3 成立" in h["verdict"], h
    assert "video_auc" in out["video"], out["video"]

    print("retrieval_eval 自测通过：")
    print("  1. AUC 四个已知答案（1.0 / 0.0 / 0.5 / 0.25）全对，含并列取平均秩")
    print("  2. 双簇 top-1 = 1.000；单样本无 gallery 时 n_query=0（排除自身生效）")
    print("  3. 同向堆叠异标签 → top-1 = 0.000")
    print("  4. 端到端：域内 top-1=1.000、跨域 %.3f → 退化 %.1f pt，判为 H-D3 成立"
          % (out["groups"]["cdf"]["top1"], -h["degradation_top1"] * 100))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="eval", choices=["eval", "selftest", ""])
    ap.add_argument("--json", default="")
    ap.add_argument("--json-out", default="")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--group-key", default="domain")
    a = ap.parse_args()

    if a.cmd == "selftest":
        sys.exit(selftest())
    if not (a.json and os.path.exists(a.json)):
        raise SystemExit("需要 --json <feats.json>（或用 selftest）")
    with open(a.json, encoding="utf-8-sig") as f:
        d = json.load(f)
    samples = d["samples"] if isinstance(d, dict) else d
    _LABELS_CACHE[id(None)] = {}
    out = evaluate(samples, k=a.k, group_key=a.group_key)
    report(out)
    if a.json_out:
        os.makedirs(os.path.dirname(a.json_out) or ".", exist_ok=True)
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print("  已写 %s" % a.json_out)


if __name__ == "__main__":
    main()
