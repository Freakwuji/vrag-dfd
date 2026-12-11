# -*- coding: utf-8 -*-
"""G2 材料：把冻结清单渲染进 `03_计划/03-experiments-proto-v2.md` 的 <!--FREEZE-->。

为什么：G2 要签「测试集冻结」，签字页上的哈希必须是从磁盘现算的。
手抄哈希的签字页等于没签——改了文件没人知道。

同时做三件事的交叉核对（任一不一致即非 0 退出）：
  ① 盘上 sha256_16
  ② `docs/trace.md` 里登记的同一文件哈希
  ③ 台账 `results/results.json` 的 `frozen` 数组
三方必须一致，这才是"冻结"。
"""
import io, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
DOC = os.path.join(PROJ, "03_计划", "03-experiments-proto-v2.md")
TRACE = os.path.join(PROJ, "docs", "trace.md")
LEDGER = os.path.join(HERE, "results", "results.json")
MK = "<!--FREEZE-->"

TARGETS = [
    ("splits/split_v1_ffpp.json", "FF++ 官方视频级划分"),
    ("splits/split_v1_sowaiba.json", "Sowaiba 配对集划分"),
    ("splits/split_v1_video_level.json", "H-D2 对照臂：视频级"),
    ("splits/split_v1_frame_level.json", "H-D2 对照臂：帧级随机"),
    ("splits/split_v1_identity.json", "identity 级（防同人跨侧）"),
    ("splits/split_v1_celebdf.json", "跨库子集 37 视频划分"),
    ("splits/celebdf_subset_v1.csv", "跨库子集逐行清单（含每行像素哈希）"),
]


def sha16(p):
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()[:16]


def trace_map():
    if not os.path.exists(TRACE):
        return {}
    m = {}
    for line in io.open(TRACE, encoding="utf-8"):
        t = line.strip()
        if not t.startswith("|"):
            continue
        cells = [c.strip().strip("`") for c in t.split("|")[1:-1]]
        if len(cells) >= 2 and re.fullmatch(r"[0-9a-f]{16}", cells[1]):
            m[cells[0].replace("\\", "/")] = cells[1]
    return m


def ledger_frozen():
    if not os.path.exists(LEDGER):
        return {}
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    return {(e.get("path") or "").replace("\\", "/"): e.get("sha256_16")
            for e in (d.get("frozen") or [])}


def row_count(p, rel):
    if rel.endswith(".csv"):
        with io.open(p, encoding="utf-8-sig") as f:
            return sum(1 for _ in f) - 1
    return None


def build():
    tm, lf = trace_map(), ledger_frozen()
    lines, bad = [], []
    lines.append("| 冻结文件 | 用途 | sha256_16（盘上现算） | 字节 | 行数 | trace 登记 | 台账 frozen |")
    lines.append("|---|---|---|---|---|---|---|")
    for rel, why in TARGETS:
        p = os.path.join(HERE, rel)
        prefix = "05_代码与实验/data/"
        if not os.path.exists(p):
            bad.append("文件缺失：%s" % rel)
            continue
        h = sha16(p)
        n = os.path.getsize(p)
        rows = row_count(p, rel)
        t_ok = tm.get(prefix + rel) == h
        l_ok = lf.get(prefix + rel) == h
        if not t_ok:
            bad.append("trace 不一致：%s（盘上 %s / 登记 %s）" % (rel, h, tm.get(prefix + rel)))
        if not l_ok:
            bad.append("台账 frozen 不一致：%s（盘上 %s / 登记 %s）" % (rel, h, lf.get(prefix + rel)))
        lines.append("| `%s` | %s | `%s` | %d | %s | %s | %s |"
                     % (rel, why, h, n, ("%d" % rows) if rows is not None else "—",
                        "✅" if t_ok else "❌", "✅" if l_ok else "❌"))
    lines.append("")
    lines.append("稠密表格的冻结口径：`celebdf_subset_v1.csv` 的行数 + 每行像素 `bytes_sha16` 已在文件内，"
                 "改一行像素即行哈希变；划分 json 的 `sha256_16` 同时内嵌在文件内（可自证）。")
    return "\n".join(lines), bad


def main():
    block, bad = build()
    print("== 冻结清单三方核对 ==")
    print(block)
    print()
    if bad:
        print("—— 不一致 %d 条 ——" % len(bad))
        for b in bad:
            print("  " + b)
        print("  未写入文档（宁可签字页空着，也不写一个对不上的哈希）")
        return 1
    s = io.open(DOC, encoding="utf-8").read()
    if MK not in s:
        print("  文档里找不到占位标记 %s" % MK)
        return 2
    s = s.replace(MK, block)
    io.open(DOC, "w", encoding="utf-8", newline="\n").write(s)
    print("—— 三方一致 %d/%d，已写入签字页 ——" % (len(TARGETS), len(TARGETS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
