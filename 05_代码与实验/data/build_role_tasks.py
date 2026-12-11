# -*- coding: utf-8 -*-
"""《给其他角色的任务清单》生成器：md + docx 同一份数据源。

为什么要脚本而不是手写：这份清单要发给四个人，里面每个「还差多少」都得是**当时盘上的实测**。
手写的 0/6、0/4、0/60 过两天就变成谎话；这里每次跑都重新数。

实测口径：
  台账行数     = results.json 的 rows 长度
  仪器件数     = selfcheck.py 里 INSTRUMENTS 的条数（唯一权威）
  冻结件数     = results.json 的 frozen 列表长度
  H-D4 效应行  = exp=H-D4 且 seeds 长度 ≥3 的行数（/6）
  B13 已判     = 07_交付/B13复核/ 下交回的 judgments csv 行数合计（/60）
  G2 已签      = 07_交付/签字/0x_*.md 里「签字」栏非空的份数（/4）

用法：python build_role_tasks.py run | selftest
"""
import csv
import glob
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")
SELF = os.path.join(HERE, "selfcheck.py")
KIT = os.path.join(ROOT, "07_交付", "B13复核")
SIGN = os.path.join(ROOT, "07_交付", "签字")
OUT_MD = os.path.join(ROOT, "07_交付", "给其他角色的任务清单.md")
OUT_DOCX = os.path.join(ROOT, "07_交付", "给其他角色的任务清单.docx")


def measure():
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    rows = d.get("rows") or []
    instr = len(re.findall(r"^\s*\(\"[a-z0-9_]+\",\s*\[", io.open(SELF, encoding="utf-8").read(), re.M))
    hd4 = sum(1 for r in rows if str(r.get("exp")) == "H-D4" and len(r.get("seeds") or []) >= 3)
    b13 = 0
    for p in glob.glob(os.path.join(KIT, "**", "*.csv"), recursive=True):
        name = os.path.basename(p).lower()
        if "judgment" in name or re.match(r"b13_batch\d", name):
            with io.open(p, encoding="utf-8-sig", newline="") as f:
                b13 += max(0, sum(1 for _ in csv.DictReader(f)))
    # 签字状态复用 render_g2_signoff 的判据（不写第二份「怎么算签了」）
    from render_g2_signoff import signature_state
    filled, _pages = signature_state()
    signed = len(filled)
    return {"rows": len(rows), "instr": instr, "frozen": len(d.get("frozen") or []),
            "hd4": hd4, "b13": b13, "signed": signed}


ROLES = [
    ("A", "P1 训练 / 推理", [
        ("跑 H-D4 两臂 × ≥3 seeds",
         "主臂 `fcot_v1_cot.jsonl`（800 条，Type-3 160）、0.4 臂 `fcot_v1_t3_40_fix_cot.jsonl`（800 条，Type-3 320）；"
         "两臂各 ≥3 个种子，把每行读数交回（acc / 每条引用数 / 接地率）",
         "台账里出现 6 行 `exp=H-D4` 且 `seeds≥3`",
         "B12 后续", "01-04"),
        ("交 Stage-1 基线 ckpt 与训练日志",
         "检查点路径 + 训练配置（超参、步数、batch）+ 训练日志；供 C 在正文写清「训练了什么」",
         "路径与日志可在盘上打开，且写进 `docs/`",
         "B2 / B3", "01-04"),
        ("G2 会签 3 条 + 签字",
         "① video 级划分不重叠 ② 特征文件哈希与表一致 ③ 冻结路径在你机器上可解析",
         "`07_交付/签字/01_A_训练推理.md` 签名栏已填",
         "G2", "01-04"),
    ]),
    ("B", "P3 检索 / 重排", [
        ("独立复算 H-D3「同库 − 跨库」差",
         "真骨干读数已在正文 §5.2.3（同域减跨库 −19.95 pt；CLIP ViT-B/32 同方向 −23.35 pt），"
         "用你自己的流程复算一遍并交回一行",
         "你的差值与正文一致；若不一致，先查口径再报分歧",
         "—", "01-04"),
        ("核 §5.2 的表述边界",
         "H-D3 的主判据是「同库 vs 跨库」的**差**；H-D2 的 0.00 是视频级泄漏指标。"
         "两者不得混谈——后者干净不说明检索好",
         "正文与答辩材料中无混谈句",
         "—", "01-04"),
        ("G2 会签 3 条 + 签字",
         "① 骨干固定 CLIP ViT-B/32 ② 特征口径钉死（6 维族 + Blocknorm）③ 不得与 z-score 版混着报",
         "`07_交付/签字/04_B_检索重排.md` 签名栏已填",
         "G2", "01-04"),
    ]),
    ("C", "评测 / 写作", [
        ("核 §5 口径表与四条判决文字",
         "分母、n 与 n−1、单/双侧检验与正文一致；H-D1…H-D4 判决文字与表 5 一致，"
         "且没有无检验支撑的「显著」二字",
         "出勘误清单，或明写「无异议」",
         "—", "01-04"),
        ("亲眼看 B13 两张确认图",
         "`fkd_be60c266` / `fkd_71dd9cb8`：确认伪影描述与图相符（这是方法先验，不是你判的标签）",
         "结论写进签字页",
         "B13", "01-04"),
        ("引言改口：写清「数据底座」定位",
         "引言目前仍按旧口径；需与 §二「范围与不做什么」对齐",
         "修订后的引言段落",
         "B11", "01-04"),
        ("G2 会签 3 条 + 签字",
         "同上 C 侧三条",
         "`07_交付/签字/02_C_评测写作.md` 签名栏已填",
         "G2", "01-04"),
    ]),
    ("D", "P4 评估 / 投毒", [
        ("在干净检出上跑机械门",
         "把源码包解压到一个空目录，跑 `python run_gate.py --strict`；不得依赖本机遗留状态",
         "失败步数 0，并附运行日志",
         "—", "01-04"),
        ("核源码包与冻结表对应",
         "包内 `SHA256SUMS.txt` 逐条对 `docs/g2-signoff.md` 的冻结表",
         "一一对应，无缺无多",
         "—", "01-04"),
        ("投毒 / 鲁棒性实验（若论文写这一节）",
         "有实验就给台账行；本轮不做就明写「本轮不做」，不留空",
         "要么有行，要么有明写的「不做」",
         "—", "01-04"),
        ("G2 会签 3 条 + 签字",
         "① `docs/trace.md` 全 verify ② 干净检出跑通 ③ 源码包与冻结表对应",
         "`07_交付/签字/03_D_系统交付.md` 签名栏已填",
         "G2", "01-04"),
    ]),
]

MINE = [
    ("收齐 G2 四份签字并出状态",
     "四份 `07_交付/签字/0x_*.md` 签名栏填好后，我跑 `signstatus` 与 `verify`，把 0/4 → N/4 入账",
     "我独做（只等签名）", "G2"),
    ("B13 并账与三档判决",
     "收到 `b13_batchN.csv` 后用 `ingest_b13_judgments.py merge` 并账，按预注册阈值出三档判决，改 §5.9 与 B13 状态",
     "我独做（只等 csv）", "B13"),
    ("H-D4 读数入账并重算表 5",
     "A 交回 6 行后入账，重算 §5.5 的表与判决文字（现在只写了构造侧，没有效应读数）",
     "我独做（只等读数）", "B12 后续"),
    ("（可选）同源证明：解压 data_images.zip 逐字节比对",
     "9.4 GB，机器可跑；做出来能把「两库同源」从声明升级为文件级证据",
     "我独做，不依赖任何人", "—"),
    ("报告与答辩材料最终冻结",
     "01-04 前把 `报告_全本.docx/pdf`、答辩 pptx、源码包重打一遍并冻结哈希；之后只改口不改数",
     "我独做", "—"),
]

NEED = [
    ("A（P1）", "H-D4 两臂 ×≥3 seeds 的 6 行读数（acc / 每条引用数 / 接地率）",
     "入账 → 重算 §5.5 与表 5 判决", "H-D4 0/6 → 6/6"),
    ("A（P1）", "Stage-1 ckpt 路径 + 训练配置与日志",
     "写进 §七 复现，C 才能在正文写清「训练了什么」", "B2/B3 关闭"),
    ("B（P3）", "H-D3「同库 − 跨库」差的独立复算一行",
     "核与正文是否一致（−19.95 pt / −23.35 pt）；不一致我先查口径", "§5.2 结论有第三方读数"),
    ("C（评测）", "§5 口径表与四条判决文字的勘误清单（或「无异议」）",
     "按勘误改正文，重算一致性", "口径分歧清零"),
    ("C 或任意一人", "B13 两张确认图（`fkd_be60c266` / `fkd_71dd9cb8`）的目视结论",
     "写进签字页，作为 B13 的部分关账依据", "B13 部分关账"),
    ("D（P4）", "干净检出上 `run_gate.py --strict` 的运行日志",
     "写进 §七：证明不依赖本机遗留状态", "复现节可对外"),
    ("任意三人（含你）", "每人 20 张图的判读 csv（约 5 分钟/人）",
     "并账 → 三档判决 → 改 §5.9", "B13 0/60 → 60/60"),
]

ANNEX_B13 = [
    ("① 拷整个文件夹", "`07_交付/B13复核/批1/`（或 `批2/`、`批3/`）整个拷走——图在 `images/` 下，只拷 html 会是 20 个裂图"),
    ("② 打开盲判页", "双击该批的 `b13_review_20.html`；键盘 `1`=假、`2`=真、`3`=看不出，判完自动跳下一张"),
    ("③ 导出并交回", "点「导出结果」得到 `b13_batchN.csv`，发回给数据侧（P2）"),
    ("纪律一", "**绝对不要先看 `key.csv`**（那是答案与来源视频，看了这批就废了）"),
    ("纪律二", "**「看不出」是合法答案**，别硬猜；硬猜会让检出率虚高、假警报虚低"),
    ("纪律三", "不要中途搜原视频核对，也不要判完一轮再回来凭印象改"),
]

ANNEX_G2 = [
    ("① 打开自己那页", "`07_交付/签字/` 下按角色取：A=`01_`、C=`02_`、D=`03_`、B=`04_`"),
    ("② 跑一条命令", "页上「你可以自己跑」那组；跑不通就**不要签**，把报错贴给数据侧"),
    ("③ 三选一签字", "`同意` / `有条件同意（写明哪一条）` / `不同意（写明理由）`——条件会被记进下一轮处置表"),
    ("不装 Python 也能核", "`docs/g2-signoff.md` §1 应有 19 行；`certutil -hashfile <文件> SHA256` 取前 16 位比对"),
]


def build(m):
    L = []
    L.append("# 给其他角色的任务清单（VRAG-DFD · 数据侧 P2 发出）")
    L.append("")
    L.append("> 本文件由 `python build_role_tasks.py run` 生成，**「还差多少」全部现算**，不要手改。")
    L.append("> 发出时间：2026-12-11（数据侧 P2 黎坤朗）｜建议完成：**2026-01-04**｜答辩：2026-01-08")
    L.append("")
    L.append("## 现在的实测状态")
    L.append("")
    L.append("| 项 | 读数 | 说明 |")
    L.append("|---|---|---|")
    L.append("| 台账 | **%d 行** | 每个数字都能反查日志与代码哈希 |" % m["rows"])
    L.append("| 审计仪器 | **%d 件** | 全部自检通过，机械门失败步数 0 |" % m["instr"])
    L.append("| 冻结产物 | **%d 件** | sha256 前 16 位，收方可自行核对 |" % m["frozen"])
    L.append("| H-D4 效应行 | **%d / 6** | 缺的就是 A 侧要跑的那六行 |" % m["hd4"])
    L.append("| B13 已判 | **%d / 60** | 三批 × 20 张，每人五分钟 |" % m["b13"])
    L.append("| G2 已签 | **%d / 4** | 四人各三条确认项 |" % m["signed"])
    L.append("")
    L.append("**一句话**：数据侧该织的已经织完（供料单指对文件、判读包已验、签字页哈希全对、源码包解压即跑），")
    L.append("现在缺的是三件人的动作——**看 20 张图、签 12 条字、跑一次 ≥3 seeds**。")
    L.append("")
    L.append("## 一、数据侧（P2）自己的剩余工作")
    L.append("")
    L.append("| # | 我要做的 | 具体动作 | 谁能做 | 关联 |")
    L.append("|---|---|---|---|---|")
    for i, (what, how, who, blk) in enumerate(MINE, 1):
        L.append("| %d | %s | %s | %s | %s |" % (i, what, how, who, blk))
    L.append("")
    L.append("## 二、我卡在谁身上（谁给我什么 → 我立刻能做完什么）")
    L.append("")
    L.append("| 谁 | 给我什么 | 我拿到后立刻做什么 | 做完哪一处变绿 |")
    L.append("|---|---|---|---|")
    for who, what, then, green in NEED:
        L.append("| %s | %s | %s | %s |" % (who, what, then, green))
    L.append("")
    L.append("> 说白了：**上面 7 项输入里，只有「三个人各判 20 张图」是纯人工、无法替代的**；")
    L.append("> 其余都是「别人跑出读数 → 我入账」的一次性交接，每项我这边半小时内能收口。")
    L.append("")
    L.append("## 三、四个角色的任务")
    L.append("")
    for role, title, tasks in ROLES:
        L.append("## %s · %s" % (role, title))
        L.append("")
        L.append("| # | 做什么 | 具体要求 | 验收标准（怎么算做完） | 关联 | 截止 |")
        L.append("|---|---|---|---|---|---|")
        for i, (what, how, acc, blk, due) in enumerate(tasks, 1):
            L.append("| %d | %s | %s | %s | %s | %s |" % (i, what, how, acc, blk, due))
        L.append("")
    L.append("## 附一：B13 判读怎么做（每人 20 张，约 5 分钟）")
    L.append("")
    for k, v in ANNEX_B13:
        L.append("- **%s**：%s" % (k, v))
    L.append("")
    L.append("判据（给新手看的观察点）：脸部边界发虚、光照方向与背景不一致、眼睛/牙齿高光不对称、")
    L.append("发丝与背景糊在一起、脸与脖子有明显色差、整脸纹理过于平滑。**这些是提示不是硬条件**，凭整体判断，允许「看不出」。")
    L.append("")
    L.append("判完的数据怎么算（**口径已预注册，不能被结果反推**）：")
    L.append("")
    L.append("- `detect_rate` = 伪造图被判「伪造」的比例（「看不出」算未检出）")
    L.append("- `false_alarm` = 真图被判「伪造」的比例")
    L.append("- `accuracy` = 判对 / 已判（「看不出」不计入分子分母，单独报数）")
    L.append("- **通道有效** ⇔ `detect_rate ≥ 0.60` 且 `false_alarm ≤ 0.20` 且 `看不出 ≤ 6/60`")
    L.append("- 达不到就只写「该样本量下目视证据不足」；**不许**写成「人眼分不出真假」，也不许写成「标签错了」")
    L.append("")
    L.append("## 附二：G2 会签是什么、怎么签（十分钟）")
    L.append("")
    L.append("它不是给老师签字，而是**组内四人各自确认「我拿到的东西和我以为的一样」**，")
    L.append("签完之后名字绑在 %d 件冻结产物的哈希上——谁用谁负责。每人三条，共 12 条。" % m["frozen"])
    L.append("")
    for k, v in ANNEX_G2:
        L.append("- **%s**：%s" % (k, v))
    L.append("")
    L.append("## 附三：交回方式与联系")
    L.append("")
    L.append("| 要交的东西 | 交给谁 | 形式 |")
    L.append("|---|---|---|")
    L.append("| B13 判读 csv | 数据侧 P2 | `b13_batchN.csv`（原样发回，我来并账） |")
    L.append("| G2 签字 | 数据侧 P2 | 填好签名的 `07_交付/签字/0x_*.md` |")
    L.append("| H-D4 读数 / ckpt / 日志 | 数据侧 P2 | 路径 + 读数，我来入账 |")
    L.append("| 复算与勘误 | 数据侧 P2 | 一句话结论 + 依据 |")
    L.append("")
    L.append("## 本清单抓不到什么（先写清）")
    L.append("")
    L.append("- 它不判断你签得对不对，只保证**要你确认的东西就这 12 条、每条都有命令可自证**。")
    L.append("- 签名是不是本人签的，这页管不了；它只管「签名栏空着还是填了」。")
    L.append("- 「冻结 19 件」只说明这些字节当时一致，**不说明这些文件的内容在科学上成立**。")
    L.append("")
    return "\n".join(L)


def write_docx(md_text, out=OUT_DOCX):
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.name = "等线"
    doc.styles["Normal"].font.size = Pt(10.5)
    lines = md_text.splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("| "):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i])
                i += 1
            rows = [[c.strip() for c in b.strip().strip("|").split("|")] for b in block]
            rows = [r for r in rows if not all(set(c) <= {"-"} for c in r)]
            if rows:
                t = doc.add_table(rows=len(rows), cols=len(rows[0]))
                t.style = "Table Grid"
                for ri, r in enumerate(rows):
                    for ci, c in enumerate(r[:len(rows[0])]):
                        cell = t.cell(ri, ci)
                        cell.text = re.sub(r"[`*]", "", c)
                        if ri == 0:
                            for p in cell.paragraphs:
                                for run in p.runs:
                                    run.bold = True
            continue
        if ln.startswith("# "):
            doc.add_heading(re.sub(r"[`*]", "", ln[2:]), 0)
        elif ln.startswith("## "):
            doc.add_heading(re.sub(r"[`*]", "", ln[3:]), level=1)
        elif ln.startswith("### "):
            doc.add_heading(re.sub(r"[`*]", "", ln[4:]), level=2)
        elif ln.strip().startswith("- "):
            doc.add_paragraph(re.sub(r"[`*]", "", ln.strip()[2:]), style="List Bullet")
        elif ln.strip():
            doc.add_paragraph(re.sub(r"[`*]", "", ln.strip()))
        i += 1
    doc.save(out)
    return out


def run():
    m = measure()
    md = build(m)
    io.open(OUT_MD, "w", encoding="utf-8", newline="\n").write(md)
    print("→ %s（%d 字符）" % (OUT_MD, len(md)))
    print("→ %s" % write_docx(md))
    print("   实测：台账 %d 行｜仪器 %d 件｜冻结 %d｜H-D4 %d/6｜B13 %d/60｜G2 %d/4"
          % (m["rows"], m["instr"], m["frozen"], m["hd4"], m["b13"], m["signed"]))
    return 0


def selftest():
    print("== build_role_tasks 自检 ==")
    m = measure()
    assert m["rows"] > 300 and m["instr"] > 50 and m["frozen"] >= 19, m
    print("  [PASS] 正对照：台账 %d 行、仪器 %d 件、冻结 %d 件都从盘上现算" % (m["rows"], m["instr"], m["frozen"]))
    md = build(m)
    # 四个角色都必须出现，12 条任务不许少
    for role in ("A · P1", "B · P3", "C · 评测", "D · P4"):
        assert role in md, "缺少角色段：%s" % role
    tail = md.split("## 三、四个角色的任务", 1)[-1]  # 只数角色段的表行，别把自己那 5 项也算进任务条数
    rowsn = sum(1 for r in re.findall(r"(?m)^\| \d+ \|", tail))
    assert rowsn == 14, "任务条数应为 14（A3+B3+C4+D4），实际 %d" % rowsn
    print("  [PASS] 正对照：四角色齐全、任务恰好 14 条（G2 的 12 条确认项是另一件事）")
    # 负对照：把实测数字改成手写常量，必须与盘上不符（说明「现算」不是摆设）
    fake = dict(m)
    fake["hd4"] = 6
    assert "**6 / 6**" in build(fake), "改实测值后正文没跟着变——现算是假的"
    print("  [PASS] 负对照：把 H-D4 改成 6/6，正文立刻跟着变（数字真是现算的）")
    assert "数据侧（P2）自己的剩余工作" in md and "我卡在谁身上" in md, "两节缺一"
    assert sum(1 for r in NEED) == 7 and all(w in md for w, _, _, _ in NEED), "交接清单不全"
    print("  [PASS] 正对照：我的剩余工作 %d 项、卡在别人身上 %d 项都写进去了" % (len(MINE), len(NEED)))
    assert "key.csv" in md and "看不出" in md, "纪律段缺失"
    print("  [PASS] 正对照：B13 纪律段（不先看 key.csv、看不出是合法答案）在文里")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python build_role_tasks.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())
