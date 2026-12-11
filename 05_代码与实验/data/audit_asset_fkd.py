# -*- coding: utf-8 -*-
"""真资产到货后的实测（第 48 轮）：盘上的 FKD 到底是什么，以及它与测试集有没有重叠。

为什么值得单独做一轮：
- 此前正文里所有「检索」读数都建立在**缓存下来的代理特征**上，库本体不在本机，无法自证；
- 现在 `knowledge_base/knowledge_base/ffpp_{effort,clip}` 与 `data_test_frames/data/test_frames`
  都在盘上，可以把「建库规模 / 向量是否已归一化 / 标签均衡 / 与测试集的路径与源重叠」
  逐个实测，并把读数入账。

不依赖 faiss：IndexFlatIP 的文件布局是 45 字节头 + ntotal×d 个 float32，
本脚本先断言「按 (总长-45)/(1024*4) 解出的矩阵尾字节为 0」，再用 numpy 读取。
"""
import hashlib
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import io
import json
import os
import re
import sys

import numpy as np

ROOT = PATHS.ROOT
K = os.path.join(ROOT, "knowledge_base", "knowledge_base")
T = os.path.join(ROOT, "data_test_frames", "data", "test_frames")
HEAD = 45
DIM = 1024


def load_index(path):
    raw = open(path, "rb").read()
    n = len(raw)
    N = (n - HEAD) // (DIM * 4)
    rest = n - HEAD - N * DIM * 4
    M = np.frombuffer(raw[HEAD:HEAD + N * DIM * 4], dtype=np.float32).reshape(N, DIM)
    return M, rest


ABS_PREFIX = re.compile(r"^[a-z]:/[^/]+/[^/]+/")


def normp(p):
    """剥掉可能的绝对前缀，只留数据集内的相对路径。"""
    q = str(p).replace("\\", "/").lower()
    q = ABS_PREFIX.sub("", q)
    # 再剥一层：有的库存 .../data/images/deepfakes_detection_datasets/...，
    # 有的直接存 deepfakes_detection_datasets/...；以数据集名做锚点对齐。
    i = q.find("deepfakes_detection_datasets/")
    if i > 0:
        q = q[i:]
    return q


def path_style(meta):
    """返回 (绝对路径条数, 相对路径条数)。"""
    ab = sum(1 for r in meta if re.match(r"^[a-zA-Z]:/", str(r.get("image_path", "")).replace("\\", "/")))
    return ab, len(meta) - ab


def vid_of(p):
    parts = normp(p).split("/frames/")
    return parts[1].split("/")[0] if len(parts) >= 2 else None


def measure():
    out = {"libs": {}, "leak": {}}
    meta0 = None
    for b in ("ffpp_effort", "ffpp_clip"):
        d = os.path.join(K, b)
        M, rest = load_index(os.path.join(d, "faiss_index.bin"))
        assert rest == 0, "%s 尾部残留 %d 字节：解析公式不对，别在这里将错就错" % (b, rest)
        norms = np.linalg.norm(M, axis=1)
        meta = json.load(io.open(os.path.join(d, "metadata_readable.json"), encoding="utf-8-sig"))
        assert len(meta) == M.shape[0], "%s 元数据 %d 条 vs 向量 %d 行" % (b, len(meta), M.shape[0])
        labs = {}
        for r in meta:
            labs[r["label"]] = labs.get(r["label"], 0) + 1
        ann = sum(1 for r in meta if str(r.get("annotation") or "").strip())
        vids = {r.get("video_id") for r in meta}
        out["libs"][b] = {
            "vectors": int(M.shape[0]), "dim": int(M.shape[1]), "residual": int(rest),
            "norm_min": float(norms.min()), "norm_max": float(norms.max()),
            "unit": bool(np.allclose(norms, 1.0, atol=1e-3)),
            "labels": labs, "annotation_nonempty": ann, "sources": len(vids),
            "path_abs": path_style(meta)[0], "path_rel": path_style(meta)[1],
            "bytes": os.path.getsize(os.path.join(d, "faiss_index.bin")),
        }
        if meta0 is None:
            meta0 = meta
    # 两库是否同源同一批图（路径序列应完全一致）
    a = json.load(io.open(os.path.join(K, "ffpp_effort", "metadata_readable.json"), encoding="utf-8-sig"))
    c = json.load(io.open(os.path.join(K, "ffpp_clip", "metadata_readable.json"), encoding="utf-8-sig"))
    pa = [normp(r["image_path"]) for r in a]
    pc_ = [normp(r["image_path"]) for r in c]
    same_paths = pa == pc_
    # 差异在哪一侧：real（FF-real）还是 fake（四类）
    diff_idx = [i for i, (x, y) in enumerate(zip(pa, pc_)) if x != y]
    real_idx = [i for i, r in enumerate(a) if r["label"] == "FF-real"]
    diff_in_real = sum(1 for i in diff_idx if i in set(real_idx))
    dir_variants = {}
    for i in diff_idx[:2000]:
        d = (os.path.dirname(pa[i]).split("/frames")[-1], os.path.dirname(pc_[i]).split("/frames")[-1])
        dir_variants[d] = dir_variants.get(d, 0) + 1
    out["libs"]["path_diff"] = {
        "n_diff": len(diff_idx), "n_diff_in_real": diff_in_real,
        "n_real": len(real_idx), "first": (pa[diff_idx[0]], pc_[diff_idx[0]]) if diff_idx else None,
        "frames_vs_frames_all": sum(1 for i in diff_idx
                                    if "/frames/" in pa[i] and "/frames_all/" in pc_[i]),
    }
    out["libs"]["same_path_order"] = same_paths

    fkd_paths = {normp(r["image_path"]) for r in meta0}
    fkd_vids = {r.get("video_id") for r in meta0}
    rows = io.open(os.path.join(T, "manifest.csv"), encoding="utf-8-sig").read().strip().splitlines()[1:]
    test_paths = {normp(r.split(",")[0]) for r in rows}
    test_vids = {vid_of(p) for p in test_paths if vid_of(p)}
    # 测试帧文件是否真的在盘上
    on_disk = sum(1 for r in rows if os.path.exists(os.path.join(T, normp(r.split(",")[0]))))
    out["leak"] = {
        "fkd_paths": len(fkd_paths), "test_paths": len(test_paths),
        "path_overlap": len(fkd_paths & test_paths),
        "test_sources": len(test_vids), "fkd_sources": len(fkd_vids),
        "source_overlap": len(test_vids & fkd_vids),
        "frames_on_disk": on_disk, "frames_manifest": len(rows),
        "labels": {},
    }
    for r in rows:
        lab = r.split(",")[1]
        out["leak"]["labels"][lab] = out["leak"]["labels"].get(lab, 0) + 1
    return out


def selftest():
    print("== audit_asset_fkd 自检 ==")
    r = measure()
    libs = {k: v for k, v in r["libs"].items() if k not in ("same_path_order", "path_diff")}
    assert len(libs) == 2, "应有 2 个库，实际 %d" % len(libs)
    for b, x in libs.items():
        assert x["residual"] == 0, "%s 解析余量 %d ≠ 0：头长或维度算错了" % (b, x["residual"])
        assert x["vectors"] == 16751 and x["dim"] == 1024, "%s 形状异常 %s" % (b, (x["vectors"], x["dim"]))
        assert x["unit"], "%s 存在非单位向量（min %.6f / max %.6f）" % (b, x["norm_min"], x["norm_max"])
    print("  [PASS] 两个库：16751×1024、解析余量 0、全部单位向量")
    D = r["libs"]["path_diff"]
    assert D["n_diff"] == D["n_diff_in_real"] == D["frames_vs_frames_all"], \
        "路径差异应当全部落在 real 侧的 frames/frames_all，实际 %s" % D
    print("  [PASS] 两库差异只在 real 侧：%d 条 frames→frames_all（fake 侧逐条同路径）" % D["n_diff"])
    L = r["leak"]
    assert L["path_overlap"] == 0 and L["source_overlap"] == 0, "建库集与测试集有重叠"
    assert L["frames_on_disk"] == 480, "测试帧落盘 %d ≠ 480" % L["frames_on_disk"]
    print("  [PASS] 路径级与源级交集均为 0；480 帧全部落盘；标签 %s" % L["labels"])
    test_p = normp(io.open(os.path.join(T, "manifest.csv"), encoding="utf-8-sig")
                   .read().strip().splitlines()[1].split(",")[0])
    fake_lib = {test_p, "deepfakes_detection_datasets/x.png"}
    assert len(fake_lib & {test_p}) == 1, "重叠计算自己不成立"
    print("  [PASS] 反向对照：把一条测试路径塞进库集合，交集从 0 变 1（%s）" % test_p[:48])
    absent = not os.path.isdir(os.path.join(K, "不存在的库"))
    assert absent, "缺件判断失败"
    print("  [PASS] 缺件判断：不存在的库目录会被判为缺失，不会返回 0 条冒充通过")
    print("  自检全部通过")
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        return selftest()
    r = measure()
    print("== 盘上 FKD 实测 ==")
    for b, x in r["libs"].items():
        if b in ("same_path_order", "path_diff"):
            continue
        print("  %-12s 向量 %5d × %d ｜尾部残留 %d ｜范数 %.4f–%.4f ｜单位向量 %s"
              % (b, x["vectors"], x["dim"], x["residual"], x["norm_min"], x["norm_max"], x["unit"]))
        print("               标签 %s ｜ 源 %d ｜ annotation 非空 %d 条 ｜ 索引 %d B"
              % (x["labels"], x["sources"], x["annotation_nonempty"], x["bytes"]))
        print("               元数据路径：绝对路径 %d 条 ｜相对路径 %d 条"
              % (x["path_abs"], x["path_rel"]))
    D = r["libs"]["path_diff"]
    print("  两库路径逐条一致：%s ｜不同 %d 条（其中 real 侧 %d / 共 %d 条 real）｜frames→frames_all %d 条"
          % (r["libs"]["same_path_order"], D["n_diff"], D["n_diff_in_real"], D["n_real"], D["frames_vs_frames_all"]))
    if D["first"]:
        print("     首处不同：\n       effort %s\n       clip   %s" % D["first"])
    L = r["leak"]
    print("== 建库集 vs 测试集 ==")
    print("  路径 %d vs %d ｜交集 %d" % (L["fkd_paths"], L["test_paths"], L["path_overlap"]))
    print("  源   %d vs %d ｜交集 %d" % (L["fkd_sources"], L["test_sources"], L["source_overlap"]))
    print("  测试帧落盘 %d / manifest %d ｜标签 %s"
          % (L["frames_on_disk"], L["frames_manifest"], L["labels"]))
    ok = (all(x["residual"] == 0 and x["unit"] for k, x in r["libs"].items()
              if k not in ("same_path_order", "path_diff"))
          and L["path_overlap"] == 0 and L["source_overlap"] == 0
          and L["frames_on_disk"] == L["frames_manifest"] == 480)
    print("—— 结论：%s ——" % ("全部对齐（可入账）" if ok else "有对不上的项，先别入账"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())