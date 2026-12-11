# -*- coding: utf-8 -*-
"""把「冻结产物清单」写进台账，让 check_paper 的 SAMPLE_NOT_FROZEN 真正生效。

为什么要写进台账而不是只写在 docs：
  check_paper.py 的 `hash_files()` 只在**台账里**找 `{path, sha256_16}` 形状的登记，
  找到才会去盘上重算哈希比对。只写 docs/trace.md 的话，这一项会打印
  "台账无登记，跳过" —— 等于 S8 少了一道门。

路径口径：一律**项目根相对路径**，且要求从项目根运行 check_paper
（`run_gate.py` 负责 cd）。这样台账可以随项目搬走，而不是钉死在本机绝对路径上。
"""
import hashlib, io, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")

TARGETS = [
    ("05_代码与实验/data/splits/split_v1_ffpp.json", "FF++ 官方视频级划分（含内嵌自证哈希）"),
    ("05_代码与实验/data/splits/split_v1_sowaiba.json", "Sowaiba 配对集划分"),
    ("05_代码与实验/data/splits/split_v1_video_level.json", "H-D2 视频级对照"),
    ("05_代码与实验/data/splits/split_v1_frame_level.json", "H-D2 帧级对照"),
    ("05_代码与实验/data/splits/split_v1_identity.json", "配对集 identity 级划分"),
    ("05_代码与实验/data/splits/split_v1_celebdf.json", "DA7 跨库子集划分"),
    ("05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs.jsonl", "FKD 取证知识库骨架（800 条 1:1）"),
    ("05_代码与实验/data/fcot/fcot_v1.jsonl", "F-CoT 主臂（T3=20%）"),
    ("05_代码与实验/data/fcot/fcot_v1_t3_40.jsonl", "F-CoT 对照臂（T3=40%）"),
    ("05_代码与实验/data/splits/celebdf_subset_v1.csv", "DA7 跨库子集索引（行级自证）"),
    ("05_代码与实验/data/feats/proxy_v2.json", "代理骨干特征（3 域 3530 条 × 321 维）"),
    ("05_代码与实验/data/feats/h_d3_proxy_v2.json", "H-D3 四臂测量结果"),
    ("05_代码与实验/data/fkd/visual_audit_raw_12.jsonl", "B13 目视抽检原始回答（视觉模型逐条记录，含 vision_model）"),
    ("05_代码与实验/data/fkd/fkd_visual_audit_summary.json", "B13 目视抽检聚合（一致率/假阳/Fisher/逐类判决）"),
    ("05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs_annotated_v2.jsonl", "FKD 标注版 v2（2 条抬为 visual-confirmed-partial）"),
    ("05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs_annotated.jsonl", "FKD 800 条先验标注版（region/artifact_desc 已填，含 annotation_source）"),
    ("05_代码与实验/data/fcot/fcot_v1_t3_40_fix.jsonl", "H-D4 修复臂（提示词按 cot_type 重建，改写 160 条）"),
    ("05_代码与实验/data/fcot/fcot_v1_t3_40_fix_cot.jsonl", "F-CoT 证据接地链（800 条，4000 处引用逐字接地，cot_source=evidence-grounded-template-v2）"),
]


def sha16(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()[:16]


def main():
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    rows, miss = [], []
    for rel, note in TARGETS:
        p = os.path.join(PROJ, rel.replace("/", os.sep))
        if not os.path.exists(p):
            miss.append(rel)
            continue
        rows.append({"path": rel.replace("/", os.sep), "sha256_16": sha16(p),
                     "bytes": os.path.getsize(p), "note": note})
    if miss:
        raise SystemExit("以下冻结目标不存在，拒绝写入残缺清单：%s" % miss)
    d["frozen"] = rows
    with io.open(LEDGER, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    print("== 冻结清单已写入台账：%d 个文件 ==" % len(rows))
    for r in rows:
        print("  %-58s %s  %8d B" % (r["path"], r["sha256_16"], r["bytes"]))
    print()
    print("  口径：路径为项目根相对，必须从项目根运行 check_paper（用 run_gate.py）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
