# -*- coding: utf-8 -*-
"""源码打包器 + 交付完整性门：`07_交付/源码包.zip`。

起因（第 29 轮实测发现）：`07_交付/code/` 里只有 `MANIFEST.json` 和 `README.md` 两个文件——
**它是源码的清单，不是源码**。交付表那行一直写「进行中」，所以没构成虚报，但如果哪天有人
照着清单以为包里有代码，就是事故。这个脚本把代码本体装进包，并且**打开自己写的包再验一遍**：
包里没有 = 没交付；包里的字节和盘上不一致 = 交付了个假的。

包内不含数据集（体积与授权），但含 18 个冻结产物的哈希，收方可以核对自己那份。
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DATA = HERE
CODE = os.path.join(ROOT, "07_交付", "code")
def _find(cands):
    for c in cands:
        if os.path.exists(c):
            return c
    return cands[0]


# 仓库布局是 07_交付/code/MANIFEST.json；包内布局是脚本旁边直接放 MANIFEST.json。
# 两种都要认，否则收方解压后 selfcheck 会因为「找不到清单」而失败——那才是交付事故。
MANIFEST = _find([os.path.join(CODE, "MANIFEST.json"), os.path.join(HERE, "MANIFEST.json")])
SIGNOFF = _find([os.path.join(ROOT, "docs", "g2-signoff.md"), os.path.join(HERE, "g2-signoff.md")])
OUT = os.path.join(ROOT, "07_交付", "源码包.zip")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def env_lines():
    """运行环境现测现写，不手打版本号——手打的版本在别人机器上就是假信息。"""
    out = [f"* Python {sys.version.split()[0]}（打包机实测）"]
    for mod in ("torch", "transformers", "numpy", "PIL", "matplotlib", "docx"):
        try:
            if mod in ("PIL", "docx"):
                __import__(mod)
                v = "已安装"
            else:
                from importlib.metadata import version
                v = version(mod)
        except Exception:
            v = "未安装"
        out.append(f"* {mod}: {v}")
    return out




def payload():
    """(盘上路径, 包内路径) 清单。以 MANIFEST 为权威：清单承诺了什么，包里就必须有什么。"""
    if not os.path.exists(MANIFEST):
        raise AssertionError("缺 MANIFEST.json：先跑 build_code_manifest.py，不许凭记忆打包")
    man = json.load(io.open(MANIFEST, encoding="utf-8-sig"))
    files = man.get("files") or []
    if not files:
        raise AssertionError("MANIFEST 的 files 为空——空清单打包等于交付空气")
    # 包内布局**照抄仓库布局**，不自造 code/：脚本都按「上两级 = 仓库根」算路径，
    # 换成一层 code/ 之后 ROOT 会指到临时目录的父目录，台账与日志全部找不到（第 29 轮实测踩过）。
    ARC = "05_代码与实验/data"
    pl = [(os.path.join(DATA, f["file"]), f"{ARC}/{f['file']}") for f in files]
    led_path = os.path.join(DATA, "results", "results.json")
    pl.append((led_path, f"{ARC}/results/results.json"))
    # 台账里每个数字都写了 log 指向日志。收方拿到台账却拿不到日志，就等于
    # 交付了一句没法核对的承诺——包内跑 `ledger_add.py verify` 会整表红。
    # 所以：凡是被台账引用的日志文件必须进包（不整目录打包，只打包被引用的）。
    led = json.load(io.open(led_path, encoding="utf-8-sig"))
    logs = sorted({r.get("log", "") for r in led["rows"] if r.get("log")})
    for lg in logs:
        p = os.path.normpath(os.path.join(ROOT, lg.replace("/", os.sep)))
        if not os.path.exists(p):
            raise AssertionError(f"台账引用了不存在的日志：{lg}（先补日志或改账，再打包）")
        pl.append((p, lg.replace("\\", "/")))
    for extra in ("MANIFEST.json", "README.md"):
        p = _find([os.path.join(CODE, extra), os.path.join(HERE, extra)])
        if os.path.exists(p):
            pl.append((p, f"07_交付/code/{extra}"))
    # 运行说明承诺了「包内有冻结产物哈希可核」，那它就必须在包里——
    # 说明文件指向一个不存在的文件，等于在包里再写一份空头承诺。
    if os.path.exists(SIGNOFF):
        pl.append((SIGNOFF, "docs/g2-signoff.md"))
    else:
        raise AssertionError(f"运行说明会引用 {SIGNOFF}，但它不存在：先跑 render_g2_signoff.py")
    # **打包合同**：文档命令审计的 TARGETS + 全部交付 md + 论文正文与图，必须全部进包。
    # 审计在收方那边坚持「名单里的文件必须都在」，那这些文件就必须进包——共用一份名单，
    # 不会出现「我加了道门、门在收方那边过不去」。第 33 轮实测：漏发论文与几份 docs 时，
    # 包内 selfcheck 红 10 件、run_gate --strict 红 4 步。
    import audit_doc_commands as _adc
    already = {arc for _, arc in pl}
    # 答辩页进包：`audit_deck_numbers.py` 核的就是它，页不在包里那条命令在收方那儿必然红
    # （第 36 轮实测：冷启动 7/8，唯一红的就是它）。
    _deck = [p for p in ("07_交付/答辩_数据侧.pptx",)
             if os.path.exists(os.path.join(ROOT, "07_交付", "答辩_数据侧.pptx"))]
    wanted = list(_adc.TARGETS) + _deck + sorted(
        f"07_交付/{fn}" for fn in os.listdir(os.path.join(ROOT, "07_交付"))
        if fn.endswith(".md")) + ["paper/main.md"] + sorted(
        # 签字页整目录进包：写死 01/02/03 会把后补的人漏在包外（第 14 轮实测：04_B 就没在包里，
        # 而「收方要据以签字的文件」不在包内，等于让第 4 个人签一份没发给他的页）
        f"07_交付/签字/{fn}" for fn in os.listdir(os.path.join(ROOT, "07_交付", "签字"))
        if fn.endswith(".md")) + sorted(
        # B13 复核包必须进包：收方（C）要照着这五件东西**动手**（盲判页、答案 key、
        # 复核指南、预注册阈值、预写结论）。教义「交付包里收方要据以行动的文件必须在
        # 完整性清单内」——不打包就等于让收方拿着一份没有工具的说明书。
        f"07_交付/B13复核/{fn}"
        for fn in os.listdir(os.path.join(ROOT, "07_交付", "B13复核"))
        if os.path.isfile(os.path.join(ROOT, "07_交付", "B13复核", fn))) + sorted(
        # 盲判页的图在子目录 images/ 里：只列目录下第一层会把它们全漏掉（第 15 轮实测包 416 KB、
        # 一张图都没有——页面在包里，图没在，收方打开就是 60 个裂图）
        f"07_交付/B13复核/images/{fn}"
        for fn in (os.listdir(os.path.join(ROOT, "07_交付", "B13复核", "images"))
                   if os.path.isdir(os.path.join(ROOT, "07_交付", "B13复核", "images")) else [])
        if os.path.isfile(os.path.join(ROOT, "07_交付", "B13复核", "images", fn)))
    # 注意：`wanted` 的消费循环挪到**所有追加之后**（第 22 轮实测：循环写在这里，
    # 后面 `wanted +=` 的东西根本没人读——docs/review.md、trace.md、splits 全没进包，
    # 而打包脚本自己还报「完整性 1.0000」，因为它核的是 pl 与清单是否一致，不是「该在的都在」）。
    # 论文正文引用的图在 results/ 不在 paper/（第 33 轮解压才发现 build_report_full_docx
    # 在收方那边报「图缺文件」）；清单辅助件与带计数声明的记录类文档也必须进包，
    # 否则收方跑 audit_doc_consistency 会因为语料太少而触发它自己的非空转门。
    wanted += [f"05_代码与实验/data/results/{fn}" for fn in
               sorted(os.listdir(os.path.join(DATA, "results"))) if fn.lower().endswith(".png")]
    wanted += ["05_代码与实验/data/code_helpers.json", "PROGRESS.md", "docs/trace.md",
               "docs/review.md", "docs/instrument-log.md", "docs/fkd-visual-audit.md"]
    # 第 22 轮实测：把包解到空目录后，报告 §七 那五条命令有 4 条红（selfcheck 9 件仪器失败）——
    # 因为包里**只有脚本，没有脚本要读的输入**：splits/*.csv（冻结划分）、results/*.png（论文图）、
    # results/paper_numbers.md、fcot/*.jsonl、fkd/*.jsonl 全都没进包，trace.md 也不在。
    # 于是「交出去能复现」只是在我这棵工作树上成立。规则改成：**data/ 整个目录进包**（脚本 + 它的输入），
    # 只排掉缓存与临时物；数据集（几十 GB 的原图）不在 data/ 下，不会误打进来。
    skip_dir = {"__pycache__", ".pytest_cache", ".ipynb_checkpoints"}
    skip_ext = {".pyc", ".pyo", ".tmp", ".log.gz"}
    for base_, dirs_, fnames_ in os.walk(DATA):
        dirs_[:] = [d for d in dirs_ if d not in skip_dir]
        for fn_ in fnames_:
            if os.path.splitext(fn_)[1].lower() in skip_ext:
                continue
            full_ = os.path.join(base_, fn_)
            rel_ = os.path.relpath(full_, ROOT).replace(os.sep, "/")
            pl.append((full_, rel_))
    # 第 22 轮实测之二：`docs/trace.md` 登记了 `_agent/runs/**` 下的日志，而那些日志没进包 →
    # 收方跑 `make_trace.py --verify` 直接报「文件消失（trace.md 有、磁盘无）」。
    # trace 是「每个数字的出处」清单，出处不在包里，等于清单作废。日志很小（96 个 .log），全带。
    agent_root = os.path.join(ROOT, "_agent")
    skip_dir.add("__pycache__")
    # 第 73 轮：解压副本 / 打包副本绝不能被走进去（否则包会把包自己装进来）
    skip_dir.update({"unpack", "pkgcheck", "dsh-pkgcheck"})
    skip_ext = set(skip_ext) | {".zip"}
    for base_, dirs_, fnames_ in os.walk(agent_root):
        dirs_[:] = [d for d in dirs_ if d not in skip_dir]
        for fn_ in fnames_:
            # 原来只带 .log/.csv/.json，结果 trace 登记的 `_agent/**/code_sha.txt` 又漏了（第 22 轮第三次漏）。
            # 规则改成「除缓存外全带」——同一类错不该按扩展名一个个补。
            if os.path.splitext(fn_)[1].lower() in skip_ext:
                continue
            # 第 73 轮：`_agent` 下的 .py 是**一次性补丁脚本**，不是交付代码。
            # 实测包里 480 个 .py 有 396 个属于这一类，其中一个还带语法错，收方一 `py_compile` 就见红。
            # 台账 code_sha 只引用 `05_代码与实验/data/*.py`；`.log/.csv/.json`（数字的凭证）照旧全带。
            if os.path.splitext(fn_)[1].lower() == ".py":
                continue
            full_ = os.path.join(base_, fn_)
            rel_ = os.path.relpath(full_, ROOT).replace(os.sep, "/")
            pl.append((full_, rel_))
    # 第 22 轮实测之三：`docs/` 只带了 4 份，trace 登记了 `docs/literature.json` 等 → 包内 --verify 继续红。
    # docs/ 一共 27 个文件 247 KB，全带；它是「出处与判据」的语料，不是可选项。
    for base_, dirs_, fnames_ in os.walk(os.path.join(ROOT, "docs")):
        dirs_[:] = [d for d in dirs_ if d not in skip_dir]
        for fn_ in fnames_:
            if os.path.splitext(fn_)[1].lower() in skip_ext:
                continue
            full_ = os.path.join(base_, fn_)
            rel_ = os.path.relpath(full_, ROOT).replace(os.sep, "/")
            pl.append((full_, rel_))
    # 第 22 轮实测之四（收口）：trace 登记的顶层只有四层（_agent 101、05_代码与实验 90、docs 8、03_计划 1；另有 9 个
    # `../数据集/…` 外部指针随数据集走）。所以「整棵树进包」是过度打包，改成**按 trace 的顶层口径补齐**：
    # 只差 `03_计划/` 这一件，补上即闭环。教训是「别用更大的网去补一个洞」——整棵树进包会把数据集目录卷进来。
    for base_, dirs_, fnames_ in os.walk(os.path.join(ROOT, "03_计划")):
        dirs_[:] = [d for d in dirs_ if d not in skip_dir]
        for fn_ in fnames_:
            if os.path.splitext(fn_)[1].lower() in skip_ext:
                continue
            full_ = os.path.join(base_, fn_)
            rel_ = os.path.relpath(full_, ROOT).replace(os.sep, "/")
            pl.append((full_, rel_))
    # `wanted` 全齐之后再消费（位置见上面的注释：这里以前写在中间，后面的追加没人读）
    for rel in wanted:
        arc = rel.replace("\\", "/")
        if arc in already:
            continue
        p = os.path.normpath(os.path.join(ROOT, rel.replace("/", os.sep)))
        if not os.path.exists(p):
            raise AssertionError(f"打包合同里的文件不在盘上：{rel}（要么补文件，要么改合同，不许删门）")
        pl.append((p, arc))
    figdir = os.path.join(ROOT, "paper")
    for fn in sorted(os.listdir(figdir)) if os.path.isdir(figdir) else []:
        if fn.lower().endswith((".png", ".jpg", ".svg")):
            pl.append((os.path.join(figdir, fn), f"paper/{fn}"))
    # **包内路径必须唯一**（第 33 轮实测：TARGETS 与原有 extras 都指向 07_交付/README.md，
    # zip 里出现两条同名条目，解压只留最后一条、SHA256SUMS 与清单数就对不上）。
    # 同名同来源去重；同名不同来源直接拒绝——那说明两份文件在争一个交付位。
    seen, conflict = {}, []
    for p, arc in pl:
        if arc in seen:
            if os.path.normpath(seen[arc]) != os.path.normpath(p):
                conflict.append(f"{arc}: {seen[arc]} vs {p}")
        else:
            seen[arc] = p
    if conflict:
        raise AssertionError("同一包内路径来自两个不同文件，拒绝打包：" + "; ".join(conflict))
    pl = [(p, arc) for arc, p in seen.items()]
    for p, _ in pl:
        if not os.path.exists(p):
            raise AssertionError(f"清单里有但盘上没有：{p}（先补文件再打包）")
    return pl, files


def readme_text(n_code, n_rows, frozen_n):
    L = ["# 运行说明（数据侧代码包）\n",
         "> 本文件由 `build_code_package.py` 生成；版本号一行行现测，不是手打。\n",
         "## 环境", ""]
    L += env_lines()
    L += ["", "## 布局", "", "```",
          "05_代码与实验/data/        数据侧全部脚本（.py）+ results/results.json",
          "07_交付/code/MANIFEST.json  脚本清单：谁是仪器、自检命令、字节与哈希",
          "docs/g2-signoff.md          18 个冻结产物的字节数与 sha256",
          "_agent/runs/...             台账引用到的全部日志（数字的凭证）",
          "SHA256SUMS.txt   包内每个文件的 sha256", "```", "",
         "## 一条命令复验", "", "```powershell",
          "cd 05_代码与实验/data", "python ledger_add.py verify    # 包内保证可跑：台账自证（log 在、sha 合法、口径已声明）",
          "python selfcheck.py            # 全部仪器（件数见 MANIFEST.json）——**仓库级检查**，见下方边界",
          "python audit_doc_commands.py run   # 包内承诺 2/3：文档里每条命令都真被核对过（解压实测 exit=0）",
          "python audit_doc_consistency.py run  # 包内承诺 3/3：文档计数声明 vs 盘上事实（解压实测 exit=0）",
          "# 下面两条是仓库级检查，包内必然报缺失，不是包的缺陷：",
          "#   python run_gate.py --strict    # 需要冻结数据集与全部 docs/07_交付 状态",
          "#   python make_trace.py --verify  # 需要数据集与全部文件在位",
          "```", "",
          "**包内验收面（本轮收缩，只承诺跑过的）**：上面 3 条命令 + `SHA256SUMS.txt` 逐字节核对。\n",
          "**包内跑 `selfcheck.py` 的诚实预期**：仍可能有仪器失败，原因只能是两类——"
           "没随包发布的冻结资产（数据集 / 特征 / 权重 / 18 个冻结产物），或文档语料只是仓库子集。"
           "第 33 轮实测：包 112 文件、解压后上面 3 条承诺命令全绿，selfcheck 的失败里没有一条是「数值不一致」。\n",
          "判断包好不好，用 `SHA256SUMS.txt` 逐条核；不要用「selfcheck 全绿」判断包，那判断的是仓库。", "",
         "## 包里没有的东西（必须说清楚）", "",
         f"- **数据集与 18 个冻结产物**不随包发布（体积与使用授权）。它们的字节数与 sha256 见 "
         "`code/MANIFEST.json` 与包内 `g2-signoff` 快照；收方拿到数据后应逐字节核对，"
         "不一致就不要跑我们的仪器——数字对不上时先怀疑数据版本。",
         "- 模型权重与训练侧代码在 A 侧；检索重排在 B 侧；评测与写作为 C 侧。",
         "",
         f"包内脚本 {n_code} 个 .py；台账 {n_rows} 行；冻结产物 {frozen_n} 个（只含哈希）。"]
    return "\n".join(L) + "\n"


def build(out_path=None, drop=None, tamper=None):
    out_path = out_path or OUT
    pl, man_files = payload()
    if drop:
        pl = [x for x in pl if not x[1].endswith(drop)]
    led = json.load(io.open(os.path.join(DATA, "results", "results.json"), encoding="utf-8-sig"))
    rows, frozen = len(led["rows"]), len(led.get("frozen", []))
    sums = []
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in pl:
            data = open(src, "rb").read()
            if tamper and arc.endswith(tamper):
                data = data[:-1] + bytes([(data[-1] + 1) % 256])
            z.writestr(arc, data)
            sums.append((hashlib.sha256(data).hexdigest(), arc))
        # 运行说明也必须进哈希清单：收方是**照着它**跑复验的，一个没有哈希的说明书
        # 就是包里唯一可以被改动而无人能查的文件（只有 SHA256SUMS.txt 自身允许自指除外）。
        rd = readme_text(len(man_files), rows, frozen).encode("utf-8")
        z.writestr("运行说明.md", rd)
        sums.append((hashlib.sha256(rd).hexdigest(), "运行说明.md"))
        z.writestr("SHA256SUMS.txt", "\n".join(f"{h}  {a}" for h, a in sums).encode("utf-8"))
    return out_path, {"n_code": len(man_files), "n_rows": rows, "n_frozen": frozen}


def verify(zip_path):
    """打开自己写的包核三件事：清单承诺的都在、字节与盘上一致、SHA256SUMS 与内容相符。"""
    pl, man_files = payload()
    want = {arc: src for src, arc in pl}
    bad, missing, checked = [], [], 0
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        have_sums = {}
        if "SHA256SUMS.txt" not in names:
            raise AssertionError("包里没有 SHA256SUMS.txt：收方无法核对，这个包不合格")
        for line in z.read("SHA256SUMS.txt").decode("utf-8").splitlines():
            h, _, a = line.partition("  ")
            have_sums[a] = h
        for arc, src in want.items():
            if arc not in names:
                missing.append(arc)
                continue
            data = z.read(arc)
            checked += 1
            disk = open(src, "rb").read()
            if hashlib.sha256(data).hexdigest() != have_sums.get(arc):
                bad.append(f"{arc}：与 SHA256SUMS 不符")
            if data != disk:
                bad.append(f"{arc}：与盘上字节不一致")
        for arc in names - {"SHA256SUMS.txt", "运行说明.md"}:
            if arc not in have_sums:
                bad.append(f"{arc}：包里有但校验和里没有")
    total = len(want)
    return {"checked": checked, "total": total, "missing": missing, "bad": bad,
            "rate": (total - len(missing) - len(bad)) / float(total) if total else 0.0,
            "n_code": len(man_files)}


def render_sums_note(v):
    return (f"包内清单承诺 {v['total']} 个文件，逐字节核对通过 {v['checked'] - len(v['bad'])} 个，"
            f"完整性 {v['rate']:.4f}")


def selftest():
    import tempfile
    print("== build_code_package 自检 ==")
    tmp = os.path.join(tempfile.gettempdir(), "_pkg_probe.zip")
    p, info = build(tmp)
    v = verify(p)
    assert not v["missing"] and not v["bad"] and v["rate"] == 1.0, v
    print(f"  [PASS] 正对照：{render_sums_note(v)}（清单承诺 {v['n_code']} 个 .py）")
    with zipfile.ZipFile(p) as z:
        assert "运行说明.md" in z.namelist()
        txt = z.read("运行说明.md").decode("utf-8")
        assert "Python" in txt and "run_gate.py --strict" in txt
    print("  [PASS] 正对照：包内有运行说明，且版本号是现测的（不是模板占位）")
    p2 = os.path.join(tempfile.gettempdir(), "_pkg_probe_drop.zip")
    build(p2, drop="selfcheck.py")
    v2 = verify(p2)
    assert v2["missing"], "少打包一个 selfcheck.py 竟然没被抓到"
    print(f"  [PASS] 反向对照：包里少一个脚本 → 点名 {v2['missing'][:1]}")
    p3 = os.path.join(tempfile.gettempdir(), "_pkg_probe_tamper.zip")
    build(p3, tamper="ledger_add.py")
    v3 = verify(p3)
    assert v3["bad"], "改了包内一个字节竟然没被抓到"
    print(f"  [PASS] 反向对照：包内字节被改 → 判定不一致 {v3['bad'][:1]}")
    keep = MANIFEST
    try:
        globals()["MANIFEST"] = os.path.join(tempfile.gettempdir(), "_nope.json")
        payload()
        raise SystemExit("缺 MANIFEST 却没拒绝")
    except AssertionError as e:
        assert "MANIFEST" in str(e), e
        print("  [PASS] 反向对照：没有清单就拒绝打包（不凭记忆列文件）")
    finally:
        globals()["MANIFEST"] = keep
    for f in (tmp, p2, p3):
        os.remove(f)
    print("  自检全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    _, info = build()
    v = verify(OUT)
    if v["missing"] or v["bad"] or v["rate"] < 1.0:
        raise AssertionError(f"拒绝交付：{v['missing'][:4]} {v['bad'][:4]}")
    size = os.path.getsize(OUT) / 1024.0
    print("== 源码包已生成 ==")
    print(f"  {render_sums_note(v)}｜.py {v['n_code']} 个｜台账 {info['n_rows']} 行｜冻结 {info['n_frozen']} 个（仅哈希）")
    print(f"  体积 {size:,.1f} KB")
    print(f"  → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
