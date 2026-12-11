# -*- coding: utf-8 -*-
"""「不要留空」检查器（仪器 #47）：`07_交付/复核处置表.md` 的 13 条必须条条落地。

为什么单独做一件：处置表是生成物，但**生成物也会留空**——状态写成「待定」、谁写成「—」、
卡在哪一句命令写成「稍后补」。答辩前最怕的正是这种：页面上看着齐全，追一句就空。
所以这件的判据是硬的：

  ① 13 条齐（B1..B13 全覆盖，且不重复）
  ② 每条的 状态 ∈ {已处置, 已处置（会签另计）, 需他人, 需资源}（不许「待定/进行中/TBD」）
  ③ 每条的 谁 不许是空/「—」/「?」
  ④ 每条的 卡在哪一句命令 不许为空，且若是 `python xxx.py …` 形式，**脚本必须真在盘上**
  ⑤ 凡标「已处置」的，其证据列必须点到至少一个真实存在的文件/台账事实（出现 `xxx.py` 或 `xxx.md`
     或 `xxx.json` 的名字就要在盘上找得到）

`selftest` 在临时副本上做四类改坏：删一条（B7）/ 状态改「待定」/ 谁改成「—」/ 命令指向不存在的脚本。

用法：
    python check_open_items.py run
    python check_open_items.py selftest
"""
import io
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
TABLE = os.path.join(ROOT, "07_交付", "复核处置表.md")
COLD = os.environ.get("DSH_COLD") == "1"
OK_STATES = ("已处置", "需他人", "需资源", "已处置（会签另计）")
BAD_STATES = ("待定", "进行中", "TBD", "稍后", "?", "未知")
FILE_TOKEN = re.compile(r"[0-9A-Za-z_\u4e00-\u9fa5\-]+\.(?:py|md|json|docx|pdf|csv|zip|html)")
CMD_TOKEN = re.compile(r"`python\s+([0-9A-Za-z_\-]+\.py)")


def parse(path):
    """只认表体行（以 | B 开头），返回 [{no,problem,evidence,state,who,cmd}]。"""
    rows = []
    for line in io.open(path, encoding="utf-8").read().splitlines():
        if not re.match(r"\|\s*\**B\d+", line):
            continue
        cells = [c.strip().strip("*").strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 6:
            cells += [""] * (6 - len(cells))
        rows.append({"no": cells[0], "problem": cells[1], "evidence": cells[2],
                     "state": cells[3], "who": cells[4], "cmd": cells[5], "raw": line})
    return rows


def _exists_anywhere(name):
    for base in (HERE, os.path.join(ROOT, "07_交付"), os.path.join(ROOT, "docs"),
                 os.path.join(ROOT, "paper"), ROOT):
        if os.path.exists(os.path.join(base, name)):
            return True
    for dp, _, fn in os.walk(ROOT):
        if "_agent" in dp or "knowledge_base" in dp:
            continue
        if name in fn:
            return True
    return False


def check(table=TABLE):
    out = []
    if not os.path.exists(table):
        return [("处置表在盘", None if COLD else False,
                 "冷跑里 07_交付 不随包 → 测不到" if COLD else "缺 07_交付/复核处置表.md")]
    rows = parse(table)
    nos = [r["no"] for r in rows]
    want = ["B%d" % i for i in range(1, 14)]
    out.append(("13 条齐（B1..B13）", nos == want, "读到 %d 条：%s" % (len(nos), nos)))
    out.append(("编号不重复", len(set(nos)) == len(nos), "重复：%s"
                % [n for n in set(nos) if nos.count(n) > 1]))
    for r in rows:
        st = r["state"]
        # 状态允许带括注（如「已处置（效应侧仍等 A）」）：括注是补充，不是另一个状态。
        # 判据：括注前那一段必须是四种标准状态之一，且整格不许出现「待定/进行中/TBD」这类没落地的词。
        base_state = re.split(r"[（(]", st)[0].strip()
        note = st[len(base_state):].strip("（()） ")
        ok_state = (base_state in OK_STATES
                    and not any(b in st for b in BAD_STATES)
                    and (not note or note.strip("（） )") != ""))
        out.append(("%s 状态明确" % r["no"], ok_state,
                    "状态＝「%s」%s" % (st, "" if ok_state else "（括注为空或用了待定类词）")))
        out.append(("%s 有人认领" % r["no"],
                    bool(r["who"]) and r["who"] not in ("—", "-", "?", "无"),
                    "谁＝「%s」" % r["who"]))
        cmd = r["cmd"]
        m = CMD_TOKEN.search(cmd)
        if m:
            out.append(("%s 命令脚本在盘" % r["no"], _exists_anywhere(m.group(1)),
                        "命令点到的 %s %s" % (m.group(1), "在盘" if _exists_anywhere(m.group(1)) else "找不到")))
        else:
            out.append(("%s 卡点写清" % r["no"], bool(cmd.strip()), "卡点＝「%s」" % cmd[:40]))
        if st.startswith("已处置"):
            toks = FILE_TOKEN.findall(r["evidence"])
            miss = [t for t in toks if not _exists_anywhere(t)]
            out.append(("%s 已处置的证据可核" % r["no"], toks and not miss,
                        "证据点到 %d 个文件｜找不到：%s" % (len(toks), miss)))
    return out


def summary(rows):
    return [r for r in rows if r[1] is False], [r for r in rows if r[1] is None]


def run():
    rows = check()
    bad, un = summary(rows)
    for name, state, msg in rows:
        if state is False:
            print("  [FAIL] %s｜%s" % (name, msg))
    print("\n== 复核处置表 %d 项｜失败 %d｜测不到 %d ==" % (len(rows), len(bad), len(un)))
    if un:
        print("   本次没判 %d 项：%s" % (len(un), "、".join(r[0] for r in un)))
    return len(bad)


def selftest():
    print("== check_open_items 自检 ==")
    rows = check()
    bad, un = summary(rows)
    assert not bad, "真盘上处置表就有失败项：%s" % [(r[0], r[2]) for r in bad]
    print("  [PASS] 正对照：真盘 %d 项全过（测不到 %d）" % (len(rows), len(un)))

    tmp = tempfile.mkdtemp(prefix="openitems_")
    try:
        p = os.path.join(tmp, "t.md")
        base = io.open(TABLE, encoding="utf-8").read()

        def probe(text, label, expect):
            io.open(p, "w", encoding="utf-8", newline="\n").write(text)
            b, _ = summary(check(p))
            hit = [r for r in b if expect in r[0]]
            assert hit, "%s 没被抓到（失败项：%s）" % (label, [r[0] for r in b])
            print("  [PASS] 反向对照：%s → 报「%s」" % (label, hit[0][0]))

        lines = base.splitlines()
        drop = [l for l in lines if not re.match(r"\|\s*\**B7", l)]
        probe("\n".join(drop), "删掉 B7 一行", "13 条齐")
        probe(base.replace("| **已处置** | 数据侧 |", "| **待定** | 数据侧 |", 1), "某条状态改成「待定」", "状态明确")
        probe(base.replace("| **已处置** | 数据侧 |", "| **已处置** | — |", 1), "某条「谁」改成「—」", "有人认领")
        probe(base.replace("python ledger_add.py verify", "python no_such_tool.py run", 1),
              "命令指向不存在的脚本", "命令脚本在盘")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python check_open_items.py [run|selftest]")
    raise SystemExit(selftest() if argv[0] == "selftest" else run())
