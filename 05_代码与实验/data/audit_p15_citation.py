# -*- coding: utf-8 -*-
"""B1 机械化：原论文报告值（p15）一旦被引用，同一处必须写明「未复现」。

为什么要做成仪器：B1 的评审意见是「有主张无痕迹」——把原论文数字放在我们结果旁边却不标注。
纸面承诺（`07_交付/p15_reported_vs_reproduced.md`）能告诉 C 怎么改，但**管不住下一次粘贴**。
这道门扫我们自己产出的 docx / pptx / md：只要出现那组报告值，同一段落里必须有标注，否则点名。

标注清单不写死在代码里：从 `07_交付/p15_reported_vs_reproduced.md` 的 ```reported 代码块读，
一份清单两处用（人看的那份和机器用的那份必须是同一份）。
"""
import argparse
import glob
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "07_交付", "p15_reported_vs_reproduced.md")
OUT = os.path.join(ROOT, "docs", "p15-citation-audit.md")
BLOCK = re.compile(r"```reported\s*\n(.*?)```", re.S)
MARKERS = ("未复现", "原论文报告值", "reported", "本组未复现")
SCAN = [os.path.join(ROOT, "paper", "main.md")]


def reported(src=SRC):
    m = BLOCK.search(io.open(src, encoding="utf-8-sig").read())
    if not m:
        raise AssertionError("清单缺失：%s 里没有 ```reported 代码块——"
                             "要么补上清单，要么别声称这道门在管事" % os.path.basename(src))
    vals = []
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        num = re.match(r"([\d.]+)", line)
        if num:
            vals.append(num.group(1))
    if len(vals) < 3:
        raise AssertionError("清单太少（%d 条），不像完整覆盖 p15" % len(vals))
    return vals


def units(path):
    """把交付物切成「同一处」的文本单元：md 按段，docx 按段落与表格行，pptx 按页。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".md":
        return [p for p in io.open(path, encoding="utf-8-sig").read().split("\n\n") if p.strip()]
    if ext == ".docx":
        from docx import Document
        d = Document(path)
        out = [p.text for p in d.paragraphs if p.text.strip()]
        for t in d.tables:
            out += [" | ".join(c.text for c in r.cells) for r in t.rows]
        return out
    if ext in (".pptx", ".ppt"):
        from pptx import Presentation
        prs = Presentation(path)
        out = []
        for sl in prs.slides:
            buf = []
            for sh in sl.shapes:
                if sh.has_text_frame:
                    buf.append(sh.text_frame.text)
                if sh.has_table:
                    buf += [" | ".join(c.text for c in r.cells) for r in sh.table.rows]
            out.append("\n".join(buf))
        return out
    return []


def pats(vals):
    """数字要用「不是更长数字的一部分」的边界：清单里 0.3 会被 0.3333 误命中。"""
    return [(v, re.compile(r"(?<![\d.])" + re.escape(v) + r"(?![\d])")) for v in vals]


def scan(vals=None, extra=None):
    vals = vals if vals is not None else reported()
    PP = pats(vals)
    targets = list(SCAN) + sorted(glob.glob(os.path.join(ROOT, "07_交付", "*.docx")) +
                                  glob.glob(os.path.join(ROOT, "07_交付", "*.pptx")))
    hits, bad = 0, []
    for path in targets:
        rel = os.path.relpath(path, ROOT).replace("\\", "/")
        for i, unit in enumerate(units(path), 1):
            for v, rx in PP:
                if rx.search(unit):
                    hits += 1
                    if not any(k in unit for k in MARKERS):
                        bad.append("%s:%d 引用 %s（无标注）：%s" % (rel, i, v, unit.strip()[:40]))
    units_extra = 0
    if extra:
        for unit in extra:
            for v, rx in PP:
                if rx.search(unit):
                    hits += 1
                    units_extra += 1
                    if not any(k in unit for k in MARKERS):
                        bad.append("（构造样例）引用 %s（无标注）：%s" % (v, unit[:40]))
    total = hits
    rate = 1.0 if total == 0 else (total - len(bad)) / float(total)
    return {"rate": rate, "n_hits": total, "n_bad": len(bad), "bad": bad,
            "n_targets": len(targets), "n_vals": len(vals), "n_extra": units_extra}


def render(a):
    L = ["# p15 引用合规审计（reported vs reproduced）\n",
         "清单 %d 个原论文报告值，扫 %d 份交付物，命中 %d 处引用，合规率 %.4f。\n"
         % (a["n_vals"], a["n_targets"], a["n_hits"], a["rate"])]
    if a["bad"]:
        L.append("## 无标注的引用（必须补「未复现」小字）\n")
        L += ["- `%s`" % b for b in a["bad"]]
    else:
        L.append("本组成品里没有发现无标注的引用。")
    L.append("\n## 这道检查抓不到什么\n")
    L.append("- 抓不到**改写后的**数字（0.451 写成 45.1% 之外还能写成「四成五」或图里的柱子）；"
             "匹配的是字面量，不是语义。")
    L.append("- 抓不到别人手里还没交上来的 ppt：只扫 `paper/main.md` 与 `07_交付/` 下的 docx/pptx。")
    L.append("- 抓不到口头答辩——那需要 A/C 现场按 `p15_reported_vs_reproduced.md` 的口径说。")
    io.open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    return OUT


def selftest():
    print("== audit_p15_citation 自检 ==")
    vals = reported()
    assert len(vals) >= 3
    print("  [PASS] 正对照：清单 %d 条，与 people-facing 文件同一份来源" % len(vals))
    a = scan()
    assert a["n_bad"] == 0, "我们自己的交付物里有无标注引用：\n  " + "\n  ".join(a["bad"][:5])
    print("  [PASS] 正对照：现有 %d 份成品无「引用报告值却不标注」" % a["n_targets"])
    b1 = scan(extra=["零样本 AUC 从 0.451 提升到 0.694，说明检索增强有效。"])
    assert b1["n_bad"] >= 1 and b1["rate"] < 1.0
    print("  [PASS] 反向对照：粘贴 0.451 / 0.694 而不标注 → 点名并拉低合规率")
    b2 = scan(extra=["零样本 AUC 0.451 → 0.694（原论文报告值，本组未复现）。"])
    assert b2["n_bad"] == 0
    print("  [PASS] 反向对照：同样两个数字，带上「未复现」即合规")
    try:
        reported(src=os.devnull)
        raise SystemExit("空清单没被抓到")
    except AssertionError as e:
        assert "清单缺失" in str(e) or "太少" in str(e), e
        print("  [PASS] 反向对照：清单文件缺块 → 拒绝运行（不许假装这道门在管事）")
    print("  自检全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    r = scan()
    p = render(r)
    print("== p15 引用合规审计 ==")
    print("  清单 %d 条 / 扫 %d 份 / 命中 %d 处 / 无标注 %d 处 / 合规率 %.4f"
          % (r["n_vals"], r["n_targets"], r["n_hits"], r["n_bad"], r["rate"]))
    for b in r["bad"][:6]:
        print("   [无标注] %s" % b)
    print("  → %s" % p)
    return 1 if r["bad"] else 0


if __name__ == "__main__":
    sys.exit(main())
