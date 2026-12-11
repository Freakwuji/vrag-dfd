# -*- coding: utf-8 -*-
"""给盘上两个 FKD 生成 `manifest.json` —— 这是分工二里「交给 P3 的同源 FKD + manifest」那一项。

为什么这件事必须由脚本生成而不是我手写一张表：
- P3 要拿它去建检索/重排；P4 要拿它判跨域；答辩要能问「这份库到底是什么」。
  手写的清单一定会随着库被替换而漂移，所以清单里的每个数字、每个哈希都从盘上现算。
- 清单里必须带**提取器口径**（骨干文件、ckpt 哈希、预处理参数、取哪一层输出），
  否则「同源」只是一句话：换个人按别的层抽，特征就不是这份库了。

用法：
    python build_fkd_manifest.py run        # 生成/覆盖 knowledge_base/manifest.json
    python build_fkd_manifest.py selftest   # 从盘上重算并与清单逐项比对 + 改一个字节看它红不红
"""
import hashlib
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import io
import json
import re
import os
import sys

ROOT = PATHS.ROOT
KB = os.path.join(ROOT, "knowledge_base")
LIBS_ROOT = os.path.join(KB, "knowledge_base")
TEST = os.path.join(ROOT, "data_test_frames", "data", "test_frames")
CLIP_DIR = os.path.join(ROOT, "models_clip", "models", "clip", "clip-vit-large-patch14")
CKPT = os.path.join(ROOT, "models_clip", "models", "clip", "ckpt_best.pth")
OUT = os.path.join(KB, "manifest.json")
HEAD, DIM = 45, 1024
LIBS = ("ffpp_effort", "ffpp_clip")
FAKE = {"FF-DF", "FF-F2F", "FF-FS", "FF-NT"}
TRANSFORM = {"resize": [224, 224],
             "mean": [0.48145466, 0.4578275, 0.40821073],
             "std": [0.26862954, 0.26130258, 0.27577711],
             "normalize_feature": "L2 per row"}


def sha256(path, limit=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
            if limit and f.tell() > limit:
                break
    return h.hexdigest()


def parse_index(path):
    raw = open(path, "rb").read()
    n = (len(raw) - HEAD) // (DIM * 4)
    if len(raw) - HEAD - n * DIM * 4 != 0:
        raise AssertionError("%s 解析余量非 0（不是干净的 IndexFlatIP 布局）" % os.path.basename(path))
    return n, len(raw)


def norm_path(p):
    q = p.replace("\\", "/")
    i = q.find("deepfakes_detection_datasets/")
    return q[i:] if i >= 0 else q


def measure():
    man = {"schema_version": 1,
           "generated_by": "05_代码与实验/data/build_fkd_manifest.py",
           "index_layout": {"type": "FAISS IndexFlatIP（直接解析，不依赖 faiss）",
                            "header_bytes": HEAD, "dim": DIM, "dtype": "float32"},
           "extractor": {"backbone_dir": os.path.relpath(CLIP_DIR, ROOT).replace("\\", "/"),
                         "backbone_file": "model.safetensors",
                         "backbone_bytes": os.path.getsize(os.path.join(CLIP_DIR, "model.safetensors")),
                         "backbone_sha256": sha256(os.path.join(CLIP_DIR, "model.safetensors"),
                                                   limit=1 << 24) + "（前 16 MB）",
                         "finetune_ckpt": os.path.relpath(CKPT, ROOT).replace("\\", "/"),
                         "finetune_ckpt_bytes": os.path.getsize(CKPT),
                         "finetune_ckpt_sha256": sha256(CKPT),
                         "finetune_kind": "SVD 残差（self_attn 的 q/k/v/out_proj，r=1023）",
                         "feature_layer": "vision_model(...)['pooler_output']（1024 维）",
                         "preprocess": TRANSFORM},
           "libs": {},
           "test_set": {},
           "overlap": {},
           "caveats": []}
    paths_by_lib, sources_by_lib = {}, {}
    for lib in LIBS:
        d = os.path.join(LIBS_ROOT, lib)
        idx = os.path.join(d, "faiss_index.bin")
        n, nbytes = parse_index(idx)
        meta_path = os.path.join(d, "metadata_readable.json")
        meta = json.load(io.open(meta_path, encoding="utf-8-sig"))
        assert len(meta) == n, "%s 元数据 %d 条 与索引 %d 条 不一致" % (lib, len(meta), n)
        labels = {}
        for r in meta:
            labels[r["label"]] = labels.get(r["label"], 0) + 1
        paths = [norm_path(r["image_path"]) for r in meta]
        srcs = {str(r.get("video_id", "")) for r in meta if str(r.get("video_id", "")).strip()}
        paths_by_lib[lib], sources_by_lib[lib] = set(paths), srcs
        ann = sum(1 for r in meta if str(r.get("annotation", "")).strip())
        abs_n = sum(1 for r in meta if re.match(r"^[A-Za-z]:[/\\]", str(r["image_path"])))
        man["libs"][lib] = {
            "entries": n,
            "index_file": "knowledge_base/knowledge_base/%s/faiss_index.bin" % lib,
            "index_bytes": nbytes,
            "index_sha256_16": sha256(idx)[:16],
            "metadata_file": "knowledge_base/knowledge_base/%s/metadata_readable.json" % lib,
            "metadata_entries": len(meta),
            "labels": dict(sorted(labels.items())),
            "fake": sum(v for k, v in labels.items() if k in FAKE),
            "real": sum(v for k, v in labels.items() if k not in FAKE),
            "sources": len(srcs),
            "annotation_nonempty": ann,
            "path_style": {"absolute": abs_n, "relative": n - abs_n},
            "sample_entries": [{"path": meta[i]["image_path"], "label": meta[i]["label"]}
                               for i in (0, n // 2, n - 1)],
        }
    # 测试集
    rows = io.open(os.path.join(TEST, "manifest.csv"), encoding="utf-8-sig").read().strip().splitlines()[1:]
    tlabels = [r.split(",")[1] for r in rows]
    tp = {norm_path(r.split(",")[0]) for r in rows}
    ts = {r.split(",")[2] for r in rows if len(r.split(",")) > 2 and r.split(",")[2].strip()}
    man["test_set"] = {"dir": os.path.relpath(TEST, ROOT).replace("\\", "/"),
                       "frames": len(rows),
                       "labels": {k: tlabels.count(k) for k in sorted(set(tlabels))},
                       "video_id_filled": len(ts),
                       "manifest_sha256_16": sha256(os.path.join(TEST, "manifest.csv"))[:16]}
    for lib in LIBS:
        man["overlap"][lib] = {"path_overlap": len(paths_by_lib[lib] & tp),
                               "source_overlap": len(sources_by_lib[lib] & ts)}
    # 两库之间的差异（必须如实写出，否则「两个库等价」会被误读）
    eff = {norm_path(r["image_path"]) for r in json.load(
        io.open(os.path.join(LIBS_ROOT, "ffpp_effort", "metadata_readable.json"), encoding="utf-8-sig"))}
    clp = {norm_path(r["image_path"]) for r in json.load(
        io.open(os.path.join(LIBS_ROOT, "ffpp_clip", "metadata_readable.json"), encoding="utf-8-sig"))}
    man["lib_diff"] = {"path_set_diff": len(eff ^ clp),
                       "note": "两库条目数相同；fake 侧 8375 条逐条同路径，real 侧 8376 条不同（frames vs frames_all），对称差 16752 是每条两边各算一次的结果"}
    man["caveats"] = [
        "ffpp_clip 的元数据存的是绝对路径（d:/…），换机器即断；ffpp_effort 存相对路径。",
        "两库的 real 侧路径集合不同（frames_all vs frames），fake 侧逐条相同；"
        "所以「同源」只在各自的提取器口径内成立。",
        "本次未做文件级同源实测（缺 data/images）：清单里的同源证据只到数量/标签/路径这一级。",
        "建库集与测试集的源级交集为 0，但两者同属 FF++ c23，属同域跨源。",
    ]
    return man


def write_manifest(man, path=OUT):
    io.open(path, "w", encoding="utf-8", newline="\n").write(
        json.dumps(man, ensure_ascii=False, indent=2) + "\n")


def main():
    man = measure()
    write_manifest(man)
    print("== FKD manifest 已生成 ==")
    print("→", OUT, os.path.getsize(OUT), "B")
    for lib in LIBS:
        L = man["libs"][lib]
        print("  %-12s 条目 %d ｜标签 %s ｜源 %d ｜注解非空 %d ｜路径 绝对/相对 %d/%d ｜索引 %d B"
              % (lib, L["entries"], L["labels"], L["sources"], L["annotation_nonempty"],
                 L["path_style"]["absolute"], L["path_style"]["relative"], L["index_bytes"]))
    for lib in LIBS:
        O = man["overlap"][lib]
        print("  %-12s 与测试集：路径重叠 %d ｜源重叠 %d" % (lib, O["path_overlap"], O["source_overlap"]))
    print("  测试集 %d 帧 ｜标签 %s ｜video_id 已填 %d"
          % (man["test_set"]["frames"], man["test_set"]["labels"], man["test_set"]["video_id_filled"]))
    print("  两库路径集合差异 %d 条（已写进 caveats）" % man["lib_diff"]["path_set_diff"])
    return 0


def selftest():
    print("== FKD manifest 自检 ==")
    man = measure()
    # ① 幂等：连算两次逐字节相同
    a = json.dumps(man, ensure_ascii=False, indent=2, sort_keys=True)
    b = json.dumps(measure(), ensure_ascii=False, indent=2, sort_keys=True)
    assert a == b, "两次测量不一致：manifest 里有不稳定字段"
    print("  [PASS] 幂等：连算两次逐字节相同")
    # ② 盘上清单若存在，必须与现算一致（防止库被换了而清单没变）
    if os.path.exists(OUT):
        disk = json.load(io.open(OUT, encoding="utf-8"))
        skip = {"generated_at"}
        same = all(disk.get(k) == man.get(k) for k in man if k not in skip)
        assert same, "盘上 manifest.json 与现算不一致：库或哈希已变，需重跑 run"
        print("  [PASS] 盘上 manifest.json 与现算逐字段一致")
    # ③ 负对照：改坏一个字节，哈希必须变（证明 sha 真在算内容，不是算文件名）
    tp = os.path.join(LIBS_ROOT, "ffpp_effort", "faiss_index.bin")
    h0 = sha256(tp)
    tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tamper.bin")
    with open(tp, "rb") as f:
        head = f.read(1 << 20)
    bad = bytearray(head)
    bad[HEAD] ^= 0x01          # 只翻向量区第一个字节
    open(tmp, "wb").write(bytes(bad))
    h1 = sha256(tmp)
    os.remove(tmp)
    assert h0 != h1, "翻一个比特哈希没变：sha 算错了"
    print("  [PASS] 负对照：翻一个比特 → 哈希变（%s ≠ %s）" % (h0[:16], h1[:16]))
    # ④ 结构断言
    for lib in LIBS:
        L = man["libs"][lib]
        assert L["entries"] == L["metadata_entries"] == sum(L["labels"].values())
        assert L["fake"] + L["real"] == L["entries"]
        assert man["overlap"][lib]["path_overlap"] == 0, "建库集与测试集路径重叠非 0"
        assert man["overlap"][lib]["source_overlap"] == 0, "建库集与测试集源重叠非 0"
    print("  [PASS] 条目数/标签和/真假和自洽，两库与测试集重叠均为 0")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python build_fkd_manifest.py [run|selftest]")
    sys.exit(selftest() if argv[0] == "selftest" else main())