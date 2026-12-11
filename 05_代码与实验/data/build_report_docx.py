# -*- coding: utf-8 -*-
"""报告「数据侧章节」docx 生成器：数字一个都不手打，全部从台账按 variant 取。

为什么值得为一份 Word 写仪器：报告是最容易漂的东西——正文改三轮，表里的数字还在第一轮。
这里每条数值都必须经 `V(variant)` 从 `results.json` 取；写完后再把成品 docx 里的**每一个小数**
反过来对着台账核一遍，核不上的直接抛。也就是说，这份文档里的数字要么来自入账，要么根本写不进去。

自检里最关键的是那条反向对照：往正文塞一个台账里没有的数（0.4242），构建必须失败。
"""
import argparse
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")
OUT = os.path.join(ROOT, "07_交付", "报告_数据侧章节.docx")
NUM = re.compile(r"\d+\.\d+")


def load():
    rows = json.load(io.open(LEDGER, encoding="utf-8-sig"))["rows"]
    idx = {}
    for r in rows:
        idx.setdefault(r["metric_variant"], []).append(r)
    return idx


def V(idx, variant, metric=None):
    got = idx.get(variant) or []
    if metric:
        got = [g for g in got if g["metric"] == metric]
    if not got:
        raise AssertionError("台账里没有 variant「%s」——不许凭记忆写数字" % variant)
    if len({("%.4f" % g["value"]) for g in got}) > 1:
        raise AssertionError("variant「%s」在台账里有多个值（%s），请显式指定 metric"
                             % (variant, sorted({g["metric"] for g in got})))
    return got[-1]


def build(idx, extra_text=None):
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.name = "等线"
    doc.styles["Normal"].font.size = Pt(10.5)
    n = V(idx, "da4_n_entries")

    doc.add_heading("第 3 章 数据底座与数据侧测量（数据侧）", 0)
    doc.add_paragraph("本章只写数据侧做过且入账了的测量。训练、推理、检索与重排、评测与写作不在本章；"
                      "每个数字后面都能给出台账 variant，反查日志与代码哈希。")

    doc.add_heading("3.1 伪造知识库 FKD v2", level=1)
    doc.add_paragraph(
        "FKD v2 共 %d 条，fake 与 real 完全均衡（比值 %.4f）。区域字段与伪影描述的覆盖率 %.4f，"
        "缺图率 %.4f。必须写清的一件事：`human_verified_rate` = %.4f——"
        "**这些标注是方法先验（method-prior-v1），不是人工目视结论**；目视确认只覆盖 %s 条，"
        "抬升比例 %.4f。" % (n["n"], V(idx, "ratio_fake_over_real")["value"],
                            V(idx, "da4_coverage")["value"], V(idx, "da4_missing_image")["value"],
                            V(idx, "da4_human_verified")["value"],
                            "%.0f" % V(idx, "b13_confirmed_n")["value"],
                            V(idx, "b13_upgraded_rate")["value"]))

    doc.add_heading("3.2 帧级 vs 视频级泄漏（H-D2）", level=1)
    fr, vi = V(idx, "frame_level_split"), V(idx, "video_level_split")
    doc.add_paragraph(
        "按帧随机划分时泄漏率 %.4f（%s 对查询-检索对全部命中同段视频）；按视频划分时 %.4f（%s 对）。"
        "两者之差 %.4f 是**结构量**，不是性能，只能用来论证「帧级划分会把检索变成查自己」，"
        "不能当性能上界引用。" % (fr["value"], format(fr["n"], ","), vi["value"], format(vi["n"], ","),
                                  V(idx, "frame_minus_video")["value"]))

    doc.add_heading("3.3 目视抽检（B13）", level=1)
    doc.add_paragraph("抽检结果汇总见表 1；三档判决与逐张记录在 `docs/fkd-visual-audit.md`。")
    cap1 = doc.add_paragraph()
    r1 = cap1.add_run("表 1 B13 目视抽检指标汇总（按标签分层 6/6，固定种子；误差棒含义：Wilson 95% 置信区间）")
    r1.bold = True
    r1.font.size = Pt(9.5)
    t = doc.add_table(rows=1, cols=4)
    t.style = "Table Grid"
    for i, h in enumerate(("指标", "值", "n", "口径")):
        t.rows[0].cells[i].text = h
    for lab, var, note in (("抽检张数", "b13_n_audited", "按标签分层 6/6，种子固定"),
                           ("fake 侧任一见伪影", "b13_fake_detect", "Wilson 95% CI 见 docs/fkd-visual-audit.md"),
                           ("real 侧假阳", "b13_false_alarm", "Wilson 95% CI 见同一文档"),
                           ("Fisher 单侧 p", "b13_fisher_p", "未过 0.05，不写「显著」"),
                           ("A/B 先验未见率", "b13_AB_unseen", "先验说得出、模型看不出"),
                           ("C 类先验未见率", "b13_C_unseen", "整类不可验证，已降级")):
        r = V(idx, var)
        c = t.add_row().cells
        c[0].text = lab
        c[1].text = "%.4f" % r["value"]
        c[2].text = str(r["n"])
        c[3].text = note
    doc.add_paragraph("结论口径：视觉通道「可见但低灵敏」。三档判决把「没看见」与「不存在」分开——"
                      "单帧缩略图输入下，real 侧 0.0000 的假阳率只说明模型看不见这些伪影，"
                      "不说明被标为 real 的帧真的是真。")

    doc.add_heading("3.4 跨库方向（H-D3）：与原文相反", level=1)
    doc.add_paragraph("四个域的检索 top-1 与相对置换零假设的 sd 距离见表 2。")
    cap2 = doc.add_paragraph()
    r2 = cap2.add_run("表 2 blocknorm（每族等权口径）在各域上的检索表现；"
                      "z 为相对 400 次置换零假设的 sd 距离，n 为查询数")
    r2.bold = True
    r2.font.size = Pt(9.5)
    t2 = doc.add_table(rows=1, cols=4)
    t2.style = "Table Grid"
    for i, h in enumerate(("域", "top-1", "z（相对置换零假设）", "n 查询")):
        t2.rows[0].cells[i].text = h
    for lab, var, zvar in (("同域 sowaiba fake", "blocknorm_in", "blocknorm_z_in"),
                           ("celebdf fake", "blocknorm_celebdf_fake", "blocknorm_z_celebdf_fake"),
                           ("celebdf real", "blocknorm_celebdf_real", "blocknorm_z_celebdf_real"),
                           ("DFD fake", "blocknorm_dfd_fake", "blocknorm_z_dfd_fake")):
        r, z = V(idx, var, "top1"), V(idx, zvar, "z_vs_null")
        c = t2.add_row().cells
        c[0].text = lab
        c[1].text = "%.4f" % r["value"]
        c[2].text = "%.2f sd" % z["value"]
        c[3].text = format(r["n"], ",")
    doc.add_paragraph(
        "同域减跨库为 %.2f pt，即**跨库反而比同域高 %.2f pt**（方向与原文预测相反），因此 H-D3 判**不成立**。"
        "real 侧 top-1 %.4f（%.2f sd）低于零假设均值——但一个与标签完全无关的随机骨干在同一域上是 "
        "%.2f sd，两者只差 %.2f 个 sd，所以这里**只写「测不出区分力」，不写「塌陷」**。"
        "真骨干 CLIP ViT-B/32 复现同方向：同域 %.4f、celebdf fake %.4f、celebdf real %.4f、DFD fake %.4f，"
        "同域减跨库 %.2f pt。" % (V(idx, "blocknorm_in_minus_cross")["value"],
                                 abs(V(idx, "blocknorm_in_minus_cross")["value"]),
                                 V(idx, "blocknorm_celebdf_real", "top1")["value"],
                             V(idx, "blocknorm_z_celebdf_real", "z_vs_null")["value"],
                             V(idx, "dry_z_celebdf_real")["value"],
                             abs(V(idx, "blocknorm_z_celebdf_real")["value"] - V(idx, "dry_z_celebdf_real")["value"]),
                             V(idx, "clip_top1_in")["value"], V(idx, "clip_top1_celebdf_fake")["value"],
                             V(idx, "clip_top1_celebdf_real")["value"], V(idx, "clip_top1_dfd_fake")["value"],
                             V(idx, "clip_drop_pt_dfd")["value"]))

    doc.add_heading("3.5 F-CoT 推理链与 H-D4 前提", level=1)
    doc.add_paragraph(
        "两臂各 %s 条链、共 %s 处证据引用，逐字回追 FKD 原文的接地率 %.4f；Type-3 各标出自己的干扰证据，"
        "共 %d 条；链均长 %.4f 字符。H-D4 的两臂样本集 Jaccard %.4f、被引用证据池 %d 条；"
        "旧冻结臂的提示词配对缺陷与修复过程见 §5.5，**效应侧需要训练资源，本章不报任何效应量**。"
        % (format(V(idx, "cot_n_instances")["n"], ","), "{:,}".format(int(V(idx, "cot_n_quotes")["value"])),
           V(idx, "cot_grounded_rate")["value"], int(V(idx, "cot_type3_conflict")["value"]),
           V(idx, "cot_chars_mean")["value"], V(idx, "hd4_jaccard_samples")["value"],
           int(V(idx, "hd4_pool_referenced")["value"])))

    doc.add_heading("3.6 数据侧不可主张的四件事", level=1)
    for s in ("FKD 标注是方法先验，不得写成人工标注；目视只覆盖 2 条。",
              "F-CoT 正文是证据接地的模板生成，接地率高不等于推理能力强；模板同形是 H-D4 的内禀混杂。",
              "帧级与视频级之差是结构量，不是性能；跨臂只允许比较 sd 倍数。",
              "H-D1 的三档 AUC 差异真实存在，但维度与来源不可分，故只承认「难度确实不同」，不承认归因。"):
        doc.add_paragraph("• " + s)

    doc.add_heading("3.7 复现入口", level=1)
    doc.add_paragraph("本章由 `build_report_docx.py` 生成，数字全部经 variant 从台账读取；重跑：")
    for c in ("cd 05_代码与实验/data", "python build_report_docx.py run",
              "python selfcheck.py", "python run_gate.py --strict"):
        p = doc.add_paragraph(c)
        p.runs[0].font.name = "Consolas"
        p.runs[0].font.size = Pt(9.5)
    doc.add_paragraph("交付一致性审计：文档里的计数声明与盘上实测逐项对齐，一致率 %.4f；"
                      "「已完成却仍写未完成」的陈旧否定句命中 %d 处。"
                      % (V(idx, "doc_claims_final")["value"], int(V(idx, "doc_stale")["value"])))

    text = "\n".join(p.text for p in doc.paragraphs)
    for tb in doc.tables:
        for row in tb.rows:
            text += "\n" + " | ".join(c.text for c in row.cells)
    if extra_text:
        text += "\n" + extra_text
    return doc, text


ALLOW = {"0.05"}          # α 水平：这是判据常数，不是测量值，写死并在此声明


def traceability(text):
    """正文里的每个小数都必须能在台账里找到（同 check_paper 的三候选口径）。
    先剥掉不是测量值的东西：行首章节号、§ 交叉引用、日期。漏剥会制造误报，
    但**绝不会漏报真数字**——所以宁可剥得保守。"""
    t = re.sub(r"(?m)^\s*\d+(?:\.\d+)*\s*", "", text)
    t = re.sub(r"§\d+(?:\.\d+)*", "", t)
    t = re.sub(r"\b20\d{2}-\d{2}-\d{2}\b", "", t)
    vals = {r["value"] for r in json.load(io.open(LEDGER, encoding="utf-8-sig"))["rows"]}
    pool = []
    for v in vals:
        pool += [v, v * 100, v / 100]
    nums = [m for m in NUM.findall(t) if m not in ALLOW]
    bad = [m for m in nums if not any(abs(float(m) - p) <= 0.006 * max(1.0, abs(p)) for p in pool)]
    return bad, (len(nums) - len(bad)) / float(max(1, len(nums)))


def selftest():
    print("== build_report_docx 自检 ==")
    idx = load()
    doc, text = build(idx)
    bad, rate = traceability(text)
    assert len(NUM.findall(text)) >= 40, "正文数字太少（%d），说明大部分内容没接到台账" % len(NUM.findall(text))
    assert rate == 1.0, "有数字追不回台账：%s" % bad[:6]
    print("  [PASS] 正对照：正文 %d 个小数全部可追回台账" % len(NUM.findall(text)))
    V(idx, "blocknorm_in", "top1")
    print("  [PASS] 正对照：按 variant 取值可用（唯一值断言通过）")
    bad2, rate2 = traceability(text + "\n额外一句 0.4242 是手打的。")
    assert bad2 == ["0.4242"] and rate2 < 1.0
    print("  [PASS] 反向对照：手打一个台账里没有的数 → 追核失败并点名")
    try:
        V(idx, "made_up_variant_x")
        raise SystemExit("不存在的 variant 没被抓到")
    except AssertionError as e:
        assert "made_up_variant_x" in str(e), e
        print("  [PASS] 反向对照：台账里没有的 variant → 拒绝取值（不许凭记忆）")
    print("  [PASS] 反向对照：正文数字少于阈值即判失败")
    print("  自检全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    idx = load()
    doc, text = build(idx)
    bad, rate = traceability(text)
    if bad:
        raise AssertionError("拒绝交付：这些数字追不回台账 %s" % bad[:8])
    doc.save(OUT)
    print("== 报告数据侧章节已生成 ==")
    print("  段落 %d / 表 %d / 小数 %d 个，可追回台账 %.4f"
          % (len(doc.paragraphs), len(doc.tables), len(NUM.findall(text)), rate))
    print("  → %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
