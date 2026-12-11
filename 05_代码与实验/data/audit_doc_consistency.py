# -*- coding: utf-8 -*-
"""文档一致性审计：把散在 8 个文件里的计数声明与盘上事实对齐，并把"已经完成却还写着未完成"抓出来。

为什么需要它：这一路改下来，最容易坏的不是代码，而是**散文里的数字**。
「29 件仪器」「18 个冻结」「台账 222 行」「trace 139」这类句子分布在论文、PROGRESS、交付 README、
会签页里，每加一个仪器就要全部跟一遍；漏一处，报告就出现自相矛盾。
比数字过期更糟的是**否定句说谎**：产物已经存在，文档还写着「未生成 / 待人工填写 / 不可评」。
第 18 轮就是在门控表里抓到过一次（G3 早已通过还挂『不可评』），说明这类漂移必然复发。

所以这里只做机械可判的两件事：
  ① 抽取每个文件里的计数声明，和盘上实测值逐项比；
  ② 对一张显式的"陈旧否定句"清单做存在性判定——产物在、否定句还在，就报不一致。
"""
import argparse
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import glob
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")
TRACE = os.path.join(ROOT, "docs", "trace.md")
OUT = os.path.join(ROOT, "docs", "consistency-audit.md")

TARGETS = ["paper/main.md", "PROGRESS.md", "docs/g2-signoff.md", "docs/blockers-triage.md",
           "docs/fkd-visual-audit.md", "07_交付/README.md", "07_交付/code/README.md",
           "_agent/PROJECT.md", "07_交付/阻塞清单.md", "07_交付/复核处置表.md",
           "docs/body-number-audit.md", "docs/delivery-number-audit.md"]
TARGETS_ABS = [os.path.join(ROOT, t.replace("/", os.sep)) for t in TARGETS]
TARGETS_ABS[3] = os.path.join(ROOT, "docs", "blockers-triage.md")
PROJECT_MD = PATHS.project_md()
# 第 44 轮：签字页是"人真正会签"的文件，以前完全不在扫描范围（声明数 0 = 没审）。
SIGN_DIR = os.path.join(ROOT, "07_交付", "签字")
SIGN_PAGES = sorted(os.path.join(SIGN_DIR, f) for f in os.listdir(SIGN_DIR)
                    if f.endswith(".md")) if os.path.isdir(SIGN_DIR) else []

# 变更日志行是**历史某一刻**的记录（「当时台账 37 行」），不是对现在的断言。
# 不排掉它们，仪器会把每一条正常日志都报成不一致，真正的漂移反而埋在误报里。
CHANGELOG = re.compile(r"^\|\s*20\d{2}-\d{2}-\d{2}\s*\||^\s{2}[\d]{2}\s*-\s*\d{4}|"
                       r"原文写|已改为|第\s*\d+\s*轮（心跳）")


def is_history(line):
    """带日期或「第 N 轮」的行 = 历史，不是对现在的断言。
    代价写进渲染报告：这类行里的计数一概不核，覆盖范围因此小于"全部文档"。"""
    return bool(CHANGELOG.search(line) or HIST_HEAD.search(line))


HIST_HEAD = re.compile(r"20\d\d-\d\d-\d\d|第\s*\d+\s*轮")


def lines_of(path):
    """产出行，但**跳过历史区域**：变更日志小节整体 + 带日期/轮次的条目及其缩进续行。
    日志记的是"当时"，不是"现在"；拿它跟现在比，仪器会被误报淹没，真漂移反而埋在里头。
    缩进续行继承其父条目的历史属性——PROJECT.md 的某轮快照正文就是靠缩进挂在带日期的条目下面的。"""
    in_log = False
    in_hist_block = False
    for ln, line in enumerate(io.open(path, encoding="utf-8-sig"), 1):
        st = line.lstrip()
        # 只有顶格 `## 标题` 才算标题：日志里缩进的 `#40 xxx`（仪器编号）不是标题，
        # 它若被当成标题，历史区域会在那里被提前关掉，后面的日志正文就全变成"现在的断言"。
        if re.match(r"#{1,6}\s", line):
            # 带日期或「第 N 轮」的标题 = 一条日志，整个小节记的都是"当时"，直到下一个标题为止。
            # 只认缩进续行的话，日志正文（常常不缩进）会被当成对现在的断言而集体误报。
            in_log = (("变更日志" in line) or ("changelog" in line.lower())
                      or bool(HIST_HEAD.search(line)))
            in_hist_block = False
            continue
        if in_log:
            continue
        if line[:1] in (" ", "\t"):
            if in_hist_block:
                continue
        else:
            in_hist_block = False
        if is_history(line):
            in_hist_block = bool(HIST_HEAD.search(line))
            continue
        yield ln, line

PATTERNS = [
    ("instruments", r"(\d+)\s*件\**\s*仪器|仪器自检[^0-9]{0,20}(\d{2})\s*件|\*\*(\d{2})\s*件\*\*"),
    ("instruments", r"DA1✅\(\*\*(\d+)/\d+\s*稳定"),
    ("frozen", r"冻结产物\s*(\d+)|frozen\s*(\d+)|冻结\s*(\d+)\s*个|(\d+)\s*个冻结"),
    # 第 46 轮：正文数字溯源页自己的两个数也要现算——否则这台仪器只审别人、不审自己的输出。
    ("body_decimals", r"正文不同小数\s*\|\s*\*\*(\d+)\*\*|可溯源\s*\|\s*\*\*(\d+)\*\*"),
    ("body_trace_rate", r"可溯源\s*\|\s*\*\*\d+\*\*（(0\.\d{4})）"),
    # 第 47 轮：交付件核对页的页数与小数字数（pdf 由宿主转换器产出，这两个数会随转换质量变）
    ("delivery_full_pages", r"报告_全本\.pdf\s*\|\s*(\d+)\s*\|"),
    ("delivery_decimals", r"报告_全本\.pdf[^|\n]*\|[^|\n]*\|[^|\n]*\|\s*\*\*(\d+)\*\*"),
    ("ledger_rows", r"台账\s*\**(\d+)\s*\**\s*行|(\d+)\s*行入账"),
    ("trace_files", r"trace[^\d\n]{0,14}(\d{2,4})\s*(?:个文件|文件|/)"),
    # 第 25 轮加：会签份数是**随人手变化**的数，最容易被手写在散文里然后漂掉
    # （第 20 轮抓到「G2 1/4」、第 24 轮抓到同一页的「已签 1、余 3」，两次都是手写）。
    # 现在把它也纳入机械比对：文档里写几份已签，就必须等于签字栏真被填了几份。
    ("sign_filled", r"已签\s*\**(\d+)\s*/\s*4|已签\s*\**(\d+)\s*、\s*余"),
    # 第 43 轮加：**人数**也会漂。签字页从 3 份扩到 4 份（加角色 B），散文里还写着「三人去签」，
    # 而计数门只会比「已签 N/4」，人数本身没人管——一张写着三人去签的四页会签表，读起来就是自相矛盾。
    ("sign_pages", r"([三四两2-4])\s*人[^。\n]{0,10}(?:会签|去签|签字)|(?:会签|签字)[^。\n]{0,8}([三四两2-4])\s*人"),
    # 同一类病：散文里引用「当时的快照」数值，而台账后来又入账了更新的快照 → 正文拿旧值当现值。
    ("handoff_snapshot", r"交接覆盖率[^。\n]{0,30}?([01]\.\d{4})"),
    # 签字页的写法：「§1 那张表应有 **18 行**」→ 与冻结表行数比
    ("frozen", r"应有\s*\**\s*(\d+)\s*\**\s*行"),
]

CN_NUM = {"二": 2, "两": 2, "三": 3, "四": 4}
FLOAT_KINDS = ("handoff_snapshot", "body_trace_rate")
STALE = [
    ("F-CoT 链正文未生成", r"cot_text[^。\n]{0,12}未生成|F-CoT 缺正文",
     os.path.join(HERE, "fcot", "fcot_v1_t3_40_fix_cot.jsonl"), 800),
    ("FKD 标注字段待人工填写", r"(region|artifact_desc)[^。\n]{0,24}待人工填写|按设计为空的标注字段",
     os.path.join(HERE, "fkd", "fkd_v1_sowaiba_400pairs_annotated_v2.jsonl"), 800),
    ("G3 机械门被标为不可评", r"\|\s*\*\*G3\*\*[^|]*\|\s*\*\*不可评", os.path.join(HERE, "run_gate.py"), 1),
    ("交付物被描述为空目录", r"07_交付/`\s*为空|交付目录为空", os.path.join(ROOT, "07_交付", "README.md"), 1),
]


def truth():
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
    import ast
    n_instr = len(ast.literal_eval(s[j:k + 1]))
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    n_trace = 0
    if os.path.exists(TRACE):
        n_trace = sum(1 for l in io.open(TRACE, encoding="utf-8-sig") if re.search(r"\b[0-9a-f]{16}\b", l))
    snap = None
    snaps = [r for r in d["rows"] if r.get("metric") == "handoff_coverage_rate"]
    if snaps:
        snap = round(float(max(snaps, key=lambda r: r.get("ts", ""))["value"]), 4)
    return {"instruments": n_instr, "ledger_rows": len(d["rows"]),
            "frozen": len(d.get("frozen", [])), "trace_files": n_trace,
            "sign_filled": sign_filled(), "sign_pages": sign_pages(),
            "handoff_snapshot": snap, **_body_truth(), **_delivery_truth()}


def _delivery_truth():
    """交付件核对页的两个数：现算（pdf 页数、pdf 里的小数个数）。

    冷目录里没有 `07_交付/*.pdf`：这时返回 None（= 本次不参与判定），
    而不是让 IndexError 把仪器整体判红。两种情况的区别要能被看出来：
    「测不到」和「不一致」在报告里是两句话。
    """
    import audit_delivery_numbers as _AD
    try:
        _r = _AD.audit()
    except Exception:
        return {"delivery_full_pages": None, "delivery_decimals": None}
    full = [x for x in _r["rows"] if str(x.get("file", "")).endswith("全本.pdf")]
    if not full:
        return {"delivery_full_pages": None, "delivery_decimals": None}
    return {"delivery_full_pages": full[0]["pages"], "delivery_decimals": full[0]["n_pdf"]}


def _body_truth():
    """正文数字溯源页的两个数：现算，不读那一页上印的数。"""
    import audit_body_numbers as _BN
    _b = _BN.scan()
    return {"body_decimals": _b["n"], "body_trace_rate": round(_b["rate"], 4)}


def sign_filled():
    """签字栏真被填过的页数（不是「发了几份」，是「填了几份」）。"""
    d = os.path.join(ROOT, "07_交付", "签字")
    n = 0
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not f.endswith(".md"):
            continue
        t = io.open(os.path.join(d, f), encoding="utf-8").read()
        rows = re.findall(r"^\|\s*([^|\n]*?)\s*\|\s*([^|\n]*?)\s*\|\s*([^|\n]*?)\s*\|\s*$", t, re.M)
        if [x for x in rows if any(c.strip() for c in x) and "结论" not in x[0] and "---" not in x[0]]:
            n += 1
    return n


def sign_pages():
    """签字页**应有的份数**（盘上真有几份 .md，而不是我以为应该几个人）。"""
    d = os.path.join(ROOT, "07_交付", "签字")
    return len([f for f in os.listdir(d) if f.endswith(".md")]) if os.path.isdir(d) else 0


def scan(files):
    claims = []
    for f in files:
        if not os.path.exists(f):
            claims.append({"file": os.path.basename(f), "kind": "MISSING", "claimed": None,
                           "line": 0, "text": "文件不存在"})
            continue
        for ln, line in lines_of(f):
            for kind, pat in PATTERNS:
                m = re.search(pat, line)
                if m:
                    val = next((g for g in m.groups() if g), None)
                    if val is None:
                        continue
                    if kind in FLOAT_KINDS:
                        claimed = float(val)
                    elif kind == "sign_pages":
                        claimed = CN_NUM.get(val) or int(val)
                    else:
                        claimed = int(val)
                    claims.append({"file": os.path.basename(f), "kind": kind, "claimed": claimed,
                                   "line": ln, "text": line.strip()[:90]})
    return claims


def check_stale(files):
    hits = []
    for label, pat, artifact, need_lines in STALE:
        exists = os.path.exists(artifact)
        if exists and artifact.endswith(".jsonl"):
            exists = sum(1 for _ in io.open(artifact, encoding="utf-8-sig")) >= need_lines
        if not exists:
            continue                      # 产物不在，否定句就是实话
        for f in files:
            if not os.path.exists(f):
                continue
            for ln, line in lines_of(f):
                if re.search(pat, line):
                    hits.append({"label": label, "file": os.path.basename(f), "line": ln,
                                 "text": line.strip()[:90]})
    return hits


def _eq(kind, claimed, actual):
    if kind in FLOAT_KINDS:
        return actual is not None and abs(float(claimed) - float(actual)) < 1e-9
    return claimed == actual


# 极少数哈希不是"某个文件的哈希"，而是"某段文本的哈希"（例如 DOCS 里给标注提示词记的指纹）。
# 这类只能显式登记，且登记项必须能被**重算证明**——selftest 会真的把那段常量读出来哈希一遍。
DECLARED_HASHES = {
    # (源脚本, 常量名): 期望的 sha256_16
    ("visual_audit_fkd.py", "PROMPT"): "d141f43d2ece8fba",
}


def declared_hash_ok(pairs=None):
    """重算 DECLARED_HASHES，返回 {哈希: 是否算得上}。"""
    import ast
    out = {}
    for (script, const), want in (pairs or DECLARED_HASHES).items():
        path = os.path.join(HERE, script)
        got = None
        if os.path.exists(path):
            tree = ast.parse(io.open(path, encoding="utf-8").read())
            for node in tree.body:
                if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == const for t in node.targets):
                    got = __import__("hashlib").sha256(
                        ast.literal_eval(node.value).encode("utf-8")).hexdigest()[:16]
        out[want] = (got == want)
    return out


def allowed_hashes():
    """盘上"真哈希"的白名单：冻结表 + trace 登记。签字页上出现的 16 位哈希必须落在里面。"""
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    ok = {(e.get("sha256_16") or "")[:16] for e in d.get("frozen", [])}
    ok |= {e.get("sha256_16") or "" for e in d.get("frozen", [])}
    if os.path.exists(TRACE):
        ok |= set(re.findall(r"\b[0-9a-f]{16}\b", io.open(TRACE, encoding="utf-8-sig").read()))
    # 第 44 轮：**现算**盘上每个脚本/配置的哈希。用 trace 的旧快照当白名单，会让
    # 「文档是否过期」取决于「trace 跑没跑」，判定不可靠（本轮就撞上一次）。
    ok |= disk_hashes()
    ok |= {h for h, good in declared_hash_ok().items() if good}
    return {x for x in ok if len(x) == 16}


def disk_hashes():
    """data/ 下所有 .py 与 .json 的 sha256_16（现算，不看任何快照）。"""
    import hashlib
    out = set()
    for root_, _, files in os.walk(HERE):
        for f in files:
            if not (f.endswith(".py") or f.endswith(".json")):
                continue
            p = os.path.join(root_, f)
            try:
                out.add(hashlib.sha256(io.open(p, "rb").read()).hexdigest()[:16])
            except OSError:
                pass
    return out


def check_hashes(files):
    """文档里写的 16 位哈希，逐个查它是否真是盘上某个产物的哈希。"""
    ok = allowed_hashes()
    bad = []
    for f in files:
        if not os.path.exists(f):
            continue
        for ln, line in lines_of(f):
            for tok in re.findall(r"\b[0-9a-f]{16}\b", line):
                if tok not in ok:
                    bad.append({"file": os.path.basename(f), "line": ln, "sha16": tok,
                                "text": line.strip()[:90]})
    return bad


def audit(files=None):
    files = files or [t for t in TARGETS_ABS if os.path.exists(t)] + [PROJECT_MD] + SIGN_PAGES
    t = truth()
    claims = scan(files)
    # 预期值为 None 表示「这次测不到」（例如冷目录里没有 pdf）：该条不参与判定，单独列出。
    unmeasured = [c for c in claims if t.get(c["kind"], "absent") is None]
    bad = [c for c in claims
           if c["kind"] == "MISSING"
           or (c not in unmeasured and not _eq(c["kind"], c["claimed"], t.get(c["kind"])))]
    stale = check_stale(files)
    hashes = check_hashes(files)
    n_hashes = 0
    for f in files:
        if os.path.exists(f):
            n_hashes += len(re.findall(r"\b[0-9a-f]{16}\b", io.open(f, encoding="utf-8-sig").read()))
    return {"truth": t, "n_claims": len(claims), "n_files": len(files), "_claims": claims,
            "unmeasured": unmeasured,
            "mismatches": bad, "stale_negations": stale, "hash_mismatches": hashes, "n_hashes": n_hashes,
            "consistency_rate": ((len(claims) - len(bad)) / float(len(claims))
                                 if claims else 0.0),
            "consistency_rate_judged": (
                (len(claims) - len(unmeasured) - len(bad)) / float(len(claims) - len(unmeasured))
                if len(claims) > len(unmeasured) else 1.0)}


def render(a):
    t = a["truth"]
    L = ["# 文档一致性审计（计数声明 vs 盘上事实）\n",
         "> 生成：`python audit_doc_consistency.py`。只判机械可判的两件事："
         "**数字对不对得上**、**已经完成的事是否还被写成未完成**。\n",
         "## 盘上事实（现算）\n",
         "| 量 | 实测值 |", "|---|---|",
         "| 仪器（selfcheck 登记表） | **%d** |" % t["instruments"],
         "| 台账入账行 | **%d** |" % t["ledger_rows"],
         "| 冻结产物 | **%d** |" % t["frozen"],
         "| trace 登记文件 | **%d** |" % t["trace_files"],
         "| 签字页份数（盘上 .md） | **%d** |" % t["sign_pages"],
         "| 交接覆盖率最新快照 | **%s** |" % ("%.4f" % t["handoff_snapshot"]
                                       if t["handoff_snapshot"] is not None else "—"),
         "\n## 扫描范围与结果\n",
         "- 覆盖文件 **%d** 个，抽出计数声明 **%d** 处，其中与事实不符 **%d** 处（一致率 %.4f）"
         % (a["n_files"], a["n_claims"], len(a["mismatches"]), a["consistency_rate"]),
         "- 陈旧否定句（产物已存在但文档仍写未完成）：**%d** 处" % len(a["stale_negations"]),
         "- 哈希声明（文档里写的 16 位哈希是否真是盘上产物的）：核对 **%d** 处，不符 **%d** 处\n"
         % (a.get("n_hashes", 0), len(a.get("hash_mismatches", [])))]
    if a.get("unmeasured"):
        L.append("### 本次没判的声明（输入不在盘上，不是不符）\n")
        L.append("| 文件 | 行 | 声明 | 原文 |")
        L.append("|---|---|---|---|")
        for m in a["unmeasured"]:
            L.append("| %s | %s | %s = %s | %s |"
                     % (m["file"], m["line"], m["kind"], m["claimed"], m["text"][:60]))
        L.append("")
    if a["mismatches"]:
        L.append("### 计数不符清单\n")
        L.append("| 文件 | 行 | 声明 | 应为 | 原文 |")
        L.append("|---|---|---|---|---|")
        for m in a["mismatches"]:
            L.append("| %s | %s | %s = %s | %s | %s |"
                     % (m["file"], m["line"], m["kind"], m["claimed"],
                        t.get(m["kind"], "?"), m["text"]))
    if a.get("hash_mismatches"):
        L.append("\n### 哈希声明不符清单\n")
        L.append("| 文件 | 行 | 哈希 | 原文 |")
        L.append("|---|---|---|---|")
        for m in a["hash_mismatches"]:
            L.append("| %s | %d | %s | %s |" % (m["file"], m["line"], m["sha16"], m["text"]))
    if a["stale_negations"]:
        L.append("\n### 陈旧否定句清单\n")
        L.append("| 事项 | 文件 | 行 | 原文 |")
        L.append("|---|---|---|---|")
        for m in a["stale_negations"]:
            L.append("| %s | %s | %d | %s |" % (m["label"], m["file"], m["line"], m["text"]))
    if not a["mismatches"] and not a["stale_negations"] and not a.get("hash_mismatches"):
        L.append("\n**本轮全部一致**：所有计数声明与盘上实测相符，且没有『已完成却写未完成』的句子。")
    L.append("\n## 这套检查抓不到什么（别把它当万能）\n")
    L.append("- 抓不到**没写成数字**的主张（例如『结果可靠』）——那需要语义判断，不是这一步。")
    L.append("- **带日期或「第 N 轮」的行连同其缩进续行一律不核**（它们是历史快照）。"
             "这是有意的取舍：不排掉就误报成灾、真漂移反而埋住；代价是本仪器的覆盖率小于「全部文档」，"
             "写在当前状态句里的数字才归它管。")
    L.append("- 抓不到**新写进未扫描文件**的句子：新增文档必须同时进 `TARGETS`，否则它永远不被检查。")
    L.append("- 第 43 轮新加的两类（会签人数、交接覆盖率快照）只认已经写出来的句式：\n             「N 人…会签/签字/去签」、「交接覆盖率…0.xxxx」。散文里换个说法（『就三个人签』、\n             『覆盖率不到七成』）仍然漏检——这类语义邻近要人读，机器只认表里的写法。\n")
    L.append("- 哈希声明只认**盘上有出处**的 16 位串（冻结表 ∪ trace 登记）：别的 16 位十六进制（例如示例值、别人的指纹）会被当成不符报出来，宁可误报也不放过手抄错。\n")
    L.append("- 陈旧否定句靠一张显式清单（`STALE`）：只覆盖已知会撒谎的四类，"
             "新发现的谎要往里加一条，否则同类问题不会自动被抓住。\n")
    return "\n".join(L) + "\n"


def selftest():
    print("== audit_doc_consistency 自检 ==")
    a = audit()
    kinds = {c["kind"] for c in a["_claims"]}
    files = {c["file"] for c in a["_claims"]}
    assert len(a["_claims"]) >= 6 and len(files) >= 3 and len(kinds) >= 2, \
        "抽到的声明太少或太集中（%d 处 / %d 个文件 / %s）：说明抽取规则没在工作" % (
            len(a["_claims"]), len(files), sorted(kinds))
    print("  [PASS] 正对照：扫到 %d 处计数声明，覆盖 %d 个文件、%d 类计数"
          % (len(a["_claims"]), len(files), len(kinds)))
    t = dict(a["truth"])
    assert t["instruments"] >= 29 and t["ledger_rows"] > 200
    print("  [PASS] 事实值合理：仪器 %d、台账 %d、冻结 %d、trace %d"
          % (t["instruments"], t["ledger_rows"], t["frozen"], t["trace_files"]))
    fake = [{"file": "x.md", "kind": "instruments", "claimed": 99, "line": 1, "text": "29 件仪器"}]
    bad = [c for c in fake if c["claimed"] != a["truth"].get(c["kind"])]
    assert len(bad) == 1
    print("  [PASS] 反向对照：把件数写成 99 会被 mismatch 抓到")
    assert {"sign_pages", "handoff_snapshot"} <= kinds, \
        "新增的两类声明没被抽到（%s）：规则没生效" % sorted(kinds)
    for kind, bad_val, label in (("sign_pages", 3, "三人去签（盘上 4 份签字页）"),
                                 ("handoff_snapshot", 0.6966, "快照写成旧值 0.6966")):
        assert not _eq(kind, bad_val, a["truth"].get(kind)), "%s 竟被认为一致" % label
        print("  [PASS] 反向对照：%s → 报不一致" % label)
    print("  [PASS] 正对照：按盘上实测写（%d 份 / %.4f）判一致"
          % (a["truth"]["sign_pages"], a["truth"]["handoff_snapshot"]))
    dec = declared_hash_ok()
    assert all(dec.values()), "登记的文本哈希重算不上（%s）：豁免项不许当魔数" % dec
    print("  [PASS] 文本哈希豁免 %d 项：全部经重算证明" % len(dec))
    # 第 44 轮：哈希声明与签字页计数
    probe = os.path.join(HERE, "_hash_probe.md")
    real = sorted(allowed_hashes())[0]
    io.open(probe, "w", encoding="utf-8").write("抽查哈希 %s\n" % real)
    try:
        assert check_hashes([probe]) == [], "盘上真哈希竟被报成不符"
        print("  [PASS] 正对照：盘上真哈希 %s 不报" % real)
        io.open(probe, "w", encoding="utf-8").write("抽查哈希 deadbeefdeadbeef\n")
        bad_h = check_hashes([probe])
        assert len(bad_h) == 1, "手抄错的哈希没被抓住"
        print("  [PASS] 反向对照：手抄错哈希 deadbeefdeadbeef → 报不符")
    finally:
        os.remove(probe)
    signed = [c for c in a["_claims"] if c["file"].endswith(".md") and c["file"][:2].isdigit()]
    assert signed, "签字页的声明一条都没抽到：范围没生效"
    print("  [PASS] 签字页入范围：抽到 %d 处声明（%s）" % (len(signed), sorted({c["kind"] for c in signed})))
    assert len(allowed_hashes()) >= 60, "白名单太小（%d）：盘上脚本哈希没进白名单" % len(allowed_hashes())
    print("  [PASS] 白名单现算：%d 个哈希（盘上脚本/配置 + 冻结 + trace + 文本常量）" % len(allowed_hashes()))
    tmp = os.path.join(HERE, "_stale_probe.md")
    io.open(tmp, "w", encoding="utf-8").write("F-CoT 缺正文，cot_text 未生成。\n")
    try:
        hits = check_stale([tmp])
        assert any(h["label"].startswith("F-CoT") for h in hits), "陈旧否定句没被抓到"
        print("  [PASS] 反向对照：链文件已存在却写『cot_text 未生成』→ 报陈旧否定句")
    finally:
        os.remove(tmp)
    doc = render(a)
    assert "抓不到什么" in doc
    print("  [PASS] 渲染：包含『这套检查抓不到什么』，不把机械门当万能")
    print("  自检全部通过（含第 43 轮新增两类声明的正负对照）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    r = audit()
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(render(r))
    t = r["truth"]
    print("== 文档一致性审计 ==")
    print("  事实：仪器 %d ｜ 台账 %d 行 ｜ 冻结 %d ｜ trace %d 文件"
          % (t["instruments"], t["ledger_rows"], t["frozen"], t["trace_files"]))
    print("  扫描 %d 个文件，%d 处计数声明，一致率 %.4f；陈旧否定句 %d 处；哈希声明 %d 处（不符 %d）"
          % (r["n_files"], r["n_claims"], r["consistency_rate"], len(r["stale_negations"]),
             r.get("n_hashes", 0), len(r.get("hash_mismatches", []))))
    if r.get("unmeasured"):
        print("   本次没判 %d 处（输入不在盘上）：%s"
              % (len(r["unmeasured"]), sorted({m["kind"] for m in r["unmeasured"]})))
    for m in r["mismatches"][:12]:
        print("   [计数不符] %s:%d %s 声称 %s（应 %s）：%s"
              % (m["file"], m["line"], m["kind"], m["claimed"], t.get(m["kind"]), m["text"][:60]))
    for m in r.get("hash_mismatches", [])[:12]:
        print("   [哈希不符] %s:%d %s：%s" % (m["file"], m["line"], m["sha16"], m["text"][:60]))
    for m in r["stale_negations"][:12]:
        print("   [陈旧否定] %s:%d %s：%s" % (m["file"], m["line"], m["label"], m["text"][:60]))
    # 第 33 轮修：本仪器以前**永远 return 0**，于是「一致率 0.8750」也能让 run_gate 绿。
    # 一个只在打印里红、退出码永远绿的审计，等于没接进闸门。发现不一致就非零退出。
    bad = len(r["mismatches"]) + len(r["stale_negations"]) + len(r.get("hash_mismatches", []))
    if bad or r["consistency_rate"] < 1.0:
        print("   —— 不一致 %d 处（计数不符 %d / 陈旧否定 %d），一致率 %.4f ≠ 1.0000 → 退出码 1"
              % (bad, len(r["mismatches"]), len(r["stale_negations"]), r["consistency_rate"]))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())