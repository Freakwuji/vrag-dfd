# -*- coding: utf-8 -*-
"""审计规模自述：仪器数 / 断言数 / trace 覆盖 / 冻结数，全部从盘上现算。

为什么要这个脚本而不是手写数字：
  `check_paper.py` 会比对**结果段里每一个 ≥10 的整数**和每一个带小数的数。
  "17 件仪器""208 条断言"这类审计规模数字若手写进正文，台账里找不到
  ⇒ UNTRACED_NUMBER ⇒ 机械门 FAIL。所以它们必须和实验数字一样，
  先有可复现的来源（本脚本）、再进台账、再进正文。

口径：
  · 仪器数 = `selfcheck.py` 里登记的条目数（正则是 `("名字", [..]`），不是"我记得有 17 个"
  · 断言数 = 目录下所有 `.py` 里行首 `assert ` 的条数
  · trace 覆盖 = `docs/trace.md` 表行数（以 `| ` 开头且含 sha256 列的行）
  · 冻结数 = 台账 `frozen` 数组长度
"""
import io, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
DOCS = os.path.join(PROJ, "docs")
LEDGER = os.path.join(HERE, "results", "results.json")


def instruments():
    s = io.open(os.path.join(HERE, "selfcheck.py"), encoding="utf-8").read()
    return len(re.findall(r'^\s*\("([a-z_0-9]+)",\s*\[', s, re.M))


def assertions():
    n = 0
    per = {}
    for f in sorted(os.listdir(HERE)):
        if not f.endswith(".py"):
            continue
        c = len(re.findall(r"^\s*assert\s", io.open(os.path.join(HERE, f), encoding="utf-8").read(), re.M))
        if c:
            per[f] = c
            n += c
    return n, per


def trace_rows():
    p = os.path.join(DOCS, "trace.md")
    if not os.path.exists(p):
        return 0
    n = 0
    for line in io.open(p, encoding="utf-8"):
        t = line.strip()
        # 行格式：| `path` | `sha256_16` | bytes | mtime |（哈希带反引号）
        if t.startswith("|") and re.search(r"`[0-9a-f]{16}`", t):
            n += 1
    return n


def frozen():
    if not os.path.exists(LEDGER):
        return 0
    return len(json.load(io.open(LEDGER, encoding="utf-8-sig")).get("frozen") or [])


def main():
    ni, na, nt, nf = instruments(), assertions()[0], trace_rows(), frozen()
    per = assertions()[1]
    print("== 审计规模（全部现算） ==")
    print("  仪器数            instruments        = %d" % ni)
    print("  断言数            assertions         = %d" % na)
    print("  trace 覆盖文件    trace_files        = %d" % nt)
    print("  冻结产物          frozen_artifacts   = %d" % nf)
    print()
    print("  断言分布（前 8）:")
    for k, v in sorted(per.items(), key=lambda kv: -kv[1])[:8]:
        print("    %-28s %d" % (k, v))
    print()
    print("  口径：仪器数取 selfcheck 登记条目；断言数按行首 `assert `；")
    print("        trace 覆盖按 trace.md 中含 16 位哈希的表行；冻结数取台账 frozen 长度")
    return {"instruments": ni, "assertions": na, "trace_files": nt,
            "frozen_artifacts": nf}


if __name__ == "__main__":
    r = main()
    if "--json" in sys.argv:
        print(json.dumps(r, ensure_ascii=False))
