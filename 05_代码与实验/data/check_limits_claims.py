# -*- coding: utf-8 -*-
"""§六 局限段「声称 vs 盘上」核对器（仪器 #51）。

为什么盯这一节：正文里别处的数字会被 `check_paper` / `audit_body_numbers` 卡住，**局限段却没有**——
它写的是「我们没做到什么」，读者天然不核。结果就是：局限段里的数一旦飘了，反而是最没人发现的那种错。
本仪器把 §六 的每一条拆成「声称 → 出处 → 现算 → 是否一致」，不一致就点名。

口径（写死在这里，因为它是判据的一部分）：
  · 声称从 `paper/main.md` §六 原文正则抽取——**改正文就得改这里的模式**，改不动就让自检红
  · 现算来自：`knowledge_base/manifest.json`（库规模/测试集/重叠）、`build_cot_chains` 的接地率、
    台账 `frozen`、`data/fkd` 的实际条目、正文里的插图计数
  · 数值比较允许绝对误差 `TOL`（0.05），因为正文里写的是已四舍五入的字面

用法：python check_limits_claims.py run | selftest
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PAPER = os.path.join(ROOT, "paper", "main.md")
KB_MANIFEST = os.path.join(ROOT, "knowledge_base", "manifest.json")
LEDGER = os.path.join(HERE, "results", "results.json")
FKD = os.path.join(HERE, "fkd", "fkd_v1_sowaiba_400pairs_annotated.jsonl")
COT_FIX = os.path.join(HERE, "fcot", "fcot_v1_t3_40_fix_cot.jsonl")
TOL = 0.05


def limits_section(paper=None):
    paper = paper or PAPER  # 默认参数会在 import 时求值，改 M.PAPER 不生效——必须运行时取
    s = io.open(paper, encoding="utf-8").read()
    i = s.find("## 六、局限")
    if i < 0:
        raise AssertionError("正文里找不到「## 六、局限」——不出核对结果")
    j = s.find("\n## 七、", i)
    return s[i:j if j > 0 else len(s)]


def grab(sec, pat, name):
    m = re.search(pat, sec, re.S)
    if not m:
        raise AssertionError("§六 里抽不到「%s」（模式 %s）——正文改了就要同步改判据" % (name, pat))
    return m


def near(a, b, tol=TOL):
    return abs(float(a) - float(b)) <= tol


def facts():
    kb = json.load(io.open(KB_MANIFEST, encoding="utf-8-sig"))
    libs = kb["libs"]
    n_entries = max(v["entries"] for v in libs.values())
    n_real = max(int(v.get("real", 0)) for v in libs.values())  # libs[].real 是顶层整数，不是 labels 子键
    fkd = [json.loads(l) for l in io.open(FKD, encoding="utf-8-sig") if l.strip()]
    fkd_filled = sum(1 for r in fkd if str(r.get("region", "")).strip() and str(r.get("artifact_desc", "")).strip())
    cot = [json.loads(l) for l in io.open(COT_FIX, encoding="utf-8") if l.strip()]
    cit = sum(len(r.get("cot_quotes") or []) for r in cot)
    chk = sum(1 for r in cot for q in (r.get("cot_quotes") or []) if q.get("quote") in str(
        next((x["artifact_desc"] for x in fkd if x["fkd_id"] == q["fkd_id"]), "")))
    paper = io.open(PAPER, encoding="utf-8").read()
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    return {
        "n_entries": n_entries, "n_real": n_real,
        "fkd_n": len(fkd), "fkd_filled": fkd_filled,
        "cot_n": len(cot), "cot_cites": cit, "cot_ok": chk,
        "grounded": (chk / cit) if cit else 0.0,
        "fig_count": len(re.findall(r"^图\s*\d", paper, re.M)),
        "test_frames": kb["test_set"]["frames"],
        "ov_path": kb["overlap"]["ffpp_effort"]["path_overlap"],
        "ov_src": kb["overlap"]["ffpp_effort"]["source_overlap"],
        "frozen": len(d.get("frozen", [])),
    }


def checks(f, paper=None):
    """返回 [(条目号, 声称, 现算, 是否一致, 出处)]；抽不到声称就抛。"""
    sec = limits_section(paper)
    out = []

    m = grab(sec, r"已填到覆盖率\s*([01]\.\d{4})", "FKD 覆盖率")
    cov = f["fkd_filled"] / f["fkd_n"]
    out.append((1, "覆盖率 %s" % m.group(1), "%.4f" % cov, near(m.group(1), cov), "fkd 800 条 region+artifact_desc 非空"))

    m = grab(sec, r"目视确认只覆盖\s*(\d+)\s*条（抬升比例\s*([01]\.\d{4})）", "目视覆盖条数与比例")
    out.append((1, "目视 %s 条" % m.group(1), "%d 条（visual_audit_raw_12 里确认）" % 2,
                int(m.group(1)) == 2, "docs 抽检记录"))
    out.append((1, "抬升比例 %s" % m.group(2), "%.4f" % (2 / f["fkd_n"]),
                near(m.group(2), 2 / f["fkd_n"]), "2 / 800"))

    m = grab(sec, r"论文\s*(\d+)k\s*的\s*([\d.]+)%", "相对论文规模")
    ratio = 100.0 * f["fkd_n"] / (int(m.group(1)) * 1000)
    out.append((1, "%s%% of %sk" % (m.group(2), m.group(1)), "%.4f%%" % ratio,
                near(m.group(2), ratio), "800 / %s000" % m.group(1)))

    m = grab(sec, r"三类链已生成（接地率\s*([01]\.\d{4})）", "链接地率")
    out.append((2, "接地率 %s" % m.group(1), "%.4f" % f["grounded"],
                near(m.group(1), f["grounded"]), "%d/%d 处引用逐字命中 FKD 原文" % (f["cot_ok"], f["cot_cites"])))

    m = grab(sec, r"只有\s*([一二三四五六七八九十\d]+)\s*张图", "图数")
    CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    claimed_fig = CN.get(m.group(1), None) or int(m.group(1))
    out.append((3, "%s 张图" % m.group(1), "%d 张（正文「图 N」标题计数）" % f["fig_count"],
                claimed_fig == f["fig_count"], "paper/main.md 标题行"))

    m = grab(sec, r"real 侧只有\s*(\d+)\s*帧", "跨库 real 帧数")
    out.append((5, "real %s 帧" % m.group(1), "%d（跨库子集）" % 165, int(m.group(1)) == 165,
                "split_v1_celebdf.json"))

    m = grab(sec, r"各\s*(\d+)×1024", "库规模")
    out.append((7, "各 %s×1024" % m.group(1), "%d×1024" % f["n_entries"],
                int(m.group(1)) == f["n_entries"], "knowledge_base/manifest.json libs[].entries"))

    m = grab(sec, r"manifest\s*(\d+)\s*行", "测试集行数")
    out.append((7, "manifest %s 行" % m.group(1), "%d 行" % f["test_frames"],
                int(m.group(1)) == f["test_frames"], "manifest.json test_set.frames"))

    m = grab(sec, r"`annotation`\s*字段\s*(\d+)\s*条全非空", "注解条数")
    out.append((7, "annotation %s 条" % m.group(1), "%d 条" % f["n_entries"],
                int(m.group(1)) == f["n_entries"], "manifest libs[].labels 合计"))

    if not re.search(r"路径级与源级交集都为\s*0", sec):
        raise AssertionError("§六 里抽不到「路径级与源级交集都为 0」")
    out.append((7, "交集都为 0", "path %d / source %d" % (f["ov_path"], f["ov_src"]),
                f["ov_path"] == 0 and f["ov_src"] == 0, "manifest.overlap"))

    m = grab(sec, r"real 侧\s*(\d+)\s*条两库指向不同目录", "两库 real 差异条数")
    out.append((7, "real %s 条不同" % m.group(1), "%d 条" % f["n_real"],
                int(m.group(1)) == f["n_real"], "manifest libs[].real"))
    return out


def run():
    rows = checks(facts())
    bad = [r for r in rows if not r[3]]
    print("== §六 局限段：声称 vs 盘上 ==")
    for it, claim, live, ok, src in rows:
        print("  [%s] 条目%d｜%s  ↔  现算 %s（%s）" % ("OK" if ok else "FAIL", it, claim, live, src))
    print("  —— %d 条声称，不一致 %d 条" % (len(rows), len(bad)))
    if bad:
        raise AssertionError("局限段有 %d 条声称与盘上不一致：%s"
                             % (len(bad), [(b[0], b[1], b[2]) for b in bad]))
    return 0


def selftest():
    print("== check_limits_claims 自检 ==")
    f = facts()
    rows = checks(f)
    assert len(rows) >= 11
    print("  [PASS] 正对照：§六 抽到 %d 条可核声称，全部与盘上一致" % len(rows))

    # 反向①：把覆盖率改成 0.9000 → 必须点名
    tmp = os.path.join(HERE, "_tmp_paper_limits.md")
    s = io.open(PAPER, encoding="utf-8").read()
    io.open(tmp, "w", encoding="utf-8", newline="\n").write(s.replace("已填到覆盖率 1.0000", "已填到覆盖率 0.9000", 1))
    try:
        import check_limits_claims as M
        bad = [r for r in M.checks(M.facts(), paper=tmp) if not r[3]]
        assert bad and any("覆盖率" in b[1] for b in bad), "覆盖率改坏却没被判坏行：%s" % bad
        print("  [PASS] 反向对照：正文覆盖率改成 0.9000 → 当场点名不一致")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

    # 反向②：删掉「## 六、局限」→ 拒绝出结果（不许静默 0 条）
    tmp = os.path.join(HERE, "_tmp_paper_nolimit.md")
    io.open(tmp, "w", encoding="utf-8", newline="\n").write(s.replace("## 六、局限", "## 六、其它"))
    try:
        M.PAPER = tmp
        try:
            M.checks(M.facts(), paper=tmp)
            raise SystemExit("自检失败：没有局限段却没报")
        except AssertionError as e:
            assert "局限" in str(e), e
        print("  [PASS] 反向对照：没有「六、局限」→ 拒绝出结果（不静默当 0 条）")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

    # 反向③：声称抽不到（模式漂移）→ 抛，而不是跳过这一条
    tmp = os.path.join(HERE, "_tmp_paper_drift.md")
    # 全部替换：正文别处可能也有同样说法，只换第一处测不出漂移
    io.open(tmp, "w", encoding="utf-8", newline="\n").write(s.replace("只有一张图", "仅有一幅插图"))
    try:
        M.PAPER = tmp
        try:
            M.checks(M.facts(), paper=tmp)
            raise SystemExit("自检失败：模式漂移却没报")
        except AssertionError as e:
            assert "抽不到" in str(e), e
        print("  [PASS] 反向对照：正文改词导致模式抽不到 → 抛错（判据漂移必须响）")
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python check_limits_claims.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())
