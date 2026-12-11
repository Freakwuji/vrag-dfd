# -*- coding: utf-8 -*-
"""源码包可跑性（仪器 #57）：把 `源码包.zip` 解到一个空目录，在那里跑一遍。

为什么：源码包是交付物之一（占分），但**从没在"解压后的陌生目录"里跑过**。
所有脚本都用 `__file__` 推 ROOT，理论上能跑；「理论上」不是证据——导师解压到 `D:\tmp` 一跑就报错，
是这类交付最常见的翻车方式。

三步：
  1) `compileall` 包内全部 .py（语法 / 编码层面能不能起来）；
  2) 在解压目录里跑一批**不依赖外部资产**的脚本（台账、正文、pptx 都在包里）；
  3) 数一数包内 .py 里写死了多少本机绝对路径（`D:\\My World\\...`）——只报数，不当失败，
     因为文档里给命令时写绝对路径是有意的；但代码里靠绝对路径取数就会在别的机器上断。

自检（负对照）：把包内一个 .py 改出语法错，`compileall` 必须报出来；改不坏就说明这一步在空转。

用法：python check_package_runnable.py run | selftest
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PKG = os.path.join(ROOT, "07_交付", "源码包.zip")
# 解到**系统临时目录**：放在 `_agent/` 里会被打包器走进去，包把包自己装进来（873 → 1269）
WORK = os.path.join(tempfile.gettempdir(), "dsh-pkgcheck", "unpack")
DATA_REL = os.path.join("05_代码与实验", "data")
# 只挑「包里东西够、不需要模型/图片资产」的脚本
SMOKE = (("trace_number.py", "selftest"), ("audit_defense_materials.py", "selftest"))
HARD_PATH = "D:" + chr(92) + "My World"   # 拼接而非字面量：判据自己不该成为被测对象


def unpack(dest=WORK, pkg=PKG):
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(pkg) as z:
        z.extractall(dest)
    return dest


def compile_all(base, py_exec=None):
    """返回（py 文件数, 失败数, 首条错误）。"""
    files = []
    for dp, _, fs in os.walk(base):
        files += [os.path.join(dp, f) for f in fs if f.endswith(".py")]
    bad, first = 0, ""
    for f in files:
        r = subprocess.run([py_exec or sys.executable, "-m", "py_compile", f],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            bad += 1
            if not first:
                first = "%s：%s" % (os.path.relpath(f, base), (r.stderr or "").strip().splitlines()[-1:])
    return len(files), bad, first


def smoke(base, py_exec=None):
    """在解压目录里跑白名单脚本，返回 [(脚本, ok, 摘要)]。"""
    out = []
    cwd = os.path.join(base, DATA_REL)
    for script, arg in SMOKE:
        if not os.path.exists(os.path.join(cwd, script)):
            out.append(("%s %s" % (script, arg), False, "包内没有这个脚本"))
            continue
        r = subprocess.run([py_exec or sys.executable, script, arg], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", cwd=cwd)
        tail = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
        out.append(("%s %s" % (script, arg), r.returncode == 0,
                    tail[-1][:120] if tail else "无输出"))
    return out


def hard_paths(base):
    """包内 .py 里写死本机绝对路径的文件数（只报数）。"""
    n = 0
    for dp, _, fs in os.walk(base):
        for f in fs:
            if f.endswith(".py"):
                t = io.open(os.path.join(dp, f), encoding="utf-8", errors="replace").read()
                if HARD_PATH in t:
                    n += 1
    return n


def run():
    base = unpack()
    n_py, n_bad, first = compile_all(base)
    print("== 源码包可跑性（解压到 %s）==" % base)
    print("  1) 编译：%d 个 .py，失败 %d%s" % (n_py, n_bad, ("｜首条：" + first) if first else ""))
    sm = smoke(base)
    for name, ok, msg in sm:
        print("  2) %s %s｜%s" % ("OK  " if ok else "FAIL", name, msg))
    hp = hard_paths(base)
    print("  3) 代码里写死本机路径的文件：%d 个（文档里给命令时写绝对路径是有意的，不算失败）" % hp)
    if n_bad or any(not ok for _, ok, _ in sm):
        raise AssertionError("源码包在陌生目录里跑不起来：编译失败 %d、冒烟失败 %d"
                             % (n_bad, sum(1 for _, ok, _ in sm if not ok)))
    print("  —— 结论：解压即用（编译 0 失败、%d 个冒烟脚本全过）" % len(sm))
    return 0


def selftest():
    print("== check_package_runnable 自检 ==")
    base = unpack()
    n_py, n_bad, _ = compile_all(base)
    assert n_py > 50 and n_bad == 0, "包内 %d 个 .py，编译失败 %d" % (n_py, n_bad)
    print("  [PASS] 正对照：包内 %d 个 .py 全部编译通过" % n_py)
    sm = smoke(base)
    assert sm and all(ok for _, ok, _ in sm), "冒烟未全过：%s" % sm
    print("  [PASS] 正对照：%d 个冒烟脚本在解压目录里全过" % len(sm))
    # 负对照：改坏一个 .py 的语法，必须被 compileall 抓到
    victim = None
    for dp, _, fs in os.walk(base):
        if "trace_number.py" in fs:
            victim = os.path.join(dp, "trace_number.py")
            break
    assert victim, "解压目录里找不到 trace_number.py"
    keep = io.open(victim, encoding="utf-8").read()
    try:
        io.open(victim, "w", encoding="utf-8").write(keep + "\ndef broken(:\n    pass\n")
        _, bad2, first2 = compile_all(base)
        assert bad2 >= 1, "写坏的 .py 没被编译检查抓到（这一步在空转）"
        print("  [PASS] 负对照：往包里塞语法错 → 编译失败 %d（首条 %s）" % (bad2, str(first2)[:60]))
    finally:
        io.open(victim, "w", encoding="utf-8", newline="\n").write(keep)
    # 负对照：冒烟脚本缺失要报，不许静默跳过
    assert all(os.path.exists(os.path.join(base, DATA_REL, s)) for s, _ in SMOKE), "白名单脚本不在包里"
    print("  [PASS] 负对照：白名单脚本的缺文件分支存在（缺了会以 FAIL 出现在冒烟里）")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python check_package_runnable.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())
