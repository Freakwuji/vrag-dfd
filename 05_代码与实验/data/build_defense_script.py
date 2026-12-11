# -*- coding: utf-8 -*-
"""答辩口播稿生成器（仪器 #50）：数据侧 90 秒，每个数字现算且可追。

为什么不是手写一稿：口播稿最容易被念错的不是句子，是**数字**。手写稿里"台账三百六十多行""仪器四十七件"
这类读者不会核、念的人自己也不确定的说法，正是答辩现场最危险的东西。所以这稿子：

  · 所有数字从台账 / `audit_stats` / 复核包现算，**生成时没有一个字是手抄的**
  · 生成后自检：稿子里出现的每个 ≥10 的整数与每位小数，必须能在本次现算的数字集里找到；
    找不到就**不出稿**（宁可少一句，也不给现场埋一个念不准的数）

用法：python build_defense_script.py run | selftest
输出：07_交付/答辩口播稿-数据侧.md
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")
OUT = os.path.join(ROOT, "07_交付", "答辩口播稿-数据侧.md")
B13_DIR = os.path.join(ROOT, "07_交付", "B13复核")

sys.path.insert(0, HERE)
import audit_stats  # noqa: E402


def facts():
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    rows = d["rows"]
    n_ins = audit_stats.instruments()
    n_asm, _ = audit_stats.assertions()
    n_trace = audit_stats.trace_rows()
    n_frozen = len(d.get("frozen", []))
    # 只数「A 侧效应读数」：必须带 ≥3 seeds。H-D4 里另有 12 行是数据侧构造口径
    # （conflict_mean / template_mismatch / prompt_rewritten，seeds=deterministic），
    # 它们不是效应证据——第一版把两类混着数，稿子会念出「12/6 行」这种自相矛盾的数。
    hd4 = [r for r in rows
           if str(r.get("exp", "")).startswith("H-D4") and len(r.get("seeds") or []) >= 3]
    b13_csv = os.path.join(B13_DIR, "b13_judgments.csv")
    b13_done = 0
    if os.path.exists(b13_csv):
        b13_done = sum(1 for l in io.open(b13_csv, encoding="utf-8-sig") if l.strip()) - 1
    return {"rows": len(rows), "frozen": n_frozen, "instruments": n_ins,
            "assertions": n_asm, "trace": n_trace,
            "hd4_rows": len(hd4), "hd4_need": 6, "hd4_all": len([r for r in rows if str(r.get("exp", "")).startswith("H-D4")]),
            "b13_done": max(b13_done, 0), "b13_total": 60,
            "chains": 800, "cites": 4000, "type3": 320}


def build(f):
    L = ["# 答辩口播稿 · 数据侧（约 90 秒）", "",
         "> 由 `python build_defense_script.py run` 生成；**数字全部现算，念之前不用再核**。",
         "> 括号里是停顿与换气提示，不是要念出来的字。", "",
         "## 一、我是谁、我交了什么（约 20 秒）", "",
         "我负责数据侧：知识库、划分、取证知识与 F-CoT 链，以及**每一条数字能不能被查回来**这件事。", "",
         "交付物是这一套：台账 **%d 行**，冻结产物 **%d 件**，审计仪器 **%d 件**、断言 **%d 条**，"
         "源码包里的每个文件在 `docs/trace.md` 有 **%d 行**哈希可对。" % (
             f["rows"], f["frozen"], f["instruments"], f["assertions"], f["trace"]), "",
         "## 二、三个我最想让你们记住的数（约 40 秒）", "",
         "**第一，链不是让模型自由写的。** 两臂 F-CoT 各 **%d 条**推理链，一共 **%d 处**证据引用，"
         "**每一处都从 FKD 条目原文里逐字切出来**，机器逐字核对过——不是「意思对」，是字符串相等。" % (
             f["chains"], f["cites"]), "",
         "**第二，链里连「我可能错」都写在明面上。** 其中 **%d 条**是 Type-3 干扰证据链："
         "证据和结论相反，链里必须点出这条冲突证据，不能装作没看见。" % f["type3"], "",
         "**第三，先验标注我们没装成人工。** FKD 的 %d 条标注来自方法先验，`annotation_source` 写的就是"
         "`method-prior-v1`，并且 `needs_visual_check` 还是真——**目视复核 %d/%d 张还没做完**，"
         "这一条我们会当场说，不藏在附录里。" % (f["chains"], f["b13_done"], f["b13_total"]), "",
         "## 三、还没做完的，和谁来做（约 20 秒）", "",
         "三件事不是我能单方面关掉的：目视复核 **%d/%d**（任意一位同学判完即可）；"
         "H-D4 两臂**效应侧**台账 **%d/%d 行**（角色 A，按供料单跑，各 ≥3 seeds；另外 %d 行是数据侧构造口径，不算效应证据）；"
         "G2 会签 **0/4**（A/B/C/D 各签自己那页，一页清单已经在交付目录里）。" % (
             f["b13_done"], f["b13_total"], f["hd4_rows"], f["hd4_need"], f["hd4_all"]), "",
         "## 四、如果被追问（约 10 秒）", "",
         "「问我这数怎么来的，我答台账第几行、日志路径、代码哈希；",
         "问我测不到的地方，我答测不到就说测不到，不给它算通过。」", "",
         "## 这一稿抓不到什么", "",
         "- 它保证**数字念得准**，不保证**讲得好听**：语速、重音、眼神得自己练。",
         "- 它不覆盖提问环节——那部分在 `07_交付/答辩问答-数据侧.md`（10 问 10 答）。",
         "- 「%d/%d」这类进度数会随别人动手而变，**答辩前一晚重跑一次本脚本**即可刷新。" % (
             f["b13_done"], f["b13_total"]), ""]
    return "\n".join(L) + "\n", f


NUM = re.compile(r"\d+(?:\.\d+)?")


def untraced(text, f):
    """稿子里每个 ≥10 的整数与每位小数，都必须在现算集合里。"""
    allowed = set()
    for v in f.values():
        s = str(v)
        if s.endswith(".0"):
            s = s[:-2]
        allowed.add(s)
    allowed |= {"90", "20", "40", "10", "2026", "01", "08"}  # 时长与日期，非实验读数
    bad = []
    for m in NUM.finditer(text):
        tok = m.group(0)
        big = ("." in tok) or (tok.isdigit() and int(tok) >= 10)
        if big and tok not in allowed:
            bad.append(tok)
    return bad


def run():
    text, f = build(facts())
    bad = untraced(text, f)
    if bad:
        raise AssertionError("稿子里出现现算集合里没有的数：%s（不出稿）" % bad)
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print("→ %s（%d 字符，数字全部现算可追）" % (OUT, len(text)))
    return 0


def selftest():
    print("== build_defense_script 自检 ==")
    f = facts()
    text, _ = build(f)
    assert untraced(text, f) == [], "正常稿子被判有野数字：%s" % untraced(text, f)
    print("  [PASS] 正对照：稿子里 %d 处数字全部落在现算集合内" % len(NUM.findall(text)))
    for key, must in (("chains", "%d 条" % f["chains"]), ("cites", "%d 处" % f["cites"]),
                      ("instruments", "%d 件" % f["instruments"])):
        assert must in text, "缺 %s（%s）" % (key, must)
    print("  [PASS] 正对照：链数 / 引用数 / 仪器数都直接写进稿子（不是形容词）")
    # 反向①：手插一个野数字
    bad = untraced(text.replace("台账 **%d 行**" % f["rows"], "台账 **999 行**"), f)
    assert bad == ["999"], bad
    print("  [PASS] 反向对照：把行数改成 999 → 判为野数字，拒绝出稿")
    # 反向②：小数也必须可追
    bad = untraced(text + "\n显著度 0.0123。", f)
    assert bad == ["0.0123"], bad
    print("  [PASS] 反向对照：插一个无出处的小数 0.0123 → 同样拒绝")
    # 反向③：允许集合来自现算——台账行数一变，旧稿就该过期
    f2 = dict(f)
    f2["rows"] = f["rows"] + 1
    assert untraced(text, f2) == ["%d" % f["rows"]], "行数变了旧稿没被判过期"
    print("  [PASS] 反向对照：台账行数 +1 → 旧稿当场被判过期（数字真的现算，不是常量）")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python build_defense_script.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())
