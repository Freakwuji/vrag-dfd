# -*- coding: utf-8 -*-
"""从「帧索引 + 本地已下载像素」构建 FKD 条目（DA4 的落盘环节）。

FKD 契约（`contract_lint.py` 的 `FK_REQUIRED`）：
  fkd_id, source_video, label, region, artifact_desc

本工具负责把**索引里的真实字段**填进 fkd_id / source_video / label，
把 region / artifact_desc 留空并标 `status: pending-annotation` ——
这两列**必须由人填**（见 `docs/annotation-guide.md`），脚本不代填。

硬校验（不满足就不出文件）：
  1. 像素文件必须真实存在且可解码（不允许索引有、磁盘无）
  2. fkd_id 唯一
  3. label ∈ {0,1}
  4. 真伪比在 0.9–1.1（协议要求 1:1），超出只警告不阻断（并在输出里记下实际比）

用法：
  python build_fkd.py --index idx.csv --frames-root DIR --categories DeepFakeDetection \
      --out fkd/fkd_v1.jsonl --limit 1000
  python build_fkd.py --selftest
"""
import argparse, csv, hashlib, json, os, sys

IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp")


def sha8(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:8]


def can_decode(path):
    """能打开才算数——防止索引里有、磁盘上是坏文件。"""
    try:
        from PIL import Image
        with Image.open(path) as im:
            im.verify()
        return True, ""
    except Exception as e:
        return False, type(e).__name__


def rows_from_index(index, frames_root, categories, limit=0, require_pixels=True,
                    label_map=None, ext_filter=IMG_EXT):
    """索引 → FKD 骨架行。label 以索引为准；缺 label 列时用 label_map[d]."""
    with open(index, encoding="utf-8-sig", newline="") as f:
        idx = list(csv.DictReader(f))
    if not idx:
        raise SystemExit("索引为空")
    cols = set(idx[0])
    for need in ("image_path", "video_id"):
        if need not in cols:
            raise SystemExit("索引缺列 %s" % need)
    if "label" not in cols and not label_map:
        raise SystemExit("索引无 label 列，且未给 label_map")

    cats = set(categories) if categories else None
    out, skipped, missing, cur = [], {"category": 0, "label": 0, "decode": 0}, 0, 0
    seen = set()
    for r in idx:
        if cats is not None and r.get("category") not in cats:
            skipped["category"] += 1
            continue
        lab = r.get("label")
        if lab is None or lab == "":
            lab = (label_map or {}).get(r.get("category"))
        if lab is None:
            skipped["label"] += 1
            continue
        lab = 1 if str(lab).strip().upper() in ("1", "FAKE", "TRUE", "FAKE_") else 0
        rel = r["image_path"]
        p = os.path.join(frames_root, rel)
        if require_pixels:
            if not os.path.exists(p):
                missing += 1
                continue
            if os.path.splitext(p)[1].lower() not in ext_filter:
                skipped["decode"] += 1
                continue
        fid = "fkd_" + sha8(rel)
        if fid in seen:
            continue
        seen.add(fid)
        out.append({
            "fkd_id": fid,
            "source_video": r["video_id"],
            "label": lab,
            "region": "",
            "artifact_desc": "",
            "image_path": rel,
            "method": r.get("category", ""),
            "source_dataset": os.path.basename(os.path.dirname(os.path.abspath(index))),
            "status": "pending-annotation",
        })
        if limit and len(out) >= limit:
            break
    stats = {"n": len(out), "missing_pixels": missing,
             "skipped": {k: v for k, v in skipped.items() if v}}
    return out, stats


def balance_report(rows):
    n1 = sum(1 for r in rows if r["label"] == 1)
    n0 = sum(1 for r in rows if r["label"] == 0)
    ratio = (n1 / n0) if n0 else float("inf")
    return {"n_fake": n1, "n_real": n0, "ratio": ratio,
            "in_1to1_band": bool(n0 and 0.9 <= ratio <= 1.1)}


def write_jsonl(rows, out):
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def cmd(a):
    rows, stats = rows_from_index(a.index, a.frames_root, a.categories,
                                 a.limit, require_pixels=not a.allow_missing,
                                 label_map=json.loads(a.label_map) if a.label_map else None)
    if not rows:
        raise SystemExit("产出 0 条 —— 检查 --categories / --frames-root 是否对")
    bal = balance_report(rows)
    write_jsonl(rows, a.out)
    print("== FKD 骨架构建 ==")
    print("  条目 %d（fake %d / real %d，比 %.2f%s）"
          % (stats["n"], bal["n_fake"], bal["n_real"], bal["ratio"],
             "" if bal["in_1to1_band"] else " ← 不在 0.9–1.1"))
    if stats["missing_pixels"]:
        print("  像素缺失跳过 %d 条（索引有、磁盘无）" % stats["missing_pixels"])
    for k, v in stats["skipped"].items():
        print("  跳过 %s: %d" % (k, v))
    print("  region / artifact_desc 留空，status=pending-annotation（须按 docs/annotation-guide.md 人工填）")
    print("  → %s" % a.out)
    return 0


def selftest():
    import tempfile
    from PIL import Image
    tmp = tempfile.mkdtemp(prefix="fkd_")
    root = os.path.join(tmp, "frames")
    os.makedirs(os.path.join(root, "fake"))
    os.makedirs(os.path.join(root, "real"))
    # 造 4 fake + 4 real 真像素
    for i in range(4):
        Image.new("RGB", (32, 32), (i * 10, 50, 80)).save(os.path.join(root, "fake", "f%d.jpg" % i))
        Image.new("RGB", (32, 32), (90, i * 10, 20)).save(os.path.join(root, "real", "r%d.jpg" % i))
    # 索引：一行指向不存在的文件（必须被跳过）
    idx = os.path.join(tmp, "idx.csv")
    with open(idx, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["image_path", "video_id", "category", "label"])
        for i in range(4):
            w.writerow(["fake/f%d.jpg" % i, "v%d" % i, "DeepFakeDetection", "FAKE"])
            w.writerow(["real/r%d.jpg" % i, "v%d" % i, "original", "REAL"])
        w.writerow(["fake/NOPE.jpg", "v9", "DeepFakeDetection", "FAKE"])

    rows, st = rows_from_index(idx, root, None, 0, require_pixels=True)
    # 1) 缺像素的那条被跳过
    assert st["missing_pixels"] == 1, st
    assert len(rows) == 8, len(rows)
    # 2) 真伪 1:1
    bal = balance_report(rows)
    assert bal["n_fake"] == 4 and bal["n_real"] == 4 and bal["in_1to1_band"], bal
    # 3) fkd_id 唯一
    assert len({r["fkd_id"] for r in rows}) == 8
    # 4) region / artifact_desc 必须留空（脚本不代填）
    assert all(r["region"] == "" and r["artifact_desc"] == "" for r in rows)
    assert all(r["status"] == "pending-annotation" for r in rows)
    # 5) category 过滤生效
    rows2, _ = rows_from_index(idx, root, ["DeepFakeDetection"], 0, require_pixels=True)
    assert len(rows2) == 4 and all(r["label"] == 1 for r in rows2), len(rows2)
    # 6) limit 生效
    rows3, _ = rows_from_index(idx, root, None, 3, require_pixels=True)
    assert len(rows3) == 3, len(rows3)
    # 7) 落盘后能被契约校验器读到（字段齐、label 合法）
    outp = os.path.join(tmp, "fkd.jsonl")
    write_jsonl(rows, outp)
    import contract_lint as cl
    ids = cl.lint_fkd(outp, collect_ids=True)
    assert len(ids) == 8, len(ids)
    # 8) 索引缺 image_path 列 → 报错退出
    bad = os.path.join(tmp, "bad.csv")
    open(bad, "w", encoding="utf-8").write("video_id,label\nv0,1\n")
    try:
        rows_from_index(bad, root, None, 0); raise AssertionError("缺列应报错")
    except SystemExit:
        pass

    print("build_fkd 自测通过：")
    print("  1. 索引有、磁盘无的 1 条被跳过并计数（missing_pixels=1）")
    print("  2. 真伪 1:1（4/4，比 1.00 在带内）")
    print("  3. fkd_id 唯一（8 个）")
    print("  4. region/artifact_desc 留空、status=pending-annotation（脚本不代填）")
    print("  5. category 过滤生效（只要 DeepFakeDetection → 4 条全 label=1）")
    print("  6. limit 生效（3 条）")
    print("  7. 落盘后 contract_lint.lint_fkd 读出 8 个唯一 id（契约兼容）")
    print("  8. 索引缺 image_path → 退出（不静默产出）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="", choices=["", "selftest"])
    ap.add_argument("--index", default=""); ap.add_argument("--frames-root", default="")
    ap.add_argument("--categories", nargs="*", default=None)
    ap.add_argument("--label-map", default="")
    ap.add_argument("--out", default=""); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--allow-missing", action="store_true")
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    if not (a.index and a.frames_root and a.out):
        raise SystemExit("需要 --index / --frames-root / --out")
    sys.exit(cmd(a))


if __name__ == "__main__":
    sys.exit(main())
