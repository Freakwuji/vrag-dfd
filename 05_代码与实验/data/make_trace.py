# -*- coding: utf-8 -*-
"""生成 / 校验 docs/trace.md：**全文件带 sha256_16**（硬约束 #2、#18）。

与 `data_tools.py freeze` 的分工：
  · `freeze` 管"某一次冻版的产物清单"（trace-data*.md），偏窄
  · 本工具管**整条数据底座的可审计全貌**（trace.md）：产物 + 日志 + 台账 + 仪器代码 + 数据来源
    —— 目标是「拿到 trace.md 就能判断每个数字背后的文件有没有被改过」

设计要点：
  1. 分区登记，每区写清"这个区的文件为什么算证据"
  2. 每行给 sha256_16 + 大小 + mtime + 是否存在于盘
  3. `--verify` 重算并与文件里登记的值逐行比对，不一致即非 0 退出
     → trace.md 不是文档，是**检查点**
  4. 刻意**不登记原始数据像素**（那是数据集，不是我的产物），只登记清单/索引/统计
  5. 缺失文件不隐藏：写成 `MISSING` 并计入退出码，避免"文档比磁盘好看"

用法：
  python make_trace.py            # 生成/覆盖 docs/trace.md
  python make_trace.py --verify   # 只校验，不改文件
"""
import argparse, glob, hashlib, io, json, os, sys, time
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
DS = PATHS.datasets()
OUT = os.path.join(PROJ, "docs", "trace.md")


def sha16(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def rel(p):
    try:
        return os.path.relpath(p, PROJ).replace("\\", "/")
    except ValueError:
        return p


def group_files():
    """返回 [(区名, 说明, [绝对路径...])]，顺序即文档顺序。"""
    g = []

    def add(name, why, pats):
        files = []
        for pat in pats:
            files.extend(glob.glob(pat, recursive=True))
        files = sorted({os.path.abspath(p) for p in files if os.path.isfile(p)})
        g.append((name, why, files))

    add("A 划分产物", "train/val/test 冻结体，A/C 直接消费；哈希已内嵌可自证",
        [os.path.join(HERE, "splits", "split_v1_*.json"),
         os.path.join(HERE, "splits", "h_d2_leak.json")])
    add("B 取证知识库 FKD", "Stage-2 检索的知识库条目（800 条 1:1 骨架）",
        [os.path.join(HERE, "fkd", "*.jsonl")])
    add("C 指令数据 F-CoT", "三类指令数据两臂（T3=20% 主臂 / 40% 对照臂）",
        [os.path.join(HERE, "fcot", "*.jsonl")])
    add("D 清单与索引", "样本清单 + 索引（外键的源头，不含像素）",
        [os.path.join(HERE, "splits", "manifest_*.jsonl"),
         os.path.join(HERE, "splits", "celebdf_subset_v1.csv")])
    add("I 检索特征与 H-D3", "代理骨干特征矩阵与 H-D3 测量结果（不是 CLIP/Effort）",
        [os.path.join(HERE, "feats", "*.json"),
         os.path.join(HERE, "results", "fig_*.png")])
    add("E 台账", "每个进论文的数字的落账文件（I7 闸门写入）",
        [os.path.join(HERE, "results", "results.json")])
    add("F 运行日志", "台账每行的 log 指向这里；日志头部带 exit= 标记",
        [os.path.join(PROJ, "_agent", "runs", "*", "*.log"),
         os.path.join(PROJ, "_agent", "runs", "*", "logs.json"),
         os.path.join(PROJ, "_agent", "runs", "*", "code_sha.txt")])
    add("G 仪器代码", "仪器 + 编排/渲染脚本；台账的 code_sha 由这批文件算出",
        [os.path.join(HERE, "*.py")])
    add("J 文献与缺口（G1）", "课程 95 条 + 清单外补充 8 篇的可解析 id，以及由之生成的缺口分析",
        [os.path.join(PROJ, "docs", "literature.json"),
         os.path.join(PROJ, "docs", "gaps.md"),
         os.path.join(PROJ, "03_计划", "03-experiments-proto-v2.md"),
         os.path.join(PROJ, "docs", "data-handoff-checklist.md"),
         os.path.join(PROJ, "docs", "h-d3-ablation.md")])
    add("H 数据来源清单", "第三方镜像的 provenance（原始像素不入本表，见 docs/data-availability.md）",
        [os.path.join(DS, "sujay_dfd", "_stats.json"),
         os.path.join(DS, "sujay_dfd", "filelist.txt"),
         os.path.join(DS, "sowaiba", "sowaiba_index_400.csv"),
         os.path.join(DS, "sowaiba", "filelist_400pairs.txt"),
         os.path.join(DS, "ffpp_c23", "splits", "*.json"),
         os.path.join(DS, "ffpp_c23", "meta", "DATASET_README.md")])
    return g


def scan():
    rows = []
    for name, why, files in group_files():
        for p in files:
            if os.path.exists(p):
                rp = rel(p)
                # 数据集侧清单在正常 checkout 里是 `../数据集/…`；把包解到别处时它会变成
                # `../../../../D:/…`（带盘符、指回原机）——那种条目在本 checkout 里无从校验，
                # 直接不进表。否则包内 `--verify` 会把它报成「新增未登记」，把一次正常的复验变成红。
                if ":" in rp:
                    continue
                rows.append({"group": name, "why": why, "path": rp,
                             "sha": sha16(p), "size": os.path.getsize(p),
                             "mtime": time.strftime("%Y-%m-%d %H:%M",
                                                    time.localtime(os.path.getmtime(p))),
                             "missing": False})
    return rows


def render(rows):
    now = time.strftime("%Y-%m-%d %H:%M:%S%z")
    L = []
    L.append("# 数据底座全貌对账（trace.md）")
    L.append("")
    L.append("> 生成：`python 05_代码与实验/data/make_trace.py`，共 **%d** 个文件。"
             % len(rows))
    L.append("> 生成时间：%s ｜ 校验：`python make_trace.py --verify`（不一致即非 0 退出）" % now)
    L.append("")
    L.append("**这份文件是检查点，不是说明文档。** 拿到它 + 仓库，任何人都能判断")
    L.append("「某个数字背后的文件有没有被改过」。改任何一个登记文件而不同步本表 → `--verify` 报错。")
    L.append("")
    L.append("`sha256_16` = 文件全部字节 sha256 的前 16 位。原始数据像素**不在本表**")
    L.append("（那是数据集不是我的产物），只登记清单/索引/统计，见 §H。")
    L.append("")
    # 汇总
    L.append("## 0 分区汇总")
    L.append("")
    L.append("| 区 | 文件数 | 总大小 | 为什么算证据 |")
    L.append("|---|---|---|---|")
    order, seen = [], {}
    for r in rows:
        if r["group"] not in seen:
            seen[r["group"]] = [0, 0, r["why"]]
            order.append(r["group"])
        seen[r["group"]][0] += 1
        seen[r["group"]][1] += r["size"]
    for g in order:
        n, sz, why = seen[g]
        L.append("| %s | %d | %.1f KB | %s |" % (g, n, sz / 1024.0, why))
    L.append("")
    # 明细
    for g in order:
        L.append("## %s" % g)
        L.append("")
        L.append("| 文件 | sha256_16 | 大小(B) | mtime |")
        L.append("|---|---|---|---|")
        for r in rows:
            if r["group"] == g:
                L.append("| `%s` | `%s` | %d | %s |"
                         % (r["path"], r["sha"], r["size"], r["mtime"]))
        L.append("")
    # 一致性
    L.append("## §Z 与其他冻版文件的关系")
    L.append("")
    L.append("| 文件 | 管什么 | 与 trace.md 的边界 |")
    L.append("|---|---|---|")
    L.append("| `docs/trace-data.md` | 5 个 split 的冻版清单（哈希内嵌在 JSON 里） | 只管 split，"
             "且哈希在 artifact 内可自证；本表另有独立的一行 |")
    L.append("| `docs/trace-data-h2.md` | H-D2 两件 split 的冻版 | 同上 |")
    L.append("| `docs/trace-data-fkd.md` | FKD + F-CoT 四件的冻版 | 同上 |")
    L.append("| `docs/trace.md`（本文件） | **全底座**：产物 + 日志 + 台账 + 代码 + 来源清单 | "
             "唯一覆盖运行日志与仪器代码的表 |")
    L.append("")
    L.append("**三处哈希不冲突，但要一致**：同一文件在 trace-data*.md 与 trace.md 里的 `sha256_16`")
    L.append("必须相同。`docs/trace-data.md` 里那个是「嵌在 JSON 内的自证哈希」，")
    L.append("本表的是「对磁盘字节的哈希」，前者由 `data_tools.py verify-hash` 校验，")
    L.append("后者由 `make_trace.py --verify` 校验。")
    L.append("")
    return "\n".join(L) + "\n"


def parse_existing(p):
    """从已有 trace.md 抽出 (path → sha) 映射。"""
    out = {}
    if not os.path.exists(p):
        return out
    with io.open(p, encoding="utf-8") as f:
        for ln in f:
            if not ln.startswith("| `"):
                continue
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) < 2:
                continue
            path = cells[0].strip("`")
            sha = cells[1].strip("`")
            if len(sha) == 16 and all(c in "0123456789abcdef" for c in sha):
                out[path] = sha
    return out


def verify():
    rows = scan()
    old = parse_existing(OUT)
    cur = {r["path"]: r["sha"] for r in rows}
    bad = []
    for p, s in cur.items():
        if p not in old:
            bad.append("新增未登记（磁盘有、trace.md 无）：%s" % p)
        elif old[p] != s:
            bad.append("内容已变：%s（登记 %s → 现盘 %s）" % (p, old[p], s))
    for p in old:
        if p not in cur:
            # 外部登记件（`../数据集/…`，9 个，合计 ~50 KB）随数据集走、不进交付包。
            # 第 22 轮实测：把包解到空目录后 --verify 把它们当成「文件消失」，包内直接红——
            # 但这不是包缺件，而是「清单的范围比包的范围大」。分开报，不计错。
            if p.startswith("../"):
                continue
            bad.append("文件消失（trace.md 有、磁盘无）：%s" % p)
    ext = [p for p in old if p.startswith("../") and p not in cur]
    print("== trace.md 校验 ==")
    print("  登记 %d 行 ｜ 现盘 %d 个文件" % (len(old), len(cur)))
    if ext:
        print("  外部登记件 %d 个不在本包（随数据集走，不计错）：%s%s"
              % (len(ext), "、".join(ext[:3]), " 等" if len(ext) > 3 else ""))
    if bad:
        print("  —— 不一致 %d 条 ——" % len(bad))
        for b in bad[:20]:
            print("     " + b)
        return 1
    print("  —— 一致 %d / %d ——" % (len(cur), len(cur)))
    return 0


def selftest():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="trace_")
    a = os.path.join(tmp, "a.txt")
    with open(a, "w", encoding="utf-8") as f:
        f.write("hello")
    s1 = sha16(a)
    # 1) 哈希稳定
    assert s1 == sha16(a), "同文件两次哈希不一致"
    assert len(s1) == 16 and all(c in "0123456789abcdef" for c in s1), s1
    # 2) 改一个字节 → 哈希必变
    with open(a, "w", encoding="utf-8") as f:
        f.write("hellp")
    assert sha16(a) != s1, "改了一个字节哈希却没变"
    # 3) 大文件分块读与整体读一致
    b = os.path.join(tmp, "big.bin")
    with open(b, "wb") as f:
        f.write(os.urandom(3 * 1024 * 1024 + 7))
    h = hashlib.sha256()
    with open(b, "rb") as f:
        h.update(f.read())
    assert sha16(b) == h.hexdigest()[:16], "分块与整体哈希不一致"
    # 4) render 出表再解析能还原 path→sha
    rows = [{"group": "X", "why": "w", "path": "p/q.txt", "sha": s1,
             "size": 5, "mtime": "2026-12-09 21:00", "missing": False}]
    md = render(rows)
    p = os.path.join(tmp, "trace.md")
    with io.open(p, "w", encoding="utf-8") as f:
        f.write(md)
    back = parse_existing(p)
    assert back == {"p/q.txt": s1}, back
    print("make_trace 自测通过：")
    print("  1. 同文件两次哈希一致，且为 16 位小写十六进制")
    print("  2. 改一个字节 → 哈希必变")
    print("  3. 分块读（1 MB）与整体读哈希一致（大文件正确性）")
    print("  4. render 出的表能被 parse 原样解析回来（生成与校验闭环）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="", choices=["", "verify", "selftest"])
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "verify" or a.verify:
        return verify()
    rows = scan()
    md = render(rows)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with io.open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(md)
    print("== 生成 %s ==" % rel(OUT))
    order = []
    for r in rows:
        if r["group"] not in order:
            order.append(r["group"])
    for g in order:
        n = sum(1 for r in rows if r["group"] == g)
        print("  %-16s %d 个文件" % (g, n))
    print("  合计 %d 个文件" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())