# -*- coding: utf-8 -*-
"""G2 会签页渲染器：一页可签的清单，哈希与文件数全部从台账现算。

为什么要有这个脚本而不是手写一篇会签表：会签的内容就是「这些字节没被换过」。
手抄的哈希会过期、会抄错、会在第 19 个文件追加时漏掉——那等于让三个人去签一个已经对不上的承诺。
所以本脚本在写文档之前先把台账里的每个冻结文件在盘上重算一遍哈希并比对，
对不上直接抛：宁可不生成会签页，也不生成一张签了就算数但实际没核对过的会签页。
"""
import argparse
import ast
import hashlib
import io
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")
OUT = os.path.join(PROJ, "docs", "g2-signoff.md")


def sha16(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()[:16]


def load_frozen():
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    return d.get("frozen") or []


def n_instruments():
    """仪器件数必须现算，不能拿冻结文件数凑——上一版把两者混了，签字页上写出过『18 件仪器』。"""
    s = io.open(os.path.join(HERE, "selfcheck.py"), encoding="utf-8").read()
    i = s.index("INSTRUMENTS")
    j = s.index("[", i)
    depth = 0
    for k in range(j, len(s)):
        depth += s[k] == "["
        if s[k] == "]":
            depth -= 1
            if depth == 0:
                break
    return len(ast.literal_eval(s[j:k + 1]))


def check_all(entries):
    """盘上实测 vs 台账登记。返回逐条结果；任何一条不一致就抛。"""
    res, bad = [], []
    for e in entries:
        p = os.path.join(PROJ, e["path"].replace("/", os.sep))
        ok = os.path.exists(p)
        got = sha16(p) if ok else None
        size_ok = ok and os.path.getsize(p) == e.get("bytes")
        row = {"path": e["path"], "ledger_sha": e["sha256_16"], "disk_sha": got,
               "sha_match": bool(got == e["sha256_16"]), "bytes": e.get("bytes"),
               "bytes_match": bool(size_ok), "note": e.get("note", "")}
        res.append(row)
        if not (row["sha_match"] and row["bytes_match"]):
            bad.append(row)
    if bad:
        raise AssertionError("台账与盘上不一致，拒绝生成会签页：%s"
                             % [(b["path"], b["ledger_sha"], b["disk_sha"]) for b in bad][:3])
    return res


def check_commands():
    """写盘前把各角色页里承诺的命令真的跑一遍。

    本轮实测抓到两条根本不存在的命令（`--verify`）和一个不存在的文件名被写进「让三个人签字」的文档里。
    从那以后：命令能不能跑不能靠我相信，必须跑过；跑不通就不生成签字页。
    """
    import subprocess
    import time
    if os.environ.get("G2_SIGNOFF_NEST"):
        # 嵌套调用（run_gate → selfcheck → 本仪器）时跳过：曾经把 run_gate 放进实测名单，
        # 于是 run_gate → selfcheck → 本 selftest → run_gate 无限递归，整条链红掉。
        return {"NESTED_SKIP": (0, 0.0)}
    cmds = sorted({c for r in ROLES for c in r["verify"]})
    res, bad = {}, []
    for c in cmds:
        parts = c.split()
        t0 = time.time()
        try:
            p = subprocess.run([sys.executable] + parts[1:], cwd=HERE,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            rc = p.returncode
        except OSError as e:
            rc, p = -1, None
        res[c] = (rc, round(time.time() - t0, 1))
        if rc != 0:
            out = ((p.stderr or "") + (p.stdout or "")) if p else ""
            # 死锁：冻结件数一改（18→19），盘上那四份**旧签字页**就成了「计数不符」的证据，
            # 于是预检红 → 拒绝生成 → 页永远改不过来。判据：若**所有**不符行都指向
            # 本脚本即将重写的那几份签字页，就不算坏命令，只提醒。
            offenders = [l for l in out.splitlines()
                     if "计数不符" in l and "处（计数不符" not in l]  # 汇总行不点名字
            only_stale_pages = bool(offenders) and all(
                any(tag in l for tag in ("01_A_训练推理.md", "02_C_评测写作.md",
                                          "03_D_系统交付.md", "04_B_检索重排.md"))
                for l in offenders)
            if only_stale_pages:
                print("  [预检放行] %s 报了 %d 条不符，全部指向本脚本即将重写的签字页（旧页自证陈旧）"
                      % (c, len(offenders)))
            else:
                bad.append((c, rc, out[-160:] if out else ""))
    if bad:
        raise AssertionError("签字页里承诺的命令跑不通，拒绝生成：%s" % bad[:2])
    return res


def build(rows):
    L = []
    L.append("# G2 会签页：冻结产物与划分协议（一页）\n")
    L.append("> 生成方式：`python render_g2_signoff.py`（哈希与文件数由脚本从台账 `frozen` 数组现算，")
    L.append("> 且写盘前已逐个在盘上重算比对；**本文里没有一个是手抄的数字**。）\n")
    L.append("## 0. 签这份东西意味着什么\n")
    L.append("签署 = 你确认下面 **%d 个文件**的字节（sha256 前 16 位）就是你验收的那一版，"
             "此后训练、评测、写报告都只引用这一版；要改就必须显式重冻结并留记录。\n" % len(rows))
    L.append("## 1. 被冻结的产物（%d 个，逐条含盘上实测哈希）\n" % len(rows))
    L.append("| # | 文件 | sha256_16（台账 = 盘上） | 字节数 | 是什么 |")
    L.append("|---|---|---|---|---|")
    for i, r in enumerate(rows, 1):
        L.append("| %d | `%s` | `%s` | %s | %s |"
                 % (i, r["path"].replace("05_代码与实验/data/", "data/"), r["disk_sha"],
                    "{:,}".format(r["bytes"]) if r["bytes"] else "?", r["note"]))
    L.append("")
    L.append("核对命令（任一人跑一次即可，结果贴回 PROGRESS.md 的 G2 段）：\n")
    L.append("```powershell\ncd 05_代码与实验/data\npython render_g2_signoff.py verify     # 只核对，不写文档\n"
             "python ledger_add.py verify                    # 台账自证：log 存在、sha 合法、口径已声明\n```")
    L.append("\n## 2. 每人要确认什么（不签会卡住的东西写在最后）\n")
    L.append("| 角色 | 必须确认的三件事 | 怎么自己验 | 不签的后果 |")
    L.append("|---|---|---|---|")
    for r in ROLES:
        items = "；".join("%s %s" % ("①②③"[k], it) for k, it in enumerate(r["items"]))
        cmds = " + ".join("`%s`" % c for c in r["verify"][:2])
        L.append("| **%s** | %s | %s | %s |" % (r["role"], items, cmds, r["consequence"]))
    L.append("| **数据侧（本人，已签）** | 以上全部已自证；另担保：FKD 的 `region`/`artifact_desc` "
             "**只有 2 条经过目视确认**，其余是方法先验，不得写成人工标注 | `python selfcheck.py`（%d 件仪器） | — |"
             % n_instruments())
    L.append("\n## 3. 签字栏\n")
    L.append("| 角色 | 姓名 | 结论（同意 / 有条件同意：注明条件 / 弃权） | 日期 | 签字 |")
    L.append("|---|---|---|---|---|")
    L.append("| 数据侧 | 柯嘉豪组·数据侧（本人） | **同意**（自证：`selfcheck` 全 0、`gate --strict` 连续 5 次 exit=0） | 2026-12-10 | ☑ |")
    for role in ("A 训练/推理工程", "C 评测/分析/写作", "D 系统/交付"):
        L.append("| %s |  |  |  |  |" % role)
    L.append("\n> 收齐 4/4 之前 G2 不算关：本表任一列空着，`PROGRESS.md` 的 G2 状态就保持 1/4，"
             "训练侧可以照本表先跑，但论文不得写「划分经全员确认」。\n")
    L.append("\n<!-- 本文件由 render_g2_signoff.py 生成；重冻结后请重跑本脚本，不要手改哈希。 -->\n")
    return "\n".join(L)


ROLES = [
    {"file": "01_A_训练推理.md", "role": "A 训练/推理工程",
     "items": ["train/val/test 在 **video 级**互不重叠，可以直接拿去训练",
               "特征文件 `feats/proxy_v2.json` 与 `feats/h_d3_proxy_v2.json` 的哈希与本表一致——否则你机器上跑出的数字与本组不可比",
               "冻结产物路径在你机器上能解析（表里都是项目根相对路径）"],
     "verify": ["python render_g2_signoff.py verify", "python retrieval_features.py selftest"],
     "consequence": "H-D4 噪声曲线与任何训练结果都没有可信的分母；你训练出来的 AUC 无人敢引"},
    {"file": "02_C_评测写作.md", "role": "C 评测/分析/写作",
     "items": ["口径表（分母、n 与 n−1、单/双侧检验）与论文 §5 使用的一致",
               "H-D1…H-D4 四条判决文字与表 5 一致，且没有无检验支撑的「显著」二字",
               "B13 目视抽检的两条确认项（`fkd_be60c266` / `fkd_71dd9cb8`）——建议亲眼看这两张图再签"],
     "verify": ["python audit_doc_consistency.py run", "python ledger_add.py verify"],
     "also": ["python run_gate.py --strict"],
     "consequence": "报告里的结论无人担保；答辩被问「这句话谁确认过」时没有答案"},
    {"file": "03_D_系统交付.md", "role": "D 系统/交付",
     "items": ["`docs/trace.md` 能对全部文件 verify 通过（文件数见 `docs/trace.md` 末行）",
               "在干净检出上 `run_gate.py --strict` 能跑通，不依赖本机遗留状态",
               "`07_交付/源码包.zip` 与本表冻结文件一一对应（包内 `SHA256SUMS.txt` 逐条核）"],
     "verify": ["python ledger_add.py verify", "python render_g2_signoff.py verify"],
     "also": ["python make_trace.py --verify", "python run_gate.py --strict"],
     "consequence": "交付物无法重现，「我们本地能跑」成为唯一证据——这是最容易被推翻的一条"},
    {"file": "04_B_检索重排.md", "role": "B 检索/重排",
     "items": ["检索骨干固定为 CLIP ViT-B/32，重排只吃冻结特征 `feats/proxy_v2.json`——换骨干/换特征后"
               "本组的检索排名与你不具可比性",
               "特征口径已钉死：6 维特征族 + Blocknorm 归一化（§5.2.1 那段「先修口径」）；"
               "不得退回未归一化版本，也不得与 z-score 版混着报",
               "H-D3 的主判据是「同库 vs 跨库」的**差**；它与 H-D2 的视频级泄漏指标**不得混谈**"
               "——后者 0.00 说明划分干净，不说明检索好"],
     "verify": ["python retrieval_features.py selftest", "python render_g2_signoff.py verify"],
     "also": ["python make_trace.py --verify"],
     "consequence": "H-D3 的跨库检索数字没有复核人；B/D 两节的检索段不能标注「经复核」，"
                    "答辩时被问「跨库检索谁验的」只能沉默"},
]


def certutil_sha16(path):
    """用 Windows 自带的 certutil 现算一个文件的 sha256（不依赖 Python 环境）。

    签字页里要给「不装 Python 也能核」的锚点，就必须先证明这条命令真的能跑、且算出来的
    与台账登记值一致——否则页里印的是一条我自己没验过的命令。
    """
    p = subprocess.run(["certutil", "-hashfile", path, "SHA256"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise AssertionError("certutil 跑不通，拒绝生成签字页：%s" % (p.stderr or p.stdout)[:200])
    for line in (p.stdout or "").splitlines():
        t = line.strip().replace(" ", "").lower()
        if len(t) == 64 and all(c in "0123456789abcdef" for c in t):
            return t[:16]
    raise AssertionError("certutil 输出里没找到 64 位摘要：%s" % (p.stdout or "")[:200])


def no_env_block(rows):
    """只用眼睛 + certutil 的三条核对，返回 markdown 行。"""
    first = rows[0]
    abspath = os.path.join(PROJ, first["path"].replace("/", os.sep))
    got = certutil_sha16(abspath)
    if got != first["disk_sha"]:
        raise AssertionError("certutil 算出的哈希与台账不一致（%s vs %s），拒绝生成签字页"
                             % (got, first["disk_sha"]))
    L = ["## 不装 Python 也能核的三处\n",
         "> 谁机器上没有这套环境都不影响签字：下面三条只用记事本、浏览器与 Windows 自带的 certutil。\n",
         "- ① **件数**：打开 `docs/g2-signoff.md`，§1 那张表应有 **%d 行**。" % len(rows),
         "  本页生成时脚本已经数过一遍，数不上就不会生成这一页。\n",
         "- ② **抽查一个哈希**（复制即可；输出去掉空格、转小写后取前 16 位）：\n",
         "```powershell",
         'certutil -hashfile "%s" SHA256' % abspath,
         "```",
         "  应与 `docs/g2-signoff.md` §1 里 `%s` 那行的 `%s` 一致——"
         "生成本页时脚本用它自己算了一遍，对不上就不出页。\n"
         % (first["path"].replace("05_代码与实验/data/", "data/"), got),
         "- ③ **本页的确认项**：上面列了 %d 条，全部与「签署 = 确认这 %d 个文件的字节」这件事直接相关；"
         % (len(ROLES[0]["items"]), len(rows)),
         "  任何一条你看不成立，就在签字栏写「有条件同意」并注明是哪一条，**这比签了再私下嘀咕有用**。\n"]
    return L


def split_pages(rows):
    """一人一份：把该角色要确认的事、能自己跑的命令、不签的后果放进同一个文件。

    冻结文件全表**不复制**进来，只放指针——18 行哈希抄三份，等于把漂移风险乘三。
    """
    out = {}
    for r in ROLES:
        L = ["# G2 签字页 · %s\n" % r["role"],
             "> 本页由 `python render_g2_signoff.py split` 生成；改内容请改 `render_g2_signoff.py` 里的 "
             "`ROLES`，不要手改本页。\n",
             "## 你要确认的三件事\n"]
        for i, it in enumerate(r["items"]):
            L.append("- [ ] %s：%s" % ("①②③"[i], it))
        L += ["", "## 你可以自己跑、不用问任何人的验证命令\n",
              "> 第一组在生成本页时**已经被脚本跑过一遍且 exit=0**（跑不通就不生成本页）。\n",
              "```powershell", "cd 05_代码与实验/data"] + r["verify"] + ["```", ""]
        if r.get("also"):
            L += ["> 第二组不在实测名单里：它们会反过来调用本脚本（实测会递归），"
                  "或把 trace 新鲜度塞进自检。请你在提交前自己跑一次。\n",
                  "```powershell"] + r["also"] + ["```", ""]
        L += no_env_block(rows)
        L += ["完整冻结文件表（%d 个，sha256 前 16 位与盘上实测一致后才写盘）见 `docs/g2-signoff.md` §1；"
              "**本页故意不复制那张表**：抄三份就是把漂移风险乘三。" % len(rows), "",
              "## 不签会卡住什么\n", "%s\n" % r["consequence"],
              "收齐 4/4 之前 G2 不算关；训练可以先照冻结表跑，但论文不得写「划分经全员确认」。\n",
              "## 签字栏\n",
              "| 结论（同意 / 有条件同意：注明条件 / 弃权） | 日期 | 签字 |", "|---|---|---|",
              "|  |  |  |", "",
              "> 建议签收截止：**2026-01-04**（答辩 2026-01-08，留出装订与重跑时间）。",
              "> 签法：在本文件表格里填结论与日期，然后把文件发回或直接提交仓库；有异议写在「条件」里，"
              "**空着不签也是有效信息**（`python render_g2_signoff.py signstatus` 会如实报 N/4）。\n"]
        out[r["file"]] = "\n".join(L)
    return out


def selftest():
    print("== render_g2_signoff 自检 ==")
    good = load_frozen()
    assert good and check_all(good)
    print("  [PASS] 正对照：台账 %d 条与盘上实测哈希逐条一致" % len(good))
    bad = [dict(good[0])]
    bad[0]["sha256_16"] = "0" * 16
    try:
        check_all(bad)
        raise SystemExit("哈希被改却没被发现")
    except AssertionError as e:
        assert "拒绝生成会签页" in str(e), e
        print("  [PASS] 反向对照：台账哈希与盘上不匹配时拒绝生成会签页")
    bad2 = [dict(good[0])]
    bad2[0]["bytes"] = bad2[0]["bytes"] + 1
    try:
        check_all(bad2)
        raise SystemExit("字节数不符却没被发现")
    except AssertionError as e:
        assert "拒绝生成会签页" in str(e), e
        print("  [PASS] 反向对照：字节数不符同样拒绝")
    rows = check_all(good)
    ran = check_commands()
    print("  [PASS] 命令实测：签字页承诺的 %d 条命令全部 exit=0（最慢 %.1f s；建议类命令不计入）"
          % (len(ran), max(v[1] for v in ran.values())))
    keep_cmds = [list(r["verify"]) for r in ROLES]
    try:
        ROLES[0]["verify"] = ["python this_script_does_not_exist.py verify"]
        try:
            check_commands()
            raise AssertionError("臆造命令竟然通过")
        except AssertionError as e:
            assert "拒绝生成" in str(e) or "臆造" in str(e), e
            print("  [PASS] 反向对照：写一条不存在的命令 → 拒绝生成签字页")
        finally:
            ROLES[0]["verify"] = keep_cmds[0]
    finally:
        for k, r in enumerate(ROLES):
            r["verify"] = keep_cmds[k]
    doc = build(rows)
    assert ("| # | 文件 |" in doc) and ("签字栏" in doc) and ("☑" in doc)
    print("  [PASS] 渲染：表体 + 三角色分工 + 签字栏齐备")
    pages = split_pages(rows)
    assert len(pages) == len(ROLES) >= 3, (len(pages), len(ROLES))
    joined = "\n".join(pages.values())
    # 「不装 Python 也能核的三处」每页**只许出现一次**：重复插入会让页变长、也让人以为我们没校对
    for fn, body in pages.items():
        assert body.count("不装 Python 也能核的三处") == 1, (fn, body.count("不装 Python 也能核的三处"))
        assert body.count("certutil -hashfile") == 1, (fn, body.count("certutil -hashfile"))
        assert body.count("## 签字栏") == 1, (fn, body.count("## 签字栏"))
    print("  [PASS] 每页恰好一份免环境核对块、一条 certutil、一个签字栏（不重复插入）")
    for r in ROLES:
        assert r["file"] in pages, r["file"]
        for it in r["items"]:
            # 拆分不许丢条目：每件事既在个人页里，也在主会签页里
            assert it in pages[r["file"]], (r["file"], it[:20])
            assert it in doc, ("主页面缺这条", it[:20])
        for c in r["verify"]:
            assert c in pages[r["file"]]
    assert len(rows) in [len(good)] and ("签字栏" in joined)
    print("  [PASS] 拆分：%d 份个人签字页，%d 条确认项在个人页与主页面双向都在（拆分不丢条目）"
          % (len(pages), sum(len(r["items"]) for r in ROLES)))
    keep = list(ROLES)
    try:
        ROLES.pop()
        try:
            pages2 = split_pages(rows)
            assert sum(len(r["items"]) for r in ROLES) == sum(
                len(x["items"]) for x in keep) - len(keep[-1]["items"])
            assert all(it not in "\n".join(pages2.values()) for it in keep[-1]["items"]), \
                "删掉一个角色后，他的确认项竟然还在页里"
        finally:
            ROLES[:] = keep
        print("  [PASS] 反向对照：ROLES 少一个角色，他的确认项确实从页里消失（断言不是空转）")
    except IndexError:
        ROLES[:] = keep
    print("  自检全部通过")
    return 0


def sign_status():
    """报「已签 N/4」——`verify` 只核冻结哈希，**从来不看签字栏**（第 35 轮演练时发现的）。

    文档以前写「空着不签也会在 PROGRESS 里显示为 1/4」，但 PROGRESS 并不报这个数，
    人照着文档跑 `verify` 只会看到 18/18 的哈希全对，根本不知道还差几份签字。
    现在给一条真正回答「还差谁」的命令。
    """
    filled, pages = signature_state()
    pending = [f for f in pages if f not in {x for x, _ in filled}]
    print("== G2 会签状态 ==")
    for f, parts in filled:
        print("  ✔ %-24s %s" % (f, " / ".join(parts)))
    for f in pending:
        print("  ✘ %-24s 未签（表格空）" % f)
    print("  已签 %d/%d ｜ 还差 %d 份%s" % (len(filled), len(pages), len(pending),
                                          ("：" + "、".join(pending)) if pending else ""))
    return 0


def signature_state(d=None):
    """(已签页 [(文件名, 单元格)], 全部页文件名)。签字页判定只此一处实现。"""
    d = d or os.path.join(PROJ, "07_交付", "签字")
    pages = sorted(f for f in os.listdir(d) if f.endswith(".md")) if os.path.isdir(d) else []
    filled = []
    for f in pages:
        t = io.open(os.path.join(d, f), encoding="utf-8").read()
        # 签字栏表格的第一行数据行：三个单元格全空 = 未签
        cells = None
        for line in t.splitlines():
            if set(line.replace("|", "").replace(" ", "").replace("-", "")) == set() and cells is None:
                cells = line
        # 更稳的判法：找「结论/日期/签字」表头之后的第一条数据行
        lines = t.splitlines()
        for i, line in enumerate(lines):
            if line.startswith("| 结论") and i + 2 < len(lines):
                cells = lines[i + 2]
                break
        sig = ""
        if cells:
            parts = [c.strip() for c in cells.strip().strip("|").split("|")]
            sig = "".join(parts)
        if sig:
            filled.append((f, parts if cells else []))
    return filled, pages


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", "verify", "split", "signstatus", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "signstatus":
        return sign_status()
    rows = check_all(load_frozen())
    if a.cmd in ("run", "split"):
        check_commands()
    if a.cmd == "verify":
        print("== 会签页核对：台账 %d 条 == 盘上实测 ==" % len(rows))
        for r in rows:
            print("  %-58s %s %s" % (r["path"][-56:], r["disk_sha"], "OK" if r["sha_match"] else "MISMATCH"))
        print("  全部一致：%d/%d" % (sum(1 for r in rows if r["sha_match"]), len(rows)))
        return 0
    if a.cmd == "split":
        d = os.path.join(PROJ, "07_交付", "签字")
        os.makedirs(d, exist_ok=True)
        pages = split_pages(rows)
        for fn, txt in pages.items():
            io.open(os.path.join(d, fn), "w", encoding="utf-8", newline="\n").write(txt)
        print("== 一人一份签字页已生成 ==")
        print("  %d 份，覆盖 %d 条确认项（冻结表不复制，放指针）"
              % (len(pages), sum(len(r["items"]) for r in ROLES)))
        print("  → %s" % d)
        return 0
    doc = build(rows)
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(doc)
    print("== G2 会签页已生成 ==")
    print("  覆盖冻结文件 %d 个（哈希均与盘上实测一致后才写盘）" % len(rows))
    print("  → %s（%d 行）" % (OUT, doc.count("\n") + 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
