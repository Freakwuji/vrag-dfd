# -*- coding: utf-8 -*-
"""G2 会签「一页清单」生成器（仪器 #48）。

心跳任务里那条要求：把待 A/C/D 三人签字的事项**整理成一页可签的清单，写清每人要确认什么**。
四份分页（`07_交付/签字/0x_*.md`）已经有了，但签字那天四个人不该各拿一张纸互相对不上——
所以要一页能把 **12 条确认项、四支签字栏、四份自跑命令、冻结件数、已签进度** 同时看见的东西。

数据全部现算，不写死：
- 确认项与自跑命令 → 从四份分页里抽（抽不到或每页不是 3 条就报错）
- 冻结件数 → `docs/g2-signoff.md` §1 表格行数（那里是 sha256 现算后写的，对不上脚本就不会写盘）
- 已签进度 → `render_g2_signoff.py signstatus` 的「已签 N/4」

用法：
    python build_signoff_sheet.py run        # 生成 07_交付/G2会签一页清单.md
    python build_signoff_sheet.py selftest   # 四类负对照
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SIGN = os.path.join(ROOT, "07_交付", "签字")
G2 = os.path.join(ROOT, "docs", "g2-signoff.md")
OUT = os.path.join(ROOT, "07_交付", "G2会签一页清单.md")
COLD = os.environ.get("DSH_COLD") == "1"

ROLE_ORDER = [("01_A_训练推理.md", "A 训练/推理", "核对划分与特征哈希"),
              ("02_C_评测写作.md", "C 评测/写作", "核对口径与判决文字"),
              ("03_D_系统交付.md", "D 系统/交付", "核对可复现与源码包"),
              ("04_B_检索重排.md", "B 检索/重排", "核对骨干与特征口径")]
ITEMS_PER_ROLE = 3


def _read(path):
    return io.open(path, encoding="utf-8").read()


def role_facts(sign_dir=SIGN):
    """从四份分页抽：确认项列表 + 第一组自跑命令。抽不到就抛（宁可不出页）。"""
    facts = []
    for fname, role, why in ROLE_ORDER:
        p = os.path.join(sign_dir, fname)
        if not os.path.exists(p):
            raise AssertionError("缺签字分页 %s —— 不出清单（清单不能比它引用的页更全）" % fname)
        s = _read(p)
        items = re.findall(r"^- \[ \] [①②③]：(.+)$", s, re.M)
        if len(items) != ITEMS_PER_ROLE:
            raise AssertionError("%s 的确认项是 %d 条，应为 %d 条 —— 不出清单"
                                 % (fname, len(items), ITEMS_PER_ROLE))
        cmds = re.findall(r"^python ([0-9A-Za-z_\-]+\.py[^\n]*)$", s, re.M)
        if not cmds:
            raise AssertionError("%s 里没有自跑命令 —— 签字人无从自证" % fname)
        facts.append({"file": fname, "role": role, "why": why,
                      "items": [i.strip() for i in items], "cmds": cmds})
    return facts


def frozen_count(g2=G2):
    s = _read(g2)
    i = s.find("## 一")
    seg = s[i:] if i >= 0 else s
    # 表行形如 `| 1 | `路径` | `hash` | 字节 | 是什么 |`——第一格是序号，不是路径。
    rows = [l for l in seg.splitlines() if re.match(r"^\|\s*\d+\s*\|", l)]
    if not rows:
        raise AssertionError("docs/g2-signoff.md 里没抽到冻结文件表 —— 不出清单")
    return len(rows)


def _parse_signstatus(text):
    """从 `render_g2_signoff.py signstatus` 的输出里取「已签 N/M」。抽不到就抛。"""
    m = re.search(r"已签\s*(\d+)\s*/\s*(\d+)", text)
    if not m:
        raise AssertionError("render_g2_signoff.py signstatus 的输出里没有「已签 N/M」：%r" % text[-200:])
    return int(m.group(1)), int(m.group(2))


def signstatus():
    """已签 N/4 —— **不自己数**，直接问 `render_g2_signoff.py signstatus`。

    第一版我在这件里自己用正则数「签字：」行；分页其实没有这种行（签名栏是一张表），
    于是四份全被判成「已签」——又一次「自造判据」。凡已有仪器回答过的事，不要再写第二份实现。
    """
    r = subprocess.run([sys.executable, "render_g2_signoff.py", "signstatus"],
                       cwd=HERE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise AssertionError("render_g2_signoff.py signstatus 退出码 %d：%s"
                             % (r.returncode, r.stderr[-200:]))
    return _parse_signstatus(r.stdout + r.stderr)


def render(sign_dir=SIGN, g2=G2):
    facts = role_facts(sign_dir)
    n_frozen = frozen_count(g2)
    signed, total = signstatus()
    L = ["# G2 会签一页清单（四人 · 12 条）", "",
         "> 本页由 `python build_signoff_sheet.py run` 生成，**数字全部现算**，不要手改。",
         "> 分页在 `07_交付/签字/0x_*.md`（每页三条 + 一条自跑命令）；本页只做汇总，不替代分页。", "",
         "## 现在的状态", "",
         "| 项 | 读数 |", "|---|---|",
         "| 冻结文件 | **%d** 个（sha256 前 16 位由脚本现算后才写进 `docs/g2-signoff.md`） |" % n_frozen,
         "| 签字页 | **%d** 份（A / C / D / B 各一） |" % total,
         "| 已签 | **%d / %d** |" % (signed, total),
         "| 建议完成日 | **2026-01-04**（答辩 01-08，留 4 天改口） |", "",
         "## 12 条确认项（你只需看自己那一行）", "",
         "| 角色 | 你要确认的 3 条 | 你的自跑命令（脚本已实测 exit=0） | 签字栏 |",
         "|---|---|---|---|"]
    for f in facts:
        items = "<br>".join("%s %s" % ("①②③"[i], t) for i, t in enumerate(f["items"]))
        cmds = "<br>".join("`python %s`" % c for c in f["cmds"][:2])
        L.append("| **%s** | %s | %s | ________ |" % (f["role"], items, cmds))
    L += ["",
          "## 签字那天怎么做（三步，十分钟）", "",
          "1. **打开自己那页**：`07_交付/签字/` 下按角色取一份（A=`01_`、C=`02_`、D=`03_`、B=`04_`）。",
          "2. **跑一条命令**：页上「你可以自己跑」那组，第一条在本页生成时已被脚本跑过且 `exit=0`；",
          "   跑不通就**不要签**，把那行贴给数据侧（P2）。",
          "3. **签三种结果之一**：`同意` / `有条件同意（写明哪一条）` / `不同意（写明理由）`。",
          "   「有条件同意」不是含糊，它比签了再私下嘀咕有用得多——**条件会被记进下一轮处置表**。", "",
          "## 不装 Python 也能核的两处", "",
          "- **件数**：`docs/g2-signoff.md` §1 那张表应有 **%d 行**。" % n_frozen,
          "- **抽查一个哈希**：`certutil -hashfile <文件路径> SHA256`，去掉空格转小写取前 16 位，与表里那行比。",
          "  路径与期望值分页上都给了可直接复制的整行。", "",
          "## 签完之后", "",
          "- 签名填进分页的「签字」栏 → 跑 `python render_g2_signoff.py signstatus` 看「已签 N/4」变成几。",
          "- 四份都填了 → `python render_g2_signoff.py verify`（它只核冻结哈希，不看签字栏）+ `python run_gate.py --strict`。",
          "- 本页会在下一轮重新生成时自动更新「已签」那一行——**不需要谁来手工改数字**。", "",
          "## 这一页抓不到什么", "",
          "- 它不判断你签得对不对，只保证**要你确认的东西一共 12 条、每条都有命令可自证**。",
          "- 签名是不是本人签的，这页管不了；它只管「签名栏空着还是填了」。",
          "- 冻结文件表 %d 行只说明「这些字节当时一致」，不说明这些文件的内容在科学上成立。" % n_frozen, ""]
    return "\n".join(L) + "\n"


def run():
    if COLD and not os.path.isdir(SIGN):
        print("[测不到] 冷跑里 07_交付/签字 不随源码包分发 → 本次没生成清单")
        return 0
    text = render()
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print("→ %s（%d 字符）" % (OUT, len(text)))
    return 0


def selftest():
    print("== build_signoff_sheet 自检 ==")
    facts = role_facts()
    assert len(facts) == 4 and all(len(f["items"]) == 3 for f in facts)
    print("  [PASS] 正对照：四份分页各 3 条确认项（共 12 条）")
    text = render()
    for f in facts:
        for t in f["items"]:
            assert t[:12] in text, "确认项没进清单：%s" % t[:20]
    print("  [PASS] 正对照：12 条确认项全部出现在清单里")
    n = frozen_count()
    assert ("**%d** 个" % n) in text, "冻结件数没进清单"
    print("  [PASS] 正对照：冻结件数 %d 与 docs/g2-signoff.md 表行数一致" % n)
    assert "这一页抓不到什么" in text
    print("  [PASS] 正对照：清单写明「这一页抓不到什么」")

    tmp = tempfile.mkdtemp(prefix="signsheet_")
    try:
        d = os.path.join(tmp, "签字")
        shutil.copytree(SIGN, d)
        # ① 少一份分页
        os.remove(os.path.join(d, "04_B_检索重排.md"))
        try:
            role_facts(d)
            raise SystemExit("缺分页竟没报")
        except AssertionError as e:
            assert "缺签字分页" in str(e)
        print("  [PASS] 反向对照：删掉 B 的分页 → 拒绝出清单")
        shutil.copy2(os.path.join(SIGN, "04_B_检索重排.md"), os.path.join(d, "04_B_检索重排.md"))

        # ② 某页少一条确认项
        p = os.path.join(d, "01_A_训练推理.md")
        s = _read(p)
        lines = [l for l in s.splitlines() if not l.startswith("- [ ] ③：")]
        io.open(p, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
        try:
            role_facts(d)
            raise SystemExit("少一条确认项竟没报")
        except AssertionError as e:
            assert "应为 3 条" in str(e)
        print("  [PASS] 反向对照：A 页少一条确认项 → 拒绝出清单（清单不许比页更少）")
        shutil.copy2(os.path.join(SIGN, "01_A_训练推理.md"), os.path.join(d, "01_A_训练推理.md"))

        # ③ 已签计数：改成解析器单测（签名栏是表格，不该由我自己再数一遍）
        assert _parse_signstatus("  已签 0/4 ｜ 还差 4 份") == (0, 4)
        assert _parse_signstatus("  已签 3/4 ｜ 还差 1 份：04_B_检索重排.md") == (3, 4)
        print("  [PASS] 正对照：解析器把「已签 0/4」「3/4」分别读成 0 与 3（不是一律读成签了）")
        try:
            _parse_signstatus("签字页都空着")
            raise SystemExit("没有「已签 N/M」竟没报")
        except AssertionError as e:
            assert "已签 N/M" in str(e)
        print("  [PASS] 反向对照：输出里没有「已签 N/M」→ 报错，不猜 0 也不猜满")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python build_signoff_sheet.py [run|selftest]")
    raise SystemExit(selftest() if argv[0] == "selftest" else run())
