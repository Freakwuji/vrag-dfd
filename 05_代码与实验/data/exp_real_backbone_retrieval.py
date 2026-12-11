# -*- coding: utf-8 -*-
"""真骨干 × 真库：检索式判定的四格对照（可复算，不重抽特征）。

数据来源（都由本机真资产产出，不是代理特征）：
- `feats/real_backbone/clip_l14_test480.npz`：CLIP ViT-L/14 vision tower 的 pooler_output（480×1024，逐条 L2）；
- `feats/real_backbone/effort_test480.npz`：`EffortDetector`（同一 CLIP 底座 + `ckpt_best.pth` 的 SVD 残差）
  的 `features()` 输出（480×1024，逐条 L2）；
- 库：`knowledge_base/ffpp_{effort,clip}`，各 16751×1024 单位向量（按 IndexFlatIP 的文件布局直接解析）。

四格的意义：对角线是「查询特征与库同源」，非对角线是错配。同源是否真的更好，要由读数回答，
不能因为「应该更好」就这么写——本脚本把四格都印出来。
"""
import io
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import json
import os
import sys

import numpy as np

ROOT = PATHS.ROOT
D = os.path.join(ROOT, "05_代码与实验", "data")
K = os.path.join(ROOT, "knowledge_base", "knowledge_base")
FE = os.path.join(D, "feats", "real_backbone")
OUTJSON = os.path.join(D, "results", "real_backbone_retrieval.json")
HEAD, DIM = 45, 1024
FAKE = {"FF-DF", "FF-F2F", "FF-FS", "FF-NT"}
LIBS = ("ffpp_effort", "ffpp_clip")


def load_index(path):
    raw = open(path, "rb").read()
    N = (len(raw) - HEAD) // (DIM * 4)
    if len(raw) - HEAD - N * DIM * 4 != 0:
        raise AssertionError("%s 解析余量非 0" % os.path.basename(path))
    return np.frombuffer(raw[HEAD:HEAD + N * DIM * 4], dtype=np.float32).reshape(N, DIM)


def lib_labels(name):
    meta = json.load(io.open(os.path.join(K, name, "metadata_readable.json"), encoding="utf-8-sig"))
    return np.array([r["label"] for r in meta])


def score(Q, V, lab, labels_q, k=1):
    S = Q @ V.T
    truth = np.array([l in FAKE for l in labels_q])
    idx = np.argpartition(-S, k, axis=1)[:, :k]
    votes = np.array([sum(1 for j in row if lab[j] in FAKE) for row in idx])
    pred = votes * 2 > k
    fm = S[:, np.isin(lab, list(FAKE))].max(1)
    rm = S[:, ~np.isin(lab, list(FAKE))].max(1)
    sc = fm - rm
    order = np.argsort(-sc)
    tp = np.cumsum(truth[order])
    fp = np.cumsum(~truth[order])
    return {
        "top%d_acc" % k: float((pred == truth).mean()),
        "recall_fake": float(pred[truth].mean()),
        "recall_real": float((~pred[~truth]).mean()),
        "auc": float(np.trapezoid(tp / truth.sum(), fp / (~truth).sum())),
    }


def table():
    out = {"queries": {}, "cells": []}
    cache_v = {n: load_index(os.path.join(K, n, "faiss_index.bin")) for n in LIBS}
    cache_l = {n: lib_labels(n) for n in LIBS}
    for qn, fn in (("effort", "effort_test480.npz"), ("clip_l14", "clip_l14_test480.npz")):
        z = np.load(os.path.join(FE, fn))
        Q, labels = z["F"], [str(x) for x in z["labels"]]
        assert Q.shape == (480, 1024), "%s 形状 %s" % (fn, Q.shape)
        assert abs(np.linalg.norm(Q, axis=1) - 1).max() < 1e-5, "%s 未单位化" % fn
        out["queries"][qn] = {"shape": list(Q.shape), "fake": int(sum(l in FAKE for l in labels)),
                              "real": int(sum(l not in FAKE for l in labels))}
        for ln in LIBS:
            m = score(Q, cache_v[ln], cache_l[ln], labels, k=1)
            m.update({"query": qn, "lib": ln, "same_source": (qn == "effort") == (ln == "ffpp_effort")})
            out["cells"].append(m)
            print("   %-8s → %-11s top1 %.4f ｜AUC %.4f ｜假召回 %.4f ｜真召回 %.4f ｜同源 %s"
                  % (qn, ln, m["top1_acc"], m["auc"], m["recall_fake"], m["recall_real"],
                     m["same_source"]))
    return out


def selftest():
    print("== 真骨干四格 自检 ==")
    t = table()
    assert all(q["fake"] == 240 and q["real"] == 240 for q in t["queries"].values()), "测试集应为 240/240"
    for c in t["cells"]:
        assert 0.0 <= c["top1_acc"] <= 1.0 and 0.0 <= c["auc"] <= 1.0
    print("  [PASS] 四格读数都在 [0,1]，测试集 240 真 / 240 假")
    # 负对照：把查询标签打乱 200 次，top-1 应回到 0.5 附近
    z = np.load(os.path.join(FE, "effort_test480.npz"))
    Q, labels = z["F"], [str(x) for x in z["labels"]]
    V, lab = load_index(os.path.join(K, "ffpp_effort", "faiss_index.bin")), lib_labels("ffpp_effort")
    S = Q @ V.T
    idx = np.argpartition(-S, 1, axis=1)[:, :1]
    votes = np.array([lab[j] in FAKE for j in idx[:, 0]])
    rng = np.random.default_rng(0)
    accs = []
    for _ in range(200):
        perm = rng.permutation(len(labels))
        truth = np.array([labels[i] in FAKE for i in perm])
        accs.append(float((votes == truth).mean()))
    mean_acc, lo, hi = float(np.mean(accs)), float(np.percentile(accs, 2.5)), float(np.percentile(accs, 97.5))
    print("  [对照] 打乱标签 200 次：均值 %.4f ｜95%% 区间 [%.4f, %.4f]" % (mean_acc, lo, hi))
    assert abs(mean_acc - 0.5) < 0.06, "负对照没回到 0.5（%.4f）：投票方向算错了" % mean_acc
    print("  [PASS] 负对照回到 0.5 附近：预测侧没有偷看真值")
    print("  自检全部通过")
    return 0


def main():
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python exp_real_backbone_retrieval.py [run|selftest]")
    if argv[0] == "selftest":
        return selftest()
    print("== 真骨干 × 真库 四格 ==")
    t = table()
    os.makedirs(os.path.dirname(OUTJSON), exist_ok=True)
    io.open(OUTJSON, "w", encoding="utf-8", newline="\n").write(json.dumps(t, ensure_ascii=False, indent=2))
    print("→", OUTJSON)
    return 0


if __name__ == "__main__":
    sys.exit(main())