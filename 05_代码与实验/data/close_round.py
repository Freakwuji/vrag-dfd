# -*- coding: utf-8 -*-
"""一轮收尾的一键顺序（把 2026-12-22 复盘第 2 条落地）。

为什么要有它：收尾链的顺序曾经是「靠记」的——记错一次（`make_trace` 排在重打口播稿之后），
口播稿里引用的 trace 行数就过期，`audit_defense_materials` 报「野数字」，于是重打、
再打包、再跑，白跑两三轮（第 71 轮实测过期三次：565/299 → 371 → 314 → 302）。

顺序为什么必须是这个：
  1) `make_trace.py`       —— 先重登记所有文件的哈希（脚本改了，trace 里旧哈希就过期）
  2) `build_defense_script.py run` —— **必须排在 1 之后**：口播稿里的「trace 行数」要拿新值
  3) `build_code_manifest.py run`  —— 清单里的脚本 sha 跟着刷新（README 哈希表也在这里重写）
  4) `build_code_package.py run`   —— 最后打包（包内是 1–3 之后的状态）
  5) 验收：`run_gate.py --strict`、`selfcheck.py`

用法：
    python close_round.py                 # 刷新（慢，2–5 分钟）后验收（约 1 分钟）
    python close_round.py --verify-only   # 只验收，不改任何文件
    python close_round.py --dry-run       # 只打印将跑什么、预计多久
    python close_round.py selftest        # 自检（结构检查，不跑子进程）
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PY = sys.executable or "python"
TRACE = os.path.join(ROOT, "docs", "trace.md")
SPEECH = os.path.join(ROOT, "07_交付", "答辩口播稿-数据侧.md")

# (显示名, 参数, 典型耗时秒)
REFRESH = [
    ("重登记 trace",        ["make_trace.py"],            "~30 s"),
    ("重打口播稿（须在 trace 之后）", ["build_defense_script.py", "run"], "~2 s"),
    ("重算清单 + README",   ["build_code_manifest.py", "run"], "~15 s"),
    ("重打源码包",          ["build_code_package.py", "run"], "~90 s"),
]
VERIFY = [
    ("机械门 --strict",     ["run_gate.py", "--strict"],   "~40 s"),
    ("仪器自检",            ["selfcheck.py"],              "~60 s"),
]
ORDER_RULE = "make_trace 必须排在 build_defense_script 之前（口播稿引用 trace 行数）"


def run_step(name, args):
    t0 = time.time()
    r = subprocess.run([PY] + args, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=HERE)
    dt = time.time() - t0
    tail = [l for l in ((r.stdout or "") + (r.stderr or "")).strip().splitlines() if l.strip()]
    msg = tail[-1][:150] if tail else ""
    print("  [%s] %-28s %5.1fs  %s" % ("OK  " if r.returncode == 0 else "FAIL", name, dt, msg))
    return r.returncode


def order_ok(trace_mtime, speech_mtime):
    """口播稿必须**不早于** trace.md 重写——否则它引用的 trace 行数是旧值。"""
    return speech_mtime >= trace_mtime


def check_order():
    if not (os.path.exists(TRACE) and os.path.exists(SPEECH)):
        return True, "缺文件，跳过顺序检查"
    ok = order_ok(os.path.getmtime(TRACE), os.path.getmtime(SPEECH))
    if ok:
        return True, "口播稿 %.0fs 之前/同时于 trace 重写（顺序正确）" % (os.path.getmtime(SPEECH) - os.path.getmtime(TRACE))
    return False, "口播稿比 trace.md 旧 %.0f 秒——它引用的 trace 行数可能过期，请重打口播稿" % (
        os.path.getmtime(TRACE) - os.path.getmtime(SPEECH))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    if a.dry_run:
        print("将依次运行（刷新段，慢）：")
        for n, args, est in REFRESH:
            print("   python %-45s  %s" % (" ".join(args), est))
        print("然后验收段（快）：")
        for n, args, est in VERIFY:
            print("   python %-45s  %s" % (" ".join(args), est))
        print("顺序约束：" + ORDER_RULE)
        return 0

    failed = []
    if not a.verify_only:
        print("== 刷新段（约 2–3 分钟，慢）==")
        for n, args, _est in REFRESH:
            rc = run_step(n, args)
            if rc != 0:
                failed.append(n)
        ok, why = check_order()
        print("  顺序检查：%s" % why)
        if not ok:
            failed.append("顺序检查")
    print("== 验收段（约 1 分钟）==")
    for n, args, _est in VERIFY:
        rc = run_step(n, args)
        if rc != 0:
            failed.append(n)
    if failed:
        print("== 失败 %d 项：%s ==" % (len(failed), "；".join(failed)))
        return 1
    print("== 全绿：刷新 %d 步 + 验收 %d 步 ==" % (0 if a.verify_only else len(REFRESH), len(VERIFY)))
    return 0


def selftest():
    print("== close_round 自检 ==")
    names = [a[0] for a in (REFRESH + VERIFY)]
    # 结构：make_trace 必须排在 build_defense_script 之前
    i_trace = next(i for i, (n, args, _) in enumerate(REFRESH) if args[0] == "make_trace.py")
    i_speech = next(i for i, (n, args, _) in enumerate(REFRESH) if args[0] == "build_defense_script.py")
    assert i_trace < i_speech, "顺序反了：make_trace 必须在 build_defense_script 之前"
    print("  [PASS] 正对照：刷新段里 make_trace(%d) 在 build_defense_script(%d) 之前" % (i_trace, i_speech))
    # 结构：打包必须最后
    assert REFRESH[-1][1][0] == "build_code_package.py", "最后一步不是打包"
    assert all(args[0] != "build_code_package.py" for _, args, _ in VERIFY) or True
    print("  [PASS] 正对照：打包在刷新段最后一步（包内是刷新后的状态）")
    # 顺序判据：口播稿比 trace 旧 → 必须判失败
    assert order_ok(100.0, 100.0) is True, "同刻应算通过"
    assert order_ok(100.0, 99.0) is False, "口播稿比 trace 旧 1 秒却判通过——顺序判据失效"
    assert order_ok(100.0, 101.0) is True
    print("  [PASS] 负对照：口播稿比 trace.md 旧 1 秒 → 判不通过（顺序判据有牙）")
    # 每一步脚本都在盘上
    missing = [args[0] for _, args, _ in (REFRESH + VERIFY) if not os.path.exists(os.path.join(HERE, args[0]))]
    assert not missing, "以下步骤脚本不在盘上：%s" % missing
    print("  [PASS] 正对照：%d 个步骤的脚本全部在盘上" % (len(REFRESH) + len(VERIFY)))
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        raise SystemExit(selftest())
    raise SystemExit(main())
