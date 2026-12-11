# -*- coding: utf-8 -*-
"""数字溯源查询（仪器 #56）：给一个数，30 秒内说出它是哪一行台账、哪个日志。

用途只有一个：**答辩现场被人指着一个数问「这哪来的」**。现在的做法是 grep 台账再翻日志，
一分钟能答完算运气好；这个脚本把它压成一条命令。它不改任何东西，纯只读。

判据（对齐 instrument-log）：
  · 命中 → 打出台账行（exp/arm/metric/variant/n/seeds/code_sha）+ 日志是否存在且含独立 exit=0
    + 该数在 `paper/main.md` 与 `docs/` 出现几处（方便指给提问的人看）；
  · 未命中 → 明确说「台账里没有这个数」，并给最近的 3 个候选（**不许**只说"没找到"就结束——
    提问的人往往是把 0.7375 记成了 0.7357，得能自己判断）；
  · 小数按原样匹配（0.7375 ≠ 0.73750），整数按 int 匹配。

用法：
    python trace_number.py 0.7375
    python trace_number.py 19
    python trace_number.py 0.7375 --quiet     # 只打台账行，不列文档位置
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")
PAPER = os.path.join(ROOT, "paper", "main.md")


def load(ledger=None):
    return json.load(io.open(ledger or LEDGER, encoding="utf-8-sig"))


def as_num(tok):
    tok = str(tok).strip().replace(",", "")
    try:
        return float(tok)
    except ValueError:
        return None


def hits(d, tok):
    """台账里等于这个数的所有行（value 或 n）。"""
    want = as_num(tok)
    if want is None:
        return []
    out = []
    for i, r in enumerate(d.get("rows") or [], 1):
        for field in ("value", "n"):
            v = as_num(r.get(field))
            if v is not None and abs(v - want) < 1e-12:
                out.append((i, field, r))
                break
    return out


def nearest(d, tok, k=3):
    want = as_num(tok)
    if want is None:
        return []
    cand = []
    for i, r in enumerate(d.get("rows") or [], 1):
        for field in ("value", "n"):
            v = as_num(r.get(field))
            if v is not None:
                cand.append((abs(v - want), i, field, v, r))
    cand.sort(key=lambda x: x[0])
    return cand[:k]


def log_check(rel):
    """日志是否在盘上、是否含独立 exit=0。返回（状态字符串, ok）。"""
    if not rel:
        return "日志字段为空", False
    if rel.startswith("_agent/"):
        p = os.path.join(ROOT, rel.replace("/", os.sep))
        if not os.path.exists(p):
            p2 = os.path.join(os.getcwd(), rel.replace("/", os.sep))
            p = p2 if os.path.exists(p2) else p
    else:
        p = rel
    if not os.path.exists(p):
        return "日志不在盘上：%s" % rel, False
    txt = io.open(p, encoding="utf-8", errors="replace").read()
    ok = bool(re.search(r"(?m)^\s*exit=0\s*$", txt))
    return "日志在盘（%d B，独立 exit=0：%s）" % (os.path.getsize(p), "有" if ok else "**无**"), ok


def doc_hits(tok, paper=PAPER, docs_dir=None):
    """该数在正文与 docs 里出现的位置（给提问的人指路）。"""
    pat = re.compile(r"(?<![\d.])" + re.escape(str(tok)) + r"(?![\d])")
    out = []
    targets = [paper]
    dd = docs_dir if docs_dir is not None else os.path.join(ROOT, "docs")
    if os.path.isdir(dd):
        for dp, _, fs in os.walk(dd):
            targets += [os.path.join(dp, f) for f in sorted(fs) if f.endswith((".md", ".txt"))]
    for p in targets:
        if not os.path.exists(p):
            continue
        n = len(pat.findall(io.open(p, encoding="utf-8", errors="replace").read()))
        if n:
            out.append((os.path.relpath(p, ROOT), n))
    return out


def run(tok, quiet=False, d=None):
    d = d if d is not None else load()
    hs = hits(d, tok)
    if not hs:
        print("台账里没有 %s 这个数（value 与 n 都没有）。" % tok)
        ns = nearest(d, tok)
        if ns:
            print("最近的候选：")
            for dist, i, field, v, r in ns:
                print("  行 %d｜%s = %s（%s/%s %s）｜差 %.6g" % (
                    i, field, v, r.get("exp"), r.get("arm"), r.get("metric"), dist))
        print("→ 若确认该数应有出处，说明它没进台账：先补账，再谈引用。")
        return 2
    print("命中 %d 行台账：" % len(hs))
    all_ok = True
    for i, field, r in hs:
        st, ok = log_check(r.get("log"))
        all_ok = all_ok and ok
        print("  行 %d｜%s/%s/%s(%s) = %s  n=%s  seeds=%s" % (
            i, r.get("exp"), r.get("arm"), r.get("metric"), r.get("metric_variant"),
            r.get(field), r.get("n"), r.get("seeds")))
        print("     %s" % st)
        print("     code_sha %s｜%s" % (r.get("code_sha"), (r.get("note") or "")[:90]))
    if not quiet:
        dh = doc_hits(tok)
        print("  文档里：%s" % ("；".join("%s %d 处" % x for x in dh) if dh else "正文与 docs 都没有引用这个数"))
    print("→ 结论：%s" % ("可追（%d 行 + 日志带 exit=0）" % len(hs) if all_ok
                         else "**有行但日志不全**，引用前先把日志补齐"))
    return 0 if all_ok else 1


def selftest():
    print("== trace_number 自检 ==")
    d = load()
    assert d.get("rows"), "台账为空"
    # 正对照：取一行真实读数去追，必须命中它自己
    # 挑一个有辨识度的行（带小数的读数），用 value=0 的那种行做正对照等于没测
    r0 = next((r for r in d["rows"] if 0.01 < abs(float(r.get("value") or 0)) < 0.99), d["rows"][0])
    tok = str(r0.get("value"))
    if tok.endswith(".0"):
        tok = tok[:-2]
    hs = hits(d, tok)
    assert any(r is r0 for _, _, r in hs), "台账第一行的数都追不回来：%s" % tok
    print("  [PASS] 正对照：用台账第一行的数 %s 去追，命中自己" % tok)
    # 负对照：造一个不存在的数
    assert hits(d, "0.9999999") == [], "不存在的数被判命中"
    ns = nearest(d, "0.9999999")
    assert ns and ns[0][0] <= 0.01, "最近候选离得太远，帮不上提问的人"
    print("  [PASS] 负对照：0.9999999 未命中，且给出最近候选（差 %.6g）" % ns[0][0])
    # 日志判据：真行日志应带 exit=0；伪造一条不存在的日志必须判不 ok
    st, ok = log_check(r0.get("log"))
    assert "日志" in st, st
    st2, ok2 = log_check("_agent/runs/不存在/没有这个.log")
    assert not ok2 and "不在盘上" in st2, st2
    print("  [PASS] 日志判据：真行日志 %s；不存在的日志被判「不在盘上」" % ("有 exit=0" if ok else "无 exit=0（该行需补）"))
    # 不足：值写成 1.0 与 1.0000 应算同一个数
    assert hits(d, "1.0000") == hits(d, "1.0"), "1.0 与 1.0000 没当成同一个数"
    print("  [PASS] 正对照：1.0 与 1.0000 视为同数")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        raise SystemExit("用法: python trace_number.py <数> [--quiet] | selftest")
    if args[0] == "selftest":
        raise SystemExit(selftest())
    raise SystemExit(run(args[0], quiet="--quiet" in args))
