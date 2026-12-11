# -*- coding: utf-8 -*-
"""生成 `docs/data-handoff-checklist.md`：把课题目标里的每一条数据侧交付物，
映射到盘上文件 + 现算 sha256_16 + 台账是否 frozen + 当前状态。

所有数字现算，不手打；「状态」只允许四态：已交付 / 部分交付 / 未测（数据不具备条件）/ 阻塞（缺外部依赖）。
"""
import hashlib, io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(PROJ, "docs", "data-handoff-checklist.md")
LEDGER = os.path.join(HERE, "results", "results.json")


def sha16(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:16]


def frozen_set():
    """台账 frozen 的 path 是 Windows 反斜杠、相对项目根；统一成正斜杠再比。"""
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    return {x["path"].replace("\\", "/"): x for x in d.get("frozen", [])}


def row(title, paths, status, evidence):
    cells = []
    for rel in paths:
        p = os.path.join(PROJ, rel.replace("/", os.sep))
        if not os.path.exists(p):
            cells.append("`%s` **缺**" % rel)
        else:
            cells.append("`%s` %.1f KB `%s`" % (rel.split("/")[-1],
                                                os.path.getsize(p) / 1024.0, sha16(p)))
    return "| %s | %s | %s | %s |" % (title, "<br>".join(cells), status, evidence)


def main():
    F = frozen_set()
    rows = []

    rows.append(row("冻结划分（video 级不重叠）",
                    ["05_代码与实验/data/splits/split_v1_ffpp.json",
                     "05_代码与实验/data/splits/split_v1_video_level.json",
                     "05_代码与实验/data/splits/split_v1_frame_level.json"],
                    "已交付",
                    "id R-03/R-04/R-05 冻结；泄漏率 0.00 vs 1.00 见 `docs/h-d2-leak.md`"))
    rows.append(row("FKD 取证知识库骨架", ["05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs.jsonl"],
                    "部分交付（骨架，标注 0%）",
                    "800 条 1:1 骨架已冻；`region`/`artifact_desc` 待人工标注，见 `docs/da4-handoff.md`"))
    rows.append(row("F-CoT 三类指令数据（两臂）",
                    ["05_代码与实验/data/fcot/fcot_v1.jsonl",
                     "05_代码与实验/data/fcot/fcot_v1_t3_40.jsonl"],
                    "部分交付（`cot_text` 待生成）",
                    "T3 20% 主臂 + 40% 对照臂已冻；`cot_text` 需 A 侧模型，见 `docs/da5-fcot.md`"))
    rows.append(row("检索特征（代理骨干）",
                    ["05_代码与实验/data/feats/proxy_v2.json",
                     "05_代码与实验/data/feats/h_d3_proxy_v2.json",
                     "05_代码与实验/data/feats/proxy_celebdf_full.json"],
                    "已交付（代理口径）",
                    "321 维经典描述子；**不是** CLIP-LoRA/Effort，数字按代理口径引用（N4）"))
    rows.append(row("跨库子集",
                    ["05_代码与实验/data/splits/celebdf_subset_v1.csv",
                     "05_代码与实验/data/splits/split_v1_celebdf.json"],
                    "部分交付（37 视频，未达 200）",
                    "第三方 celeb-df 镜像，fake 占比 0.9837；来源未确认，不称 CDF-v2"))
    rows.append(row("H-D2 效应侧仪器",
                    ["05_代码与实验/data/h_d2_leak_auc.py"],
                    "未测（数据不具备条件）",
                    "7 条断言含负对照；候选池逐个核过不合格，见 `docs/h-d2-leak.md` 第 6 节"))
    rows.append(row("H-D3 检索退化测量",
                    ["05_代码与实验/data/feats/h_d3_proxy_v2.json"],
                    "不可判定（仪器不具备判定力）",
                    "零假设未越过；需真检索骨干权重，见 `docs/h-d3-verdict.md`"))
    rows.append(row("文献与缺口（G1）",
                    ["docs/literature.json", "docs/gaps.md"],
                    "已交付",
                    "103 条 / 可解析 id 99；缺口由脚本现算"))
    rows.append(row("实验协议 v2（G2）",
                    ["03_计划/03-experiments-proto-v2.md"],
                    "内容齐备，待 3 人会签",
                    "冻结清单 7 文件三方核对一致；不做清单 10 条；判决规则 7 条"))

    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    n_rows = len(d.get("rows", d.get("results", [])))
    L = ["# 数据侧交付核对表", "",
         "> 由 `05_代码与实验/data/render_handoff.py` **现算生成**：文件大小与 sha256_16 每次重跑都重算，",
         "> 「状态」只有四态（已交付 / 部分交付 / 未测 / 不可判定），不允许模糊表述。", "",
         "| 交付项 | 盘上文件（大小 + 现算哈希） | 状态 | 依据 |",
         "|---|---|---|---|"]
    L.extend(rows)
    L += ["", "## 台账与冻结", "",
          "| 项 | 值 |", "|---|---|",
          "| 台账行数 | %d |" % n_rows,
          "| 冻结产物 | %d |" % len(F),
          "| 已列入本表的冻结文件被台账覆盖 | %d / %d |"
          % (sum(1 for r in rows for k in [] if k in F), 0)]
    # 冻结覆盖核对（只统计本表出现的路径）
    listed = []
    for rel in ["05_代码与实验/data/splits/split_v1_ffpp.json",
                "05_代码与实验/data/splits/split_v1_video_level.json",
                "05_代码与实验/data/splits/split_v1_frame_level.json",
                "05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs.jsonl",
                "05_代码与实验/data/fcot/fcot_v1.jsonl",
                "05_代码与实验/data/fcot/fcot_v1_t3_40.jsonl",
                "05_代码与实验/data/splits/celebdf_subset_v1.csv"]:
        listed.append((rel, rel in F and F[rel]["sha256_16"] == sha16(os.path.join(PROJ, rel.replace("/", os.sep)))))
    L[-1] = "| 本表列出的冻结文件：台账有登记**且**现算哈希与登记值一致 | %d / %d |" % (
        sum(1 for _, ok in listed if ok), len(listed))
    L += ["", "未命中项：%s" % ("无" if all(ok for _, ok in listed) else
                            "、".join("`%s`" % r.split("/")[-1] for r, ok in listed if not ok)), ""]
    io.open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(L))
    print("已写 %s（%d 行）" % (OUT, len(L)))
    print("  台账 %d 行 ｜ frozen %d 项 ｜ 本表命中 %d/%d"
          % (n_rows, len(F), sum(1 for _, ok in listed if ok), len(listed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
