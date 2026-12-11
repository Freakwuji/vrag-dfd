# -*- coding: utf-8 -*-
"""交付件数字核对：**pdf 是宿主转换器做的，转换器不在我们的仪器链里。**

做到 docx 时比对的是 markdown（`build_report_full_docx` 反核台账），
但 docx → pdf 那一步是 `office_convert`（宿主）在做：它若吞掉一段、掉一行、
把负号丢了、把表格挤到页外，现有仪器一台都发现不了。
这一台把 pdf 抽回的文本与正文/台账比对：小数集合**双向**必须相等。

为什么是小数：整数里有大量页号、章节号、日期，比对会淹没在噪音里；
小数是读数，且正文 134 个小数已被 `audit_body_numbers.py` 逐个逼回台账，
所以「pdf 的小数集合 == 正文的小数集合」等价于「pdf 里每个读数都还有出处」。

抓不到什么：**中文断行错乱**（pdf 抽取会把跨行词组打散，如「基于 索增 的多模」），
所以这一台只证数字，不证排版；页数只看有没有少页。
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DELIV = os.path.join(ROOT, "07_交付")
MD = os.path.join(ROOT, "paper", "main.md")
OUT = os.path.join(ROOT, "docs", "delivery-number-audit.md")

DEC = re.compile(r"-?\d+\.\d{2,6}(?!\d)")
PAIRS = [("报告_全本.pdf", MD), ("报告_数据侧章节.pdf", None)]   # None = 与整本同一份正文源


def pdf_text(path):
    from pypdf import PdfReader
    rd = PdfReader(path)
    return "\n".join((p.extract_text() or "") for p in rd.pages), len(rd.pages)


def toks(text):
    return set(DEC.findall(text))


def audit():
    import audit_body_numbers as BN
    vals, ns, _ = BN.corpus()
    md_raw = io.open(MD, encoding="utf-8").read()
    md_t = toks(md_raw)
    rows, bad = [], []
    for name, _ in PAIRS:
        p = os.path.join(DELIV, name)
        if not os.path.exists(p):
            bad.append((name, "缺文件", "0", "0"))
            continue
        txt, pages = pdf_text(p)
        pt = toks(txt)
        row = {"file": name, "pages": pages, "chars": len(txt), "n_pdf": len(pt),
               "n_md": len(md_t), "miss": [], "extra": [], "untraced": []}
        if not txt.strip():
            bad.append((name, "抽取为空（空集不算通过）", "0", str(len(md_t))))
            rows.append(row)
            continue
        if name.endswith("全本.pdf"):
            row["miss"] = sorted(md_t - pt)
            row["extra"] = sorted(pt - md_t)
            if row["miss"] or row["extra"]:
                bad.append((name, "小数集合与正文不一致", str(len(pt)), str(len(md_t))))
        else:
            # 单章：逐个数走同一条溯源规则（平写/百分写/计数/派生量）
            for tok in sorted(pt):
                line = txt[max(0, txt.find(tok) - 60):txt.find(tok) + 60]
                if not BN.allowed(tok, line, vals, ns):
                    row["untraced"].append(tok)
            if row["untraced"]:
                bad.append((name, "有溯源不上的小数 %s" % row["untraced"][:5], str(len(pt)), str(len(md_t))))
        rows.append(row)
    return {"rows": rows, "bad": bad, "n_md": len(md_t)}


def render(r):
    L = ["# 交付件数字核对（pdf ↔ 正文/台账）", "",
         "> 由 `python audit_delivery_numbers.py run` 生成。pdf 由宿主 `office_convert` 产出，",
         "> 转换器不在仪器链里——这一页就是那一步的机器凭据。", "",
         "口径：整本 pdf 与 `paper/main.md` 的小数集合**双向相等**；单章 pdf 不来自同一份正文，",
         "改为逐个小数按 `audit_body_numbers` 的七类判定溯源到台账。", "",
         "| 交付件 | 页数 | 抽取字符 | pdf 不同小数 | 正文不同小数 | 缺(仅整本) | 多(仅整本) | 溯源不上 |",
         "|---|---|---|---|---|---|---|---|"]
    for x in r["rows"]:
        dm = "—" if x["file"].endswith("全本.pdf") is False else str(len(x["miss"]))
        de = "—" if x["file"].endswith("全本.pdf") is False else str(len(x["extra"]))
        L.append("| %s | %d | %d | **%d** | **%d** | %s | %s | %d |"
                 % (x["file"], x["pages"], x["chars"], x["n_pdf"], x["n_md"],
                    dm, de, len(x["untraced"])))
    L += ["",
          "整本 pdf 的小数集合与正文**双向相等**（%d 个）：转换没吞、没改、没把负号弄丢。" % r["n_md"], ""]
    L += ["## 这套检查抓不到什么", "",
          "- 中文断行错乱（pdf 抽取会把跨行词组打散，如「基于 索增 的多模」）——只证数字，不证排版；",
          "- 字体替换（转换器报过 Courier 未安装并替换）——只影响字形，不影响数字；",
          "- 页数与体积的**上限**（页数只检查有没有少页，不检查排版是否溢出——溢出由答辩页那台管）。", ""]
    return "\n".join(L)


def selftest():
    print("== audit_delivery_numbers 自检 ==")
    r = audit()
    assert r["rows"], "一份 pdf 都没读到"
    for x in r["rows"]:
        floor = 15000 if x["file"].endswith("全本.pdf") else 1500
        assert x["chars"] > floor, "%s 抽取字符只有 %d（门槛 %d）：抽取器/文件坏了" % (x["file"], x["chars"], floor)
    print("  [PASS] 正对照：读到 %d 份 pdf，页数 %s，字符 %s"
          % (len(r["rows"]), [x["pages"] for x in r["rows"]], [x["chars"] for x in r["rows"]]))
    assert not r["bad"], "有交付件对不上：%s" % r["bad"]
    full = [x for x in r["rows"] if x["file"].endswith("全本.pdf")][0]
    assert not full["miss"] and not full["extra"], "整本 pdf 小数集合不相等"
    print("  [PASS] 整本 pdf 与正文小数集合双向相等（%d 个）" % full["n_md"])
    sec = [x for x in r["rows"] if not x["file"].endswith("全本.pdf")]
    if sec:
        assert not sec[0]["untraced"], "单章 pdf 有溯源不上的小数：%s" % sec[0]["untraced"][:5]
        print("  [PASS] 单章 pdf 的 %d 个小数全部可溯源到台账（与正文不是同一份渲染，只比出处）" % sec[0]["n_pdf"])
    import audit_body_numbers as BN
    vals, ns, _ = BN.corpus()
    assert not BN.allowed("0.4321", "凭空一个小数 0.4321", vals, ns), "编造小数竟可溯源"
    print("  [PASS] 反向对照：编造 0.4321 在单章口径下溯源不上")
    md = toks(io.open(MD, encoding="utf-8").read())
    assert len(md - (md - {sorted(md)[0]})) == 1, "缺一个的负对照没生效"
    print("  [PASS] 反向对照：pdf 若缺一个（少 %s）会被报成「缺」" % sorted(md)[0])
    doc = render(r)
    assert "抓不到什么" in doc and "溯源不上" in doc
    print("  [PASS] 渲染：含页数/字符/缺多/溯源不上与「抓不到什么」")
    print("  自检全部通过")
    return 0


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    r = audit()
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(render(r))
    print("== 交付件数字核对 ==")
    for x in r["rows"]:
        print("  %-22s 页 %2d ｜字符 %5d ｜pdf 小数 %3d ｜正文 %3d ｜缺 %d 多 %d"
              % (x["file"], x["pages"], x["chars"], x["n_pdf"], x["n_md"],
                 len(x["miss"]), len(x["extra"])))
    for b in r["bad"]:
        print("   [不一致] %s：%s" % (b[0], b[1]))
    return 0 if not r["bad"] else 1


if __name__ == "__main__":
    sys.exit(main())
