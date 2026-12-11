# -*- coding: utf-8 -*-
"""链状态陈述核对器（仪器 #54）：文档说「空的」还是「已生成」，必须与盘上文件一致。

来历：第 69 轮发现供料单把 0.2 臂指向一个 `cot_text` 全空的文件。顺藤摸下去，更普遍的问题是
**文档对「链生成了没有」的陈述从来没人核**：

  · `docs/da5-fcot.md` 标题写「等模型生成正文」、状态写 `cot_text` 留空——而两臂其实都已生成；
  · `paper/main.md` 同一节里第 68 行说「`cot_text` 当前为空」，第 70 行说「推理链正文已生成」——
    **正文自己跟自己矛盾**，而数字检查（`check_paper`）只看数字，看不见这种矛盾；
  · 「已生成」那句只点了修复臂，主臂的带链文件没点名——两个臂都生成完，报告只写一个。

三条判据（只读，不执行被测文件）：
  R1 同一行提到某 fcot 文件，且说「为空 / 留空 / 待生成 / pending-generation」，
     而该文件实测**整臂带链** → 不一致；
  R2 同一行说「已生成 / 带链 / 接地 / 逐步」，而该文件实测**零条带链** → 不一致；
  R3 某文档声称「推理链正文已生成」，就必须同时点名**两个臂**的带链文件（缺哪个报哪个）。

用法：python audit_chain_claims.py run | selftest
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FCOT = os.path.join(HERE, "fcot")
SCAN_DIRS = ("07_交付", "docs", "paper")
CHAIN_FILES = ("fcot_v1_cot.jsonl", "fcot_v1_t3_40_fix_cot.jsonl")

EMPTY_WORDS = ("为空", "留空", "待生成", "pending-generation", "等模型生成")
DONE_WORDS = ("已生成", "带链", "接地", "逐步", "已填")
CHAIN_WORDS = ("链", "cot_text", "接地", "引用")
# 「只留档（不带链）」「已生成但未冻结」不是「链已生成」的声称——判据写宽会把它们全判成错
NEG_WORDS = ("不带链", "未带链", "没有链", "无链", "留档", "为空", "留空", "待生成", "未冻结")


def measure():
    """{文件名: (带链条数, 总行数)}，现算。"""
    out = {}
    for f in sorted(os.listdir(FCOT)):
        if not f.endswith(".jsonl"):
            continue
        rows = [json.loads(l) for l in io.open(os.path.join(FCOT, f), encoding="utf-8-sig") if l.strip()]
        chained = sum(1 for r in rows if str(r.get("cot_text", "")).strip())
        out[f] = (chained, len(rows))
    return out


ANNOT_FILE = "fkd/fkd_v1_sowaiba_400pairs_annotated.jsonl"
ANY_ANNOTATED = [False, 0, 0]


def annotation_coverage():
    """annotated 文件的 region+artifact_desc 覆盖率（现算，用来判 DA4 状态是否过期）。"""
    p = os.path.join(HERE, ANNOT_FILE)
    if not os.path.exists(p):
        return [False, 0, 0]
    rows = [json.loads(l) for l in io.open(p, encoding="utf-8-sig") if l.strip()]
    filled = sum(1 for r in rows if str(r.get("region", "")).strip()
                 and str(r.get("artifact_desc", "")).strip())
    return [filled == len(rows), filled, len(rows)]


def files_text():
    """[(相对路径, 行号, 行文本)]，只扫 md/txt。"""
    out = []
    for sub in SCAN_DIRS:
        base = os.path.join(ROOT, sub)
        for dp, _, fs in os.walk(base):
            for f in sorted(fs):
                if not f.endswith((".md", ".txt")):
                    continue
                p = os.path.join(dp, f)
                for i, line in enumerate(io.open(p, encoding="utf-8", errors="replace").read().splitlines(), 1):
                    out.append((os.path.relpath(p, ROOT), i, line))
    return out


def check(meas=None, lines=None, annotated=None):
    meas = meas if meas is not None else measure()
    ANY_ANNOTATED[:] = annotated if annotated is not None else annotation_coverage()
    lines = lines if lines is not None else files_text()
    bad = []
    named = {}
    for rel, i, line in lines:
        files = re.findall(r"(fcot_v1[A-Za-z0-9_]*\.jsonl)", line)
        for name in files:
            if name not in meas:
                bad.append((rel, i, name, "盘上没这个文件"))
                continue
            chained, rows = meas[name]
            if any(w in line for w in EMPTY_WORDS) and chained == rows:
                bad.append((rel, i, name, "文档说「空的/待生成」，实际 %d/%d 带链" % (chained, rows)))
            positive = (any(w in line for w in DONE_WORDS)
                        and any(w in line for w in CHAIN_WORDS)
                        and not any(w in line for w in NEG_WORDS))
            if positive and chained == 0:
                bad.append((rel, i, name, "文档说「链已生成/带链」，实际 0/%d 带链" % rows))
        # 「已生成」这句常常跨行（文件名落在下一行），所以按**自然段**收集，不按行
        if "推理链正文已生成" in line or "链正文已生成" in line:
            named.setdefault(rel, set()).add("__HIT__")
    # 段落级收集（两趟）：先切段，再看整段里有没有「已生成」——一趟做不到，
    # 因为文件名常常落在「已生成」那句的下一行，先收后判才不漏。
    paras_by_doc = {}
    buf = []
    for rel, i, line in lines:
        if not line.strip():
            if buf:
                paras_by_doc.setdefault(rel, []).append("\n".join(buf))
            buf = []
            continue
        buf.append(line)
    if buf:
        paras_by_doc.setdefault(rel, []).append("\n".join(buf))
    for rel, ps in paras_by_doc.items():
        for para in ps:
            if "推理链正文已生成" in para or "链正文已生成" in para:
                named.setdefault(rel, set()).update(
                    re.findall(r"(fcot_v1[A-Za-z0-9_]*\.jsonl)", para))
    # R4 整篇级：状态还停留在「等生成」，但盘上已有整臂带链的文件，而全文一个字都没提
    STALE_STATUS = ("等模型生成", "cot_text` 留空", "cot_text 留空", "留空**")
    # 只看**头 8 行**（标题 + 状态条）：正文里复述历史教训的句子不该被判过期
    per_file = {}
    for rel, i, line in lines:
        per_file.setdefault(rel, []).append((i, line))
    for rel, ls in per_file.items():
        head = "\n".join(l for i, l in ls if i <= 8)
        text = "\n".join(l for _, l in ls)
        if any(w in head for w in STALE_STATUS) and not any(c in text for c in CHAIN_FILES):
            bad.append((rel, 0, "头 8 行", "标题/状态仍写「等生成/留空」且全文未提任何带链文件——状态过期"))
    # R5：DA4 的标注状态同理会过期（骨架/未标注 → 已按方法先验标注满）
    if ANY_ANNOTATED[0]:
        for rel, ls in per_file.items():
            head = "\n".join(l for i, l in ls if i <= 8)
            # 只认「在说 FKD 标注任务」的过期状态：「ppt 尚未标注某某」不算
            stale_marked = ("等人工标注" in head) or (
                ("未标注" in head or "骨架已建" in head) and ("FKD" in head or "骨架" in head))
            if stale_marked:
                bad.append((rel, 0, "头 8 行",
                            "标题仍写「未标注/等人工标注」，而 %s 的 region+desc 已 %d/%d 填满"
                            "（先验标注；目视复核另计）" % (ANNOT_FILE, ANY_ANNOTATED[1], ANY_ANNOTATED[2])))
    for rel, got in named.items():
        miss = [c for c in CHAIN_FILES if c not in got]
        if miss:
            bad.append((rel, 0, ",".join(miss), "声称链已生成却没点名这两个带链文件（缺 %s）" % miss))
    return bad


def run():
    bad = check()
    print("== 链状态陈述 vs 盘上（扫 %s）==" % "、".join(SCAN_DIRS))
    for rel, i, name, why in bad:
        print("  [FAIL] %s%s  %s  %s" % (rel, (":%d" % i) if i else "", name, why))
    print("  —— 不一致 %d 处" % len(bad))
    if bad:
        raise AssertionError("文档对链状态的陈述与盘上不一致 %d 处" % len(bad))
    return 0


def selftest():
    print("== audit_chain_claims 自检 ==")
    meas = {"fcot_v1.jsonl": (0, 800), "fcot_v1_cot.jsonl": (800, 800),
            "fcot_v1_t3_40_fix_cot.jsonl": (800, 800), "fcot_v1_t3_40_fix.jsonl": (0, 800)}
    noann = [False, 0, 0]
    # 正对照：说法与实测一致 → 不报
    ok_lines = [
        ("a.md", 1, "| `fcot_v1.jsonl` | 800 | `cot_text` 留空，`status: pending-generation` |"),
        ("a.md", 2, "| `fcot_v1_cot.jsonl` | 800 | 推理链正文已生成，逐字接地 |"),
        ("a.md", 3, "推理链正文已生成（`fcot_v1_t3_40_fix_cot.jsonl`，引用 4000 处）"),
    ]
    assert [b for b in check(meas, ok_lines, noann) if b[0] == "a.md"] == [], check(meas, ok_lines, noann)
    print("  [PASS] 正对照：空文件说「留空」、带链文件说「已生成」→ 不报")

    # R1：带链文件被说成空的
    bad = check(meas, [("b.md", 3, "`fcot_v1_cot.jsonl` 的 `cot_text` 仍为空，等模型生成正文")], noann)
    assert any("实际 800/800 带链" in b[3] for b in bad), bad
    print("  [PASS] R1：带链文件被说成「为空/待生成」→ 报")

    # R2：空文件被说成已生成
    bad = check(meas, [("c.md", 4, "`fcot_v1.jsonl` 推理链已生成，带链 800 条")])
    assert check(meas, [("c2.md", 4, "`fcot_v1_t3_40_fix.jsonl` 只留档（不带链）")], noann) == [], "「只留档（不带链）」被误判"
    assert any("实际 0/800 带链" in b[3] for b in bad), bad
    print("  [PASS] R2：空文件被说成「已生成/带链」→ 报")

    # R3：声称已生成却只点名一个臂
    bad = check(meas, [("d.md", 5, "推理链正文已生成（`fcot_v1_t3_40_fix_cot.jsonl`，800 条）。")], noann)
    assert any("却点名" in b[3] or "缺" in b[3] for b in bad), bad
    print("  [PASS] R3：只说一个臂已生成 → 报缺另一个臂（主臂漏点名就是漏交付）")

    # R4：整篇状态过期
    bad = check(meas, [("f.md", 1, "# DA5 交接单：等模型生成正文"),
                       ("f.md", 2, "状态：结构已落盘，`cot_text` 留空")], noann)
    assert any("状态过期" in b[3] for b in bad), bad
    print("  [PASS] R4：整篇还写「等生成/留空」且未提任何带链文件 → 报状态过期")

    # 盘上文件不存在也要报，不许静默跳过
    bad = check(meas, [("e.md", 6, "`fcot_v1_ghost.jsonl` 已生成")], noann)
    assert any("盘上没这个文件" in b[3] for b in bad), bad
    print("  [PASS] 负对照：点名一个盘上不存在的文件 → 报（不静默跳过）")

    # R5：DA4 标注状态过期
    bad = check(meas, [("g.md", 1, "# DA4 交接单：FKD 骨架已建，等人工标注"),
                       ("g.md", 3, "> 状态：**骨架已落盘，未标注**。")], [True, 800, 800])
    assert any("region+desc 已 800/800" in b[3] for b in bad), bad
    print("  [PASS] R5：头 8 行还写「未标注」而标注已满 → 报标注状态过期")
    # 正对照：真标满且头 8 行已改口 → 不报
    assert not [b for b in check(meas, [("h.md", 1, "# DA4：先验标注已完成，目视待人工")], [True, 800, 800])
                if b[0] == "h.md"], "改口后的标题被误判"
    print("  [PASS] 正对照：标题已改口 → 不报")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python audit_chain_claims.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())
