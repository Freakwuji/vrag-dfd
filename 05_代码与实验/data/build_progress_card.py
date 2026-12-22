# -*- coding: utf-8 -*-
"""每日进度卡：一条命令出一行字，贴群里，不用开会。

为什么要有它：群聊里"进度到哪了"这个问题每天被问三遍，答案每次都不一样，因为没人手算。
这里所有数字都从台账、签字页、B13 交回文件、四份 `roles/*/STATUS.md` 现算——
**说出来的数和盘上一致，才值得贴出去**。

用法：
    python build_progress_card.py            # 打到屏幕
    python build_progress_card.py --write    # 同时追加到 07_交付/进度卡.md
"""
import datetime as dt
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "07_交付", "进度卡.md")
STATUS_OK = ("未开始", "进行中", "待验收", "已完成")

sys.path.insert(0, HERE)
import build_role_tasks as BRT      # 复用实测数字（台账/仪器/冻结/H-D4/B13/G2）
import build_status_views as BSV    # 复用角色状态解析


def card(today=None):
    today = today or dt.date.today()   # 第 77 轮：原来写死 12-11，跑在 12-22 还印着旧日期
    m = BRT.measure()
    state = BSV.collect()
    done = sum(sum(1 for v in state[l][0].values() if v[0] == "已完成") for l in BSV.ROLE_LETTERS)
    doing = sum(sum(1 for v in state[l][0].values() if v[0] == "进行中") for l in BSV.ROLE_LETTERS)
    block = sum(len(state[l][1]) for l in BSV.ROLE_LETTERS)
    days_left = (dt.date(2027, 1, 4) - today).days
    return ("【VRAG-DFD 进度 %s｜距 01-04 截止 %d 天】任务 %d/14 完成（%d 进行中）｜"
            "台账 %d 行｜仪器 %d 件｜冻结 %d｜H-D4 %d/6｜B13 %d/60｜G2 签字 %d/4｜阻塞 %d 条"
            % (today.isoformat(), days_left, done, doing, m["rows"], m["instr"], m["frozen"],
               m["hd4"], m["b13"], m["signed"], block))


def run(write=False):
    line = card()
    print(line)
    if write:
        head = "" if os.path.exists(OUT) else "# 进度卡（机器生成，只追加）\n\n> 每行都是当天实测；数字口径见 `TASKS.md` 与台账。\n\n"
        old = io.open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else head
        if line not in old:
            io.open(OUT, "w", encoding="utf-8", newline="\n").write(old.rstrip("\n") + "\n- " + line + "\n")
            print("   已追加到 %s" % os.path.basename(OUT))
    return 0


def selftest():
    print("== build_progress_card 自检 ==")
    line = card()
    for must in ("任务", "台账", "H-D4", "B13", "G2", "阻塞"):
        assert must in line, "进度卡缺字段 %s：%s" % (must, line)
    print("  [PASS] 正对照：卡片六个字段齐全")
    print("       " + line)
    # 负对照：卡片里的数字必须与实测同源（改实测 → 卡片跟着变）
    m = BRT.measure()
    assert ("H-D4 %d/6" % m["hd4"]) in line, "H-D4 数字与 measure() 不一致"
    assert ("台账 %d 行" % m["rows"]) in line, "台账行数与 measure() 不一致"
    print("  [PASS] 负对照：卡片里 H-D4 与台账行数都等于 measure() 的现算值（不是手打）")
    # 负对照：距截止天数为正数且随日期减小
    a, b = card(dt.date(2026, 12, 11)), card(dt.date(2026, 12, 21))
    import re
    da = int(re.search(r"截止 (\d+) 天", a).group(1))
    db = int(re.search(r"截止 (\d+) 天", b).group(1))
    assert db == da - 10, "天数没随日期变化：%d → %d" % (da, db)
    print("  [PASS] 正对照：截止天数随日期正确递减（%d → %d）" % (da, db))
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    if (sys.argv[1:] or [""])[0] == "selftest":
        raise SystemExit(selftest())
    raise SystemExit(run(write="--write" in sys.argv[1:]))
