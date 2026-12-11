# -*- coding: utf-8 -*-
"""标注质量审计仪器（DA1.1）：raw agreement + Cohen's kappa + bootstrap 95% CI。

为什么不是只看一致率：raw agreement 在类别不平衡时会虚高。一个 9:1 的任务拿到 85%
raw，kappa 可能只有 0.2，等于瞎猜。所以 P1 判据升级为「raw >=85% 且 kappa >=0.60」。

输入 CSV（双人双盲，每维度两列 A/B）：
  item_id, dim, label_A, label_B
或宽表（每个维度两列）：
  item_id, region_A, region_B, desc_A, desc_B, artifact_A, artifact_B

用法：
  python label_audit.py --csv audit.csv                    # 宽表自动识别 *_A/*_B 对
  python label_audit.py --csv long.csv --long              # 长表 (item_id,dim,label_A,label_B)
  python label_audit.py --selftest                         # 与手算样例对拍
判据：每个维度 kappa>=0.60 且 raw>=0.85 → PASS；退出码 0/1。
"""
import argparse, csv, json, os, random, sys
from collections import defaultdict


# ---------- 核心统计 ----------

def cohen_kappa(a, b):
    """两评分者名义量表 kappa。返回 (kappa, po, pe, n)。无法计算时 kappa=None。"""
    n = len(a)
    if n == 0 or n != len(b):
        return None, None, None, n
    cats = sorted(set(a) | set(b))
    idx = {c: i for i, c in enumerate(cats)}
    k = len(cats)
    conf = [[0] * k for _ in range(k)]
    for x, y in zip(a, b):
        conf[idx[x]][idx[y]] += 1
    po = sum(conf[i][i] for i in range(k)) / n
    ra = [sum(conf[i]) / n for i in range(k)]          # 评分者 A 的边缘分布
    cb = [sum(conf[i][j] for i in range(k)) / n for j in range(k)]  # 评分者 B
    pe = sum(ra[i] * cb[i] for i in range(k))
    if abs(1 - pe) < 1e-12:
        return None, po, pe, n                          # 全同类：kappa 不可定义
    return (po - pe) / (1 - pe), po, pe, n


def bootstrap_ci(a, b, iters=2000, alpha=0.05, seed=0):
    """配对重采样 kappa 的百分位 CI。"""
    n = len(a)
    if n < 2:
        return None, None
    rnd = random.Random(seed)
    vals = []
    for _ in range(iters):
        ii = [rnd.randrange(n) for _ in range(n)]
        k, _, _, _ = cohen_kappa([a[i] for i in ii], [b[i] for i in ii])
        if k is not None:
            vals.append(k)
    if len(vals) < 50:
        return None, None
    vals.sort()
    lo = vals[int(alpha / 2 * len(vals))]
    hi = vals[int((1 - alpha / 2) * len(vals)) - 1]
    return lo, hi


def kappa_band(k):
    """Landis & Koch 1977 分档。"""
    if k is None:
        return "不可定义"
    if k < 0.00: return "差于随机"
    if k < 0.21: return "轻微 slight"
    if k < 0.41: return "一般 fair"
    if k < 0.61: return "中等 moderate"
    if k < 0.81: return "较好 substantial"
    return "几乎完全 almost perfect"


MIN_KAPPA = 0.60
MIN_RAW = 0.85


def judge(raw, kappa):
    if kappa is None:
        return "FAIL（kappa 不可定义：全同类或单标注）"
    ok = raw >= MIN_RAW and kappa >= MIN_KAPPA
    why = []
    if raw < MIN_RAW:
        why.append("raw %.3f < %.2f" % (raw, MIN_RAW))
    if kappa < MIN_KAPPA:
        why.append("kappa %.3f < %.2f" % (kappa, MIN_KAPPA))
    return "PASS" if ok else "FAIL（" + "；".join(why) + "）"


# ---------- 读表 ----------

def read_wide(path):
    """宽表：每个维度 *_A / *_B 成对。返回 {dim: (A列表, B列表)}。"""
    out = defaultdict(lambda: ([], []))
    with open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        cols = rd.fieldnames or []
        dims = sorted({c[:-2] for c in cols if c.endswith("_A") and c[:-2] + "_B" in cols})
        if not dims:
            raise SystemExit("宽表里找不到成对的 *_A/*_B 列；列名是: %s" % cols)
        for row in rd:
            for d in dims:
                va, vb = (row.get(d + "_A", "") or "").strip(), (row.get(d + "_B", "") or "").strip()
                if va == "" and vb == "":
                    continue                      # 未标该维度，跳过不计
                if va == "" or vb == "":
                    raise SystemExit("item %s 的维度 %s 只有一人标了，无法算 kappa"
                                     % (row.get("item_id", "?"), d))
                out[d][0].append(va)
                out[d][1].append(vb)
    return out


def read_long(path):
    out = defaultdict(lambda: ([], []))
    with open(path, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            d = (row.get("dim") or "").strip()
            va = (row.get("label_A") or "").strip()
            vb = (row.get("label_B") or "").strip()
            if not d or va == "" or vb == "":
                continue
            out[d][0].append(va)
            out[d][1].append(vb)
    return out


# ---------- 自测 ----------

def selftest():
    """对拍 1：教科书样例 conf=[[20,5],[10,15]] → kappa=0.4。
    对拍 2：完全一致 → kappa=1。
    对拍 3：全同类 → kappa 不可定义。"""
    a = ["1"] * 25 + ["0"] * 25
    b = ["1"] * 20 + ["0"] * 5 + ["1"] * 10 + ["0"] * 15
    k, po, pe, n = cohen_kappa(a, b)
    assert n == 50, n
    assert abs(po - 0.70) < 1e-9, po
    assert abs(pe - 0.50) < 1e-9, pe
    assert abs(k - 0.40) < 1e-9, k

    k2, _, _, _ = cohen_kappa(["1", "0", "1"], ["1", "0", "1"])
    assert abs(k2 - 1.0) < 1e-9, k2

    k3, _, _, _ = cohen_kappa(["1", "1"], ["1", "1"])
    assert k3 is None, k3

    # 不平衡陷阱（kappa 悖论）：A 全标 1，B 标 90 个 1 + 10 个 0
    # raw = 90% 看着能过，但 kappa = 0 —— 因为"全标 1"本身就能拿到 90%
    a4 = ["1"] * 100
    b4 = ["1"] * 90 + ["0"] * 10
    k4, po4, pe4, _ = cohen_kappa(a4, b4)
    assert abs(po4 - 0.90) < 1e-9, po4          # raw 看着很高
    assert abs(pe4 - 0.90) < 1e-9, pe4          # 随机一致也是 0.90
    assert abs(k4 - 0.0) < 1e-9, k4             # 所以 kappa 恰好 0
    print("自测通过：K1 po=0.70 pe=0.50 kappa=0.40 (band=%s)" % kappa_band(k))
    print("          完全一致 kappa=1.0 ｜ 全同类 kappa=不可定义")
    print("          不平衡陷阱：raw=%.2f 但 kappa=%.3f → band=%s"
          % (po4, k4, kappa_band(k4)))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="")
    ap.add_argument("--long", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--iters", type=int, default=2000)
    ap.add_argument("--json-out", default="")
    a = ap.parse_args()

    if a.selftest:
        sys.exit(selftest())
    if not a.csv or not os.path.exists(a.csv):
        raise SystemExit("需要 --csv <审计表>（或用 --selftest）")

    data = read_long(a.csv) if a.long else read_wide(a.csv)
    if not data:
        raise SystemExit("表里没有可用的成对标注")

    rows, allpass = [], True
    for dim in sorted(data):
        A, B = data[dim]
        k, po, pe, n = cohen_kappa(A, B)
        lo, hi = bootstrap_ci(A, B, iters=a.iters)
        v = judge(po if po is not None else 0.0, k)
        if not v.startswith("PASS"):
            allpass = False
        rows.append({"dim": dim, "n": n, "raw": po, "pe": pe, "kappa": k,
                     "ci_lo": lo, "ci_hi": hi, "band": kappa_band(k), "verdict": v})

    print("== 标注质量审计（P1：raw>=%.2f 且 kappa>=%.2f）==" % (MIN_RAW, MIN_KAPPA))
    print("%-16s %5s %7s %7s %8s %-18s %-22s %s"
          % ("维度", "n", "raw", "pe", "kappa", "95%CI", "分档", "判定"))
    for r in rows:
        ci = "—" if r["ci_lo"] is None else "[%.2f, %.2f]" % (r["ci_lo"], r["ci_hi"])
        print("%-16s %5d %7.3f %7.3f %8s %-18s %-22s %s"
              % (r["dim"], r["n"], r["raw"], r["pe"],
                 "n/a" if r["kappa"] is None else "%.3f" % r["kappa"],
                 ci, r["band"], r["verdict"]))
    print("—— 总结：%s ——" % ("全部 PASS" if allpass else "存在 FAIL，按 P1 三级处置"))

    if a.json_out:
        os.makedirs(os.path.dirname(a.json_out) or ".", exist_ok=True)
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump({"min_kappa": MIN_KAPPA, "min_raw": MIN_RAW,
                       "dims": rows, "all_pass": allpass}, f, ensure_ascii=False, indent=1)
        print("已写 %s" % a.json_out)
    sys.exit(0 if allpass else 1)


if __name__ == "__main__":
    main()
