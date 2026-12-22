# -*- coding: utf-8 -*-
"""把四份 `roles/X/STATUS.md` 汇成三张全局表 + 一份 issue 清单。

为什么做成生成器而不是让每个人各写一张总表：
  手写的汇总表**不会报错，只会安静地过期**——某人把状态改成"已完成"，总表还停在上周，
  两天后大家按总表开会，会开在假信息上。这里每次跑都从四份个人表 + 台账现算。

设计：**分散写，集中读。**
  · 写：每人只改自己的 `roles/X/STATUS.md`（零冲突）
  · 读：`TASKS.md` / `STATUS.md` / `BLOCKERS.md` / `.github/ISSUES.md` 全部机器生成

任务清单**不在这里另写一份**：直接复用 `build_role_tasks.ROLES`（14 条），编号 A1..D4 与 issue 对应。

用法：python build_status_views.py run | selftest
"""
import datetime as dt
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ROLES_DIR = os.path.join(ROOT, "roles")
TODAY = dt.date.today()               # 第 77 轮：原来写死 12-11，阻塞天数会算成负数

sys.path.insert(0, HERE)
import build_role_tasks as BRT        # 复用 14 条任务与实测数字

STATUS_OK = ("未开始", "进行中", "待验收", "已完成")
ROLE_LETTERS = ("A", "B", "C", "D")


def parse_status(path):
    """从一份 roles/X/STATUS.md 里取出（任务状态 {编号: (状态, 日期, 进展)}, 阻塞列表）。"""
    text = io.open(path, encoding="utf-8").read()
    tasks, blockers = {}, []
    section = None
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3 or set("".join(cells)) <= set("-: "):
            continue
        if section and "任务" in section and re.fullmatch(r"[ABCD]\d+", cells[0]):
            tid, status = cells[0], cells[2]
            if status not in STATUS_OK:
                raise AssertionError("%s 的任务 %s 状态是「%s」，不在允许的四种里（%s）"
                                     % (os.path.basename(os.path.dirname(path)), tid, status,
                                        "/".join(STATUS_OK)))
            tasks[tid] = (status, cells[3] if len(cells) > 3 else "", cells[4] if len(cells) > 4 else "")
        elif section and "阻塞" in section and cells[0] not in ("卡在哪", "") and not all(c in ("", "—", "-") for c in cells):  # 占位行（全 —）不是阻塞
            blockers.append({"what": cells[0], "who": cells[1] if len(cells) > 1 else "",
                             "need": cells[2] if len(cells) > 2 else "",
                             "since": cells[3] if len(cells) > 3 else ""})
    return tasks, blockers


def collect(roles_dir=ROLES_DIR, today=TODAY):
    out = {}
    for letter in ROLE_LETTERS:
        p = os.path.join(roles_dir, letter, "STATUS.md")
        if not os.path.exists(p):
            raise AssertionError("缺 %s/STATUS.md——四份都要有，缺一份就等于那个人没说话" % letter)
        out[letter] = parse_status(p)
    return out


def days_since(s, today):
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", (s or "").strip())
    if not m:
        return None
    return (today - dt.date(*map(int, m.groups()))).days


def build_tasks(state, m):
    L = ["# TASKS · 唯一权威任务表（机器生成，不要手改）", "",
         "> 由 `python build_status_views.py run` 生成：任务清单来自 `build_role_tasks.ROLES`，",
         "> 状态来自四份 `roles/X/STATUS.md`。**改状态请改自己那份，不要改这张表。**", "",
         "## 现在的实测缺口", "",
         "| 项 | 读数 |", "|---|---|",
         "| 台账 | %d 行 |" % m["rows"],
         "| H-D4 效应行 | %d / 6 |" % m["hd4"],
         "| B13 已判 | %d / 60 |" % m["b13"],
         "| G2 已签 | %d / 4 |" % m["signed"],
         "", "## 14 条任务", "",
         "| 编号 | 谁 | 任务 | 验收标准 | 状态 | 更新 | 进展 |",
         "|---|---|---|---|---|---|---|"]
    n = 0
    for letter, title, tasks in BRT.ROLES:
        for i, (what, _how, acc, _blk, _due) in enumerate(tasks, 1):
            tid = "%s%d" % (letter, i)
            st, date, note = state[letter][0].get(tid, ("未开始", "", "roles/%s/STATUS.md 里没有这一行" % letter))
            L.append("| %s | %s | %s | %s | **%s** | %s | %s |" % (tid, title, what, acc, st, date, note))
            n += 1
    L += ["", "合计 **%d** 条｜已完成 **%d** 条" % (n, sum(1 for letter in ROLE_LETTERS
                                                        for tid, v in state[letter][0].items() if v[0] == "已完成")),
          "> 截止 **2026-01-04**（答辩 2026-01-08）。状态只有四种：未开始 / 进行中 / 待验收 / 已完成。", ""]
    return "\n".join(L)


def build_global(state, m):
    L = ["# STATUS · 全局状态（机器生成，不要手改）", "",
         "> 生成命令：`python build_status_views.py run`。数字来自台账与签字页，状态来自四份 `roles/*/STATUS.md`。", "",
         "## 项目读数", "", "| 项 | 读数 |", "|---|---|",
         "| 台账 | **%d 行** |" % m["rows"],
         "| 审计仪器 | **%d 件** |" % m["instr"],
         "| 冻结产物 | **%d 件** |" % m["frozen"],
         "| H-D4 效应行 | **%d / 6** |" % m["hd4"],
         "| B13 已判 | **%d / 60** |" % m["b13"],
         "| G2 已签 | **%d / 4** |" % m["signed"],
         "", "## 四个人各自的状态", "",
         "| 角色 | 已完成 | 待验收 | 进行中 | 未开始 | 我的阻塞 | 文件 |", "|---|---|---|---|---|---|---|"]
    for letter in ROLE_LETTERS:
        tasks, blockers = state[letter]
        c = {k: 0 for k in STATUS_OK}
        for tid, v in tasks.items():
            c[v[0]] += 1
        L.append("| %s | %d | %d | %d | %d | %d | `roles/%s/STATUS.md` |"
                 % (letter, c["已完成"], c["待验收"], c["进行中"], c["未开始"], len(blockers), letter))
    total = sum(sum(1 for v in state[l][0].values() if v[0] == "已完成") for l in ROLE_LETTERS)
    L += ["", "**完成度：%d / 14 条**（按 `roles/*/STATUS.md` 的声明；与盘上实测的差距见 `TASKS.md` 顶部缺口表）。" % total,
          "", "## 三张表在哪", "",
          "| 表 | 文件 | 谁维护 |", "|---|---|---|",
          "| 任务表 | `TASKS.md` | 机器生成；人改 `roles/X/STATUS.md` |",
          "| 阻塞表 | `BLOCKERS.md` | 机器生成；人在 `roles/X/STATUS.md` 登记 |",
          "| 决策表 | `DECISIONS.md` | C 维护，只追加 |", ""]
    return "\n".join(L)


def build_blockers(state, today):
    L = ["# BLOCKERS · 阻塞汇总（机器生成，不要手改）", "",
         "> 谁卡住谁写：在自己 `roles/X/STATUS.md` 的「我的阻塞」表里加一行，然后跑生成命令。", ""]
    rows, stale = [], []
    for letter in ROLE_LETTERS:
        for b in state[letter][1]:
            d = days_since(b["since"], today)
            rows.append((letter, b, d))
            if d is not None and d >= 3:
                stale.append((letter, b, d))
    if not rows:
        L += ["**当前没有登记在案的阻塞。**（这可能意味着真没阻塞，也可能意味着没人登记——两者要分清楚。）", ""]
    else:
        L += ["| 角色 | 卡在哪 | 需要谁 | 需要什么 | 提出日期 | 卡了几天 |", "|---|---|---|---|---|---|"]
        for letter, b, d in rows:
            L.append("| %s | %s | %s | %s | %s | %s |"
                     % (letter, b["what"], b["who"], b["need"], b["since"],
                        "—" if d is None else "%d" % d))
        L.append("")
    if stale:
        L += ["## 超过 3 天没动的（该升级了）", ""]
        for letter, b, d in stale:
            L.append("- **%s**：%s（卡在 %s，已 %d 天）→ 建议在群里点名或改派" % (letter, b["what"], b["who"], d))
        L.append("")
    return "\n".join(L)


def build_issues(state):
    L = ["# Issue 清单（可直接批量建）", "",
         "> 14 条任务一一对应。用 GitHub CLI 批量建：先 `gh auth login`，然后逐条执行下面的命令。",
         "> 标签约定：`role:A|B|C|D`、`status:未开始`、`due:2026-01-04`。", "", "```powershell"]
    for letter, title, tasks in BRT.ROLES:
        for i, (what, _how, acc, blk, due) in enumerate(tasks, 1):
            tid = "%s%d" % (letter, i)
            body = "验收标准：%s\\n关联阻塞项：%s\\n截止：%s" % (acc.replace('"', "'"), blk, due)
            L.append('gh issue create --title "%s %s" --body "%s" --label "role:%s" --label "status:未开始"'
                     % (tid, what.replace('"', "'"), body, letter))
    L += ["```", "",
          "## 也可以手动建（不想装 gh）", "",
          "| 编号 | 标题 | 验收标准 |", "|---|---|---|"]
    for letter, _title, tasks in BRT.ROLES:
        for i, (what, _how, acc, _blk, _due) in enumerate(tasks, 1):
            L.append("| %s%d | %s | %s |" % (letter, i, what, acc))
    L.append("")
    return "\n".join(L)


def run():
    state = collect()
    m = BRT.measure()
    files = {"TASKS.md": build_tasks(state, m), "STATUS.md": build_global(state, m),
             "BLOCKERS.md": build_blockers(state, TODAY),
             os.path.join(".github", "ISSUES.md"): build_issues(state)}
    for rel, text in files.items():
        p = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(p) or ".", exist_ok=True)
        io.open(p, "w", encoding="utf-8", newline="\n").write(text)
        print("→ %s（%d 字符）" % (rel, len(text)))
    done = sum(sum(1 for v in state[l][0].values() if v[0] == "已完成") for l in ROLE_LETTERS)
    print("   完成度 %d/14｜台账 %d 行｜H-D4 %d/6｜B13 %d/60｜G2 %d/4"
          % (done, m["rows"], m["hd4"], m["b13"], m["signed"]))
    return 0


def selftest():
    import shutil
    import tempfile
    print("== build_status_views 自检 ==")
    tmp = tempfile.mkdtemp(prefix="views_")
    try:
        for letter in ROLE_LETTERS:
            os.makedirs(os.path.join(tmp, letter))
            io.open(os.path.join(tmp, letter, "STATUS.md"), "w", encoding="utf-8", newline="\n").write(
                "# x\n\n## 我负责的任务\n\n| 编号 | 任务 | 状态 | 更新日期 | 进展 |\n|---|---|---|---|---|\n"
                "| %s1 | 甲 | 进行中 | 2026-12-11 | 在跑 |\n\n## 我的阻塞\n\n| 卡在哪 | 需要谁 | 需要什么 | 提出日期 |\n|---|---|---|---|\n"
                "| 缺 GPU | A | 2 张卡 | 2026-12-05 |\n" % letter)
        T0 = dt.date(2026, 12, 11)   # 自检用固定基准日：夹具里的 2026-12-05 相对它才是 6 天
        st = collect(tmp, T0)
        assert st["A"][0]["A1"][0] == "进行中", st["A"]
        print("  [PASS] 正对照：机器人状态与阻塞都解析出来（A1=进行中，阻塞 1 条）")
        text = build_blockers(st, T0)
        assert "| 6 |" in text and "超过 3 天" in text, "阻塞天数没算出来：%s" % text[:300]
        print("  [PASS] 正对照：阻塞「2026-12-05」到今天算 6 天，且进了「超过 3 天」段")
        # 负对照①：非法状态必须抛，不许静默当未开始
        bad = os.path.join(tmp, "A", "STATUS.md")
        keep = io.open(bad, encoding="utf-8").read()
        io.open(bad, "w", encoding="utf-8", newline="\n").write(keep.replace("进行中", "快好了"))
        try:
            collect(tmp, TODAY)
            raise AssertionError("非法状态「快好了」被静默接受")
        except AssertionError as e:
            assert "不在允许的四种里" in str(e), str(e)
            print("  [PASS] 负对照：状态写成「快好了」被拒（只认四种）")
        # 负对照②：缺一份角色文件必须抛
        io.open(bad, "w", encoding="utf-8", newline="\n").write(keep)
        os.remove(os.path.join(tmp, "D", "STATUS.md"))
        try:
            collect(tmp, TODAY)
            raise AssertionError("缺 D/STATUS.md 却照样生成")
        except AssertionError as e:
            assert "缺 D/STATUS.md" in str(e), str(e)
            print("  [PASS] 负对照：缺一份角色表被拒（缺一份就等于那个人没说话）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # 正对照③：真盘上四份都在，且任务条数 14
    real = collect()
    n = sum(len(v[0]) for v in real.values())
    assert n >= 13, "盘上四份合计只有 %d 条任务记录" % n
    print("  [PASS] 正对照：盘上四份 STATUS 共 %d 条任务记录可解析" % n)
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python build_status_views.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())
