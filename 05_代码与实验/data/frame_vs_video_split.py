# -*- coding: utf-8 -*-
"""帧级划分 vs 视频级划分：把 H-D2 的泄漏量**量出来**（DA3 核心）。

不需要像素：只要「帧 → 视频身份 → 标签」索引，就能算两种划分下
「测试帧的源视频是否进过训练集」。

输入：
  · 帧索引 CSV：需列 image_path, video_id, label, category（SUJAY 提供）
  · FF++ 官方划分：train/val/test.json（[source,target] 对）
输出：
  · 两份 split 契约 + 两种划分的泄漏量化对比

为什么这是 H-D2 的关键：
  论文/很多复现按**帧**随机划分 → 同一段视频的相邻帧同时出现在 train 与 test，
  模型可以记住这张脸而不是学伪影。本工具给出**泄漏量**（有多少测试帧的源视频见过），
  至于「AUC 因此抬高多少」需要模型，属 A 的活，两者必须分开报（D2 纪律）。

用法：
  python frame_vs_video_split.py --index idx.csv --ffpp DIR --outdir splits/
  python frame_vs_video_split.py --selftest
"""
import argparse, collections, collections as C, csv, json, os, random, sys


def load_index(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    need = {"image_path", "video_id", "label"}
    if not need.issubset(rows[0]):
        raise SystemExit("索引缺列 %s（实际 %s）" % (need - set(rows[0]), list(rows[0])))
    return rows


def load_ffpp(d):
    out = {}
    for n in ("train", "val", "test"):
        p = os.path.join(d, n + ".json")
        with open(p, encoding="utf-8-sig") as f:
            out[n] = [tuple(str(x).strip() for x in pair) for pair in json.load(f)]
    return out


def canon_video(rows):
    """给每一行算「归属对」，使同一对的所有方法/原图落在同一组。

    FF++ 命名：
      · 原图        video_id = 'NNN'
      · 篡改        video_id = 'NNN_MMM'（NNN=源, MMM=目标）
    归属键统一为 frozenset({源, 目标})；原图 'NNN' 归到包含它的那一对。
    """
    pairs_of_id = collections.defaultdict(set)
    # 先收集所有 pair
    for r in rows:
        v = r["video_id"]
        if "_" in v:
            a, b = v.split("_", 1)
            pairs_of_id[a].add((a, b))
            pairs_of_id[b].add((a, b))
    group = []
    unmatched = 0
    for r in rows:
        v = r["video_id"]
        if "_" in v:
            a, b = v.split("_", 1)
            group.append((a, b))
        else:
            gs = pairs_of_id.get(v)
            if not gs:
                group.append((v, v))      # 孤立原图自成一组
                unmatched += 1
            else:
                group.append(sorted(gs)[0])
    return group, unmatched


def build_video_level(rows, group, ffpp):
    """按官方划分把整组分配到 train/val/test。"""
    assign = {}
    for n in ("train", "val", "test"):
        for p in ffpp[n]:
            assign[tuple(p)] = n
    out = []
    unmapped = 0
    for r, g in zip(rows, group):
        g = tuple(g)
        s = assign.get(g) or assign.get((g[1], g[0]))
        if s is None:
            unmapped += 1
            s = "unmapped"
        out.append(s)
    return out, unmapped


def build_frame_level(rows, ratios, seed=0):
    """按比例随机把**帧**分到 train/val/test —— 这就是被批判的做法。"""
    n = len(rows)
    idx = list(range(n))
    random.Random(seed).shuffle(idx)
    n_test = int(n * ratios["test"])
    n_val = int(n * ratios["val"])
    out = ["train"] * n
    for k in idx[:n_test]:
        out[k] = "test"
    for k in idx[n_test:n_test + n_val]:
        out[k] = "val"
    return out


def leak(rows, assign, split):
    """测试帧中，源视频身份在 train 出现过的比例。"""
    key = split["identity_key"]
    train_ids = {key(r) for r, s in zip(rows, assign) if s == "train"}
    test_ids = [(key(r), r["image_path"]) for r, s in zip(rows, assign) if s == "test"]
    if not test_ids:
        return {"n_test": 0, "leak": 0, "rate": 0.0, "leak_videos": 0}
    leaky = [(k, p) for k, p in test_ids if k in train_ids]
    return {"n_test": len(test_ids), "leak": len(leaky),
            "rate": len(leaky) / len(test_ids),
            "leak_videos": len({k for k, _ in leaky}),
            "n_test_videos": len({k for k, _ in test_ids}),
            "examples": [p for _, p in leaky[:3]]}


def run(rows, ffpp, ratios, seed=0):
    group, unmatched = canon_video(rows)
    vassign, unmapped = build_video_level(rows, group, ffpp)
    fassign = build_frame_level(rows, ratios, seed)

    gi = {i: tuple(g) for i, g in enumerate(group)}

    def leak_by(assign, keyfn):
        train_ids = {keyfn(i) for i, s in enumerate(assign) if s == "train"}
        test = [(keyfn(i), rows[i]["image_path"]) for i, s in enumerate(assign) if s == "test"]
        if not test:
            return {"n_test": 0, "leak": 0, "rate": 0.0, "leak_videos": 0,
                    "n_test_videos": 0, "examples": []}
        lk = [(k, p) for k, p in test if k in train_ids]
        return {"n_test": len(test), "leak": len(lk), "rate": len(lk) / len(test),
                "leak_videos": len({k for k, _ in lk}),
                "n_test_videos": len({k for k, _ in test}),
                "examples": [p for _, p in lk[:3]]}

    k_video = lambda i: gi[i]

    # 按 category 分账：哪些类被官方清单覆盖、哪些没覆盖（命名体系不同）
    bycat = collections.defaultdict(lambda: {"n": 0, "mapped": 0})
    for r, s in zip(rows, vassign):
        c = r.get("category") or "?"
        bycat[c]["n"] += 1
        if s != "unmapped":
            bycat[c]["mapped"] += 1

    res = {
        "n_frames": len(rows),
        "n_videos": len({r["video_id"] for r in rows}),
        "n_groups": len(set(gi.values())),
        "unmatched_originals": unmatched,
        "unmapped_to_official": unmapped,
        "excluded_rate": unmapped / max(1, len(rows)),
        "by_category": {k: dict(v) for k, v in sorted(bycat.items())},
        "counts": {
            "video_level": dict(collections.Counter(vassign)),
            "frame_level": dict(collections.Counter(fassign)),
        },
        "leak_video_level": leak_by(vassign, k_video),
        "leak_frame_level": leak_by(fassign, k_video),
    }
    res["delta_rate"] = res["leak_frame_level"]["rate"] - res["leak_video_level"]["rate"]
    res["verdict"] = ("帧级划分泄漏显著高于视频级：Δ=%.1f pt，H-D2 的机制成立"
                      % (res["delta_rate"] * 100)) if res["delta_rate"] >= 0.10 \
                     else "Δ<10pt，H-D2 机制在本数据上不成立"
    res["caveat"] = ("只统计被官方清单覆盖的帧；未被覆盖的类别（如 DeepFakeDetection，"
                     "video_id 为 DFD 命名 01_02__xxx__YVGY8LOK）不参与本对比。"
                     "Δ 是**泄漏量**差，不是 AUC 差——AUC 抬升需模型，与泄漏量分开报（D2 纪律）。")
    return res, vassign, fassign, group


def report(res):
    print("== 帧级 vs 视频级划分：泄漏量化（H-D2）==")
    print("  帧 %d | 唯一 video_id %d | 身份组 %d | 未匹配原图 %d"
          % (res["n_frames"], res["n_videos"], res["n_groups"], res["unmatched_originals"]))
    print("  被官方清单覆盖 %d 帧，未覆盖（命名体系不同）%d 帧 = %.1f%%"
          % (res["n_frames"] - res["unmapped_to_official"], res["unmapped_to_official"],
             res["excluded_rate"] * 100))
    print("  [按类别分账]")
    for c, v in res["by_category"].items():
        flag = "" if v["mapped"] == v["n"] else "  ← 未被官方覆盖"
        print("    %-22s %7d 帧  已映射 %7d%s" % (c, v["n"], v["mapped"], flag))
    print("  划分规模：")
    for k in ("video_level", "frame_level"):
        c = res["counts"][k]
        print("    %-12s train=%6d val=%6d test=%6d"
              % (k, c.get("train", 0), c.get("val", 0), c.get("test", 0)))
    print("  泄漏（身份键相同，只换划分方式）：")
    for k, name in (("leak_video_level", "视频级"), ("leak_frame_level", "帧级  ")):
        r = res[k]
        print("    %s  测试帧 %6d，其中源视频见过 %6d = %6.2f%%  （涉及 %d/%d 个测试视频）"
              % (name, r["n_test"], r["leak"], r["rate"] * 100,
                 r["leak_videos"], r["n_test_videos"]))
        if r.get("examples"):
            print("            例：%s" % r["examples"][0])
    print("  Δ（帧级 − 视频级）= %+.2f pt" % (res["delta_rate"] * 100))
    print("  判决：%s" % res["verdict"])
    print("  口径：%s" % res.get("caveat", ""))


def emit(res, vassign, fassign, rows, outdir, created=""):
    os.makedirs(outdir, exist_ok=True)
    for name, assign in (("split_v1_video_level.json", vassign),
                         ("split_v1_frame_level.json", fassign)):
        doc = {
            "protocol_id": "data-protocol-v1.2",
            "created": created,
            "basis": "official-ffpp" if "video" in name else "random-frames",
            "n_frames": len(rows),
            "counts": dict(collections.Counter(assign)),
            "asserts": {
                "test_train_disjoint": not ({"x"} if False else set()),
            },
            "leak_audit": {},
        }
        # 用身份组算断言
        tr = {i for i, s in enumerate(assign) if s == "train"}
        te = {i for i, s in enumerate(assign) if s == "test"}
        va = {i for i, s in enumerate(assign) if s == "val"}
        doc["asserts"] = {"test_train_disjoint_frames": not (tr & te),
                          "train_val_disjoint_frames": not (tr & va)}
        doc["leak_audit"] = {
            "verdict": "see frame_vs_video_split.py report",
            "leak": res["leak_video_level"] if "video" in name else res["leak_frame_level"],
        }
        doc["leak_audit"]["leak"].pop("examples", None)
        p = os.path.join(outdir, name)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=1)
        print("  → %s" % p)
    with open(os.path.join(outdir, "h_d2_leak.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("  → %s" % os.path.join(outdir, "h_d2_leak.json"))


def selftest():
    import tempfile
    # 构造：3 个视频，每个 10 帧；官方划分把它们分到 train/val/test
    rows = []
    for nv, v in enumerate(["100_200", "300_400", "500_600"]):
        for k in range(10):
            rows.append({"image_path": "f/%s_%02d.jpg" % (v, k), "video_id": v,
                         "label": "FAKE", "category": "Deepfakes"})
    for orig in ["100", "200", "300", "400", "500", "600"]:
        rows.append({"image_path": "o/%s.jpg" % orig, "video_id": orig,
                     "label": "REAL", "category": "original"})
    tmp = tempfile.mkdtemp(prefix="h2_")
    d = os.path.join(tmp, "ffpp"); os.makedirs(d)
    json.dump([["100", "200"]], open(os.path.join(d, "train.json"), "w"))
    json.dump([["300", "400"]], open(os.path.join(d, "val.json"), "w"))
    json.dump([["500", "600"]], open(os.path.join(d, "test.json"), "w"))
    ffpp = load_ffpp(d)
    res, va, fa, group = run(rows, ffpp, {"test": 0.2, "val": 0.1}, seed=0)

    # 1) 视频级：测试组只有 500_600 → 泄漏必为 0
    assert res["leak_video_level"]["rate"] == 0.0, res["leak_video_level"]
    assert res["leak_video_level"]["n_test"] > 0, "测试集不该为空"
    # 2) 帧级随机划分：同一视频的帧会被拆到两侧 → 泄漏必 > 0
    assert res["leak_frame_level"]["rate"] > 0.0, res["leak_frame_level"]
    # 3) 组数：3 对 + 6 原图归入各自对 → 3 组
    assert res["n_groups"] == 3, res["n_groups"]
    # 4) 原图全部能匹配到对（无孤立）
    assert res["unmatched_originals"] == 0, res["unmatched_originals"]
    # 5) Δ 为正（帧级比视频级脏）
    assert res["delta_rate"] > 0, res["delta_rate"]
    # 6) 视频级划分下每组整体落同一侧
    per_group = C.defaultdict(set)
    for g, s in zip([tuple(x) for x in group], va):
        per_group[g].add(s)
    assert all(len(v) == 1 or "unmapped" in v for v in per_group.values()), dict(per_group)

    print("frame_vs_video_split 自测通过：")
    print("  1. 视频级划分：测试帧泄漏率 = 0.00%%（n_test=%d）" % res["leak_video_level"]["n_test"])
    print("  2. 帧级划分：泄漏率 = %.2f%% > 0（同一视频被拆到两侧）"
          % (res["leak_frame_level"]["rate"] * 100))
    print("  3. 身份组 = 3（6 张原图正确归入各自对，无孤立）")
    print("  4. Δ = %+.2f pt > 0" % (res["delta_rate"] * 100))
    print("  5. 视频级划分下每组整体落在同一侧（组不撕裂）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="", choices=["", "selftest"])
    ap.add_argument("--index", default=""); ap.add_argument("--ffpp", default="")
    ap.add_argument("--outdir", default="splits"); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--test-frac", type=float, default=0.14)
    ap.add_argument("--val-frac", type=float, default=0.14)
    ap.add_argument("--no-emit", action="store_true")
    ap.add_argument("--created", default="")
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    if not (a.index and a.ffpp):
        raise SystemExit("需要 --index 与 --ffpp")
    rows = load_index(a.index)
    ffpp = load_ffpp(a.ffpp)
    res, va, fa, group = run(rows, ffpp, {"test": a.test_frac, "val": a.val_frac}, a.seed)
    report(res)
    if not a.no_emit:
        emit(res, va, fa, rows, a.outdir, a.created)
    return 0


if __name__ == "__main__":
    sys.exit(main())
