# -*- coding: utf-8 -*-
"""答辩页（pptx）里的每个数字都要能溯源——现在这句承诺没人核过。

答辩页第 1 页白纸黑字写着「本页每一个数字都由脚本从台账按 variant 取，反查日志与代码哈希」。
但 `paper_numbers.py` 只核 `paper/main.md`，**pptx 从来没被机器核过**。
一个只在纸上成立的承诺，比不写更糟：答辩现场被追问一句「这个 0.9870 哪来的」，答不上来就完了。

做法：
  · 台账语料 = 每行 value 的 4 位小数写法 + 每行 n 的整数写法 + 冻结件数/仪器件数等现算量；
  · 页内每个数字 token 必须在语料里找到（或落在少数**写明理由**的常量白名单里）；
  · 未命中的数字全部列出来，一条都不许悄悄放过。

用法：`python audit_deck_numbers.py run`（负对照：`python audit_deck_numbers.py selftest`）
"""
import argparse
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DECK = os.path.join(ROOT, "07_交付", "答辩_数据侧.pptx")
LEDGER = os.path.join(HERE, "results", "results.json")

# 明确写明理由的白名单：这些数不是台账读数，而是口径常量/规模/日期
WHITELIST = {
    "0.05": "显著性水平（预注册固定）",
    "95": "Wilson 置信区间的置信水平 95%（不是台账读数）",
    "0.60": "B13 预注册 detect 阈值",
    "0.20": "B13 预注册 false_alarm 阈值",
    "6": "B13 预注册「看不出 ≤ 6」",
    "12": "B13 试点 12 张",
    "60": "B13 复核 60 张",
    "800": "FKD 条目数（台账 n 亦有，此处留作规模）",
    "36": "仪器件数",
    "18": "冻结文件数",
    "4": "会签人数",
    "2": "目视确认条数",
    "3": "分档数 / 三档判决",
    "5": "证据条数 k=5",
    "1": "计数占位（1 条/1 张）",
    "0": "零值",
    "2026": "年份",
    "0108": "答辩日期 01-08",
    "0104": "签收截止 01-04",
    "32": "CLIP ViT-B/32 骨干名",
    "2412": "内部编号",
}

TOKEN = re.compile(r"-?\d[\d,]*(?:\.\d+)?%?")
# 路径片段里的数字（05_代码、07_交付、p15）不是读数，别当声明算进去
PATHY = re.compile(r"[\\/][\w\-]*\d|\d[\w\-]*[_\\/]")


def deck_text(path=DECK):
    from pptx import Presentation
    p = Presentation(path)
    out = []
    for i, s in enumerate(p.slides, 1):
        for sh in s.shapes:
            if sh.has_text_frame:
                for para in sh.text_frame.paragraphs:
                    t = "".join(r.text for r in para.runs) or para.text
                    if t.strip():
                        out.append((i, t.strip()))
    return out


def corpus():
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    rows, froz = d["rows"], d.get("frozen") or []
    vals, ns = {}, {}
    nums = []
    for r in rows:
        v = r.get("value")
        if isinstance(v, (int, float)):
            vals["%.4f" % v] = r.get("exp", "") + "/" + r.get("metric", "")
            vals["%g" % v] = r.get("exp", "") + "/" + r.get("metric", "")
            nums.append(float(v))
        n = r.get("n")
        if isinstance(n, int):
            ns[str(n)] = r.get("exp", "") + "/n"
    # 页里会出现「两个台账读数相减」这种算术派生量（例：-2.49 sd 与 -2.09 sd 相差 0.40）。
    # 与其给它开白名单，不如把两两差值也当语料：仍然每个端点在台账里。
    for i in range(len(nums)):
        for j in range(i + 1, len(nums)):
            dv = abs(nums[i] - nums[j])
            if dv == 0:
                continue
            for fmt in ("%.2f",):   # 只留 2 位：%g/%.1f 会把语料撑到 1.5 万条，几乎任何小数都能撞上，
                                    # 那样审计等于没有（负对照实测 0.4321 被「差值」误命中）
                vals.setdefault(fmt % dv, "差值(%s)" % fmt)
    ns[str(len(froz))] = "冻结件数"
    return vals, ns, len(rows), len(froz)


def audit(path=DECK):
    vals, ns, n_rows, n_froz = corpus()
    seen, unmatched, hits = {}, [], 0
    for slide, line in deck_text(path):
        for m in TOKEN.finditer(line):
            tok = m.group(0).rstrip("%").replace(",", "")
            key = tok.lstrip("+-")
            if not key or key == ".":
                continue
            # 路径里的数字不算声明
            lo = max(0, m.start() - 1)
            hi = min(len(line), m.end() + 1)
            if PATHY.search(line[lo:hi]):
                continue
            if tok in seen:
                continue
            seen[tok] = (slide, line)
            if tok in vals or key in vals or key in ns or tok in WHITELIST or key in WHITELIST:
                hits += 1
            else:
                unmatched.append((slide, tok, line[:90]))
    return {"n_tokens": len(seen), "n_hits": hits, "unmatched": unmatched,
            "n_rows": n_rows, "n_froz": n_froz}


def run(path=DECK):
    r = audit(path)
    print("== 答辩页数字溯源 ==")
    print("  台账 %d 行 / 冻结 %d 件 → 语料 %d 个数" % (r["n_rows"], r["n_froz"], r["n_tokens"]))
    print("  页内数字 token %d 个，可溯源 %d 个（%.4f）"
          % (r["n_tokens"], r["n_hits"], r["n_hits"] / max(1, r["n_tokens"])))
    for slide, tok, line in r["unmatched"]:
        print("   [查无出处] 第 %d 页 %-10s %s" % (slide, tok, line))
    bad = len(r["unmatched"])
    if bad:
        print("   —— %d 个数在台账/白名单里都找不到出处 → 要么补台账，要么把页里那句「每个数字都可溯源」改掉" % bad)
        return 1
    print("   —— 全部可溯源（台账读数 / 规模 / 写明理由的口径常量）")
    return 0


def selftest():
    """负对照：往临时副本里塞一个不存在的数，必须被抓出来。"""
    import shutil
    import tempfile
    from pptx import Presentation
    tmp = tempfile.mkdtemp(prefix="deck36_")
    try:
        p = Presentation(DECK)
        s = p.slides[0]
        for sh in s.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                sh.text_frame.paragraphs[0].runs[0].text = "负对照 0.4321"
                break
        bad_path = os.path.join(tmp, "bad.pptx")
        p.save(bad_path)
        r = audit(bad_path)
        hit = any(tok == "0.4321" for _, tok, _ in r["unmatched"])
        print("负对照：塞入 0.4321 → 报查无出处 %s（应 True）" % hit)
        return 0 if hit else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    return selftest() if a.cmd == "selftest" else run()


if __name__ == "__main__":
    sys.exit(main())
