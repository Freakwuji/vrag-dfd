# -*- coding: utf-8 -*-
"""文档命令可执行性审计：把交付文档里写的每条命令都机器核一遍。

起因（第 31 轮）：我在 G2 会签页上让 A/C/D 去跑 `render_g2_signoff.py --verify`——
这条命令**根本不成立**（本仓库用位置参数），而且活了 17 轮没人发现，因为没人把它当断言去跑。
从此立规矩：文档里出现的每条命令，要么被真的执行过，要么被 argparse 的 --help 证明存在。

分级（关键设计）：
* **可解析** = 脚本在盘上 + 子命令/参数出现在该脚本的 `--help` 里 → 这是文档正确性，必须 100%；
* **绿**     = 只读命令真跑一遍且 exit=0 → 这是当前状态，允许暂时不绿（例如 trace 还没重跑），只报不拦。
把两件事混成一个通过率，会得到一个既抓不到假命令、又天天误报的门。

核对分两层：可解析性用**静态源码字面**（零副作用），只读命令再真跑一遍看退出码。
"""
import argparse
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))

TARGETS = ["paper/main.md", "07_交付/README.md", "docs/g2-signoff.md", "docs/budget-review.md",
           "07_交付/台账快照.md", "07_交付/他人章节供料骨架.md",
           # 签字页按目录枚举：写死 01/02/03 会漏掉后补的第 4 个人（B 页就是这么被漏在包外的）
           "07_交付/签字/01_A_训练推理.md", "07_交付/签字/02_C_评测写作.md",
           "07_交付/签字/03_D_系统交付.md", "07_交付/签字/04_B_检索重排.md",
           "07_交付/H-D4供料单-A.md", "07_交付/B13复核/复核指南.md",
           # 第 45 轮：这三张是"人真正照着做"的表，以前一条命令都没被核过
           "07_交付/阻塞清单.md", "07_交付/复核处置表.md", "07_交付/交付物清单.md"]
FENCE = re.compile(r"```[a-zA-Z]*\s*\n(.*?)```", re.S)
CMD = re.compile(r"^\s*python\s+([A-Za-z0-9_\-\.]+\.py)((?:\s+[^\s#]+)*)\s*$")
# 第 45 轮：`run <csv路径>`、`--level LEVEL` 这类占位符不是错参数，不该被报成"源码里找不到"
PLACEHOLDER = re.compile(r"^[<\[\{].*[>\]\}]$|^[A-Z][A-Z0-9_]{2,}$")
# 允许真跑的命令用**显式白名单**，不靠「看起来像只读」的规则猜：
# 审计工具一旦执行到会写盘的命令（`paper_numbers.py --sync`、`make_trace.py` 写入模式、
# `render_g2_signoff.py split`），就等于在被审计的文件上动手，而且登记进 selfcheck 后
# 每次跑闸门都会改一次论文。白名单外一律只做静态核对。
EXEC_OK = {
    ("ledger_add.py", "verify", frozenset()),
    ("render_g2_signoff.py", "verify", frozenset()),
    ("retrieval_features.py", "selftest", frozenset()),
    ("audit_doc_consistency.py", "run", frozenset()),
    ("make_trace.py", "", frozenset({"--verify"})),
}
MIN_COMMANDS = 20     # 少于这个数说明提取器坏了或者文档被换空，不许空转通过
# 本项目绝大多数命令写在**行内反引号**里而不是围栏块：只读围栏块时审计只看到 9/34 处，
# 却照样报 1.0000。所以行内提法必须一起读，并且断言「每一处 python 提法都被解析到了」。
MENTION = re.compile(r"python\s+([A-Za-z0-9_\-\.]+\.py)")
# 提法后面跟的可能是行内代码结束符、中文说明、注释、表格竖线——一律当参数结束
TAIL_CUT = re.compile(r"[`\n\r一-鿿（）()。，,、：；！？|＝=#]")
HELP_CACHE = {}


def source_text(script):
    """核对证据 = 脚本源码里的字面量，**不执行任何脚本**。

    为什么不用 `--help`：本仓库的 run_gate.py 根本没有 argparse，`python run_gate.py --help`
    会**直接把整条闸门跑一遍**（本轮实测），一旦这个审计登记进 selfcheck，就是
    run_gate → selfcheck → 本审计 → run_gate 的递归。静态核对的代价是偏松
    （参数名以字面形式出现在源码里即算存在），换来的是零副作用、零递归、零写盘。
    """
    if script in HELP_CACHE:
        return HELP_CACHE[script]
    p = os.path.join(HERE, script)
    txt = io.open(p, encoding="utf-8").read() if os.path.exists(p) else None
    HELP_CACHE[script] = txt
    return txt


def extract(root=None):
    """单趟扫全文：每处 `python X.py ...` 提法解析一次，位置天然去重。

    先只读围栏块（9/34），再补行内反引号（24/34），每次都照样报 1.0000——
    这就是「覆盖率不核对的通过率」有多危险。现在正文里的裸提法也算，
    并且 audit() 里断言解析数 == 提法总数，漏读直接报错。
    """
    root = root or PROJ
    cmds, missing_files = [], []
    for rel in TARGETS:
        p = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.exists(p):
            missing_files.append(rel)
            continue
        txt = io.open(p, encoding="utf-8-sig").read()
        for m in MENTION.finditer(txt):
            tail = m.string[m.end():m.end() + 100]
            tail = TAIL_CUT.split(tail)[0].split("#")[0]
            args = tail.split()
            sub = next((a for a in args if not a.startswith("-")), "")
            flags = [a for a in args if a.startswith("-")]
            line = txt[max(0, txt.rfind("\n", 0, m.start()) + 1):txt.find("\n", m.end())]
            cmds.append({"doc": rel, "script": m.group(1), "sub": sub.strip(),
                         "flags": [f.strip() for f in flags], "line": line.strip()[:90]})
    return cmds, missing_files


def resolve(cmds):
    """文档正确性：脚本在不在盘上、子命令与参数在不在 argparse 的 --help 里。"""
    bad = []
    for c in cmds:
        src = source_text(c["script"])
        if src is None:
            bad.append((c["doc"], c["line"], "脚本不存在"))
            continue
        for tok in [c["sub"]] + c["flags"]:
            if not tok or PLACEHOLDER.match(tok):
                continue          # 占位符是人要替换的真值，不是写错的参数
            if ('"%s"' % tok) not in src and ("'%s'" % tok) not in src:
                bad.append((c["doc"], c["line"], f"`{tok}` 在该脚本源码里找不到（多半是写错的参数）"))
    return bad


def run_safe(cmds):
    """只跑只读命令；退出码作为「当前状态」上报，不参与可解析率。"""
    green, red, skipped = [], [], []
    for c in cmds:
        if (c["script"], c["sub"], frozenset(c["flags"])) not in EXEC_OK:
            skipped.append(c)      # 白名单外：只核存在性，绝不执行
            continue
        argv = [sys.executable, c["script"]] + ([c["sub"]] if c["sub"] else []) + c["flags"]
        r = subprocess.run(argv, cwd=HERE, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        (green if r.returncode == 0 else red).append((c["line"], r.returncode))
    return green, red, skipped


def audit():
    cmds, missing_files = extract()
    if len(cmds) < MIN_COMMANDS:
        raise AssertionError(f"只提取到 {len(cmds)} 条命令（<{MIN_COMMANDS}）：提取器或文档集有问题，"
                             "空集上的通过率不算通过")
    if missing_files:
        raise AssertionError(f"审计清单里有文件不存在：{missing_files}（文档被改名就会静默漏检）")
    total_mentions = 0
    for rel in TARGETS:
        t = io.open(os.path.join(PROJ, rel.replace("/", os.sep)), encoding="utf-8-sig").read()
        total_mentions += len(re.findall(r"python\s+[A-Za-z0-9_\-\.]+\.py", t))
    if len(cmds) < total_mentions:
        raise AssertionError(f"漏读：文档里有 {total_mentions} 处 python 提法，只解析到 {len(cmds)} 处"
                             "——覆盖率不满的通过率没有意义（上一版就是这个形状的空转门）")
    bad = resolve(cmds)
    uniq = {(c["script"], c["sub"], tuple(c["flags"])) for c in cmds}
    green, red, skipped = run_safe(list({(c["script"], c["sub"], tuple(c["flags"])): c
                                         for c in cmds}.values()))
    return {"n": len(cmds), "mentions": total_mentions, "n_uniq": len(uniq), "bad": bad,
            "green": green, "red": red,
            "skipped": len(skipped), "rate": 1.0 - len(bad) / float(len(cmds)),
            "green_rate": len(green) / float(len(green) + len(red)) if (green or red) else 0.0}


def selftest():
    import tempfile
    shutil_ok = True
    print("== audit_doc_commands 自检 ==")
    a = audit()
    assert not a["bad"], a["bad"][:3]
    assert a["n"] == a["mentions"], (a["n"], a["mentions"])
    print(f"  [PASS] 正对照：{a['mentions']} 处提法 100% 解析（{a['n_uniq']} 条唯一），全部可解析，"
          f"其中只读真跑 {len(a['green'])} 条 exit=0、{a['skipped']} 条只核存在性")
    # 反向 1：臆造脚本名
    bad1 = resolve([{"doc": "x", "line": "python this_script_does_not_exist.py verify",
                     "script": "this_script_does_not_exist.py", "sub": "verify", "flags": []}])
    assert bad1 and "脚本不存在" in bad1[0][2], bad1
    print("  [PASS] 反向对照：臆造脚本名 → 点名")
    # 反向 2：臆造子命令（第 31 轮那个错就是这个形状：--verify 从来没被 argparse 承认过）
    bad2 = resolve([{"doc": "x", "line": "python ledger_add.py frobnicate",
                     "script": "ledger_add.py", "sub": "frobnicate", "flags": []}])
    assert bad2 and "frobnicate" in bad2[0][2], bad2
    print("  [PASS] 反向对照：臆造子命令 → 在源码字面核对里被抓")
    bad3 = resolve([{"doc": "x", "line": "python run_gate.py --nonexistent-flag",
                     "script": "run_gate.py", "sub": "", "flags": ["--nonexistent-flag"]}])
    assert bad3 and "--nonexistent-flag" in bad3[0][2], bad3
    print("  [PASS] 反向对照：臆造参数同样被抓（纯静态，不会被 --help 副作用牵连）")
    # 第 45 轮：三张"人照着做"的表必须真的在范围内，而且真的抽到命令（有个名字不算覆盖）
    cmds, _ = extract()
    got = {}
    for c in cmds:
        got[c["doc"]] = got.get(c["doc"], 0) + 1
    need = ("07_交付/阻塞清单.md", "07_交付/复核处置表.md", "07_交付/交付物清单.md")
    empty = [d for d in need if not got.get(d)]
    assert not empty, f"这些表在 TARGETS 里却没抽到任何命令（等于没审）：{empty}"
    print("  [PASS] 三张人照着做的表在范围内且抽到命令：%s"
          % "、".join("%s %d 条" % (d.split("/")[-1], got[d]) for d in need))
    # 反向 3：空集不许通过
    keep = list(TARGETS)
    try:
        TARGETS[:] = ["docs/这个文件不存在.md"]
        try:
            audit()
            raise AssertionError("文档集全空竟然没拒绝")
        except AssertionError as e:
            assert "不存在" in str(e) or "提取到" in str(e), e
            print("  [PASS] 反向对照：文档集为空/被改名 → 拒绝给出通过率（空集不算通过）")
    finally:
        TARGETS[:] = keep
    print("  自检全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    r = audit()
    print("== 文档命令可执行性审计 ==")
    print(f"  扫描 {len(TARGETS)} 份文档：{r['mentions']} 处 python 提法全部解析（围栏 + 行内）"
          f"，归并后 {r['n_uniq']} 条唯一命令")
    print(f"  可解析率 {r['rate']:.4f}（不解析的就是文档里的假命令）")
    print(f"  只读命令真跑：{len(r['green'])} 绿 / {len(r['red'])} 不绿 / {r['skipped']} 条只核存在性")
    if r["bad"]:
        for d, line, why in r["bad"][:6]:
            print(f"  [FAIL] {d}: {line} —— {why}")
        raise AssertionError(f"文档里有 {len(r['bad'])} 条命令不可解析")
    if r["red"]:
        print("  （不绿只说明当前状态，不说明文档写错：例如 trace 还没重跑）"
              + " " + "; ".join(f"{l} exit={c}" for l, c in r["red"][:3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
