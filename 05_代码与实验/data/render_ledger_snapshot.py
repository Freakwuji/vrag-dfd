# -*- coding: utf-8 -*-
"""台账快照 / 交接骨架渲染器。

两个模式：
  run      → `07_交付/台账快照.md`：全量入账表，给报告逐行对数字用。
  handoff  → `07_交付/他人章节供料骨架.md`：按角色（B 检索重排 / C 评测写作 / D 系统交付）
             分组，每组给「已备好的数字 + 你必须带的口径 + 你还缺什么」。**数字一律从台账取。**

为什么单独一个脚本：报告（C 在写）需要一个能对着打的数字表，而台账是 JSON。
手动导出会过期、会漏行、会抄错小数位。所以快照必须**每次入账后重跑一次**，
文件头写明它是生成物，任何人怀疑数字时先重跑再比对。
交接骨架同理：把"我们测到了什么"手抄给别人，抄的那一份当天就开始漂。
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")
OUT = os.path.join(ROOT, "07_交付", "台账快照.md")
OUT2 = os.path.join(ROOT, "07_交付", "他人章节供料骨架.md")
CAP = 30          # 每组最多列几行，其余指向全量快照
# 必须整组可见的 exp：四格读数少一行就拼不出「同源 vs 错配」
PER_EXP_MIN = {"REAL-BB": 20}

# (代号, 角色, 负责写的东西, 归属的 exp, 必带口径, 还缺什么)
SECTIONS = [
    # 第 38 轮实测：这里漏掉了 **H-D3 全组 42 行**（cross-db retrieval 的 top1/top5/null_mean/p 与
    # blocknorm、classical_proxy 两族），正是 B 要写的「跨库检索」正文的每一个数；
    # 也漏了 DA7（第三方 celebdf 子集实况，B 的实验就建在它上面）、H-D4（A 的两臂体检）、
    # G2（会签覆盖，D 的交付侧）。交接覆盖率因此只有 0.7216，而缺的那几组不是「数据侧自用行」。
    ("A", "训练与推理", "训练/推理章节：H-D4 两臂体检与噪声曲线，以及所有需要 GPU 的复现实验",
     ["H-D4"],
     ["跨臂只允许比 **sd 倍数**；模板同形是 H-D4 的内禀混杂，不能读成「配比有效」。",
      "`template_mismatch` 与 `prompt_rewritten` 是**改稿量**，不是模型能力；写在方法里，不写在结果里。",
      "`random_conflict_mean` 是与标签无关的零假设：任何「冲突多/少」的结论都要先跟它比。"],
     ["T3=0.2 / 0.4 × ≥3 seeds 的 GPU 训练（见 `07_交付/H-D4供料单-A.md`）；A 侧台账行现为 0/6。"]),
    ("B", "检索与重排", "检索/重排章节：目标域检索指标、置换零假设、泄漏对指标的影响",
     ["H-D2", "H-D3", "H-D3-ABL", "DRY", "DA6", "DA7"],
     ["只有 **sd 倍数**可以跨臂比；不同量纲的 top-1 / AUC 不许直接相减。",
      "帧级与视频级泄漏之差是**结构量**，只能论证划分方式，不能当性能上界。",
      "`DRY` 是与标签完全无关的随机骨干：任何「塌陷/退化」结论都必须先跟它比过。",
      "`blocknorm_celebdf_real` 的 top-1 0.0571 低于零假设均值，但同域随机骨干也低 —— 写「低于零假设」时**必须同句带上 DRY 的对照**。"],
     ["E4 检查点（需他人 + 需资源，见 B2）；重排消融需要 A 的权重。"]),
    ("C", "评测与写作", "评测与写作章节 + 答辩文字：目视复核、H-D1 三档、统计检验与文档一致性",
     ["B13", "H-D1", "AUDIT", "REAL-BB", "DA4", "DA5", "FKD-MANIFEST", "ASSET", "DATA", "DA2"],
     ["没有检验就不许写「显著」；Fisher / 置换 p 都有对应行。",
      "FKD 的标注是**方法先验**（`human_verified_rate` 见台账），不得写成人工标注。",
      "C 类先验未见率整类不可验证 → 写「不可验证」，不写「不存在」。"],
     ["B13 需要扩样到能收窄置信区间的规模（当前规模与 p 值见下表 b13 行；扩样需人眼）。"]),
    ("D", "系统与交付", "系统章节 + 交付包：demo 输入资产、源码包、一键复验、会签状态与工时账",
     ["B8", "DELIV", "G2", "BUDGET", "COLD-START", "HANDOFF", "HANDOFF-READY", "QA", "B13-BATCH", "RETR"],
     ["复验入口只有一条：`python run_gate.py --strict`（FAIL=0 WARN=0 且失败步数 0）。",
      "源码包件数以 `code/MANIFEST.json` 为准，**不要在文档里写死件数**（写过，漂过）。",
      "交付状态只允许四种：已交付 / 进行中 / 未开始 / 阻塞（阻塞要写清卡在谁手里）。",
      "`BUDGET` 那三行是**日志时间戳的跨度**，不是人力投入；写「工时」时不许拿它当分母。"],
     ["打包与运行环境说明（D 侧）；G2 会签还缺 4 人签字（`python render_g2_signoff.py signstatus` 看现状）。"]),
]

P15_NOTE = [
    "> 下表为**原论文报告值**（reported），非本组复现结果。",
    ">",
    "> 注：本页数字取自被复现论文原文，本组未复现该实验；本组复现结果见「数据与复现」一节，",
    "> 全部数字可追溯到台账与日志（`results/results.json` + `run_gate.py --strict` 退出码 0）。",
]


def render(rows, frozen_n):
    if not rows:
        raise AssertionError("空台账：拒绝渲染（空快照会让 C 以为没数字可用）")
    L = ["# 台账快照（供报告核对，勿手改）\n",
         "> 生成：`python render_ledger_snapshot.py`。每行 = 一次入账，`log` 指向日志文件（内含 exit=0 与命令行），",
         "> `code_sha` 是产出该数字的脚本哈希。**报告里任何一个数字都应能在这里找到一行**；找不到就说明它是手抄的。\n",
         "| exp | arm | dataset | metric | variant | 值 | n | n 的含义 | 日志 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda x: (x["exp"], x["arm"], x["metric"], x["metric_variant"])):
        L.append(f"| {r['exp']} | {r['arm']} | {r['dataset']} | {r['metric']} | {r['metric_variant']} | "
                 f"{r['value']:.4f} | {r['n']} | {r['n_kind']} | `{r['log']}` |")
    L.append(f"\n共 {len(rows)} 行入账，冻结产物 {frozen_n} 个。")
    return "\n".join(L) + "\n"


def handoff(rows):
    """按角色分组的供料骨架。返回 (文本, 被覆盖的台账行数)。"""
    if not rows:
        raise AssertionError("空台账：拒绝渲染交接骨架")
    by_exp = {}
    for r in rows:
        by_exp.setdefault(r["exp"], []).append(r)
    covered = set()
    printed = set()
    L = ["# 他人章节供料骨架（生成物，勿手改数字）\n",
         "> 生成：`python render_ledger_snapshot.py handoff`。**数字全部来自台账**，这里没有一处手打。",
         "> 每个角色一页：已备好的数字 → 你必须带的口径 → 你还缺什么。结论那一栏留给你写。\n",
         "## C（评测与写作）先看一眼：引用开题 p15 时必须粘这两句",
         "> 只要「结果」两个字挂在我们名义下，就必须带「未复现」三个字（B1 的底线，不是格式要求）。",
         ""]
    L += P15_NOTE
    L += ["", "清单与机器门见 `p15_reported_vs_reproduced.md` + `audit_p15_citation.py`："
          "引用了那组数字而同处没有标注，仪器会点名。\n"]

    for code, role, todo, exps, doctrine, missing in SECTIONS:
        picked = []
        groups = {}
        for e in exps:
            if e not in by_exp:
                raise AssertionError(f"归属表里的 exp「{e}」在台账里不存在——是笔误，先改这里再渲染")
            groups[e] = by_exp[e]
            for r in by_exp[e]:
                covered.add(id(r))
            picked += by_exp[e]
        L.append(f"\n## {code}｜{role}\n")
        L.append(f"**你要写的**：{todo}\n")
        L.append(f"该组共 **{len(picked)}** 行入账，按 exp 抽样列出（全量见 `台账快照.md`）：\n")
        # 按 exp 轮抽，不是按字母截断：上一版按字母排序取前 CAP 行，
        # 结果 B 那一页 14 行全是 DA6，H-D2 的泄漏行整组看不见——供料表最不该这样。
        per = max(2, CAP // len(exps))
        per = max([per] + [v for k, v in PER_EXP_MIN.items() if k in exps])
        for e in exps:
            rs = sorted(groups[e], key=lambda x: (x["metric"], x["metric_variant"]))
            L.append(f"- `{e}`：{len(rs)} 行，此处列前 {min(per, len(rs))} 行")
        L.append("")
        L.append("| exp | metric | variant | 值 | n | 日志 |")
        L.append("|---|---|---|---|---|---|")
        for e in exps:
            rs = sorted(groups[e], key=lambda x: (x["metric"], x["metric_variant"]))
            for r in rs[:per]:
                printed.add(id(r))
                L.append(f"| {r['exp']} | {r['metric']} | {r['metric_variant']} | {r['value']:.4f} | "
                         f"{r['n']} | `{r['log']}` |")
        L.append("\n**必须带的口径（缺了就算写错，不是风格问题）**")
        L += [f"- {d}" for d in doctrine]
        L.append("\n**你还缺**（数据侧无法代劳的部分）")
        L += [f"- {m}" for m in missing]
        L.append("\n**结论（本角色自填，数据侧不代写）**：＿＿＿")
    rate = len(covered) / float(len(rows))
    L.append(f"\n---\n\n**归属覆盖率**：{len(covered)} / {len(rows)} 行入账有明确角色归属"
             f"（{rate:.4f}）。\n"
             f"\n> 口径分两层，别混：**归属 {len(covered)}/{len(rows)}** 是「这一行归谁写」；"
             f"**本页实际打印 {len(printed)} 行**是受每组抽样上限（CAP 与 PER_EXP_MIN）限制的，"
             f"其余行请翻 台账快照.md（全量、无抽样）。归属 1.0000 不等于每行都印在这三页上。\n")
    booked = [r for r in rows if r.get("metric") == "handoff_coverage_rate"]
    if booked:
        L.append(f"\n> 本页的 {rate:.4f} 是**即时重算**；台账里 `handoff_coverage_rate` 那一行记的是当时的快照值 "
                 f"{booked[-1]['value']:.4f}（n={booked[-1].get('n')}）。两者不同不是错："
                 f"那行入账之后台账又长了，分母变了。**引用时以本页为准并注明重算时点**，"
                 f"别把旧快照值当现值。\n")
    L.append("\n## A 训练/推理：H-D4 效应侧的供料单\n\n"
             "判据④要的 T3 0.2 vs 0.4、≥3 seeds 的输入与判决规则已单独成文：**`07_交付/H-D4供料单-A.md`**\n"
             "（4 份冻结 F-CoT 臂的体积/行数/sha256_16、台账填法、先冻结的判决规则、以及数据侧不做的四件事）。\n"
             "**为什么单列**：A 的活是「跑」不是「写章节」，塞进 B/C/D 任一组都会让「归属 exp」表失真。\n")
    return "\n".join(L) + "\n", rate


def selftest():
    print("== render_ledger_snapshot 自检 ==")
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    doc = render(d["rows"], len(d.get("frozen", [])))
    assert doc.count("\n") >= len(d["rows"]) + 7
    for r in d["rows"][:5]:
        assert r["metric"] in doc, f"该行没进快照：{r['metric']}"
    print("  [PASS] 正对照：抽样 5 行都能在渲染结果里找到")
    h, rate = handoff(d["rows"])
    assert 0.0 < rate <= 1.0
    for must in ("检索与重排", "评测与写作", "系统与交付", "未复现", "只有 **sd 倍数**可以跨臂比"):
        assert must in h, "交接骨架缺关键内容：" + must
    miss = [e for _, _, _, exps, _, _ in SECTIONS for e in exps if f"`{e}`：" not in h]
    assert not miss, f"这些 exp 一行都没进骨架（抽样被某个大组吃光了）：{miss}"
    print("  [PASS] 正对照：三个角色齐 + p15 小字在位 + 每个 exp 都有代表行 + "
          f"交接覆盖率 {rate:.4f}")
    try:
        handoff([])
        raise SystemExit("空台账没被抓到")
    except AssertionError as e:
        assert "空台账" in str(e), e
        print("  [PASS] 反向对照：空台账直接拒绝渲染（空骨架会让别人以为没数字）")
    bad = [dict(r) for r in d["rows"][:2]]
    for r in bad:
        r["exp"] = "NOT_AN_EXP"
    keep = list(SECTIONS)
    try:
        globals()["SECTIONS"] = [("X", "测试", "测试", ["THIS_EXP_DOES_NOT_EXIST"], [], [])]
        handoff(d["rows"])
        raise SystemExit("归属表写错 exp 却没被抓到")
    except AssertionError as e:
        assert "THIS_EXP_DOES_NOT_EXIST" in str(e) or "笔误" in str(e), e
        print("  [PASS] 反向对照：归属表里写了不存在的 exp → 拒绝渲染（防笔误漏整组）")
    finally:
        globals()["SECTIONS"] = keep
    print("  自检全部通过")
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "selftest":
        return selftest()
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    if not d["rows"]:
        raise AssertionError("空台账：拒绝渲染")
    if cmd == "handoff":
        doc, rate = handoff(d["rows"])
        io.open(OUT2, "w", encoding="utf-8", newline="\n").write(doc)
        print(f"07_交付/他人章节供料骨架.md 已渲染：交接覆盖率 {rate:.4f}"
              f"（{len(d['rows'])} 行入账）")
        return 0
    doc = render(d["rows"], len(d.get("frozen", [])))
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(doc)
    print(f"07_交付/台账快照.md 已渲染：{len(d['rows'])} 行入账 / 冻结 {len(d.get('frozen', []))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
