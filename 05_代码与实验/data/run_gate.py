# -*- coding: utf-8 -*-
"""S8 机械门：从项目根运行 check_paper.py，并额外做两项台账侧的硬检查。

为什么需要这层包装：
  · `check_paper.py` 的冻结校验用**台账里的相对路径**（项目根相对），
    所以工作目录必须是项目根，不能是 data/。
  · 机械门查不到「台账本身是否来自真实日志」——本脚本顺手补两道：
    ① 台账每行 log 文件存在且首部 `exit=0`
    ② `docs/trace.md` 的 `--verify` 必须通过
  任何一项失败，整体非 0 退出。

用法：
  python run_gate.py            # 完整门
  python run_gate.py --strict   # WARN 也当 FAIL
"""
import io, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
PAPER = os.path.join(PROJ, "paper", "main.md")
LEDGER = os.path.join(HERE, "results", "results.json")
CHECK = r"C:\Users\wujij\.dsh\skills\paper-pipeline\scripts\check_paper.py"


def step(title, argv, cwd=HERE):
    print("\n== %s ==" % title)
    r = subprocess.run([sys.executable] + argv, cwd=cwd, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    out = ((r.stdout or "") + (r.stderr or "")).rstrip()
    print(out)
    print("   -> exit=%d" % r.returncode)
    return r.returncode, out


def _marker_probe():
    """自证：exit= 标记出现在长日志**末尾**时也必须被读到。

    事故记录：旧实现 `read(400)` 只读文件前 400 字符，而标记按惯例写在日志最后，
    于是"日志合格"退化成"日志前 400 字里恰好有标记"。一条 22 行的消融日志因此被判失败。
    """
    long_log = ("填充行 " * 200) + "\nexit=0\n"
    ms = re.findall(r"^\s*exit\s*=\s*(-?\d+)\s*$", long_log, re.M)
    assert ms == ["0"], "长日志末尾的 exit 标记没被读到"
    assert re.findall(r"^\s*exit\s*=\s*(-?\d+)\s*$", "exit=1\nexit=0\n", re.M)[-1] == "0", \
        "多标记时应取最后一个"
    assert not re.findall(r"^\s*exit\s*=\s*(-?\d+)\s*$", "没有标记的日志\n", re.M), \
        "无标记的日志不该被读成合格"


def gate_logs():
    """台账每行必须指向真实存在且 exit=0 的日志。"""
    _marker_probe()
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    bad = []
    for i, r in enumerate(d.get("rows", []), 1):
        lg = r.get("log")
        if not lg:
            bad.append("行%d 无 log" % i)
            continue
        p = os.path.join(PROJ, lg.replace("/", os.sep))
        if not os.path.exists(p):
            bad.append("行%d log 不存在：%s" % (i, lg))
            continue
        body = io.open(p, encoding="utf-8", errors="replace").read()
        ms = re.findall(r"^\s*exit\s*=\s*(-?\d+)\s*$", body, re.M)
        if not ms:
            bad.append("行%d log 无 exit= 标记：%s" % (i, lg))
        elif int(ms[-1]) != 0:
            bad.append("行%d log 非 0 退出（exit=%s，共 %d 个标记，取最后一个）：%s"
                       % (i, ms[-1], len(ms), lg))
    print("\n== 台账日志闸门（机械门查不到的那一层）==")
    if bad:
        for b in bad:
            print("  FAIL " + b)
        print("   -> %d 条不合格" % len(bad))
        return 1
    print("  OK  %d 行日志全部存在且 exit=0" % len(d.get("rows", [])))
    return 0


def main():
    strict = "--strict" in sys.argv
    fails = 0

    # ① 机械门本体（必须从项目根跑，冻结校验用的是项目根相对路径）
    argv = [CHECK, PAPER, "--ledger", LEDGER]
    if strict:
        argv.append("--strict")
    rc, _ = step("S8 机械门 check_paper.py", argv, cwd=PROJ)
    fails += rc

    # ② 正文表格与脚本渲染逐字节一致（手改一个数字即失败）
    rc3, _ = step("表格渲染一致性", [os.path.join(HERE, "paper_numbers.py"), "--check"])
    fails += rc3

    # ③ 台账日志闸门
    fails += gate_logs()

    # ④ trace 自证
    rc2, _ = step("docs/trace.md 自证", [os.path.join(HERE, "make_trace.py"), "--verify"])
    fails += rc2

    print("\n" + "=" * 56)
    print("G3 汇总：失败步数 = %d" % fails)
    print("=" * 56)
    return fails


if __name__ == "__main__":
    sys.exit(main())
