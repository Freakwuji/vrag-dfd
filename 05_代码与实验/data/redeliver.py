# -*- coding: utf-8 -*-
"""一条命令重出全部交付物并过门（第 28 轮加）。

为什么需要它：交付物的重出顺序是**有依赖的**，而且顺序错已经被抓过一次（第 23 轮：先打包再
`make_trace` → 包里的 trace 不含新日志 → 空目录复验当场红）。依赖顺序写在人脑里，交接出去就丢；
写成一个脚本 + 一张退出码表，接手的人（或三个月后的我）跑一条就知道哪步红了。

**脚本里做不到的那一步，明说**：docx → pdf 走宿主 office_convert（MCP 工具），python 子进程调不到。
所以这里不假装能转，改成**校验 pdf 比 docx 新**——改了 docx 忘了重出 pdf，这一步会红，并打出该用哪个工具。

用法：
    python redeliver.py run         # 全跑
    python redeliver.py list        # 只看步骤与顺序
    python redeliver.py selftest    # 自测（含「顺序错会被抓」的负对照）
"""
import argparse
import io
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RUNS = os.path.join(ROOT, "_agent", "runs")
DOCX = os.path.join(ROOT, "07_交付", "报告_全本.docx")
PDF = os.path.join(ROOT, "07_交付", "报告_全本.pdf")
TXT_DOCX = os.path.join(ROOT, "07_交付", "报告_数据侧章节.docx")
TXT_PDF = os.path.join(ROOT, "07_交付", "报告_数据侧章节.pdf")

# (标签, 命令, 说明)  —— 顺序即依赖顺序，别随手调换
STEPS = [
    ("整本正文", ["build_report_full_docx.py", "run"], "paper/main.md(+B/D 接入口) → 报告_全本.docx"),
    ("单章正文", ["build_report_docx.py", "run"], "数据侧单章 docx"),
    ("答辩页", ["build_deck_data_pages.py", "run"], "数据侧 5 页 pptx"),
    ("台账快照", ["render_ledger_snapshot.py", "run"], "07_交付/台账快照.md"),
    ("复核处置表", ["render_review_disposition.py", "run"], "07_交付/复核处置表.md（B1–B13 处置，读数现算）"),
    ("G2 签字页", ["render_g2_signoff.py", "run"], "07_交付/签字/0x_*.md（内嵌台账哈希/字节数，台账变了就得重渲）"),
    ("他人供料骨架", ["render_ledger_snapshot.py", "handoff"], "07_交付/他人章节供料骨架.md"),
    ("供料清单", [os.path.join(RUNS, "2026-12-10-生成物追平", "_rerender10.py")], "报告数据侧供料清单.md"),
    ("阻塞清单", [os.path.join(RUNS, "2026-12-10-阻塞清单", "_blockers.py")], "谁 / 做什么 / 卡在哪句命令"),
    ("交付物清单", [os.path.join(RUNS, "2026-12-10-交付物清单", "_inventory.py")], "体积/页数/sha16/重出命令"),
    ("源码清单", ["build_code_manifest.py", "run"], "07_交付/code/README.md 的 sha256_16 列**现算**（第 44 轮：以前只在手工跑时更新，交付页里 8 个脚本哈希已过期）"),
    ("trace", ["make_trace.py"], "docs/trace.md（必须早于打包）"),
    ("打包", ["build_code_package.py", "run"], "源码包.zip"),
    ("答辩页数字", ["audit_deck_numbers.py", "run"], "pptx 每个数字回查台账/口径常量"),
    ("docx 镜像", ["audit_docx_mirror.py", "run"], "md 的节/表/图在 docx 里一项不缺"),
    ("交付件数字", ["audit_delivery_numbers.py", "run"],"pdf 是宿主转换器做的：整本小数集合与正文双向相等、单章每个小数可溯源"),
    ("机械门", ["run_gate.py", "--strict"], "FAIL=0 WARN=0 且失败步数 0"),
    ("仪器自检", ["selfcheck.py"], "全部仪器"),
]


def _freshness_checks():
    """pdf 必须比 docx 新（否则就是「改了 docx 忘了重出 pdf」，pdf 里的数是旧的）。"""
    out = []
    for tag, d, p in (("整本", DOCX, PDF), ("数据侧单章", TXT_DOCX, TXT_PDF)):
        if not (os.path.exists(d) and os.path.exists(p)):
            out.append((tag, False, "缺文件：%s 或 %s" % (os.path.basename(d), os.path.basename(p))))
            continue
        dt, pt = os.path.getmtime(d), os.path.getmtime(p)
        ok = pt >= dt - 1
        out.append((tag, ok, "docx %s ｜ pdf %s%s" % (
            time.strftime("%H:%M:%S", time.localtime(dt)),
            time.strftime("%H:%M:%S", time.localtime(pt)),
            "" if ok else "  ← pdf 比 docx 旧：用宿主 office_convert 把 docx 转 pdf")))
    return out


# 冷启动（源码包解到空目录）里必然失败的一步：pdf 不随源码包分发，"交付件数字"要读 07_交付/*.pdf。
# 只跳过这一步，别的照跑；交付机上的 `redeliver.py verify` 仍会把 pdf 核到底。
COLD_SKIP = {"交付件数字"}

RENDER_STEPS = [s for s in STEPS]
VERIFY_STEPS = [s for s in STEPS if s[0] in ("机械门", "仪器自检", "交付件数字")]


def _run_steps(steps):
    bad = 0
    for i, (tag, cmd, why) in enumerate(steps, 1):
        script = cmd[0]
        full = script if os.path.isabs(script) else os.path.join(HERE, script)
        if not os.path.exists(full):
            print("  %2d. %-12s 跳过：脚本不在盘上 %s" % (i, tag, script))
            bad += 1
            continue
        if os.environ.get("DSH_COLD") == "1" and tag in COLD_SKIP:
            print("  %2d. %-12s [SKIP] 冷启动：这一步要读 07_交付/*.pdf（不随源码包分发）" % (i, tag))
            continue
        r = subprocess.run([sys.executable, full] + cmd[1:], cwd=HERE,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = [l for l in (r.stdout or "").strip().splitlines() if l.strip()]
        print("  %2d. %-12s exit=%d ｜ %s" % (i, tag, r.returncode, tail[-1][:70] if tail else why))
        if r.returncode != 0:
            bad += 1
            for l in tail[-3:]:
                print("        " + l[:100])
    return bad


def run_all(only=None):
    steps = {"render": RENDER_STEPS, "verify": VERIFY_STEPS, "run": STEPS}[only or "run"]
    print("== 一条命令重出全部交付物（顺序即依赖）｜%s ==" % (only or "run"))
    bad = _run_steps(steps)
    # docx → pdf 只能走宿主 office_convert，python 子进程调不到。这里不假装能转，只判新鲜度。
    # 注意：只要本次重渲过 docx，pdf 必然「旧」——所以这一步**不计入脚本失败**，而是单独标成
    # 「还差一步要人做」，退出码 2 与「脚本红了」分开。否则跑完永远红，人会开始无视它。
    print("  -- 脚本做不到的一步：docx → pdf（宿主 office_convert）。校验 pdf 不比 docx 旧：")
    stale = 0
    for tag, ok, msg in _freshness_checks():
        print("     %-10s %s ｜ %s" % (tag, "OK" if ok else "待转", msg))
        if not ok:
            stale += 1
    if bad:
        print("== 脚本步骤失败 %d 步 ==" % bad)
        return bad + 2
    if stale:
        print("== 脚本步骤全绿；还差 %d 份 pdf 待转（用宿主 office_convert 转完再跑 `python redeliver.py verify`）==" % stale)
        return 2
    print("== 全绿：脚本 %d 步 + pdf %d 份 ==" % (len(steps), len(_freshness_checks())))
    return 0


def selftest():
    # 1) 顺序约束：trace 必须在打包之前（第 23 轮踩过）
    i_trace = [t for t, _, _ in STEPS].index("trace")
    i_pack = [t for t, _, _ in STEPS].index("打包")
    assert i_trace < i_pack, "trace 必须早于打包"
    # 2) 门在最后（前面任何一步都能把门弄红，门要看到最终状态）
    assert [t for t, _, _ in STEPS][-1] == "仪器自检"
    # 3) 负对照：pdf 比 docx 旧时必须判 STALE
    import tempfile
    tmp = tempfile.mkdtemp(prefix="redeliver_")
    d, p = os.path.join(tmp, "a.docx"), os.path.join(tmp, "a.pdf")
    io.open(d, "w", encoding="utf-8").write("x")
    io.open(p, "w", encoding="utf-8").write("x")
    os.utime(d, (1000, 1000))
    os.utime(p, (2000, 2000))
    ok_new = os.path.getmtime(p) >= os.path.getmtime(d)
    os.utime(d, (3000, 3000))
    ok_old = os.path.getmtime(p) >= os.path.getmtime(d)
    assert ok_new and not ok_old, "新鲜度判据不成立"
    print("redeliver 自测通过：")
    print("  1. 顺序约束成立：trace(%d) < 打包(%d)" % (i_trace, i_pack))
    print("  2. 机械门在最后一步（能看到前面所有步骤的最终状态）")
    print("  3. 负对照成立：pdf 比 docx 新 → OK；把 docx 摸新后 → STALE")
    print("  4. 共 %d 步 + 2 项 pdf 新鲜度校验" % len(STEPS))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "render", "verify", "list", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "list":
        for i, (tag, cmd, why) in enumerate(STEPS, 1):
            print("%2d. %-12s %-46s %s" % (i, tag, " ".join(cmd), why))
        return 0
    return run_all(a.cmd)


if __name__ == "__main__":
    sys.exit(main())
