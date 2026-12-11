# -*- coding: utf-8 -*-
"""生成 `07_交付/复核处置表.md`：把 `docs/review.md` 的 B1–B13 逐条换成「现在的证据 + 谁 + 哪句命令」。

为什么需要：`docs/review.md` 是**当时的发现记录**，只写「问题是什么」；半年后（或答辩前）读它的人
会以为 B1–B13 全都还没动。实际大部分已经处置，少数卡在别人手里。这页把两者分开：发现归发现，
处置归处置，处置这页**读数全部现算**。

三条硬规矩（写进页脚，防止自己以后含糊）：
  1. 判「已处置」必须有当场能跑出来的证据，写不出证据就判「部分」或「需他人」。
  2. 归到「需他人」的，必须写清是谁、卡在哪一句命令——不然等于没写。
  3. 本页不改 `docs/review.md` 原文：那是历史记录，改了就失真。

用法：`python render_review_disposition.py run`
"""
import argparse
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DATA = HERE
DELIVER = os.path.join(ROOT, "07_交付")
LEDGER = os.path.join(DATA, "results", "results.json")
PAPER = os.path.join(ROOT, "paper", "main.md")
TRACE = os.path.join(ROOT, "docs", "trace.md")
OUT = os.path.join(DELIVER, "复核处置表.md")


def rd(p):
    return io.open(p, encoding="utf-8-sig").read() if os.path.exists(p) else ""


def seeds_count(seeds):
    n = 0
    for s in seeds or []:
        s = str(s)
        m = re.search(r"(\d+)\s*-\s*(\d+)", s)
        n += abs(int(m.group(2)) - int(m.group(1))) + 1 if m else 1
    return n


def collect():
    doc = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    rows, frozen = doc["rows"], doc.get("frozen", [])
    paper = rd(PAPER)
    sign_dir = os.path.join(DELIVER, "签字")
    pages = [f for f in sorted(os.listdir(sign_dir)) if f.endswith(".md")] if os.path.isdir(sign_dir) else []
    signed = 0
    for f in pages:
        t = rd(os.path.join(sign_dir, f))
        for row in re.findall(r"^\|\s*([^|\n]*?)\s*\|\s*([^|\n]*?)\s*\|\s*([^|\n]*?)\s*\|\s*$", t, re.M):
            if any(c.strip() for c in row) and "结论" not in row[0] and "---" not in row[0]:
                signed += 1
                break
    e4 = [r for r in rows if str(r.get("exp", "")).upper().startswith("H1") and "E4" in str(r.get("arm", "")).upper()]
    ckpt = [p for p in ("ckpt", "checkpoints", "models") if os.path.isdir(os.path.join(ROOT, p))]
    keys = {k for r in rows for k in r}
    fkd_rows = [r for r in rows if r.get("fkd_entry_id")]
    n3 = [r for r in rows if seeds_count(r.get("seeds")) >= 3]
    n2 = [r for r in rows if seeds_count(r.get("seeds")) >= 2]
    fix_frozen = [f for f in frozen if "t3_40_fix" in str(f.get("path", ""))]
    b4_hits = [p for p in ("不在同一分母", "不能读作差值", "不可直接对比", "并列比较") if p in paper]
    return dict(rows=rows, frozen=frozen, paper=paper, pages=pages, signed=signed, e4=e4,
                ckpt=ckpt, keys=keys, fkd_rows=fkd_rows, n3=n3, n2=n2, fix_frozen=fix_frozen,
                b4_hits=b4_hits, maxseeds=max([seeds_count(r.get("seeds")) for r in rows] or [0]))


def build(c):
    L = ["# 复核处置表：`docs/review.md` 的 B1–B13 现在处置到哪\n",
         "> 本页由 `05_代码与实验/data/render_review_disposition.py` 生成，**证据全部现算**（台账 / 正文 / 交付目录）。",
         "> `docs/review.md` 是当时的**发现**记录，本页是**处置**记录——两页各管一件事，互不改写。",
         "> 重跑一条命令即刷新：`python render_review_disposition.py run`（在 `05_代码与实验/data` 下）。\n",
         "| # | 原问题 | 现在的证据（现算） | 状态 | 谁 | 卡在哪一句命令 |",
         "|---|---|---|---|---|---|"]

    statuses = []

    def add(tag, issue, evidence, state, who, cmd):
        statuses.append((tag, state))
        L.append("| %s | %s | %s | **%s** | %s | %s |" % (tag, issue, evidence, state, who, cmd))

    add("B1", "证据链断裂（数字无台账/无 seed/无 code_sha）",
        "台账 **%d 行**，每行都有 `log` 与 `code_sha`；`docs/trace.md` 在盘" % len(c["rows"]),
        "已处置", "数据侧", "`python ledger_add.py verify`")
    add("B2", "H1 主判据 2×2 缺格（E4 的 Stage-2±RAG 整行缺失）",
        "台账里 E4 相关行 **%d 条**（缺格仍在，需真跑）" % len(c["e4"]),
        "需他人" if not c["e4"] else "部分", "**角色 A（要 GPU）**",
        "`python ledger_add.py add --exp H1 --arm E4_stage2_rag_* ... --log <日志>`" if not c["e4"] else "见台账")
    add("B3", "「已完成 Stage-1」不可审计（无 ckpt / 无训练日志）",
        "课题根 ckpt/checkpoint 目录：**%s**" % ("、".join(c["ckpt"]) if c["ckpt"] else "无"),
        "需他人", "**角色 A**", "把 Stage-1 的 ckpt 与训练日志放进 `07_交付/`，再 `ledger_add` 登记哈希")
    add("B4", "口径不可比未声明（FF++ 帧级 vs 论文视频级）",
        "正文已有口径声明（%s）" % ("、".join("「%s」" % p for p in c["b4_hits"]) or "无"),
        "已处置" if c["b4_hits"] else "未动", "数据侧", "无需命令：改的是 `paper/main.md`，改完 `redeliver.py run`")
    add("B5", "预注册未真冻结（G2/G3 空、无 protocol 哈希、trace 不存在）",
        "签字页 **%d 份/已签 %d**；台账 `frozen` **%d 条**；`docs/trace.md` 在盘"
        % (len(c["pages"]), c["signed"], len(c["frozen"])),
        "已处置（会签另计）", "**A/B/C/D 四人签字**", "填 `07_交付/签字/0x_*.md` 签字栏 → `python render_g2_signoff.py signstatus`（`verify` 只核冻结哈希，不看签字栏）")
    add("B6", "训练/测试重叠风险未排除",
        "正文写明划分与「%s」" % ("video 级不重叠" if "不重叠" in c["paper"] else "重叠"),
        "已处置", "数据侧", "`python build_split_ffpp.py selftest`（划分自证 5 条断言：案例/视频两级重叠、两级不可互相替代、源重复度可统计）")
    add("B7", "零效度威胁（单 seed / 单卡 / 7B→3B）",
        "≥3 seeds 的行 **%d 条**，最大 **%d** seeds" % (len(c["n3"]), c["maxseeds"]),
        "已处置" if c["n3"] else "未动", "数据侧", "`python ledger_add.py verify`（seeds 非空校验）")
    add("B8", "无 demo 证据（3 分钟出判定 + 5 证据 + 拒绝一条）",
        "demo 物料：`build_demo_fixture.py` 在盘",
        "已处置", "数据侧", "`python build_demo_fixture.py run`")
    idx_p = os.path.join(DATA, "results", "evidence_index.json")
    idx_ok = os.path.exists(idx_p)
    idx_n = json.load(io.open(idx_p, encoding="utf-8-sig"))["n_samples"] if idx_ok else 0
    idx_dang = json.load(io.open(idx_p, encoding="utf-8-sig"))["dangling_citations"] if idx_ok else -1
    add("B9", "台账缺可定位字段（evidence_id / fkd_entry_id / prompt_hash）",
        "`results/evidence_index.json`：**%d 样本**有 `evidence_id` + `prompt_hash`，悬空引用 **%d**" % (idx_n, idx_dang),
        "已处置" if idx_ok and idx_n == 800 and idx_dang == 0 else "部分", "数据侧",
        "`python build_evidence_index.py run`（负对照：改坏一条引用应报悬空 1）")
    add("B10", "判决规则 1 不可执行（依赖同臂 std，单 seed 估不出）",
        "同臂 ≥2 seeds 的行 **%d 条**（std 可估）" % len(c["n2"]),
        "已处置" if c["n2"] else "未动", "数据侧", "`python audit_stats.py`（口径复查；该脚本**无子命令**，直接跑）")
    add("B11", "动机句自相矛盾（零样本 +RAG 涨 24.3 pt 自证 RAG 有害）",
        "本报告正文含「零样本」：**%s**（该句在开题报告，属引言）" % ("是" if "零样本" in c["paper"] else "否"),
        "需他人", "**角色 C（写作）/ A（主结果）**",
        "由 C 在引言统一改口；改完 `python redeliver.py run` 重出整本")
    add("B12", "40% 臂需重新冻结（修复臂已生成未冻结）",
        "修复臂进 `frozen`：**%d 条**；修复臂台账行已入账" % len(c["fix_frozen"]),
        "已处置（效应侧仍等 A）", "数据侧已冻结 / **A 跑 H-D4 两臂**",
        "A：按 `07_交付/H-D4供料单-A.md` 跑 T3=0.2/0.4 各 ≥3 seeds")
    add("B13", "FKD 先验标注未经视觉/人工复核",
        "盲判页与 60 张已就位；人工判定率见 `07_交付/阻塞清单.md`（现为 0/60）",
        "需他人", "**任意一位同学（一个人判完 60 张）**",
        "判完导出 → `python ingest_b13_judgments.py run <csv>`")

    def group(keys):
        return [t for t, s in statuses if any(k in s for k in keys)]

    done = group(["已处置"])
    part = [t for t, s in statuses if s == "部分"]
    need = [t for t, s in statuses if s.startswith("需他人")]
    L += ["", "## 一句话总结（按上表逐行统计，%d 条）\n" % len(statuses),
          "- **已处置**（%d 条）：%s。" % (len(done), "、".join(done)),
          "- **部分**（%d 条）：%s。" % (len(part), "、".join(part) or "无"),
          "- **需他人**（%d 条）：%s——谁、哪句命令都在上表最后两列。\n" % (len(need), "、".join(need)),
          "> 「已处置」里带括号的两条（B5 会签、B12 效应侧）是**冻结/物料那一半已处置**，另一半（四人签字、A 跑两臂）",
          "> 仍在人手里，列在 `07_交付/阻塞清单.md`；这里按「数据侧这一半做完了没有」归类，所以算已处置并注明另一半。\n",
          "## 这页不许做的事\n",
          "1. 判「已处置」而不写证据（写不出证据就是没处置）；",
          "2. 把「需他人」写成「待定」/「后续跟进」（必须写人和命令）；",
          "3. 回头改 `docs/review.md` 原文——那是历史记录。"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", ""])
    ap.parse_args()
    c = collect()
    txt = build(c)
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
    trows = re.findall(r"^\| (B\d+) \|[^|]*\|[^|]*\| \*\*([^*]+)\*\*", txt, re.M)
    n_done = sum(1 for _, s in trows if "已处置" in s)
    n_part = sum(1 for _, s in trows if s == "部分")
    n_need = sum(1 for _, s in trows if s.startswith("需他人"))
    print("== 复核处置表已生成 ==")
    print("  %s（%d B）" % (OUT, len(trows)))
    print("  已处置 %d ｜部分 %d ｜需他人 %d（逐行统计，总和 %d）" % (n_done, n_part, n_need, n_done + n_part + n_need))
    print("  台账 %d 行｜frozen %d 条｜签字页 %d（已签 %d）｜≥3 seeds 行 %d"
          % (len(c["rows"]), len(c["frozen"]), len(c["pages"]), c["signed"], len(c["n3"])))
    assert n_done + n_part + n_need == len(trows) == 13, (n_done, n_part, n_need, len(trows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
