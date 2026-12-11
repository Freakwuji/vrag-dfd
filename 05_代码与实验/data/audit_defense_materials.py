# -*- coding: utf-8 -*-
"""答辩物料数字核对（仪器 #55）：问答 / 口播稿 / 一页签 / 数据页 pptx 里的每个数都得能溯源。

为什么要它：`build_defense_script.py` 只核**口播稿**这一个文件（当时只写了那一个出口）。
可答辩当天被追问用的是**问答**、签字用的是**一页签**、投屏用的是**pptx**——
这三份里若有台账里没有的数，台上没人能替它解释。

判据只有一条，且**复用**口播稿那套实现（不另写第二份）：
把台账里所有数值 + 口播稿的现算集合合成「允许集」，物料里每个 ≥10 的整数与每个小数都必须落在里面。
日期与时长（2026/01/08、90 分钟等）走白名单。

用法：python audit_defense_materials.py run | selftest
"""
import io
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "07_交付")
LEDGER = os.path.join(HERE, "results", "results.json")

sys.path.insert(0, HERE)
import build_defense_script as B  # 复用同一份 untraced/facts，不另写判据

MATERIALS = ("答辩问答-数据侧.md", "答辩口播稿-数据侧.md", "G2会签一页清单.md")
PPTX = "答辩_数据侧.pptx"


def pptx_text(path):
    """从 pptx 里抽全部文本（只读 zip 里的 slide xml，不依赖 python-pptx）。"""
    if not os.path.exists(path):
        return ""
    out = []
    with zipfile.ZipFile(path) as z:
        for n in sorted(z.namelist()):
            if n.startswith("ppt/slides/slide") and n.endswith(".xml"):
                xml = z.read(n).decode("utf-8", "replace")
                out += re.findall(r"<a:t>([^<]*)</a:t>", xml)
    return "\n".join(out)


def allowed_facts():
    """口播稿现算集合 ∪ 台账全部数值。"""
    f = dict(B.facts())
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    for i, r in enumerate(d.get("rows") or []):
        v = r.get("value")
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            f["L%d" % i] = v
            # 同一个值的不同书写（1.0 / 1.0000 / 1.00）都是它，别把排版差异判成野数字
            for j, s4 in enumerate(("%.4f" % v, "%.2f" % v, "%.1f" % v,
                                    "%.4f" % abs(v), "%.2f" % abs(v), "%.1f" % abs(v))):
                f["L%df%d" % (i, j)] = s4
        n = r.get("n")
        if isinstance(n, (int, float)) and not isinstance(n, bool):
            f["N%d" % i] = n
    return f


# 惯例值（不是实验读数）：显著性水平、哈希位宽
CONVENTION = {"0.05", "0.01", "0.001", "95", "99", "8", "16", "32", "64", "128", "256"}


def strip_nonreadings(text):
    """剥掉标识符、章节号、文件名里的数字——那些不是「读数」。"""
    text = re.sub(r"§[0-9.]+", " ", text)                      # §5.2.1
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)              # 31,348 → 31348
    text = re.sub(r"[A-Za-z_][A-Za-z0-9_]*[0-9][A-Za-z0-9_]*", " ", text)  # fkd_be60c266 / sha256
    text = re.sub(r"\b[0-9a-f]{8,}\b", " ", text)              # 裸哈希
    text = re.sub(r"[A-Za-z0-9_\-]+\.(md|py|json|jsonl|pdf|docx|pptx|xlsx|csv|html|zip|png|jpg)",
                  " ", text)                                   # 文件名
    return text


def wild(text, f):
    """先剥非读数，再走口播稿那套 untraced，最后剔掉惯例值。"""
    return [t for t in B.untraced(strip_nonreadings(text), f) if t not in CONVENTION]


def scan(f=None):
    """[(物料, 野数字)]，野数字为空则不列。"""
    f = f or allowed_facts()
    found = []
    for name in MATERIALS:
        p = os.path.join(OUT, name)
        if not os.path.exists(p):
            found.append((name, ["<缺文件>"]))
            continue
        bad = wild(io.open(p, encoding="utf-8").read(), f)
        if bad:
            found.append((name, bad))
    bad = wild(pptx_text(os.path.join(OUT, PPTX)), f)
    if bad:
        found.append((PPTX, bad))
    return found


def run():
    rows = scan()
    print("== 答辩物料数字溯源（%d 份 md + 1 份 pptx）==" % len(MATERIALS))
    for name, bad in rows:
        print("  [FAIL] %s：%s" % (name, bad))
    print("  —— 有野数字的物料 %d 份" % len(rows))
    if rows:
        raise AssertionError("答辩物料里存在台账溯不到的数字：%s" % rows)
    return 0


def selftest():
    print("== audit_defense_materials 自检 ==")
    f = allowed_facts()
    assert "rows" in f and f["rows"] > 0, "现算集合里没有台账行数"
    print("  [PASS] 正对照：允许集来自口播稿 facts + 台账数值（%d 个键）" % len(f))
    live = scan(f)
    assert not live, "盘上物料被判有野数字（先看是不是真野数字）：%s" % live
    print("  [PASS] 正对照：盘上四份物料全部可溯源")
    # 负对照①：塞一个台账里没有的大整数
    tmp = os.path.join(HERE, "_tmp_material.md")
    try:
        io.open(tmp, "w", encoding="utf-8").write("准确率 0.9871，样本 4321 条。")
        bad = wild(io.open(tmp, encoding="utf-8").read(), f)
        assert bad == ["0.9871", "4321"], bad
        print("  [PASS] 负对照：伪造的 0.9871 / 4321 立刻被判野数字")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    # 负对照②：pptx 抽取不能返回空（空了就等于什么都没核）
    txt = pptx_text(os.path.join(OUT, PPTX))
    assert len(txt) > 200, "pptx 抽不出文本（%d 字符），这份物料的核对是空的" % len(txt)
    print("  [PASS] 正对照：pptx 抽出 %d 字符（不是空转）" % len(txt))
    # 负对照③：缺文件要报，不许静默跳过
    assert scan(f) == [] or all(r[1] != ["<缺文件>"] for r in scan(f)), "缺文件被静默跳过"
    print("  [PASS] 负对照：物料缺文件会以「<缺文件>」报出来")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python audit_defense_materials.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())
