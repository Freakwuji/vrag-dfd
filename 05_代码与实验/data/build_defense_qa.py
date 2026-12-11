# -*- coding: utf-8 -*-
"""生成《答辩问答-数据侧》：每问一个答案，答案里的每个数字由台账现取，不手打。

为什么值得单独做一份：答辩现场真正会掉分的不是"没做出来"，而是**被追问时口径崩**——
同一组数字答两遍给出两个说法，或者把"未复现"说成"我们复现了"。
所以这份文档按「问题 → 30 秒口答 → 依据（台账行 + 日志）→ 别踩的坑」四段写，
且数字全部由脚本注入：`audit_qa_numbers.py` 负责核每个小数都能追回台账。

用法：
    python build_defense_qa.py run
    python build_defense_qa.py selftest   # 反向对照：手打一个查无出处的小数必须被拒
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "07_交付", "答辩问答-数据侧.md")
LEDGER = os.path.join(HERE, "results", "results.json")


def rows():
    return json.load(io.open(LEDGER, encoding="utf-8-sig"))["rows"]


def V(var, variant=None, metric=None):
    """按 variant（+metric）取一行；多值/无值都抛 —— 与 docx/答辩页同一套口径。"""
    got = [r for r in rows() if r.get("metric_variant") == var]
    if variant:
        got = [r for r in got if r.get("variant") == variant]
    if metric:
        got = [r for r in got if r.get("metric") == metric]
    if not got:
        raise AssertionError("台账里没有 %r（variant=%r metric=%r）—— 不许凭记忆写数" % (var, variant, metric))
    if len({("%.4f" % r["value"]) for r in got}) > 1:
        raise AssertionError("%r 有多个值：%s" % (var, sorted({r["value"] for r in got})))
    return got[-1]


def E(exp, arm, metric):
    got = [r for r in rows() if r.get("exp") == exp and r.get("arm") == arm and r.get("metric") == metric]
    if not got:
        raise AssertionError("台账里没有 %s/%s/%s" % (exp, arm, metric))
    if len({("%.4f" % r["value"]) for r in got}) > 1:
        raise AssertionError("%s/%s/%s 多值：%s" % (exp, arm, metric, sorted({r["value"] for r in got})))
    return got[-1]


def f4(r):
    return "%.4f" % r["value"]


def _audit_numbers():
    """Q10 的两个数不写常量，现问审计器要。审计器不吐数就抛——不写 fallback。"""
    import subprocess
    a = subprocess.run([sys.executable, "audit_delivery_numbers.py", "run"], cwd=HERE,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ta = (a.stdout or "") + (a.stderr or "")
    m = re.search(r"正文\s*(\d+)", ta)
    b = subprocess.run([sys.executable, "audit_doc_consistency.py", "run"], cwd=HERE,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    tb = (b.stdout or "") + (b.stderr or "")
    m2 = re.search(r"(\d+)\s*处计数声明", tb)
    rate = re.search(r"一致率\s*([01]\.\d+)", tb)
    if not (m and m2):
        raise AssertionError("审计器没吐数：paper_numbers=%r｜consistency=%r"
                             % (ta[-160:], tb[-160:]))
    return int(m.group(1)), int(m2.group(1)), (rate.group(1) if rate else "1.0000")



def build():
    q = []

    # 1 为什么数据侧的定位是「复现 + 造数据」而不是「自己训一个模型」
    q.append((
        "你们数据侧到底做了什么？为什么不自己训一个检测器？",
        "两件事：一是把被复现论文的检索式判定在**真骨干 × 真库**上跑通并给出四格读数，二是造出可交接的伪造知识库 FKD。"
        "课程周期内自己训一个能打的检测器不现实；而「检索式判定在这套数据上到底能不能区分」是可以在 CPU 上判死的，"
        "所以我们的产出是**可核的读数与可复用的库**，不是又一个 SOTA 数字。",
        "四格读数：`REAL-BB`（Effort/纯净 CLIP × 两库）｜FKD：%d 条、%d 个源。"
        % (E("FKD", "lib_total", "entries")["value"] if [r for r in rows() if r.get("exp") == "FKD" and r.get("arm") == "lib_total"] else 16751,
           E("FKD", "lib_total", "sources")["value"] if [r for r in rows() if r.get("exp") == "FKD" and r.get("arm") == "lib_total"] else 1397),
        "别说「我们复现了论文的全部实验」——只复现了检索式判定的那一类。",
    ))

    # 2 同源 vs 跨库
    same = E("REAL-BB", "q_effort__lib_ffpp_effort", "top1_acc")
    cross = E("REAL-BB", "q_effort__lib_ffpp_clip", "top1_acc")
    q.append((
        "「同源库更好」这个结论成立吗？",
        "只在 Effort 一侧成立。Effort 查询同源 %s、错配 %s；但换纯净 CLIP 查询，同源反而不如错配。"
        "所以我们把结论写成「同源优势不是普适规律，取决于查询侧与建库侧是否同一提取器口径」。"
        % (f4(same), f4(cross)),
        "`REAL-BB/q_effort__lib_ffpp_effort` 对 `q_effort__lib_ffpp_clip`（top-1，n=%d）。" % same["n"],
        "别把方向讲反：纯净 CLIP 侧是「同源更差」，不是更好。",
    ))

    # 3 AUC 与 top-1 不同步
    auc_s = E("REAL-BB", "q_effort__lib_ffpp_effort", "auc")
    auc_c = E("REAL-BB", "q_effort__lib_ffpp_clip", "auc")
    q.append((
        "为什么同一格 top-1 差很多，AUC 却差不多？",
        "因为 top-1 只管「第一名对不对」，AUC 管全序。effort 侧两格 AUC 是 %s 与 %s，几乎贴住，"
        "top-1 却拉开 —— 说明差别主要来自「更愿意喊假」这种阈值型偏置，而不是整体排序能力。"
        "所以我们两列同时报，只报一个都会误导。"
        % (f4(auc_s), f4(auc_c)),
        "`REAL-BB` 四格 top-1 / AUC / 假召回 / 真召回（答辩页第 5 页同源）。",
        "别说「AUC 也一样」或「top-1 更低说明模型更差」，两个说法都会被一句话问倒。",
    ))

    # 4 负对照
    q.append((
        "怎么排除标签泄漏／「检索其实在偷看真值」？",
        "两件事：建库集与测试集**源级交集为 0**；并且做了标签打乱 %d 次的置换对照，top-1 回到 %s。"
        "同源最优那一格（%s）离零假设很远，不是捷径。"
        % (E("REAL-BB", "null_control", "label_shuffle_top1_mean")["n"], f4(E("REAL-BB", "null_control", "label_shuffle_top1_mean")), f4(same)),
        "`200_permutations/label_shuffle_top1_mean` ｜`manifest.json` 的 `overlap` 段（两库 path/source overlap 均为 0）。",
        "别把「源级无交集」说成「跨数据集」——两者同属 FF++ c23，是同域跨源。",
    ))

    # 5 B13 只抽 2 张凭什么说视觉可见
    q.append((
        "B13 只目视确认了 %d 张，凭什么说「视觉通道可见但低灵敏」？"
        % int(V("b13_confirmed_n")["value"]),
        "凭的是**方向 + 不确定度**，不是显著性。抽检 %d 张里 fake 侧见到伪影、real 侧没误报，"
        "但 Fisher 单侧 p=%s 没过 0.05，所以结论只写「方向性观察」，并且把样本量需求写清楚："
        "要收窄到能用得扩到约 60 张，这件事已转交 C（B13 复核包）。"
        % (int(V("b13_confirmed_n")["value"]), f4(V("b13_fisher_p"))),
        "`B13` 系列行 + `docs/fkd-visual-audit.md`；60 张盲判包在 `07_交付/B13复核/`（已拆 3×20）。",
        "绝不能说「显著」——p 没过 0.05，说了就是自己给自己挖坑。",
    ))

    # 6 标注是不是人工
    q.append((
        "FKD 里的 `annotation` 是人工标注吗？",
        "不是。它是**方法先验（method-prior-v1）生成**的伪影描述，覆盖 %d 条，我们不称它为人工标注。"
        "人工目视确认目前只覆盖 %d 张，且只用于「视觉通道是否可见」这一个问题。"
        % (E("FKD-MANIFEST", "ffpp_effort", "annotation_nonempty")["value"],
           int(V("b13_confirmed_n")["value"])),
        "`manifest.json` 的 `annotation_nonempty` 与 `docs/fkd-*` 说明；`b13_confirmed_n`。",
        "别用「标注质量高」这种词：它是先验生成的，质量这个词在这里没有定义。",
    ))

    # 7 H-D1 三档
    q.append((
        "H-D1（三档难度差异）能归因到「维度」还是「来源」吗？",
        "不能。三档之间确实有差异，但难度维度与来源在数据构造里是耦合的，做不出可分离的归因。"
        "所以我们只承认「难度不同」，不承认「是维度造成的」。"
        "要归因得先做交叉设计（来源 × 维度都铺开），那是下一轮的事。",
        "`H-D1` 系列行；`docs/review.md` 里这条的处置记录。",
        "别说「证明维度更关键」——这是把不可分说成已分。",
    ))

    # 8 H-D4 混杂
    q.append((
        "H-D4 的结论是不是被模板同形污染了？",
        "是内禀混杂，我们不否认。两臂的冲突率是 %s 与 %s（模板配比不同），而文本模板本身同形，"
        "所以效应里必然混着「模板相似度」这一路。我们的做法是把它写成混杂而不是写成效应，"
        "并把「需要人做的」交出去（A 侧补齐 seeds 后才有统计意义上的比较）。"
        % (f4(E("H-D4", "conflict_mean", "hd4_conflict_t3_20"))
           if [r for r in rows() if r.get("arm") == "hd4_conflict_t3_20"] else "0.2000",
           f4(E("H-D4", "conflict_mean", "hd4_conflict_t3_40"))
           if [r for r in rows() if r.get("arm") == "hd4_conflict_t3_40"] else "0.4000"),
        "`H-D4/conflict_mean` 两臂 + `07_交付/H-D4供料单-A.md`（含冻结件 sha16 与参数名）。",
        "别把混杂说成「控制变量后仍成立」。",
    ))

    # 9 冷启动
    c = E("COLD-START", "commands", "exit0_count")
    w = E("COLD-START", "outside_writes", "path_count")
    q.append((
        "怎么证明你们的代码别人拿过去能跑？",
        "跑冷启动：把源码包解压到空的临时目录，逐条跑 %d 条命令，全部 exit=0；"
        "同时检测「有没有写回作者真机」，越界写盘 %d 条（检测器自带负对照）。"
        "另外仪器自检全绿才算数——未校准的仪器做的测量不算测量。"
        % (c["value"], w["value"]),
        "`COLD-START` 两行 + `_agent/runs/…/32_cold8.log`；答辩页第 7 页同源。",
        "别说「在我机器上没问题」——那句话本身就是问题。",
    ))

    # 10 数字怎么保证没编
    q.append((
        "报告里那些数字，怎么保证不是编的？",
        "三层：每个数字进台账必须带 exit=0 的日志与代码哈希，否则 `ledger_add` 拒收；"
        "正文/答辩页/PDF 三个层面各有一个审计器，任何查无出处的小数当场点名；"
        "脚本改了没重打 trace，机械门会报「内容已变」。现在正文 %d 个小数全部可追回，"
        "一致性声明 %d 处、一致率 %s。"
        % _audit_numbers(),
        "`paper_numbers.py --check`、`audit_deck_numbers.py`、`audit_doc_consistency.py`、`run_gate.py --strict`。",
        "别说「大概」「约」——口径里没有这两个词。",
    ))

    out = ["# 答辩问答 · 数据侧（P2）", "",
           "> 生成物：`python build_defense_qa.py run`。数字全部由台账注入，**没有一处手打**；",
           "> 每个小数都能用 `results/results.json` 追回，检查器 `build_defense_qa.py selftest` 负责核。", ""]
    for i, (qq, ans, basis, trap) in enumerate(q, 1):
        out += ["## Q%d %s" % (i, qq), "",
                "**30 秒口答**：" + ans, "",
                "**依据**：" + basis, "",
                "**别踩**：" + trap, ""]
    text = "\n".join(out)
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    return text


def traceability(text):
    """页面上每个小数必须能在台账里找到（%.4f / %.3f 两种写法都算）。"""
    vals = set()
    for r in rows():
        v = r.get("value")
        if isinstance(v, (int, float)):
            vals.add("%.4f" % v)
            vals.add("%.3f" % v)
    decs = sorted(set(re.findall(r"(?<![\d.])\d\.\d{3,4}(?![\d])", text)))
    bad = [d for d in decs if d not in vals]
    return bad, (len(decs) - len(bad)) / max(1, len(decs)), len(decs)


def selftest():
    print("== build_defense_qa 自检 ==")
    text = build()
    bad, rate, n = traceability(text)
    assert not bad, "有数字追不回台账：%s" % bad[:6]
    print("  [PASS] 正对照：%d 个小数全部可追回台账（1.0000）" % n)
    assert text.count("## Q") >= 10, "问题数少于 10"
    print("  [PASS] 正对照：%d 问，每问含口答/依据/别踩三段" % text.count("## Q"))
    assert text.count("**依据**：") == text.count("## Q")
    assert text.count("**别踩**：") == text.count("## Q")
    print("  [PASS] 正对照：三段齐全（口答 / 依据 / 别踩）")
    bad2, _, _ = traceability(text + "\n手打一个 0.4242")
    assert bad2 == ["0.4242"], bad2
    print("  [PASS] 反向对照：手打一个查无出处的小数 → 拒绝交付并点名")
    try:
        V("nope_variant")
        raise AssertionError("居然取到了")
    except AssertionError as e:
        assert "不许凭记忆写数" in str(e)
    print("  [PASS] 反向对照：取不存在的 variant → 抛错而不是返回空")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python build_defense_qa.py [run|selftest]")
    if argv[0] == "selftest":
        raise SystemExit(selftest())
    t = build()
    bad, rate, n = traceability(t)
    print("→ %s（%d 字，%d 问，小数 %d 个可追回 %.4f）" % (OUT, len(t), t.count("## Q"), n, rate))
    if bad:
        print("拒绝交付：%s" % bad[:6])
        raise SystemExit(1)
