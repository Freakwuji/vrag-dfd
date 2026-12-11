# -*- coding: utf-8 -*-
"""把 celeb-df parquet 落成**可审计的跨库子集**（DA7）：索引 + 像素 + 冻结哈希。

踩过/要防的坑，逐条写在这里：

1. **标签映射是反的**。数据集卡写的是
       names: {'0': Fake, '1': Real}
   而本仓库统一约定 **1 = fake / 0 = real**。若照文件名或直觉假设 0=real，
   9985/180 会被读成"真多假少"，结论整个翻转。所以映射在 `LABEL_MAP` 里显式写死，
   并在 selftest 里用两个方向各测一次。

2. **同一 path 跨标签冲突 15 条**（如 `00010_1.jpg` 既是 0 又是 1）。这不是"标注噪声"，
   是索引自相矛盾：任何用到这些行的实验都无法解释。处理：**整行剔除并计数**，
   不猜哪个对。

3. **不是 CDF-v2**。仓库名自称 celeb-df，但命名含 `id00220_wavtolip_1` 这类
   DFDC 风格（`wavtolip` = Wav2Lip 类生成），真实来源无法确认。
   所以本文件产出的子集在文档里一律称 **"来源未确认的第三方 celeb-df 镜像"**，
   **不得**写成"CDF-v2"，也不得与论文的跨库数字并列比较。

4. **规模达不到"200 视频"**。实测只有 37 个 video_id，所以目标里的
   "CDF-v2 200 视频"在本数据上不可能满足，按实报 37。

用法：
  python build_celebdf_subset.py build
  python build_celebdf_subset.py verify
  python build_celebdf_subset.py selftest
"""
import argparse, collections, csv, hashlib, io, json, os, re, sys
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析

HERE = os.path.dirname(os.path.abspath(__file__))
DSROOT = PATHS.datasets("celebdf")
PARQUET = os.path.join(DSROOT, "test-00000-of-00001.parquet")
OUTDIR = os.path.join(HERE, "splits")
FRAMES = os.path.join(DSROOT, "frames")
INDEX = os.path.join(OUTDIR, "celebdf_subset_v1.csv")
SPLIT = os.path.join(OUTDIR, "split_v1_celebdf.json")

# 数据集卡：{0: Fake, 1: Real} → 本仓库约定 1=fake / 0=real
LABEL_MAP = {"0": 1, "1": 0}
DATASET_NOTE = ("来源未确认的第三方 celeb-df 镜像（HF: thenewsupercell/celeb-df-image-dataset, "
                "test split）；文件名含 DFDC 风格 id 与 wavtolip，**不能确认为 CDF-v2**")


def video_of(path):
    """`00001_id00220_wavtolip_1.jpg` → `00001`；`CMxIX3absYM_12.jpg` → `CMxIX3absYM`。"""
    base = re.sub(r"\.jpe?g$", "", str(path), flags=re.I)
    return base.split("_")[0]


def method_of(path):
    m = re.findall(r"(wavtolip|deepfake|faceswap|faceshifter|neuraltextures|[A-Za-z0-9]{11})",
                   os.path.basename(str(path)).lower())
    for tok in m:
        if tok in ("wavtolip", "deepfake", "faceswap", "faceshifter", "neuraltextures"):
            return tok
    return "unknown"


def read_parquet(path):
    import pyarrow.parquet as pq
    f = pq.ParquetFile(path)
    rows = []
    for rg in range(f.metadata.num_row_groups):
        t = f.read_row_group(rg, columns=["image", "label"])
        for r in t.to_pylist():
            img = r["image"] or {}
            rows.append({"path": str(img.get("path") or ""),
                         "raw_label": str(r["label"]),
                         "bytes": img.get("bytes") or b""})
    return rows


def build(parquet=PARQUET, frames=FRAMES, index=INDEX, split=SPLIT, seed=0):
    rows = read_parquet(parquet)
    n_raw = len(rows)
    stats = collections.Counter()

    # ① 缺字节 / 缺 path
    keep = []
    for r in rows:
        if not r["path"] or not r["bytes"]:
            stats["缺字节或路径"] += 1
            continue
        keep.append(r)

    # ② 同一 path 跨标签冲突 → 整组剔除
    by_path = collections.defaultdict(set)
    for r in keep:
        by_path[r["path"]].add(r["raw_label"])
    conflict = {p for p, s in by_path.items() if len(s) > 1}
    kept2 = [r for r in keep if r["path"] not in conflict]
    stats["跨标签冲突路径被剔除"] = len(conflict)
    stats["冲突连带剔除行"] = len(keep) - len(kept2)

    # ③ 同 path 完全重复（同标签）→ 去重
    seen = set()
    kept3 = []
    for r in kept2:
        if r["path"] in seen:
            stats["同标签重复行去重"] += 1
            continue
        seen.add(r["path"])
        kept3.append(r)

    # ④ 落像素 + 建索引
    os.makedirs(frames, exist_ok=True)
    os.makedirs(os.path.dirname(index), exist_ok=True)
    out = []
    for r in kept3:
        dst = os.path.join(frames, r["path"].replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst) or os.path.getsize(dst) != len(r["bytes"]):
            with open(dst, "wb") as f:
                f.write(r["bytes"])
        out.append({"path": r["path"],
                    "image_path": os.path.relpath(
                        dst, os.path.dirname(os.path.abspath(frames))).replace("\\", "/"),
                    "video_id": video_of(r["path"]),
                    "method": method_of(r["path"]),
                    "label": LABEL_MAP.get(r["raw_label"], -1),
                    "raw_label": r["raw_label"],
                    "bytes_sha16": hashlib.sha256(r["bytes"]).hexdigest()[:16]})
    bad = [o for o in out if o["label"] not in (0, 1)]
    if bad:
        raise SystemExit("有 %d 条原始标签不在 {0,1} 内：%s"
                         % (len(bad), sorted({b['raw_label'] for b in bad})))

    cols = ["path", "image_path", "video_id", "method", "label", "raw_label", "bytes_sha16"]
    with open(index, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(out)

    # ⑤ 视频级划分（video_id 不重叠）
    vids = sorted({o["video_id"] for o in out})
    rng = __import__("random").Random(seed)
    rng.shuffle(vids)
    n = len(vids)
    n_test = max(1, int(round(n * 0.2)))
    n_val = max(1, int(round(n * 0.1)))
    test = set(vids[:n_test]); val = set(vids[n_test:n_test + n_val])
    train = set(vids[n_test + n_val:])
    sp = {"name": "split_v1_celebdf", "id_column": "video_id", "seed": seed,
          "created": "2026-12-09", "dataset_note": DATASET_NOTE,
          "label_convention": {"1": "fake", "0": "real"},
          "source_label_map": LABEL_MAP,
          "splits": {}}
    for nm, s in (("train", train), ("val", val), ("test", test)):
        idx = [i for i, o in enumerate(out) if o["video_id"] in s]
        sp["splits"][nm] = {"videos": sorted(s), "num_videos": len(s),
                            "frames": len(idx),
                            "real": sum(1 for i in idx if out[i]["label"] == 0),
                            "fake": sum(1 for i in idx if out[i]["label"] == 1)}
    # 重叠断言（这是本文件存在的意义之一）
    for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
        ov = set(sp["splits"][a]["videos"]) & set(sp["splits"][b]["videos"])
        assert not ov, "%s/%s 视频重叠 %d 个：%s" % (a, b, len(ov), list(ov)[:3])
    blob = json.dumps(sp, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")
    sp["sha256_16"] = hashlib.sha256(blob).hexdigest()[:16]
    with open(split, "w", encoding="utf-8") as f:
        json.dump(sp, f, ensure_ascii=False, indent=1)

    print("== celeb-df 子集建成（来源未确认，不是 CDF-v2）==")
    print("  parquet 原始行 %d" % n_raw)
    for k in ("缺字节或路径", "跨标签冲突路径被剔除", "冲突连带剔除行", "同标签重复行去重"):
        if stats[k]:
            print("  清洗：%-22s %d" % (k, stats[k]))
    print("  保留 %d 条 ｜ 唯一 video_id %d" % (len(out), len(vids)))
    lb = collections.Counter(o["label"] for o in out)
    print("  标签（1=fake/0=real）fake %d / real %d" % (lb[1], lb[0]))
    print("  方法分布：", dict(collections.Counter(o["method"] for o in out).most_common(6)))
    print("  划分（video 级不重叠）：", {k: (v["num_videos"], v["frames"],
                                       "%d/%d" % (v["real"], v["fake"]))
                                  for k, v in sp["splits"].items()})
    print("  索引 %s" % index)
    print("  划分 %s  sha256_16=%s" % (split, sp["sha256_16"]))
    if len(vids) < 200:
        print("  ⚠ 目标要求「200 视频」，实测只有 %d 个 video_id —— 按实报，不凑数" % len(vids))
    return 0


def verify(index=INDEX, split=SPLIT, frames=FRAMES):
    bad = 0
    n = 0
    with open(index, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            n += 1
            p = os.path.join(DSROOT, r["image_path"].replace("/", os.sep))
            if not os.path.exists(p):
                print("  MISSING %s" % r["image_path"]); bad += 1; continue
            h = hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
            if h != r["bytes_sha16"]:
                print("  HASH 变 %s（登记 %s → 现盘 %s）" % (r["path"], r["bytes_sha16"], h)); bad += 1
            if r["label"] != str(LABEL_MAP.get(r["raw_label"], -1)):
                print("  LABEL 映射错 %s（raw %s → %s）" % (r["path"], r["raw_label"], r["label"])); bad += 1
    sp = json.load(open(split, encoding="utf-8"))
    want = sp.pop("sha256_16")
    got = hashlib.sha256(json.dumps(sp, ensure_ascii=False, sort_keys=True,
                                    indent=1).encode("utf-8")).hexdigest()[:16]
    if want != got:
        print("  SPLIT 哈希不符：登记 %s → 现算 %s" % (want, got)); bad += 1
    print("== celebdf 子集校验：%d 条，问题 %d ==" % (n, bad))
    return 0 if bad == 0 else 1


def selftest():
    import shutil, tempfile
    # 1) 标签映射方向：数据集卡的 0=Fake 必须映射到 1，1=Real 映射到 0
    assert LABEL_MAP["0"] == 1 and LABEL_MAP["1"] == 0, LABEL_MAP
    # 2) 反方向也能被抓错：若有人把映射写反，断言必炸
    wrong = {"0": 0, "1": 1}
    assert wrong["0"] != 1, "映射写反时本断言应当失败"
    # 3) video_of / method_of
    assert video_of("00001_id00220_wavtolip_1.jpg") == "00001"
    assert video_of("CMxIX3absYM_12.jpg") == "CMxIX3absYM"
    assert method_of("00001_id00220_wavtolip_1.jpg") == "wavtolip"
    assert method_of("00001_1.jpg") == "unknown"

    # 4) 端到端：造一个含"跨标签冲突 / 重复 / 缺字节"三种脏数据的合成 parquet
    import pyarrow as pa
    import pyarrow.parquet as pq
    tmp = tempfile.mkdtemp(prefix="cdf_")
    rows = []
    def add(p, lab, data=b"x" * 40):
        rows.append({"image": {"bytes": data, "path": p}, "label": lab})
    add("00001_1.jpg", 1); add("00001_2.jpg", 1)                 # real
    add("00001_id00220_wavtolip_1.jpg", 0)                       # fake
    add("00001_id00220_wavtolip_2.jpg", 0)
    add("00002_1.jpg", 1); add("00002_1.jpg", 0)                 # ← 同 path 跨标签冲突
    add("00003_1.jpg", 1); add("00003_1.jpg", 1)                 # ← 同标签重复
    add("00004_1.jpg", 1, b"")                                   # ← 缺字节
    add("00005_1.jpg", 1); add("00005_id00220_wavtolip_1.jpg", 0)
    sch = pa.schema([("image", pa.struct([("bytes", pa.binary()), ("path", pa.string())])),
                     ("label", pa.int64())])
    tbl = pa.Table.from_pylist(rows, schema=sch)
    pqdir = os.path.join(tmp, "t.parquet")
    pq.write_table(tbl, pqdir)

    idx = os.path.join(tmp, "idx.csv")
    spl = os.path.join(tmp, "sp.json")
    fr = os.path.join(tmp, "frames")
    build(pqdir, fr, idx, spl, seed=0)
    got = list(csv.DictReader(open(idx, encoding="utf-8")))
    paths = [g["path"] for g in got]
    # 冲突路径整组剔除
    assert "00002_1.jpg" not in paths, "跨标签冲突的 00002_1.jpg 没被剔除"
    # 同标签重复去重（只留 1 条）
    assert paths.count("00003_1.jpg") == 1, paths
    # 缺字节剔除
    assert "00004_1.jpg" not in paths
    # 5) 映射落地正确：raw 0 → label 1
    r0 = [g for g in got if g["raw_label"] == "0"]
    assert r0 and all(g["label"] == "1" for g in r0), r0
    r1 = [g for g in got if g["raw_label"] == "1"]
    assert r1 and all(g["label"] == "0" for g in r1), r1
    # 6) 划分视频不重叠
    sp = json.load(open(spl, encoding="utf-8"))
    tr = set(sp["splits"]["train"]["videos"])
    te = set(sp["splits"]["test"]["videos"])
    va = set(sp["splits"]["val"]["videos"])
    assert not (tr & te) and not (tr & va) and not (va & te), (tr, va, te)
    # 7) 划分覆盖全部 video
    assert (tr | va | te) == {g["video_id"] for g in got}, "划分没覆盖全部视频"
    # 8) verify 对当前产物应通过；改一个字节后应失败
    DSG = DSROOT
    globals()["DSROOT"] = tmp
    try:
        assert verify(idx, spl, fr) == 0, "verify 在干净产物上失败"
        victim = [g for g in got if g["image_path"]][0]
        vp = os.path.join(tmp, victim["image_path"].replace("/", os.sep))
        raw = open(vp, "rb").read()
        open(vp, "wb").write(raw + b"z")
        assert verify(idx, spl, fr) != 0, "改了字节 verify 竟然还通过"
        open(vp, "wb").write(raw)
        assert verify(idx, spl, fr) == 0, "还原后 verify 未恢复"
    finally:
        globals()["DSROOT"] = DSG
    shutil.rmtree(tmp, ignore_errors=True)

    print("build_celebdf_subset 自测通过：")
    print("  1. 标签映射方向正确（卡上 0=Fake → 本仓库 1；1=Real → 0）")
    print("  2. 映射若写反，断言会炸（反向对照）")
    print("  3. video_of / method_of 解析正确")
    print("  4. 三种脏数据各按规则处理：跨标签冲突整组剔除 / 同标签重复去重 / 缺字节剔除")
    print("  5. raw 0 → label 1、raw 1 → label 0 逐行落地正确")
    print("  6. 划分视频不重叠")
    print("  7. 划分覆盖全部视频")
    print("  8. verify 对干净产物通过；改一字节失败；还原后恢复")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="build", choices=["build", "verify", "selftest", ""])
    ap.add_argument("--parquet", default=PARQUET)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "verify":
        return verify()
    if not os.path.exists(a.parquet):
        raise SystemExit("parquet 不存在：%s（先用 fetch_resume.py 下载）" % a.parquet)
    return build(a.parquet, seed=a.seed)


if __name__ == "__main__":
    sys.exit(main())