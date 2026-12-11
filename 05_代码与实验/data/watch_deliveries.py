# -*- coding: utf-8 -*-
"""到件探针：看四件「只能别人给」的东西到了没有，到了就把下一步命令打出来。

为什么要有它：②③④⑤ 全部卡在人手，数据侧已经备齐物料。以前每一轮心跳我都要重新翻一遍
签字页、台账、paper/ 目录去确认「有没有人交东西」——那是重复劳动，而且翻漏一处就会误判。
把这件事做成一条只读探针：**没有到件就一行「无新到件」结束**，到件了立刻打下一步该跑什么。

退出码约定（给心跳用）：
  0 = 无新到件（本轮无事可做）
  2 = 有到件（该动手了，按打印的命令往下走）
  1 = 探针自己出错
"""
import csv
import glob
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DELIVER = os.path.join(ROOT, "07_交付")
DATA = HERE
LEDGER = os.path.join(DATA, "results", "results.json")
HOME = os.path.expanduser("~")


def signed_pages():
    d = os.path.join(DELIVER, "签字")
    out = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not f.endswith(".md"):
            continue
        t = io.open(os.path.join(d, f), encoding="utf-8").read()
        rows = re.findall(r"^\|\s*([^|\n]*?)\s*\|\s*([^|\n]*?)\s*\|\s*([^|\n]*?)\s*\|\s*$", t, re.M)
        if [x for x in rows if any(c.strip() for c in x) and "结论" not in x[0] and "---" not in x[0]]:
            out.append(f)
    return out


def find_judgments():
    """b13_judgments.csv 可能被放在任何地方（浏览器默认下载目录最常见）。"""
    pats = [os.path.join(DELIVER, "B13复核", "b13_judgments*.csv"),
            os.path.join(HOME, "Downloads", "b13_judgments*.csv"),
            os.path.join(HOME, "Desktop", "b13_judgments*.csv"),
            os.path.join(HOME, "下载", "b13_judgments*.csv"),
            os.path.join(ROOT, "**", "b13_judgments*.csv")]
    hits = []
    for p in pats:
        hits += glob.glob(p, recursive=True)
    return sorted(set(hits))


def hd4_rows():
    """A 侧「效应」行 = exp 含 H-D4 **且 seeds 不是 deterministic**。

    第 30 轮踩过：一开始按 `exp 含 H-D4` 数，数出 12 行，差点当成「A 已经跑完了」。
    那 12 行是**数据侧自己的** H-D4 读数（t3_20/t3_40 的 conflict_mean、template_mismatch 等，
    seeds=['deterministic']），是构造验证，不是两臂的模型效应。A 的行一定带多个真实 seed。
    """
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    rows = [r for r in d["rows"] if "H-D4" in str(r.get("exp", "")).upper()]
    data_side = [r for r in rows if "deterministic" in [str(s) for s in (r.get("seeds") or [])]]
    a_side = [r for r in rows if r not in data_side]
    return a_side, data_side


def sections():
    out = []
    for fn in ("section-b_检索.md", "section-d_系统.md"):
        p = os.path.join(ROOT, "paper", fn)
        out.append((fn, os.path.exists(p), os.path.getsize(p) if os.path.exists(p) else 0))
    return out


def main():
    rows = []
    todo = []

    js = find_judgments()
    rows.append(("② B13 判定 csv", "到了 %d 个：%s" % (len(js), os.path.basename(js[-1])) if js else "未到",
                 "python ingest_b13_judgments.py run \"%s\"" % js[-1] if js else
                 "（等 C 判完 60 张后导出）"))
    if js:
        todo.append("②")

    sg = signed_pages()
    rows.append(("③ G2 会签", "已填 %d/4 份%s" % (len(sg), ("：" + "、".join(sg)) if sg else ""),
                 "python render_g2_signoff.py verify" if sg else "（等 A/B/C/D 各自填签字栏）"))
    if sg:
        todo.append("③")

    a_side, data_side = hd4_rows()
    hr = a_side
    rows.append(("④ H-D4 两臂（A 侧）", "A 侧 %d 行（另有数据侧 %d 行，非效应侧）" % (len(a_side), len(data_side)),
                 "跑正文并入：python render_ledger_snapshot.py run" if hr else
                 "（等 A 按 H-D4供料单 跑两臂并回填；seeds 不能是 deterministic）"))
    if hr:
        todo.append("④")

    sec = sections()
    present = [fn for fn, ex, _ in sec if ex]
    rows.append(("⑤ B/D 两节", ("到了 " + "、".join(present)) if present else
                 "未到（%s）" % "、".join(fn for fn, ex, _ in sec if not ex),
                 "python redeliver.py run" if present else "（等 B/D 存成那两个文件名）"))
    if present:
        todo.append("⑤")

    print("== 到件探针（只读）==")
    for name, state, cmd in rows:
        print("  %-16s %-40s → %s" % (name, state, cmd))
    print("== 结论：%s ==" % ("有到件 " + "、".join(todo) + "，该动手了" if todo else "无新到件，本轮无事可做"))
    return 2 if todo else 0


if __name__ == "__main__":
    sys.exit(main())
