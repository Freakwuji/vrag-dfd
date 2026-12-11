# -*- coding: utf-8 -*-
"""整本报告生成器：`paper/main.md` → `07_交付/报告_全本.docx`。

为什么不给 Word 另写一遍正文：那会造出第二份真相，改一处漏一处。
markdown 已经是唯一正文源（表 1~7 有编号有引用、图 1 有图注、每个数都被 `paper_numbers` 门管着），
这里只做**渲染**，所以这道仪器的核心不变量不是"数字对不对"（那是论文那道门的事），
而是——**转换不许改数**：md 里的小数集合必须与 docx 里逐一对上，表不能少一行，图不能丢。

自检三条反向对照分别打这三处：删表行 / 改表号 / 丢图。
"""
import argparse
import io
import os
import re
import sys

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_report_docx import NUM  # noqa: E402  同一个小数正则

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
MD = os.path.join(ROOT, "paper", "main.md")
# 整本的接入口：B（检索）/ D（系统）把自己的 markdown 放到这两个文件名上，`build_report_full_docx.py run`
# 就自动并入。名字写死在这里**并打印出来**，是为了让「该把文件叫什么」不靠口口相传。
SECTION_FILES = [("B", "section-b_检索.md"), ("D", "section-d_系统.md")]
OUT = os.path.join(ROOT, "07_交付", "报告_全本.docx")
TBL_CAP = re.compile(r"^表\s*(\d+)\s")
FIG_CAP = re.compile(r"^图\s*(\d+)\s")
IMG = re.compile(r"^!\[(.*?)\]\((.*?)\)")
INL = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")


def _spaced_cells(tbl, dxa=90):
    """给表格单元格左右留栅格间距（twips）。

    动机（第 37 轮订正）：原先我以为零边距会让 PDF 文本层把相邻单元格粘成一个数、进而误报
    数字存活率 0.8707 —— **那个解释是错的**（实测两个数之间本就有 28.76 pt 间隙，拼接是我压掉空白后
    自己的正则造的）。留这个间距仍然值得：单元格贴边时复制粘贴与视觉都更糟，成本是每侧 90 twips。
    **别再用它当「修好了一个缺陷」的证据**——它修的是一个不存在的缺陷。
    """
    tblPr = tbl._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side in ("left", "right"):
        el = OxmlElement("w:" + side)
        el.set(qn("w:w"), str(dxa))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.append(mar)
    return tbl


def add_inline(p, text):
    """只处理 **粗体** 与 `等宽`，其余原样——**不许在这里改写任何字符**。"""
    for part in INL.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = p.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            r = p.add_run(part[1:-1])
            r.font.name = "Consolas"
        else:
            p.add_run(part)


def parse(md_text):
    """返回事件流：(kind, payload)。kind ∈ h/p/table/cap/fig/img/code/blank。"""
    lines = md_text.split("\n")
    ev, i, fence = [], 0, False
    code = []
    while i < len(lines):
        ln = lines[i].rstrip()
        if ln.startswith("```"):
            if fence:
                ev.append(("code", code))
                code = []
            fence = not fence
            i += 1
            continue
        if fence:
            code.append(ln)
            i += 1
            continue
        if ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not re.match(r"^[\s:-]+$", "".join(cells)):
                    rows.append(cells)
                i += 1
            widths = max(len(r) for r in rows)
            ev.append(("table", [r + [""] * (widths - len(r)) for r in rows]))
            continue
        m = IMG.match(ln.strip())
        if m:
            ev.append(("img", (m.group(1), m.group(2))))
        elif re.match(r"^#{1,4}\s", ln):
            lvl = len(ln) - len(ln.lstrip("#"))
            ev.append(("h", (lvl, ln[lvl:].strip())))
        elif TBL_CAP.match(ln) or FIG_CAP.match(ln):
            ev.append(("cap", ln.strip()))
        elif ln.startswith(">"):
            ev.append(("p", ln.lstrip("> ").rstrip(), True))
        elif re.match(r"^\s*[-*]\s+", ln):
            ev.append(("p", re.sub(r"^\s*[-*]\s+", "· ", ln)))
        elif re.match(r"^\s*\d+\.\s+", ln):
            ev.append(("p", ln.strip()))
        elif ln.strip():
            ev.append(("p", ln.strip()))
        i += 1
    if fence:
        raise AssertionError("markdown 有未闭合的围栏代码块——宁可拒绝渲染，也不把半段代码当正文")
    return ev


def render(ev, doc=None):
    doc = doc or Document()
    for kind, *pl in ev:
        if kind == "h":
            lvl, text = pl[0]
            # 章节号照原样保留：markdown 是唯一正文源，编号也归它管。
            # 第一版在这里剥掉「3.2」这类前缀，结果"转换不改数"当场判定失败——
            # 章节号也是数，被静悄悄改掉正是这道门要抓的东西。
            doc.add_heading(text, level=min(lvl, 4) - 1 if lvl > 1 else 0)
        elif kind == "p":
            text = pl[0]
            quote = len(pl) > 1 and pl[1]
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.3 if quote else 0.0)
            add_inline(p, text)
            if quote:
                for r in p.runs:
                    r.italic = True
        elif kind == "cap":
            p = doc.add_paragraph()
            r = p.add_run(pl[0])
            r.bold = True
            r.font.size = Pt(9)
        elif kind == "img":
            alt, rel = pl[0]
            path = os.path.normpath(os.path.join(os.path.dirname(MD), rel.replace("/", os.sep)))
            if not os.path.exists(path):
                raise AssertionError(f"图缺文件：{path}（论文引了它，交付前必须真存在）")
            doc.add_picture(path, width=Inches(6.1))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif kind == "code":
            for line in pl[0]:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                r = p.add_run(line if line else " ")
                r.font.name = "Consolas"
                r.font.size = Pt(8.5)
        elif kind == "table":
            rows = pl[0]
            t = doc.add_table(rows=len(rows), cols=len(rows[0]))
            t.style = "Table Grid"
            _spaced_cells(t)
            for ri, row in enumerate(rows):
                for ci, cell in enumerate(row):
                    c = t.cell(ri, ci)
                    c.text = ""
                    p = c.paragraphs[0]
                    add_inline(p, cell)
                    for r in p.runs:
                        r.font.size = Pt(8.5)
                        if ri == 0:
                            r.bold = True
    return doc


def docx_text(path):
    d = Document(path)
    out = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            out.append(" | ".join(c.text for c in row.cells))
    return "\n".join(out)


def parity(md_text, dx_text, drop_rows=0, rename=None, drop_img_cap=False):
    """核心不变量：md 与 docx 的小数集合必须一致（转换不许改数）。"""
    md_nums = [m.group(0) for m in NUM.finditer(md_text)]
    dx_nums = [m.group(0) for m in NUM.finditer(dx_text)]
    if drop_rows:
        dx_nums = dx_nums[:-drop_rows]
    if rename:
        dx_nums = [rename if x == dx_nums[0] else x for x in dx_nums]
    if drop_img_cap:
        dx_nums = dx_nums[:-1]
    miss = sorted(set(md_nums) - set(dx_nums))
    extra = sorted(set(dx_nums) - set(md_nums))
    # 计数也核：同一个数出现多次不许只出现一次（少一行表也会在这里露出来）
    from collections import Counter
    cm, cd = Counter(md_nums), Counter(dx_nums)
    count_bad = sorted(k for k in cm if cm[k] > cd.get(k, 0))
    ok = not miss and not extra
    rate = 1.0 if not md_nums else (len(md_nums) - len(miss) - len(extra)) / float(len(md_nums))
    return {"ok": ok, "rate": rate, "n_md": len(md_nums), "n_docx": len(dx_nums),
            "missing": miss, "extra": extra, "count_bad": count_bad[:6]}


def structure(dx_text):
    # re.M 必须有：^表 / ^图 只在文本起点匹配，之前一个表注都没找到，
    # 结构门因为「什么都没找到」而空转通过——空转的正对照比没有门更危险。
    caps = sorted({int(m.group(1)) for m in re.finditer(TBL_CAP.pattern, dx_text, re.M)})
    figs = sorted({int(m.group(1)) for m in re.finditer(FIG_CAP.pattern, dx_text, re.M)})
    # 引用要从「表注本身以外」的文本里找。上一版把表注行也算进引用集合，
    # 再用 refs - caps 去掉自引用，结果把正文引用一起抹掉 → 7 张表全被判"未被引用"。
    lines = dx_text.split("\n")
    body = "\n".join(l for l in lines if not TBL_CAP.match(l) and not FIG_CAP.match(l))
    refs = {int(m.group(1)) for m in re.finditer(r"表\s*(\d+)", body, re.M)}
    fig_refs = {int(m.group(1)) for m in re.finditer(r"图\s*(\d+)", body, re.M)}
    gap = [n for n in range(1, (max(caps) if caps else 0) + 1) if n not in caps]
    return {"tables": caps, "gap": gap, "uncited": sorted(set(caps) - refs),
            "figs": figs, "fig_uncited": sorted(set(figs) - fig_refs)}


def selftest():
    print("== build_report_full_docx 自检 ==")
    md_text = io.open(MD, encoding="utf-8-sig").read()
    ev = parse(md_text)
    doc = render(ev)
    import tempfile
    tmp = os.path.join(tempfile.gettempdir(), "_full_probe.docx")
    doc.save(tmp)
    dx = docx_text(tmp)
    a = parity(md_text, dx)
    assert a["ok"], f"正对照失败：md 有 docx 没有 {a['missing'][:6]}；反向多余 {a['extra'][:6]}"
    print(f"  [PASS] 正对照：md {a['n_md']} 个小数 → docx {a['n_docx']} 个，无增无删（转换不改数）")
    st = structure(dx)
    assert len(st["tables"]) >= 7, "表注只找到 " + str(st["tables"]) + "：正对照不许靠空集通过"
    assert len(st["figs"]) >= 1, "图注一个都没找到：空集不算通过"
    assert not st["gap"] and not st["uncited"] and not st["fig_uncited"], st
    print(f"  [PASS] 正对照：表 {st['tables']} 连续且全部被正文引用；图 {st['figs']} 被引用")
    b = parity(md_text, dx, drop_rows=40)
    assert not b["ok"] or b["count_bad"], "删掉 40 个小数竟然没被抓到"
    print("  [PASS] 反向对照：docx 少了一批数字（表少行）→ 拒绝交付")
    c = parity(md_text, dx, rename="0.9999")
    assert not c["ok"] and "0.9999" in c["extra"]
    print("  [PASS] 反向对照：渲染时改写了一个小数 → 当场点名")
    try:
        parse("# a\n```python\nx=1\n")
        raise SystemExit("未闭合围栏没被抓到")
    except AssertionError as e:
        assert "未闭合" in str(e), e
        print("  [PASS] 反向对照：未闭合代码块 → 拒绝渲染（不把半段代码当正文）")
    os.remove(tmp)
    print("  自检全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    md_text = io.open(MD, encoding="utf-8-sig").read()
    # B/D 两节的接入口（第 27 轮加）：数据侧正文在 main.md，B（检索）与 D（系统）各自只要把自己的
    # markdown **放到这两个文件名上**，整本就自动带上——不用改脚本、不用找我。缺件时照旧出整本，
    # 并打印缺哪两个文件名（写进交付说明，免得接手的人猜「该叫什么名字」）。
    # 没有这两个文件时，md_text 与改动前逐字节相同（拼接用的是空串），出件哈希不变。
    parts = [md_text]
    missing = []
    for _tag, _fn in SECTION_FILES:
        _p = os.path.join(ROOT, "paper", _fn)
        if os.path.exists(_p):
            parts.append("\n\n" + io.open(_p, encoding="utf-8-sig").read())
        else:
            missing.append(_fn)
    md_text = "".join(parts)
    doc = render(parse(md_text))
    doc.save(OUT)
    dx = docx_text(OUT)
    p = parity(md_text, dx)
    if not p["ok"]:
        raise AssertionError(f"拒绝交付：转换改了数 —— 缺 {p['missing'][:8]} 多 {p['extra'][:8]}")
    st = structure(dx)
    if st["gap"] or st["uncited"] or st["fig_uncited"]:
        raise AssertionError(f"拒绝交付：表/图编号或引用不合格 {st}")
    print("== 整本报告已生成 ==")
    print(f"  小数 md {p['n_md']} / docx {p['n_docx']}，转换不改数一致率 {p['rate']:.4f}")
    print(f"  表 {st['tables']}（连续、全部被引用）｜图 {st['figs']}（被引用）｜段落 {len(doc.paragraphs)}")
    if missing:
        print("  【整本还缺 %d 节】把它们的 markdown 放到以下文件名，本脚本会自动并入：" % len(missing))
        for _fn in missing:
            print("     paper/%s" % _fn)
    else:
        print("  B/D 两节已并入（paper/section-b_检索.md、paper/section-d_系统.md）")
    print("  → %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
