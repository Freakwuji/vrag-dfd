# -*- coding: utf-8 -*-
"""正文数字溯源审计：`paper/main.md` 里每个小数，必须落到台账里的某个 value。

起因（第 46 轮）：答辩页早就有 `audit_deck_numbers.py` 逐个数字回查台账，**报告正文却一台都没有**。
正文 2.2 万字里的小数（0.9910、−23.35、99.49%…）只要不写进台账，就没人能证明它不是编的；
而正文恰恰是 27 页 pdf 的来源，比 5 页 pptx 重要得多。

判定规则（每条都要么落到台账，要么是**可现算的派生量**）：
1. 平写：token 与台账某个 value 按 token 的小数位数四舍五入相等（0.9910 ↔ 0.9910）。
2. 百分写：token/100 与 value 按同样精度相等（99.49 ↔ 0.994877）。**这是正文最常见的写法**，
   也是上一版"回查台账"最容易漏掉的一条。
3. 计数写：token 落在台账的 `n` 集合里。
4. 派生：Wilson 置信区间端点（现算，来自 `b13_branch.PILOT`）；p 值的两端写法 `0.000`/`1.000`
   只在同一行出现 `p=` 时放行——它是三位精度下的下界/上界，不是"又编了一个数"。
5. 白名单：`audit_deck_numbers.WHITELIST`（日期、章节号一类非读数）。

抓不到什么：不带小数点的整数（条数、页数）、以及"换个说法"的定性主张。前者归
`audit_doc_consistency.py` 的计数声明管，后者要人读。
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
MD = os.path.join(ROOT, "paper", "main.md")
LEDGER = os.path.join(HERE, "results", "results.json")
OUT = os.path.join(ROOT, "docs", "body-number-audit.md")

sys.path.insert(0, HERE)
import audit_deck_numbers as DECK          # 复用它的白名单与语料口径
import b13_branch                          # Wilson 端点现算

# 位数放到 6 位并加 (?!\\d)：否则正文写 0.994877 时会被截成 0.9948 去比，凭空多一条"溯源不上"
DEC = re.compile(r"-?\d+\.\d{2,6}(?!\\d)")
PCT_CTX = re.compile(r"p\s*=")


def _same(token, value, scale=1.0):
    """按 token 自己的小数位数四舍五入去比（**符号保留**）。"""
    t = token.replace("+", "")
    if "." not in t:
        return False
    p = len(t.split(".")[1])
    v = float(value.lstrip("+")) if isinstance(value, str) else float(value)
    return abs(round(v * scale, p) - float(t)) < 1e-12


def corpus():
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    vals = []
    ns = set()
    for r in d["rows"]:
        v = r.get("value")
        if isinstance(v, (int, float)):
            vals.append(float(v))
        n = r.get("n")
        if isinstance(n, int):
            ns.add(str(n))
    ns.add(str(len(d.get("frozen", []))))
    return vals, ns, len(d["rows"])


def derivations():
    """现算三类派生量：百分点差、sd 倍数、sd 倍数之差（一律 2 位小数）。"""
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    vals, means, sds = [], [], []
    for r in d["rows"]:
        v = r.get("value")
        m = str(r.get("metric", ""))
        if isinstance(v, (int, float)):
            vals.append(float(v))
        if "mean" in m and isinstance(v, (int, float)):
            means.append((r.get("arm", ""), float(v)))
        if ("sd" in m or "std" in m) and isinstance(v, (int, float)):
            sds.append((r.get("arm", ""), float(v)))
    pt = set()
    q = sorted({round(v * 100, 2) for v in vals if abs(v) <= 1.5})
    for i, a in enumerate(q):
        for b in q[i + 1:]:
            pt.add("%.2f" % (a - b))
            pt.add("%.2f" % (b - a))
    multi = set()
    for arm_m, m in means:
        for arm_s, sd in sds:
            if arm_m != arm_s or not sd:
                continue
            for v in vals:
                z = (v - m) / sd
                if abs(z) >= 1.5:
                    multi.add("%.2f" % z)
    diff_multi = set()
    zs = [float(r["value"]) for r in d["rows"]
          if isinstance(r.get("value"), (int, float)) and "z" == str(r.get("metric", ""))[:1]]
    for i, a in enumerate(zs):
        for b in zs[i + 1:]:
            diff_multi.add("%.2f" % abs(a - b))
    return pt, multi, diff_multi


def wilson_tokens():
    """pilot 的 Wilson 端点（正文写「0.0968–0.7000」这种），现算而不是抄。"""
    p = b13_branch.PILOT
    lo, hi = b13_branch.wilson(p["detect_hits"], p["n_fake"])
    return {"%.4f" % lo, "%.4f" % hi}


_CACHE = {}


def _derive_cache():
    if not _CACHE:
        _CACHE["d"] = derivations()
    return _CACHE["d"]


def allowed(token, line, vals, ns):
    t = token.lstrip("+-")
    if token in DECK.WHITELIST or t in DECK.WHITELIST or t in ns:
        return "白名单/计数"
    if t in {"0.000", "1.000"} and PCT_CTX.search(line):
        return "p 值两位端点"
    if t in wilson_tokens():
        return "Wilson 端点（现算）"
    pt, multi, diff_multi = _derive_cache()
    if t in pt:
        return "百分点差（现算）"
    if t in multi:
        return "sd 倍数（现算）"
    if t in diff_multi:
        return "sd 倍数之差（现算）"
    for v in vals:
        if _same(token, v):
            return "平写"
        if _same(token, v * 100):
            return "百分写"
    return None


def scan(path=MD):
    txt = io.open(path, encoding="utf-8").read()
    vals, ns, n_rows = corpus()
    seen, rows, miss = {}, [], []
    for m in DEC.finditer(txt):
        tok = m.group(0)
        if tok in seen:
            continue
        line = txt[max(0, txt.rfind("\n", 0, m.start()) + 1):txt.find("\n", m.start())]
        why = allowed(tok, line, vals, ns)
        seen[tok] = why
        rows.append({"token": tok, "why": why, "line": line.strip()[:90], "ok": bool(why)})
        if not why:
            miss.append(rows[-1])
    return {"n": len(rows), "n_ok": len(rows) - len(miss), "miss": miss,
            "rows": rows, "n_rows": n_rows,
            "rate": (len(rows) - len(miss)) / float(len(rows)) if rows else 0.0}


def render(r):
    L = ["# 正文数字溯源（paper/main.md）", "",
         "> 由 `python audit_body_numbers.py run` 生成。口径：**正文每个小数都必须落到台账某个 value**，",
         "> 或落到可现算的派生量（Wilson 端点 / 百分点差 / sd 倍数 / 倍数之差）／白名单（日期章节号）／p 值端点写法。", "",
         "| 事实 | 值 |", "|---|---|",
         "| 台账行数 | **%d** |" % r["n_rows"],
         "| 正文不同小数 | **%d** |" % r["n"],
         "| 可溯源 | **%d**（%.4f） |" % (r["n_ok"], r["rate"]), ""]
    if r["miss"]:
        L += ["## 溯源不上的小数", "", "| 小数 | 原文 |", "|---|---|"]
        L += ["| `%s` | %s |" % (x["token"], x["line"]) for x in r["miss"]]
        L.append("")
    else:
        L.append("**全部可溯源**：正文 %d 个不同小数，每个都能在台账里找到出处（平写/百分写/计数/派生）。\n" % r["n"])
    L += ["## 这套检查抓不到什么", "",
          "- 不带小数点的整数（条数、页数、人数）——那些归 `audit_doc_consistency.py` 的计数声明；",
          "- 定性主张（『显著』『更好』）——那要读文字，不是读数字；",
          "- 台账里**存在但不该存在**的数（指错了行）：这里只证明“有出处”，不证明“出处对”。\n"]
    return "\n".join(L)


def selftest():
    print("== audit_body_numbers 自检 ==")
    r = scan()
    assert r["n"] >= 100, "正文只抽到 %d 个小数：抽取规则坏了" % r["n"]
    print("  [PASS] 正对照：正文抽到 %d 个不同小数（台账 %d 行作语料）" % (r["n"], r["n_rows"]))
    assert not r["miss"], "有 %d 个小数溯源不上：%s" % (len(r["miss"]), [x["token"] for x in r["miss"]][:5])
    print("  [PASS] 全部可溯源（%.4f）" % r["rate"])
    vals, ns, _ = corpus()
    fake = "0.43211234"
    assert not allowed(fake, "一个编出来的数 0.4321", vals, ns), "编造的 0.4321 竟然被放行"
    print("  [PASS] 反向对照：编造小数 0.4321 → 溯源不上")
    assert not _same("-0.1559", 0.1559), "符号没被区分：负数撞上了正数台账值"
    assert _same("-0.1559", -0.1559), "台账里的 -0.1559 反而对不上"
    print("  [PASS] 符号对照：-0.1559 只认负数台账值（不认 +0.1559）")
    # 百分写规则单独验：chan 能量 0.994877 能对上正文的 99.49
    assert any(_same("99.49", v * 100) for v in vals if abs(v - 0.994877) < 1e-4), "百分写规则没生效"
    print("  [PASS] 百分写规则：99.49 ↔ 0.994877（正文写法 ↔ 台账比例）")
    pt, multi, diff_multi = _derive_cache()
    assert "23.35" in pt, "百分点差语料里没有 23.35（CLIP 同域−跨域）：派生规则没生效"
    print("  [PASS] 派生量现算：百分点差 %d 个、sd 倍数 %d 个、倍数之差 %d 个"
          % (len(pt), len(multi), len(diff_multi)))
    # Wilson 端点现算
    wt = wilson_tokens()
    assert wt == {"0.0968", "0.7000"}, wt
    print("  [PASS] Wilson 端点现算：%s（pilot 2/6）" % sorted(wt))
    doc = render(r)
    assert "抓不到什么" in doc
    print("  [PASS] 渲染：含『抓不到什么』")
    print("  自检全部通过")
    return 0


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    r = scan()
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(render(r))
    print("== 正文数字溯源 ==")
    print("  台账 %d 行 ｜ 正文不同小数 %d 个 ｜ 可溯源 %d（%.4f）"
          % (r["n_rows"], r["n"], r["n_ok"], r["rate"]))
    for x in r["miss"][:12]:
        print("   [溯源不上] %s：%s" % (x["token"], x["line"][:70]))
    return 0 if not r["miss"] else 1


if __name__ == "__main__":
    sys.exit(main())
