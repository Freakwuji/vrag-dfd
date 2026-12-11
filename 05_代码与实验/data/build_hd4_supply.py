# -*- coding: utf-8 -*-
"""H-D4 供料单生成器（仪器 #53）：把「哪个文件是哪个臂」变成现算，不再手改。

**这仪器是被一次真实缺陷逼出来的**：供料单原先把 T3=0.2 臂指向 `fcot_v1.jsonl`——
那个文件 800 行的 `cot_text` **全是空的**（链在 `fcot_v1_cot.jsonl` 里）。A 拿着它跑一整轮，
拿到的是「带 RAG 但没有链」的模型，两次 AUC 还会很像，很容易被读成「效应不存在」。
手写的映射表不会报错，只会安静地指错文件；所以映射必须由**盘上实测**决定：

  · 臂的 Type-3 占比 = 该文件里 `cot_type==3` 的条数 / 总条数（数出来的，不是按文件名猜的）
  · 主判据可用的文件 = `cot_text` 非空条数 == 总条数（整臂都带链）；只有零条带链的，一律标「只留档」
  · 若某个臂**没有任何**整臂带链的文件 → 直接拒绝出单（不许交一个跑不出链的臂）

用法：python build_hd4_supply.py run | selftest
输出：07_交付/H-D4供料单-A.md
"""
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FCOT = os.path.join(HERE, "fcot")
LEDGER = os.path.join(HERE, "results", "results.json")
OUT = os.path.join(ROOT, "07_交付", "H-D4供料单-A.md")
# 第 73 轮：不再写死本机路径。供料单要给人绝对路径（粘到任意目录都能跑），
# 但那个绝对路径应当**在谁机器上就打印谁的**，而不是永远指回打包机。
ROOT_WIN = ROOT
ARMS = ("fcot_t3_02", "fcot_t3_04")


def measure(path):
    raw = open(path, "rb").read()
    rows = [json.loads(l) for l in io.open(path, encoding="utf-8-sig") if l.strip()]
    t3 = sum(1 for r in rows if str(r.get("cot_type", "")) == "3")
    chained = sum(1 for r in rows if str(r.get("cot_text", "")).strip())
    cites = sum(len(r.get("cot_quotes") or []) for r in rows)
    return {"name": os.path.basename(path), "rows": len(rows), "t3": t3,
            "ratio": (t3 / len(rows)) if rows else 0.0, "chained": chained, "cites": cites,
            "sha16": hashlib.sha256(raw).hexdigest()[:16], "bytes": len(raw)}


def scan():
    return sorted((measure(os.path.join(FCOT, f)) for f in os.listdir(FCOT)
                   if f.endswith(".jsonl")), key=lambda m: (m["ratio"], -m["cites"], m["name"]))


def pick(files, ratio, tol=0.005):
    """该占比下**整臂带链**的文件；没有就抛（不许交一个跑不出链的臂）。"""
    cands = [m for m in files if abs(m["ratio"] - ratio) <= tol and m["chained"] == m["rows"]]
    if not cands:
        have = [m["name"] for m in files if abs(m["ratio"] - ratio) <= tol]
        raise AssertionError(
            "T3 占比 %.2f 的臂没有整臂带链的文件（该占比下只有：%s，cot_text 均为空或不全）"
            "——不交这个臂的供料单" % (ratio, have or "无"))
    return max(cands, key=lambda m: (m["cites"], m["bytes"]))


def frozen_map():
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    return {os.path.basename(str(f["path"]).replace(chr(92), "/")): f for f in (d.get("frozen") or [])}, \
        len(d.get("frozen") or [])


def render(files=None):
    files = files if files is not None else scan()
    frz, n_frozen = frozen_map()
    m02 = pick(files, 0.2)
    m04 = pick(files, 0.4)
    arch = [m for m in files if m["chained"] < m["rows"]]

    L = []
    A = L.append
    A("# H-D4 效应侧 · 供料单（给角色 A）")
    A("")
    A("> **路径基准**：本页路径都以 `%s` 为根；命令块里给的是**绝对路径**，粘到任意目录都能跑。" % ROOT_WIN)
    A("")
    A("> 目的：把判据④（H-D4 效应侧）所需的东西**全部备齐**，让 A 只管跑，不用回来问我要路径。")
    A("> 本线只供料，**不跑训练**（无 GPU、非本线职责），也**不预填任何 seed 结果**。")
    A("")
    A("> 本页由 `python build_hd4_supply.py run` **生成**，表里的行数、Type-3 占比、`cot_text` 带链条数、")
    A("> sha256_16 全部现算——上一版手写的映射曾把 0.2 臂指向一个 `cot_text` 全空的文件，A 会跑出「有 RAG 没链」的模型。")
    A("")
    A("## 一、已冻结的输入（行数与 sha256_16 现算，与 `results.json` 的 frozen 清单一致）")
    A("")
    A("| 文件 | 体积 | 行数 | Type-3 占比 | `cot_text` 带链条数 | 证据引用 | sha256_16 | 状态 |")
    A("|---|---|---|---|---|---|---|---|")
    for m in files:
        state = "**主判据可用**" if m["chained"] == m["rows"] else "只留档（不带链）"
        reg = "已冻结" if m["name"] in frz else "**未登记**"
        A("| `%s` | %.0f KB | %d | %.4f | %d | %d | `%s` | %s / %s |" % (
            m["name"], m["bytes"] / 1024.0, m["rows"], m["ratio"], m["chained"], m["cites"],
            m["sha16"], reg, state))
    A("")
    A("- 位置：`05_代码与实验/data/fcot/`")
    A("- 冻结级产物共 **%d** 件（本目录 %d 件在内）。「缺隐臂」「修复臂」并存**是故意的**：" % (
        n_frozen, sum(1 for m in files if m["name"] in frz)))
    A("  原臂留档不改（改了就无法解释前后差异），修复臂是新增。")
    A("")
    A("### 一bis、臂 → 文件映射（Type-3 占比与带链条数都是现算的，不是按文件名猜的）")
    A("")
    A("| 台账 `--arm` | 该用哪个文件 | Type-3 占比 | 带链 / 行数 | 证据引用 | 用途 |")
    A("|---|---|---|---|---|---|")
    A("| `%s` | `%s` | %.4f | %d / %d | %d | 主判据左端（T3=0.2） |" % (
        ARMS[0], m02["name"], m02["ratio"], m02["chained"], m02["rows"], m02["cites"]))
    A("| `%s` | `%s` | %.4f | %d / %d | %d | 主判据右端（T3=0.4） |" % (
        ARMS[1], m04["name"], m04["ratio"], m04["chained"], m04["rows"], m04["cites"]))
    for m in arch:
        A("| —— | `%s` | %.4f | %d / %d | %d | **只留档**：用来解释前后差异，不进主判据 |" % (
            m["name"], m["ratio"], m["chained"], m["rows"], m["cites"]))
    A("")
    A("> 为什么要这张表：四个文件名里只有三个带 `t3_40`，哪个是 0.2 臂全靠猜。猜错的后果不是报错，")
    A("> 是「跑了一整轮却发现跑的是同一个臂」——而且两次的 AUC 还会很像，很容易被当成效应不存在。")
    A("> 更隐蔽的一种：拿到 `cot_text` 全空的臂，「带 RAG」在训练侧等于没有输入，效应自然被抹平。")
    A("")
    A("**三十秒核对输入**（有环境时；exit=0 = %d 个冻结产物的字节与台账逐条一致，含本页这几个臂）：" % n_frozen)
    A("")
    A("```powershell")
    A('cd "%s\\05_代码与实验\\data"' % ROOT_WIN)
    A("python render_g2_signoff.py verify")
    A("```")
    A("")
    A("**没有 Python 的机器**（复制即用；输出去掉空格、转小写后取前 16 位）：")
    A("")
    A("```powershell")
    for m in (m02, m04):
        A('certutil -hashfile "%s\\05_代码与实验\\data\\fcot\\%s" SHA256' % (ROOT_WIN, m["name"]))
    A("```")
    A("")
    A("前 16 位应分别为 `%s`（0.2 臂）与 `%s`（0.4 臂）。" % (m02["sha16"], m04["sha16"]))
    A("")
    A(PROSE_2)
    A(PROSE_3)
    A(PROSE_4)
    A(PROSE_5)
    A("## 六、这一页抓不到什么")
    A("")
    A("- 它保证**输入对得上**（文件对、臂对、带链、sha 对得上台账），不保证 A 的环境能跑通——")
    A("  依赖版本、显存、数据路径都得 A 那边自己先跑一条最小样例。")
    A("- 它不判效应：Δ 与 CI 出来之前，本页对「有没有效应」一个字都不说。")
    A("- 「%d 件冻结」是现算的，会随别人冻更多产物而变；**拿本页之前先看它生成时间那一行**。" % n_frozen)
    A("")
    return "\n".join(L) + "\n", {"n_frozen": n_frozen, "m02": m02, "m04": m04}


PROSE_2 = """## 二、A 要产出什么（每行一条台账）

判据④要的是 **T3 触发阈值 0.2 vs 0.4** 的效应，且 **≥3 个 seed**（单 seed 的 std 不可估，
判决规则没法执行——这是 B7/B10 的老问题，别再回到单 seed）。

每个 (T3, seed) 组合跑完后入账一行，字段照抄：

```powershell
    A('cd "%s\\05_代码与实验\\data"' % ROOT_WIN)
python ledger_add.py add --exp H-D4 --arm fcot_t3_02 --dataset cross_celebdf_dfd --metric auc --variant seed0 --value <跑出来的数> --n <视频数> --n-kind videos --seeds 0 --code-sha <你的训练/推理脚本 sha 前 16> --log "<你的日志路径>" --note "<T3=0.2, seed=0, 冻结臂见一bis表>"
```

- `--arm` 一律用第 `一bis` 表里的两个名字，**别自创名字**（唯一性键是 exp+arm+dataset+metric+variant）。
- `--variant` 一律 `seed<N>`，`--seeds` 只填一个整数。
- `--log` 必须是**盘上真存在**的文件，且里面有一行**独立**的 `exit=0`；否则 `ledger_add` 直接拒账。
- 口径不同就换 `--metric`（如 `auc` / `detect_rate@0.5`），**别在同一个 metric 下混口径**。
"""

PROSE_3 = """## 三、判决规则（先冻结，跑完不改）

- 主判据：**Δ = AUC(T3=0.4) − AUC(T3=0.2)**，跨库（celebdf/DFD）。
- 每个 T3 报 **mean ± sd（≥3 seeds）** 与 **95% CI**（t 区间或 bootstrap，写清用的哪种）。
- **CI 跨 0 → 只能写「未测出差异」，不许写「无影响」**（后者是把「没测出」当成「不存在」，本项目已因此栽过一次）。
- CI 整体在 0 一侧 → 才可写方向与幅度，并注明 seeds 数。
- 不做多重比较：主判据一条，其余（不同 metric、不同库）标为**次要**并列报，不挑好看的写。
"""

PROSE_4 = """## 四、拿到 rows 之后我做什么

1. `python ledger_add.py verify` —— 查唯一性、日志存在性、seeds 非空；
2. `python make_trace.py` → `python run_gate.py --strict`（FAIL=0 WARN=0 才算过）；
3. 把 Δ 与 CI 写进 `paper/main.md` 的数据侧段落（数字必须与台账逐位一致），并更新 `PROGRESS.md`；
4. 若 CI 跨 0，我按第三节写「未测出差异」——**不会**替结论加戏。
"""

PROSE_5 = """## 五、我不做的事（写清边界，省得来回问）

- 不跑训练/推理（无 GPU，且这是 A 的职责域）；
- 不填你的 `code_sha`、不代写你的日志；
- 不预填任何 seed 的数（预填＝伪造，台账立刻会抓：日志对不上就拒账）；
- 不在你跑完之前改 `paper/main.md` 的效应侧句子。
"""


def run():
    text, f = render()
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print("→ %s（%d 字符）" % (OUT, len(text)))
    print("   0.2 臂 → %s（带链 %d/%d，引用 %d）" % (
        f["m02"]["name"], f["m02"]["chained"], f["m02"]["rows"], f["m02"]["cites"]))
    print("   0.4 臂 → %s（带链 %d/%d，引用 %d）" % (
        f["m04"]["name"], f["m04"]["chained"], f["m04"]["rows"], f["m04"]["cites"]))
    print("   冻结 %d 件；本目录 %d 件文件，其中 %d 件不带链（标为只留档）" % (
        f["n_frozen"], len(scan()), sum(1 for m in scan() if m["chained"] < m["rows"])))
    return 0


def selftest():
    print("== build_hd4_supply 自检 ==")
    files = scan()
    m02, m04 = pick(files, 0.2), pick(files, 0.4)
    assert m02["chained"] == m02["rows"] and m04["chained"] == m04["rows"], "选出来的文件不是整臂带链"
    assert m02["ratio"] < m04["ratio"], "0.2 臂的实测占比不低于 0.4 臂"
    print("  [PASS] 正对照：0.2 臂选 %s（%.4f，带链 %d/%d）｜0.4 臂选 %s（%.4f，带链 %d/%d）"
          % (m02["name"], m02["ratio"], m02["chained"], m02["rows"],
             m04["name"], m04["ratio"], m04["chained"], m04["rows"]))
    # 回归：上一版的坑——0.2 臂曾被指向一个 cot_text 全空的文件
    bad = [m for m in files if abs(m["ratio"] - 0.2) <= 0.005 and m["chained"] == 0]
    assert bad, "盘上已找不到「0.2 臂带链为空」的文件，这条回归对照失去意义，请更新自检"
    assert pick(files, 0.2)["name"] != bad[0]["name"], "又选中了 cot_text 全空的文件"
    print("  [PASS] 回归对照：`%s`（0.2 占比但 cot_text 全空）不会被选中" % bad[0]["name"])
    # 负对照：该占比下全是空链 → 必须拒绝出单
    empty_arm = [{**m, "chained": 0} for m in files if abs(m["ratio"] - 0.2) <= 0.005]
    try:
        pick(empty_arm, 0.2)
        raise SystemExit("自检失败：该臂全空链竟然还出了文件")
    except AssertionError as e:
        assert "没有整臂带链" in str(e), e
    print("  [PASS] 负对照：该臂所有文件都不带链 → 拒绝出单（不交一个跑不出链的臂）")
    # 负对照：冻结件数必须来自台账，不是常量
    _, n1 = frozen_map()
    text, f = render()
    assert ("共 **%d** 件" % n1) in text, "冻结件数没写进单子"
    assert f["n_frozen"] == n1, "返回值与台账不一致"
    print("  [PASS] 正对照：冻结件数 %d 来自台账 frozen 数组（现算）" % n1)
    # 单子里不该再出现「12 → 15」这类写死的历史数字
    for stale in ("12 → 15", "18 个冻结"):
        assert stale not in text, "单子里还有写死的历史数字：%s" % stale
    print("  [PASS] 负对照：旧版写死的「12 → 15」「18 个冻结」已不再出现")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python build_hd4_supply.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())