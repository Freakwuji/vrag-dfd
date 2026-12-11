# -*- coding: utf-8 -*-
"""B13 结账器：把回收的判定按**预注册阈值**机械地判成哪一支，并给出该用哪句预写结论。

为什么要它：预注册（`07_交付/B13复核/预注册-判定阈值.md`，11:50）与预写结论
（`预写结论-三种分支.md`）都已经写好，但「这批结果落哪一支」一直靠人眼对着表看。
看着表挑分支正是预注册要防的事，所以判分支这一步也必须是脚本。

用法：
    python b13_branch.py run <b13_judgments.csv>     # 结账：判分支 + 给可粘贴的结论句
    python b13_branch.py run <csv> --write           # 另把结账卡写到 results/b13_branch_<时间>.json
    python b13_branch.py selftest                    # 自检（三分支 + 六个边界）

口径（一字不改地来自预注册文件）：
    通道有效 ⇔ detect_rate ≥ 0.60 且 false_alarm ≤ 0.20 且 看不出 ≤ 6/60
    否则     ⇔ 「该样本量下目视证据不足」（预注册只有这两档）

措辞分支（只决定用哪句预写结论，不改变上面的判定）：
    A_通道有效 — 满足阈值
    C_分不出   — 不满足阈值，且 detect ≤ 0.20 或 false_alarm ≥ 0.50（目视几乎无法区分）
    B_证据不足 — 其余
    这条 B/C 分界是**本脚本写死的措辞选择规则**，随结果一起打印，供核对；它不是预注册内容。
"""
import csv
import hashlib
import io
import json
import math
import os
import sys

DATA = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(DATA, "..", ".."))
KIT = os.path.join(ROOT, "07_交付", "B13复核")
KEY = os.path.join(KIT, "key.csv")
N = 60
THRESH = {"detect_min": 0.60, "false_alarm_max": 0.20, "unsure_max": 6}
PILOT = {"n_fake": 6, "n_real": 6, "detect_hits": 2}   # 12 张试点：detect 0.3333、false_alarm 0.0000


def load_key(path=KEY):
    rows, kit_hash = {}, None
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            rows[int(r["盲编号"])] = {"label": int(r["label"]), "video": r["source_video"],
                                      "fkd_id": r["fkd_id"]}
            kit_hash = (r.get("kit_hash") or kit_hash)
    if len(rows) != N:
        raise SystemExit("key.csv 应有 %d 行，实际 %d" % (N, len(rows)))
    return rows, kit_hash


def read_judgments(path, key, kit_hash=None):
    got = {}
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        fields = {c.strip() for c in (rd.fieldnames or [])}
        if not {"index", "is_fake"}.issubset(fields):
            raise SystemExit("表头不对：%s" % rd.fieldnames)
        for r in rd:
            if kit_hash:
                h = (r.get("kit_hash") or "").strip()
                if h and h != kit_hash:
                    raise SystemExit("这份 csv 出自另一版页面（kit_hash %s ≠ %s）：序号与现在的图对不上" % (h, kit_hash))
            i = int(r["index"])
            v = int(r["is_fake"])
            if v not in (1, 0, -1):
                raise SystemExit("#%d 取值非法：%r" % (i, v))
            got[i] = v
    if len(got) != N:
        raise SystemExit("只收到 %d/%d 行判定" % (len(got), N))
    return got


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 1.0)
    p = k / float(n)
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def fisher_one_sided(a, n1, b, n2):
    """单侧 Fisher：H1 = 第二组的比例更高（b/n2 > a/n1）。用超几何精确尾。"""
    def lc(n, k):
        return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    total, k_total = n1 + n2, a + b
    p = 0.0
    for x in range(b, min(n2, k_total) + 1):
        y = k_total - x
        if y < 0 or y > n1:
            continue
        p += math.exp(lc(n2, x) + lc(n1, y) - lc(total, k_total))
    return min(1.0, p)


def summarize(judg, key):
    judged = [i for i, v in judg.items() if v != -1]
    fakes = [i for i in range(1, N + 1) if key[i]["label"] == 1]
    reals = [i for i in range(1, N + 1) if key[i]["label"] == 0]
    det_hits = sum(1 for i in fakes if judg[i] == 1)
    fa_hits = sum(1 for i in reals if judg[i] == 1)
    correct = sum(1 for i in judged if judg[i] == key[i]["label"])
    return {"n_judged": len(judged), "n_unsure": N - len(judged),
            "detect_hits": det_hits, "n_fake": len(fakes),
            "fa_hits": fa_hits, "n_real": len(reals),
            "detect_rate": round(det_hits / float(len(fakes)), 4),
            "false_alarm": round(fa_hits / float(len(reals)), 4),
            "accuracy": round(correct / max(1, len(judged)), 4),
            "correct": correct}


def decide(s):
    """预注册判定 + 措辞分支。返回 (是否通道有效, 分支名, 逐条命中情况)。"""
    c1 = s["detect_rate"] >= THRESH["detect_min"]
    c2 = s["false_alarm"] <= THRESH["false_alarm_max"]
    c3 = s["n_unsure"] <= THRESH["unsure_max"]
    valid = c1 and c2 and c3
    if valid:
        branch = "A_通道有效"
    elif s["detect_rate"] <= 0.20 or s["false_alarm"] >= 0.50:
        branch = "C_分不出"
    else:
        branch = "B_证据不足"
    return valid, branch, {"detect≥0.60": c1, "false_alarm≤0.20": c2, "看不出≤6": c3}


def card(s, valid, branch, key):
    lo_d, hi_d = wilson(s["detect_hits"], s["n_fake"])
    lo_f, hi_f = wilson(s["fa_hits"], s["n_real"])
    p = fisher_one_sided(PILOT["detect_hits"], PILOT["n_fake"], s["detect_hits"], s["n_fake"])
    head = ("**通道有效**" if valid else "**该样本量下目视证据不足**")
    lines = [
        "== B13 结账卡 ==",
        "已判 %d/60（看不出 %d）｜判对 %d → accuracy %.4f" % (s["n_judged"], s["n_unsure"], s["correct"], s["accuracy"]),
        "detect_rate   %.4f （%d/%d，Wilson 95%% %.4f–%.4f）" % (s["detect_rate"], s["detect_hits"], s["n_fake"], lo_d, hi_d),
        "false_alarm   %.4f （%d/%d，Wilson 95%% %.4f–%.4f）" % (s["false_alarm"], s["fa_hits"], s["n_real"], lo_f, hi_f),
        "看不出        %d/60（上限 %d）" % (s["n_unsure"], THRESH["unsure_max"]),
        "与 12 张试点比（detect %.4f）Fisher 单侧 p = %.4f" % (
            PILOT["detect_hits"] / float(PILOT["n_fake"]), p),
        "",
        "预注册判定：%s" % head,
        "措辞分支：%s" % branch,
        "",
        "**结论句（照抄，变量已填）**",
        "60 张盲判中，目视对伪造图的检出率为 %.4f、对真图的误报率为 %.4f，判对率 %.4f，看不出 %d 张；"
        "按 11:50 预注册的阈值（detect ≥ 0.60、false_alarm ≤ 0.20、看不出 ≤ 6），%s。" % (
            s["detect_rate"], s["false_alarm"], s["accuracy"], s["n_unsure"],
            "目视通道在本批样本上有效" if valid else "未达阈值，结论只能是「该样本量下目视证据不足」"),
        "",
        "用哪段预写结论：`预写结论-三种分支.md` 第二节「若落在 %s 分支」那一段。" % branch.split("_")[0],
        "不许出现的句子见该文件第三节黑名单（「人工验证通过率 X%%」「说明标签有误」「人眼完全无效/有效」「已全库复核」）。",
    ]
    bad_videos = {}
    for i, v in key.items():
        pass
    return "\n".join(lines), {"metrics": s, "valid": valid, "branch": branch, "fisher_p": round(p, 4),
                              "wilson_detect": [round(lo_d, 4), round(hi_d, 4)],
                              "wilson_false_alarm": [round(lo_f, 4), round(hi_f, 4)],
                              "thresholds": THRESH, "pilot": PILOT}


def run(path, write=False):
    key, kit_hash = load_key()
    s = summarize(read_judgments(path, key, kit_hash), key)
    valid, branch, hits = decide(s)
    text, payload = card(s, valid, branch, key)
    print(text)
    print("\n逐条阈值命中：" + "｜".join("%s %s" % (k, "是" if v else "否") for k, v in hits.items()))
    if write:
        out = os.path.join(DATA, "results", "b13_branch_%s.json" % __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M"))
        io.open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        print("已写", out)
    return payload


def synth_csv(dst, key, det_hits, fa_hits, unsure):
    fakes = [i for i in range(1, N + 1) if key[i]["label"] == 1]
    reals = [i for i in range(1, N + 1) if key[i]["label"] == 0]
    ans = {i: 0 for i in range(1, N + 1)}
    for i in fakes[:det_hits]:
        ans[i] = 1
    for i in reals[:fa_hits]:
        ans[i] = 1
    pool = [i for i in fakes[det_hits:] + reals[fa_hits:]]
    for i in pool[:unsure]:
        ans[i] = -1
    with io.open(dst, "w", encoding="utf-8", newline="") as f:
        f.write("index,is_fake\n")
        for i in range(1, N + 1):
            f.write("%d,%d\n" % (i, ans[i]))
    return dst


def selftest():
    key, _ = load_key()
    tmp = os.path.join(os.environ.get("TEMP", "."), "b13_branch_selftest")
    os.makedirs(tmp, exist_ok=True)
    cases = []

    _seq = [0]

    def case(name, det, fa, unsure, want_valid, want_branch):
        _seq[0] += 1
        # 名字里带 / 会被当成路径分隔符（Windows 上直接 FileNotFound）
        p = synth_csv(os.path.join(tmp, "case%02d.csv" % _seq[0]), key, det, fa, unsure)
        s = summarize(read_judgments(p, key), key)
        valid, branch, _ = decide(s)
        ok = (valid == want_valid) and (branch == want_branch)
        cases.append((name, ok))
        print("  [%s] %-22s detect=%.2f fa=%.2f unsure=%d → %s / %s%s" % (
            "PASS" if ok else "FAIL", name, s["detect_rate"], s["false_alarm"], s["n_unsure"],
            "有效" if valid else "证据不足", branch,
            "" if ok else "（期望 %s / %s）" % ("有效" if want_valid else "证据不足", want_branch)))

    # 三分支（与预写结论表同形的三种情形）
    case("A_通道有效", 21, 3, 2, True, "A_通道有效")
    case("B_证据不足", 12, 6, 5, False, "B_证据不足")
    case("C_分不出", 3, 15, 8, False, "C_分不出")
    # 边界：恰好在阈值上要算通过（≥ / ≤ 都是闭区间）
    case("恰在阈值（18/6/6）", 18, 6, 6, True, "A_通道有效")
    case("detect 差一张（17/3/0）", 17, 3, 0, False, "B_证据不足")
    case("false_alarm 超一点（21/7/0）", 21, 7, 0, False, "B_证据不足")
    case("看不出 超一张（21/3/7）", 21, 3, 7, False, "B_证据不足")
    case("误报过半 → 分不出（21/15/0）", 21, 15, 0, False, "C_分不出")
    passed = sum(1 for _, ok in cases if ok)
    print("自检 %d/%d 通过" % (passed, len(cases)))
    return passed == len(cases)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("run", "selftest"):
        print(__doc__)
        raise SystemExit(2)
    if sys.argv[1] == "selftest":
        raise SystemExit(0 if selftest() else 1)
    run(sys.argv[2], "--write" in sys.argv)
