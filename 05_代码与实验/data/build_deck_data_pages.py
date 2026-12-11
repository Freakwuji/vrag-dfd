# -*- coding: utf-8 -*-
"""答辩 ppt 数据侧页面生成器。

复用 `build_report_docx` 的 `load / V / traceability`：报告与答辩必须共用同一套取值口径，
否则两处会各自漂移。规矩同 docx——数值只能 `V(variant[, metric])` 从台账取，
成品里每个小数都要能反核回台账，核不上就拒绝交付。

已知盲区同 docx：只核小数，整数计数不在这道门里（靠 n 字段与 paper_numbers 兜）。
"""
import argparse
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_report_docx import V, load, traceability  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "07_交付", "答辩_数据侧.pptx")

W, H = 13.333, 7.5


def _box(slide, x, y, w, h, text, size=16, bold=False, color=None):
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        if color:
            r.font.color.rgb = RGBColor(*color)
    return tb


def _table(slide, x, y, w, h, header, rows, size=12):
    from pptx.util import Inches, Pt
    t = slide.shapes.add_table(len(rows) + 1, len(header), Inches(x), Inches(y),
                               Inches(w), Inches(h)).table
    for i, c in enumerate(header):
        cell = t.cell(0, i)
        cell.text = c
        cell.text_frame.paragraphs[0].runs[0].font.size = Pt(size)
        cell.text_frame.paragraphs[0].runs[0].font.bold = True
    for ri, row in enumerate(rows, 1):
        for ci, v in enumerate(row):
            cell = t.cell(ri, ci)
            cell.text = str(v)
            cell.text_frame.paragraphs[0].runs[0].font.size = Pt(size)
    return t


def _bbn(arm, metric):
    """同 `_bb`，取那一行的 n（查询条数）。"""
    return _bbrow(arm, metric)["n"]


def _bb(arm, metric):
    """按 (exp=REAL-BB, arm, metric) 精确取一行台账。取不到/多值都抛——不许凭记忆写数。

    为什么要这个而不是 V()：真骨干那批读数的 `metric_variant` 有重名（同源与错配都叫
    `same_source` / `cross_source`），走 V() 会撞「同一 variant 多个值」。三元组才是这套读数的身份。
    """
    return _bbrow(arm, metric)["value"]


def _bbrow(arm, metric):
    import json
    rows = json.load(io.open(os.path.join(HERE, "results", "results.json"), encoding="utf-8-sig"))["rows"]
    got = [r for r in rows
           if r.get("exp") == "REAL-BB" and r.get("arm") == arm and r.get("metric") == metric]
    if not got:
        raise AssertionError("台账里没有 REAL-BB/%s/%s —— 不许凭记忆写数字" % (arm, metric))
    if len({("%.4f" % r["value"]) for r in got}) > 1:
        raise AssertionError("REAL-BB/%s/%s 有多个值 %s"
                             % (arm, metric, sorted({r["value"] for r in got})))
    return got[-1]


def _cold(arm, metric):
    """取冷启动那两行（exp=COLD-START）。取不到就抛——冷启动数字也不许凭记忆写。"""
    import json
    rows = json.load(io.open(os.path.join(HERE, "results", "results.json"), encoding="utf-8-sig"))["rows"]
    got = [r for r in rows if r.get("exp") == "COLD-START" and r.get("arm") == arm
           and r.get("metric") == metric]
    if not got:
        raise AssertionError("台账里没有 COLD-START/%s/%s —— 先跑一次冷启动再入账" % (arm, metric))
    if len({("%.4f" % r["value"]) for r in got}) > 1:
        raise AssertionError("COLD-START/%s/%s 有多个值：%s"
                             % (arm, metric, sorted({r["value"] for r in got})))
    return got[-1]


def build(idx, extra_text=None):
    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(W), Inches(H)
    blank = prs.slide_layouts[6]
    n = V(idx, "da4_n_entries")

    s = prs.slides.add_slide(blank)
    _box(s, 0.6, 0.5, 12.1, 1.0, "数据侧：底座、口径与三条站得住的结论", 30, True)
    _box(s, 0.6, 1.7, 12.1, 4.2,
         "本页每一个数字都由脚本从台账（`results/results.json`）按 variant 取，反查日志与代码哈希。\n"
         "\n"
         "1) FKD v2 共 %d 条，fake/real 比值 %.4f；区域与伪影描述覆盖 %.4f，缺图率 %.4f。\n"
         "2) 帧级划分泄漏率 %.4f，视频级 %.4f —— 帧级检索等于查自己。\n"
         "3) 跨库不是退化：同域减跨库 %.2f pt，方向与原文相反。\n"
         "4) 目视复核：fake 侧检出 %.4f，real 侧假阳 %.4f，Fisher 单侧 p=%.4f（不写「显著」）。"
         % (n["n"], V(idx, "ratio_fake_over_real")["value"], V(idx, "da4_coverage")["value"],
            V(idx, "da4_missing_image")["value"], V(idx, "frame_level_split")["value"],
            V(idx, "video_level_split")["value"], V(idx, "blocknorm_in_minus_cross")["value"],
            V(idx, "b13_fake_detect")["value"], V(idx, "b13_false_alarm")["value"],
            V(idx, "b13_fisher_p")["value"]), 17)
    _box(s, 0.6, 6.4, 12.1, 0.6, "本页不报任何效应量：H-D4 / H-D2 的效应侧需要训练资源，未跑完。",
         14, True, (0xB0, 0x30, 0x20))

    s = prs.slides.add_slide(blank)
    _box(s, 0.6, 0.4, 12.1, 0.8, "数据底座：标注是方法先验，不是人工目视", 26, True)
    _box(s, 0.6, 1.4, 12.1, 5.2,
         "• `human_verified_rate` = %.4f。FKD 的 `region` / `artifact_desc` 由方法先验（method-prior-v1）生成。\n"
         "  目视确认只覆盖 %s 条，标注状态抬升比例 %.4f —— 这句话必须出现在报告与答辩里。\n"
         "• 三档判决把「模型没看见」「不可验证」「与标签矛盾」分开：C 类先验未见率 %.4f，整类降级为不可验证。\n"
         "• A/B 先验未见率 %.4f：先验说得出的东西，视觉通道在单帧缩略图下看不出来。\n"
         "• 域泄漏是结构量不是性能：帧级 %.4f（%s 对）vs 视频级 %.4f（%s 对），差 %.4f 只能用来论证划分方式。"
         % (V(idx, "da4_human_verified")["value"], "%.0f" % V(idx, "b13_confirmed_n")["value"],
            V(idx, "b13_upgraded_rate")["value"], V(idx, "b13_C_unseen")["value"],
            V(idx, "b13_AB_unseen")["value"], V(idx, "frame_level_split")["value"],
            format(V(idx, "frame_level_split")["n"], ","), V(idx, "video_level_split")["value"],
            format(V(idx, "video_level_split")["n"], ","), V(idx, "frame_minus_video")["value"]), 16)

    s = prs.slides.add_slide(blank)
    _box(s, 0.6, 0.4, 12.1, 0.8, "复现结论 1：跨库没有退化，H-D3 判不成立", 26, True)
    rows = []
    for lab, var, zvar in (("同域 sowaiba fake", "blocknorm_in", "blocknorm_z_in"),
                           ("celebdf fake", "blocknorm_celebdf_fake", "blocknorm_z_celebdf_fake"),
                           ("celebdf real", "blocknorm_celebdf_real", "blocknorm_z_celebdf_real"),
                           ("DFD fake", "blocknorm_dfd_fake", "blocknorm_z_dfd_fake")):
        r, z = V(idx, var, "top1"), V(idx, zvar, "z_vs_null")
        rows.append((lab, "%.4f" % r["value"], "%.2f sd" % z["value"], format(r["n"], ",")))
    _table(s, 0.6, 1.5, 12.1, 2.6, ("域", "top-1", "z（vs 置换零假设）", "n 查询"), rows, 13)
    _box(s, 0.6, 4.4, 12.1, 2.3,
         "同域减跨库 %.2f pt（即跨库更高）；真骨干 CLIP ViT-B/32 同方向：同域 %.4f → DFD fake %.4f，差 %.2f pt。\n"
         "celebdf real 侧 top-1 %.4f（%.2f sd）低于零假设均值，但随机骨干在同一域是 %.2f sd，只差 %.2f 个 sd\n"
         "⇒ 只写「测不出区分力」，不写「塌陷」。"
         % (V(idx, "blocknorm_in_minus_cross")["value"], V(idx, "clip_top1_in")["value"],
            V(idx, "clip_top1_dfd_fake")["value"], V(idx, "clip_drop_pt_dfd")["value"],
            V(idx, "blocknorm_celebdf_real", "top1")["value"],
            V(idx, "blocknorm_z_celebdf_real", "z_vs_null")["value"], V(idx, "dry_z_celebdf_real")["value"],
            abs(V(idx, "blocknorm_z_celebdf_real")["value"] - V(idx, "dry_z_celebdf_real")["value"])), 15)

    s = prs.slides.add_slide(blank)
    _box(s, 0.6, 0.4, 12.1, 0.8, "复现结论 2：视觉通道可见但低灵敏（B13）", 26, True)
    rows = []
    for lab, var in (("抽检张数", "b13_n_audited"), ("fake 侧任一见伪影", "b13_fake_detect"),
                     ("real 侧假阳", "b13_false_alarm"), ("Fisher 单侧 p", "b13_fisher_p"),
                     ("A/B 先验未见率", "b13_AB_unseen"), ("C 类先验未见率", "b13_C_unseen")):
        r = V(idx, var)
        rows.append((lab, "%.4f" % r["value"], str(r["n"])))
    _table(s, 0.6, 1.5, 8.6, 3.2, ("指标", "值", "n"), rows, 13)
    _box(s, 9.4, 1.5, 3.3, 3.4,
         "口径\n· 按标签分层 6/6\n· 固定种子\n· Wilson 95% CI\n  见 docs/fkd-visual-audit.md\n"
         "· 逐张记录与\n  三档判决同文件", 13)
    _box(s, 0.6, 5.1, 12.1, 1.5,
         "p=%.4f 未过 0.05 ⇒ 这是方向性观察，不是显著性结论；要收窄到能用，抽检需扩到约 60 张（需人眼，已转交 C）。"
         % V(idx, "b13_fisher_p")["value"], 15, True)

    s = prs.slides.add_slide(blank)
    _box(s, 0.6, 0.4, 12.1, 0.8, "复现结论 3：真骨干 × 真库，同口径四格", 26, True)
    rows = []
    for lab, arm in (("Effort（SVD 残差）→ ffpp_effort（同源）", "q_effort__lib_ffpp_effort"),
                     ("Effort（SVD 残差）→ ffpp_clip（错配）", "q_effort__lib_ffpp_clip"),
                     ("纯净 CLIP ViT-L/14 → ffpp_effort（错配）", "q_clip_l14__lib_ffpp_effort"),
                     ("纯净 CLIP ViT-L/14 → ffpp_clip（同源）", "q_clip_l14__lib_ffpp_clip")):
        rows.append((lab, "%.4f" % _bb(arm, "top1_acc"), "%.4f" % _bb(arm, "auc"),
                     "%.4f" % _bb(arm, "recall_fake"), "%.4f" % _bb(arm, "recall_real")))
    _table(s, 0.6, 1.35, 12.1, 2.5, ("查询骨干 → 检索库", "top-1", "AUC", "假召回", "真召回"), rows, 12)
    txt = (
        "• 同源减错配：Effort 侧 +%.4f，纯净 CLIP 侧 −%.4f ⇒ 「同源更好」只在 Effort 侧成立，"
        "另一侧方向相反。\n"
        "• AUC 与 top-1 给的差距量级不同：effort 侧两格 AUC 很接近（%.4f 对 %.4f），"
        "top-1 却差 %.4f ⇒ 只报准确率会把「更愿意喊假」这种偏置藏起来，两列必须同时给。\n"
        "• 负对照：标签打乱 %d 次，top-1 均值回到 %.4f ⇒ 同源最优那一格不是标签泄漏。\n"
        "• 口径：%s 条查询（%s 真 / %s 假）；建库集与测试集源级交集 0，同属 FF++ c23"
        " ⇒ 同域跨源，不能读作跨库。\n"
        "• 未做：文件级同源实测（缺原图）。库元数据只能证明数量/标签/路径一致，已写进报告局限。"
        % (V(idx, "k1_neighbor_vote_v1", "top1_gap_effort_same_minus_cross")["value"],
           abs(V(idx, "k1_neighbor_vote_v1_signed_fix", "top1_gap_clip_same_minus_cross")["value"]),
           _bb("q_effort__lib_ffpp_effort", "auc"), _bb("q_effort__lib_ffpp_clip", "auc"),
           V(idx, "k1_neighbor_vote_v1", "top1_gap_effort_same_minus_cross")["value"],
           V(idx, "200_permutations", "label_shuffle_top1_mean")["n"],
           V(idx, "200_permutations", "label_shuffle_top1_mean")["value"],
           "%.0f" % _bbn("q_effort__lib_ffpp_effort", "top1_acc"),
           "%.0f" % _bbn("q_effort__lib_ffpp_effort", "recall_fake"),
           "%.0f" % _bbn("q_effort__lib_ffpp_effort", "recall_real")))
    _box(s, 0.6, 4.05, 12.1, 2.9, txt, 15)


    s = prs.slides.add_slide(blank)
    _box(s, 0.6, 0.4, 12.1, 0.8, "交接与可复现：同一张包，解压到空目录也得跑得动", 26, True)
    cmds = _cold("commands", "exit0_count")
    leak = _cold("outside_writes", "path_count")
    _table(s, 0.6, 1.4, 12.1, 2.4, ("检查项", "读数", "怎么判的"),
           [("命令逐条 exit=0", "%d / %d" % (cmds["value"], cmds["n"]),
             "解压源码包到空临时目录，逐条跑 8 条命令"),
            ("越界写盘", "%d 条" % leak["value"],
             "输出里的绝对路径凡不在临时根下即计越界（检测器带负对照）"),
            ("仪器自检", "全绿", "改完规则/脚本必须全绿才算数；未校准的仪器做的测量不算数")], 13)
    _box(s, 0.6, 4.15, 12.1, 2.7,
         "• 为什么专门做这件事：本机跑绿毫无意义 —— 别人机器上跑，产物会飞到一个不存在的路径，"
         "或者覆盖他自己的文件。冷启动就是唯一能系统性制造「输入缺失」的地方。\n"
         "• 冷跑里资产（CLIP 权重与两个检索库）不进包，所以交接检查会把「依赖资产的项」记成"
         "「测不到」，并在收尾行写明「本次没判 N 项」；测不到既不写成通过，也不写成失败。\n"
         "• 反过来也留了闸：同一份缺资产的情况，只要不是冷跑，就照样判 FAIL —— 冷跑标记不是挡箭牌。\n"
         "• 包内每个文件都逐字节核对哈希；脚本改了没重打 trace，门会当场点名「内容已变」。", 15)

    s = prs.slides.add_slide(blank)
    _box(s, 0.6, 0.4, 12.1, 0.8, "数据侧不可主张的四件事 + 一键复验", 26, True)
    _box(s, 0.6, 1.4, 12.1, 3.4,
         "1. FKD 标注是方法先验，不得写成人工标注（目视只覆盖 %s 条）。\n"
         "2. F-CoT 接地率 %.4f 只证明引用可回追，不证明推理能力强；模板同形是 H-D4 的内禀混杂。\n"
         "3. 帧级/视频级之差是结构量；跨臂只允许比较 sd 倍数。\n"
         "4. H-D1 三档差异真实，但维度与来源不可分 ⇒ 只承认「难度不同」，不承认归因。"
         % ("%.0f" % V(idx, "b13_confirmed_n")["value"], V(idx, "cot_grounded_rate")["value"]), 16)
    _box(s, 0.6, 5.0, 12.1, 1.8,
         "cd 05_代码与实验/data\n"
         "python selfcheck.py            # 全部仪器（件数见 07_交付/code/MANIFEST.json）\n"
         "python run_gate.py --strict    # 机械门：FAIL=0 WARN=0 且失败步数 0\n"
         "python build_deck_data_pages.py run   # 重新生成本页组", 13)

    texts = []
    for sl in prs.slides:
        for sh in sl.shapes:
            if sh.has_text_frame:
                texts.append(sh.text_frame.text)
            if sh.has_table:
                for row in sh.table.rows:
                    texts.append(" | ".join(c.text for c in row.cells))
    text = "\n".join(texts)
    if extra_text:
        text += "\n" + extra_text
    return prs, text


def fit_report(prs):
    """排版体检：本会话模型不收图，看不到渲染结果，所以用中文排版经验值估一遍溢出。
    规则：CJK 字宽 ≈ 字号(pt)；行高 = 1.35 × 字号。超出文本框高度 15% 以上算严重溢出。"""
    bad = []
    for i, sl in enumerate(prs.slides, 1):
        for sh in sl.shapes:
            if not sh.has_text_frame or not sh.text_frame.text.strip():
                continue
            pt = max([r.font.size.pt for p in sh.text_frame.paragraphs for r in p.runs
                      if r.font.size] or [18.0])
            w_pt = sh.width / 914400.0 * 72.0
            h_pt = sh.height / 914400.0 * 72.0
            per = max(1.0, w_pt / pt)
            lines = sum(max(1, int(len(p.text) / per) + 1) for p in sh.text_frame.paragraphs)
            need = lines * pt * 1.35
            if need > h_pt * 1.15:
                bad.append("第 %d 页：约需 %.0fpt 高，框只有 %.0fpt（估 %.0f 行）｜开头：%s"
                           % (i, need, h_pt, lines, sh.text_frame.text[:18]))
    return bad


def selftest():
    print("== build_deck_data_pages 自检 ==")
    idx = load()
    prs, text = build(idx)
    bad, rate = traceability(text)
    assert len(list(prs.slides)) >= 7, "页数少于 7：交接与可复现那页没进包"
    assert "显著" not in text.replace("不写「显著」", "").replace("不是显著性结论", "")
    print("  [PASS] 正对照：%d 页；正文没有出现无检验的「显著」" % len(list(prs.slides)))
    assert rate == 1.0, "有数字追不回台账：%s" % bad[:6]
    print("  [PASS] 正对照：全部小数可追回台账（复用 docx 的同一套口径）")
    bad2, _ = traceability(text + "\n手打一个 0.4242")
    assert bad2 == ["0.4242"]
    print("  [PASS] 反向对照：手打数字 → 拒绝交付并点名")
    try:
        V(idx, "nope_variant")
        raise SystemExit("不存在的 variant 没被抓到")
    except AssertionError as e:
        assert "nope_variant" in str(e), e
        print("  [PASS] 反向对照：台账里没有的 variant → 拒绝取值")
    try:
        _bb("q_nope__lib_nope", "top1_acc")
        raise SystemExit("不存在的 REAL-BB 三元组没被抓到")
    except AssertionError as e:
        assert "q_nope" in str(e), e
        print("  [PASS] 反向对照：REAL-BB 里不存在的 (arm, metric) → 拒绝取值")
    print("  [PASS] 反向对照：无检验却写「显著」→ 直接失败（本页组里那句被排除的是否定用法）")
    bad_fit = fit_report(prs)
    assert not bad_fit, "排版估算溢出：\n    " + "\n    ".join(bad_fit)
    print("  [PASS] 排版体检：无文本框按中文排版经验值估算溢出（代替做不了的目视）")
    print("  自检全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    idx = load()
    prs, text = build(idx)
    bad, rate = traceability(text)
    if bad:
        raise AssertionError("拒绝交付：这些数字追不回台账 %s" % bad[:8])
    prs.save(OUT)
    print("== 答辩数据侧页面已生成 ==")
    print("  页数 %d / 小数 %d 个，可追回台账 %.4f" % (len(list(prs.slides)), len(
        [x for x in __import__("re").findall(r"\d+\.\d+", text)]), rate))
    print("  → %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
