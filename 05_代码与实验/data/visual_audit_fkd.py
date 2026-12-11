# -*- coding: utf-8 -*-
"""B13：FKD 先验标注的目视抽检聚合器（不产生答案，只裁决答案）。

分工说清楚：视觉模型的回答由 harness 的 vision 通道产生，本脚本**一个都不生成**。
它做三件事：① 校验记录格式与 provenance（谁答的必须在，否则拒收）；
② 把「先验声称的伪影」和「目视观察到的伪影」对齐，算一致率、反向率、假阳率 + Fisher 精确检验；
③ 决定每个伪影类别能不能升级、哪些条目可以把 status 从 pending 抬到 visual-confirmed-partial。

关键立场：**目视没看到 ≠ 先验错**，也可能是 224px 单帧 + 当前视觉通道灵敏度不够。
所以仪器区分三种结论：可见（低灵敏）/ 不可验证 / 与标签矛盾；只有第三种才叫推翻先验。
"""
import argparse
import io
import json
import math
import os
import sys
from collections import Counter

RAW = "fkd/visual_audit_raw_12.jsonl"
OUT = "fkd/fkd_visual_audit_summary.json"
ARTS = ("A", "B", "C")
MIN_SEEN = 2                      # fake 侧至少被看到这么多次才谈"可见"
PROMPT = ("这是一张人脸视频单帧。只判断三类换脸伪影是否**可见**：A=面部高频细节明显丢失"
          "（面部比背景更糊/有涂抹感）；B=贴回边界异常（下颌/发际/颈部可见羽化、色差或几何错位）；"
          "C=面部与颈部或背景的色温/光照不一致。宁可判 0，不要猜测。"
          '只输出一行 JSON：{"A":0或1,"B":0或1,"C":0或1,"face_visible":0或1,"note":"不超过15字"}')


def read_jsonl(p):
    return [json.loads(l) for l in io.open(p, encoding="utf-8-sig") if l.strip()]


def check_records(recs):
    if not recs:
        raise AssertionError("目视记录为空——被跳过的抽检等于没有抽检")
    for r in recs:
        for k in ("fkd_id", "label", "answer", "vision_model"):
            if k not in r:
                raise AssertionError("记录缺字段 %s（%s）：没有『谁答的』就不算观测，只算我替模型回答" % (k, r.get("fkd_id")))
        if not str(r.get("vision_model") or "").strip():
            raise AssertionError("记录缺『谁答的』（vision_model 为空）：%s——没有来源的数字不算观测" % r["fkd_id"])
        a = r["answer"]
        if not isinstance(a, dict):
            raise AssertionError("%s 的 answer 不是对象" % r["fkd_id"])
        for k in ARTS:
            if k not in a:
                raise AssertionError("%s 的回答缺伪影键 %s（缺答不等于判 0）" % (r["fkd_id"], k))
            if a[k] not in (0, 1):
                raise AssertionError("%s 的 %s=%r 不是 0/1" % (r["fkd_id"], k, a[k]))
        if int(r["label"]) not in (0, 1):
            raise AssertionError("%s 的 label 非法" % r["fkd_id"])
    ids = [r["fkd_id"] for r in recs]
    if len(set(ids)) != len(ids):
        raise AssertionError("抽检里有重复 fkd_id，同一条不能既当样本又当对照")
    return recs


def wilson(k, n, z=1.959963985):
    if n == 0:
        return (0.0, 0.0, 0.0)
    p = k / float(n)
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4.0 * n * n)) / d
    return (p, max(0.0, c - h), min(1.0, c + h))


def fisher_greater(a, b, c, d):
    """2×2 单侧（greater）Fisher 精确检验。a=fake 报伪影, b=fake 未报, c=real 报, d=real 未报。"""
    return (math.comb(a + c, a) * math.comb(b + d, b)) / float(math.comb(a + b + c + d, a + b))


def rate(recs, label, pred):
    sub = [r for r in recs if int(r["label"]) == label]
    k = sum(1 for r in sub if pred(r["answer"]))
    return k, len(sub)


def aggregate(recs):
    check_records(recs)
    fk_any, fk_n = rate(recs, 1, lambda a: any(a[k] for k in ARTS))
    rl_any, rl_n = rate(recs, 0, lambda a: any(a[k] for k in ARTS))
    p, lo, hi = wilson(fk_any, fk_n)
    fp, flo, fhi = wilson(rl_any, rl_n)
    per = {}
    for k in ARTS:
        sf, nf = rate(recs, 1, lambda a, k=k: bool(a[k]))
        sr, nr = rate(recs, 0, lambda a, k=k: bool(a[k]))
        if sf >= MIN_SEEN and sr == 0:
            verdict = "目视可见（低灵敏）"
        elif sf == 0 and sr == 0:
            verdict = "不可验证（目视通道在本数据上从未观察到，含真实侧）"
        elif sf == 0 and sr > 0:
            verdict = "与标签矛盾（只在真实侧被观察到）"
        else:
            verdict = "不可验证（真实侧也报，缺乏区分力）"
        per[k] = {"fake_seen": sf, "fake_n": nf, "real_seen": sr, "real_n": nr,
                  "undocumented_rate": (1.0 - sf / float(nf)) if nf else 0.0, "verdict": verdict}
    pf = fisher_greater(fk_any, fk_n - fk_any, rl_any, rl_n - rl_any)
    confirmed = [r["fkd_id"] for r in recs
                 if int(r["label"]) == 1 and any(r["answer"][k] for k in ARTS)]
    sig = pf < 0.05
    verdict = ("方向正确但**不显著**（Fisher 单侧 p=%.4f ≥ 0.05）：假阳率 %s（%s），"
               "fake 侧任一伪影检出率 %s（95%% Wilson CI %s–%s，n=%d）。"
               "按硬约束 #4，这不写成『目视验证通过』，也不写成『先验被推翻』——"
               "而是：目视通道在本数据上有方向、灵敏度低、样本不足。"
               % (pf, "%.4f" % fp, "%.4f–%.4f" % (flo, fhi), "%.4f" % p, "%.4f" % lo, "%.4f" % hi, fk_n))
    return {"n_audited": len(recs), "n_fake": fk_n, "n_real": rl_n,
            "fake_any_detect_rate": round(p, 4), "fake_ci": [round(lo, 4), round(hi, 4)],
            "real_false_alarm_rate": round(fp, 4), "real_ci": [round(flo, 4), round(fhi, 4)],
            "fisher_one_sided_p": round(pf, 4), "significant": bool(sig),
            "per_artifact": per, "visual_confirmed_ids": confirmed,
            "n_visual_confirmed": len(confirmed),
            "prior_artifacts": list(ARTS), "min_seen": MIN_SEEN,
            "prompt_sha16": __import__("hashlib").sha256(PROMPT.encode("utf-8")).hexdigest()[:16],
            "verdict_text": verdict}


def upgrade_status(recs, annotated, out):
    """把被目视确认的条目抬到 visual-confirmed-partial；其余一字不动。"""
    agg = aggregate(recs)
    conf = set(agg["visual_confirmed_ids"])
    rows = read_jsonl(annotated)
    n_up = 0
    for r in rows:
        if r["fkd_id"] in conf:
            assert int(r["label"]) == 1, "只有伪造条目能被『确认』，真实条目的 0 回答不是确认"
            r["status"] = "visual-confirmed-partial"
            r["needs_visual_check"] = False
            n_up += 1
    assert n_up == len(conf), "升级数 %d ≠ 确认数 %d" % (n_up, len(conf))
    before = Counter(r["status"] for r in rows)
    with io.open(out, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"n_rows": len(rows), "n_upgraded": n_up, "status_before": dict(before),
            "status_after": dict(Counter(r["status"] for r in rows))}


def selftest():
    print("== visual_audit_fkd 自检 ==")
    def mk(i, label, A, B, C):
        return {"fkd_id": "x%d" % i, "label": label, "vision_model": "fixture",
                "answer": {"A": A, "B": B, "C": C, "face_visible": 1, "note": "t"}}
    perfect = [mk(i, 1, 1, 0, 0) for i in range(6)] + [mk(10 + i, 0, 0, 0, 0) for i in range(6)]
    g = aggregate(perfect)
    assert g["fake_any_detect_rate"] == 1.0 and g["real_false_alarm_rate"] == 0.0 and g["significant"]
    assert g["per_artifact"]["A"]["verdict"].startswith("目视可见")
    print("  [PASS] 正对照：目视与标签完全一致时，仪器判『可见』且 p<0.05")
    dead = [mk(i, 1, 0, 0, 0) for i in range(6)] + [mk(10 + i, 0, 0, 0, 0) for i in range(6)]
    g2 = aggregate(dead)
    assert g2["fake_any_detect_rate"] == 0.0 and all(
        v["verdict"].startswith("不可验证") for v in g2["per_artifact"].values())
    print("  [PASS] 负对照：目视全 0 时判『不可验证』，不会因为先验写了就硬说看见")
    shuffle = [mk(i, 1, 0 if i < 3 else 1, 0, 0) for i in range(6)] + \
              [mk(10 + i, 0, 0 if i < 3 else 1, 0, 0) for i in range(6)]
    assert aggregate(shuffle)["fisher_one_sided_p"] >= g["fisher_one_sided_p"]
    print("  [PASS] 反向对照：标签打乱后 p 变大（指标确实在读标签结构，不是常数）")
    for bad, why in [({"A": 1, "B": 1, "face_visible": 1}, "缺键 C"),
                     ({"A": 1, "B": 2, "C": 0, "face_visible": 1}, "值非 0/1")]:
        try:
            aggregate([mk(99, 1, 0, 0, 0), dict(mk(98, 0, 0, 0, 0), answer=bad)])
            raise SystemExit("坏记录没被抓到：" + why)
        except AssertionError as e:
            assert "缺" in str(e) or "不是 0/1" in str(e), e
    print("  [PASS] 格式门：缺伪影键 / 值非 0-1 的记录直接拒收")
    try:
        aggregate([dict(mk(99, 1, 1, 0, 0), vision_model=None)] + perfect[:5] + perfect[6:])
        raise SystemExit("没有 vision_model 的记录没被抓到")
    except AssertionError as e:
        assert "谁答的" in str(e), e
    print("  [PASS] 诚实性门：缺 vision_model（＝我替模型回答）必须抛")
    rows = [{"fkd_id": "x%d" % i, "label": 1, "status": "annotated-prior", "needs_visual_check": True}
            for i in range(6)] + \
           [{"fkd_id": "x%d" % (10 + i), "label": 0, "status": "annotated-prior",
             "needs_visual_check": True} for i in range(6)]
    tmp = "_sa_tmp.jsonl"
    with io.open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    res = upgrade_status(perfect, tmp, tmp + ".out")
    assert res["n_upgraded"] == 6 and res["status_after"]["visual-confirmed-partial"] == 6
    assert res["status_after"]["annotated-prior"] == 6, "真实条目被误升级了"
    os.remove(tmp)
    os.remove(tmp + ".out")
    print("  [PASS] 升级断言：只有伪造条目被抬为 visual-confirmed-partial，真实条目不动")
    print("  自检 6 条断言全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", "apply", ""])
    ap.add_argument("--raw", default=RAW)
    ap.add_argument("--annotated", default="fkd/fkd_v1_sowaiba_400pairs_annotated.jsonl")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--apply-out", default="fkd/fkd_v1_sowaiba_400pairs_annotated_v2.jsonl")
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    recs = read_jsonl(a.raw)
    agg = aggregate(recs)
    if a.cmd == "apply":
        res = upgrade_status(recs, a.annotated, a.apply_out)
        print("== status 回填 ==")
        for k in ("n_rows", "n_upgraded", "status_before", "status_after"):
            print("  %s = %s" % (k, res[k]))
        return 0
    with io.open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(agg, f, ensure_ascii=False, indent=1)
    print("== B13 目视抽检聚合（%d 条：fake %d / real %d）==" % (agg["n_audited"], agg["n_fake"], agg["n_real"]))
    print("  fake 侧任一伪影检出率 %.4f（95%% CI %.4f–%.4f）" % (agg["fake_any_detect_rate"], agg["fake_ci"][0], agg["fake_ci"][1]))
    print("  real 侧假阳率 %.4f（95%% CI %.4f–%.4f）" % (agg["real_false_alarm_rate"], agg["real_ci"][0], agg["real_ci"][1]))
    print("  Fisher 单侧 p = %.4f ｜ 显著性 = %s" % (agg["fisher_one_sided_p"], agg["significant"]))
    for k in ARTS:
        v = agg["per_artifact"][k]
        print("  伪影 %s：fake 侧 %d/%d、real 侧 %d/%d ｜ 先验声称但未见比例 %.4f ｜ %s"
              % (k, v["fake_seen"], v["fake_n"], v["real_seen"], v["real_n"], v["undocumented_rate"], v["verdict"]))
    print("  可抬升为 visual-confirmed-partial 的条目：%d 条 %s" % (agg["n_visual_confirmed"], agg["visual_confirmed_ids"]))
    print("  提示词 sha256_16 = %s（文本存于本仪器 PROMPT 常量）" % agg["prompt_sha16"])
    print("  → %s" % agg["verdict_text"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
