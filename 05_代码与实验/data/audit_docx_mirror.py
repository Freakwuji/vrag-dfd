# -*- coding: utf-8 -*-
"""docx 是不是 markdown 的忠实镜像——报告是 60% 的分，渲染静默丢一段没人会发现。

现有门禁的盲区：`paper_numbers.py` 读的是 `paper/main.md`，`audit_doc_consistency.py` 读的也是 md 与生成页；
**没有任何一条闸门看一眼 `报告_全本.docx` 里到底有没有那些节、那些表**。
如果哪天 markdown 里某种写法让转换器吞掉一节（或一张表的行被截断），
所有门都会保持绿色，而交上去的 27 页里就是少了一节。

做法：拿 md 的结构当合同，逐项在 docx 里点名验收——
  · 标题：md 的每个 `##/###/####` 都要在 docx 里有对应标题段（去掉 `#` 与加粗后比文本）；
  · 表格：张数相同，且每张 md 表的表头单元格都能在 docx 某张表的首行找到；
  · 图：张数相同。
用法：`python audit_docx_mirror.py run`；负对照 `selftest`（往副本里删一节和一张表，必须报出来）。
"""
import argparse
import io
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
MD = os.path.join(ROOT, "paper", "main.md")
DOCX = os.path.join(ROOT, "07_交付", "报告_全本.docx")

HEAD = re.compile(r"^(#{2,4})\s+(.*)$")
TSEP = re.compile(r"^\|[\s:\-|]+\|$")


def norm(s):
    s = s.replace("**", "").replace("`", "").replace("*", "")
    s = re.sub(r"\\([|_*`])", r"\1", s)
    return re.sub(r"\s+", "", s).strip()


def md_struct(path=MD):
    lines = io.open(path, encoding="utf-8").read().splitlines()
    heads, tables, imgs = [], [], 0
    i = 0
    while i < len(lines):
        line = lines[i]
        m = HEAD.match(line)
        if m:
            heads.append(m.group(2).strip())
        if TSEP.match(line.strip()) and i > 0 and lines[i - 1].strip().startswith("|"):
            hdr = [c.strip() for c in lines[i - 1].strip().strip("|").split("|")]
            tables.append(hdr)
        if "![" in line:
            imgs += 1
        i += 1
    return heads, tables, imgs


def docx_struct(path=DOCX):
    from docx import Document
    d = Document(path)
    styled = [p.text.strip() for p in d.paragraphs
              if p.text.strip() and p.style.name.startswith("Heading")]
    # 只有整份文档一个 Heading 样式都没有时，才退回按文本猜——否则正文里的
    # 「1.」「2.49」这类编号会被当成标题（第 37 轮实测：这样数出 27 对 23，纯是我数错）
    heads = styled if styled else [
        p.text.strip() for p in d.paragraphs
        if p.text.strip() and re.match(r"^([一二三四五六七八九十]、|\d+(\.\d+)+)", p.text.strip())]
    tables = []
    for tb in d.tables:
        try:
            cells = [c.text.strip() for c in tb.rows[0].cells]
        except IndexError:
            cells = []
        tables.append(cells)
    return heads, tables, len(d.inline_shapes), len(d.paragraphs)


def audit(docx_path=DOCX, md_path=MD):
    mh, mt, mi = md_struct(md_path)
    dh, dt, di, npara = docx_struct(docx_path)
    ndh = {norm(h) for h in dh}
    missing_heads = [h for h in mh if norm(h) not in ndh]
    missing_tables = []
    for hdr in mt:
        want = [norm(c) for c in hdr if norm(c)]
        if not any(all(w in norm("".join(cells)) for w in want) for cells in dt):
            missing_tables.append(hdr)
    return {"md_heads": len(mh), "docx_heads": len(dh), "missing_heads": missing_heads,
            "md_tables": len(mt), "docx_tables": len(dt), "missing_tables": missing_tables,
            "md_imgs": mi, "docx_imgs": di, "docx_paras": npara}


def run():
    r = audit()
    print("== docx ↔ markdown 结构镜像 ==")
    print("  标题  md %d ↔ docx %d（缺 %d）" % (r["md_heads"], r["docx_heads"], len(r["missing_heads"])))
    print("  表格  md %d ↔ docx %d（表头对不上的 %d）" % (r["md_tables"], r["docx_tables"], len(r["missing_tables"])))
    print("  插图  md %d ↔ docx %d ｜ docx 段落 %d" % (r["md_imgs"], r["docx_imgs"], r["docx_paras"]))
    for h in r["missing_heads"]:
        print("   [缺节] %s" % h)
    for hdr in r["missing_tables"]:
        print("   [缺表] %s" % " | ".join(hdr[:4]))
    bad = len(r["missing_heads"]) + len(r["missing_tables"])
    drift = (r["md_tables"] != r["docx_tables"]) or (r["md_imgs"] != r["docx_imgs"])
    if bad or drift:
        print("   —— 结构没对上：md 有而 docx 没有的东西，交上去就是没有")
        return 1
    print("   —— 一项不缺：md 的每一节、每一张表、每一张图都在 docx 里")
    return 0


def selftest():
    """负对照：删掉 docx 副本里的一个标题段和一张表，必须报「缺节」「缺表」。"""
    from docx import Document
    tmp = tempfile.mkdtemp(prefix="mirror37_")
    try:
        d = Document(DOCX)
        # 删一张表
        tb = d.tables[len(d.tables) // 2]._element
        tb.getparent().remove(tb)
        # 删一个标题段
        for p in d.paragraphs:
            if p.style.name.startswith("Heading") and p.text.strip():
                el = p._element
                el.getparent().remove(el)
                break
        bad = os.path.join(tmp, "bad.docx")
        d.save(bad)
        r = audit(bad)
        hit = len(r["missing_heads"]) >= 1 and len(r["missing_tables"]) >= 1
        print("负对照：删 1 节 + 1 表 → 报缺节 %d / 缺表 %d（应各 ≥1）"
              % (len(r["missing_heads"]), len(r["missing_tables"])))
        return 0 if hit else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    return selftest() if a.cmd == "selftest" else run()


if __name__ == "__main__":
    sys.exit(main())
