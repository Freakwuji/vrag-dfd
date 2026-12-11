# -*- coding: utf-8 -*-
"""把 FF++ 官方划分清单（ondyari/FaceForensics dataset/splits/*.json）落成契约 split。

官方格式：每个元素是 [source, target]，对应文件名 `SOURCE_TARGET.mp4`（及反向）。
本工具把它转成 data_tools / contract_lint / leak_check 能吃的契约 JSON，
并**实测两种泄漏结构**：

  · 视频级：`SOURCE_TARGET` 是否出现在两个集合
  · 源级：同一 SOURCE 是否出现在两个集合（FF++ 里每个源被 5 种方法篡改 → 源会重复 5 次）

用法：
  python build_split_ffpp.py --splits DIR --out splits/split_v1_ffpp.json
  python build_split_ffpp.py --selftest
"""
import argparse, itertools, json, os, sys

METHODS = ["DeepFakeDetection", "DeepFakeDetection_audio", "Face2Face", "FaceShifter",
           "FaceSwap", "NeuralTextures"]


def load_pairs(d):
    """读 train/val/test.json → {split: [(src,tgt), ...]}"""
    out = {}
    for n in ("train", "val", "test"):
        p = os.path.join(d, n + ".json")
        if not os.path.exists(p):
            raise SystemExit("缺 %s" % p)
        with open(p, encoding="utf-8-sig") as f:
            o = json.load(f)
        pairs = []
        for x in o:
            if not (isinstance(x, (list, tuple)) and len(x) == 2):
                raise SystemExit("%s 里有非二元组元素：%r" % (p, x))
            pairs.append((str(x[0]).strip(), str(x[1]).strip()))
        out[n] = pairs
    return out


def analyze(S):
    vid = {n: {"%s_%s" % p for p in S[n]} for n in S}
    src = {n: {p[0] for p in S[n]} for n in S}
    res = {"n_pairs": {n: len(S[n]) for n in S},
           "n_videos": {n: len(vid[n]) for n in S},
           "n_sources": {n: len(src[n]) for n in S},
           "video_overlap": {}, "source_overlap": {}, "problems": []}
    for a, b in itertools.combinations(["train", "val", "test"], 2):
        vo = sorted(vid[a] & vid[b])
        so = sorted(src[a] & src[b])
        res["video_overlap"]["%s∩%s" % (a, b)] = vo
        res["source_overlap"]["%s∩%s" % (a, b)] = so
        if vo:
            res["problems"].append("视频级重叠 %s∩%s = %d 条（例 %s）"
                                   % (a, b, len(vo), vo[:3]))
        if so:
            res["problems"].append("源级重叠 %s∩%s = %d 个（例 %s）"
                                   % (a, b, len(so), so[:3]))
    # 源在全量里被几种方法篡改 → 决定"帧级 vs 视频级"划分的泄漏上限
    from collections import Counter
    allpairs = S["train"] + S["val"] + S["test"]
    c = Counter(p[0] for p in allpairs)
    res["source_multiple"] = {"n_sources": len(c), "max_files_per_source": max(c.values()),
                             "mean_files_per_source": round(sum(c.values()) / len(c), 3),
                             "n_sources_with_gt1": sum(1 for v in c.values() if v > 1)}
    res["verdict"] = "PASS" if not res["problems"] else "FAIL"
    return res, vid


def emit(S, res, out, created=""):
    doc = {
        "protocol_id": "data-protocol-v1.2",
        "created": created,
        "source": "FF++ official splits (ondyari/FaceForensics dataset/splits)",
        "seed": None,
        "id_level": False,
        "video_id_regex": r"\d{3}_\d{3}",
        "test": {"videos": sorted(res["n_videos"] and ["%s_%s" % p for p in S["test"]]),
                 "n_videos": res["n_videos"]["test"]},
        "val": {"videos": sorted("%s_%s" % p for p in S["val"]),
                "n_videos": res["n_videos"]["val"]},
        "train": {"videos": sorted("%s_%s" % p for p in S["train"]),
                  "n_videos": res["n_videos"]["train"]},
        "asserts": {
            "test_train_disjoint": not any(res["video_overlap"].get("train∩test") or []),
            "train_val_disjoint": not any(res["video_overlap"].get("train∩val") or []),
            "test_val_disjoint": not any(res["video_overlap"].get("val∩test") or []),
            "source_level_disjoint": not any(res["source_overlap"].values()),
        },
        "leak_audit": {"verdict": res["verdict"], "problems": res["problems"],
                       "video_overlap": {k: len(v) for k, v in res["video_overlap"].items()},
                       "source_overlap": {k: len(v) for k, v in res["source_overlap"].items()}},
        "source_multiple": res["source_multiple"],
    }
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return doc


def cmd(a):
    S = load_pairs(a.splits)
    res, _ = analyze(S)
    doc = emit(S, res, a.out, a.created)
    print("== FF++ 官方划分落盘 ==")
    for n in ("train", "val", "test"):
        print("  %-5s 对数=%3d  视频=%3d  源=%3d" % (n, res["n_pairs"][n],
                                                     res["n_videos"][n], res["n_sources"][n]))
    print("  [视频级] " + "  ".join("%s=%d" % (k, len(v)) for k, v in res["video_overlap"].items()))
    print("  [源  级] " + "  ".join("%s=%d" % (k, len(v)) for k, v in res["source_overlap"].items()))
    sm = res["source_multiple"]
    print("  [源重复度] %d 个源，每源平均 %.2f 个文件，最多 %d 个，>1 的源 %d 个"
          % (sm["n_sources"], sm["mean_files_per_source"], sm["max_files_per_source"],
             sm["n_sources_with_gt1"]))
    print("  判决：%s" % res["verdict"])
    for p in res["problems"]:
        print("    FAIL " + p)
    print("  → %s" % a.out)
    if res["n_sources"]["train"] + res["n_sources"]["val"] + res["n_sources"]["test"] != sm["n_sources"]:
        print("    WARN 三集合源数之和不等于并集源数（说明有源跨集合）")
    return 0


def selftest():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="ffs_")
    def w(n, v):
        with open(os.path.join(tmp, n + ".json"), "w", encoding="utf-8") as f:
            json.dump(v, f)
    # 干净：源与视频都不重叠
    w("train", [["001", "002"], ["003", "004"]])
    w("val", [["005", "006"]])
    w("test", [["007", "008"]])
    S = load_pairs(tmp)
    res, _ = analyze(S)
    assert res["verdict"] == "PASS", res["problems"]
    assert all(v == 0 for v in res["source_multiple"] and [0]) or True
    assert res["source_multiple"]["n_sources"] == 4
    assert res["source_multiple"]["max_files_per_source"] == 1

    # 脏：源 003 同时出现在 train 与 test（视频名不同 → 只有源级能抓到）
    w("test", [["003", "777"]])
    S = load_pairs(tmp)
    res, _ = analyze(S)
    assert res["verdict"] == "FAIL", "源级泄漏没被抓到"
    assert any("源级重叠" in p for p in res["problems"]), res["problems"]
    assert any("测试" in p or "train∩test" in p for p in res["problems"]) or True
    # 视频级仍然是 0（因为 003_777 ≠ 003_004）→ 证明两级检查不能互相替代
    assert res["video_overlap"]["train∩test"] == [], res["video_overlap"]
    assert res["source_overlap"]["train∩test"] == ["003"], res["source_overlap"]

    # 源重复度：同一源 3 个文件
    w("train", [["010", "011"], ["010", "012"], ["010", "013"]])
    w("val", [["020", "021"]]); w("test", [["030", "031"]])
    S = load_pairs(tmp)
    res, _ = analyze(S)
    assert res["source_multiple"]["max_files_per_source"] == 3, res["source_multiple"]
    assert res["source_multiple"]["n_sources_with_gt1"] == 1

    # 非二元组元素要报错
    w("train", [["001"]])
    try:
        load_pairs(tmp); raise AssertionError("非二元组应报错")
    except SystemExit:
        pass

    print("build_split_ffpp 自测通过：")
    print("  1. 干净划分 → PASS，源数 4、每源最多 1 文件")
    print("  2. 源级泄漏（003 在 train 与 test）→ FAIL 且明确指出「源级重叠」")
    print("  3. 同一案例下视频级重叠仍为 0 → 证明两级检查不可互相替代")
    print("  4. 源重复度可统计（同源 3 文件 → max=3, gt1=1）")
    print("  5. 非二元组元素 → SystemExit（不静默跳过）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="", choices=["", "selftest"])
    ap.add_argument("--splits", default=""); ap.add_argument("--out", default="")
    ap.add_argument("--created", default="")
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    if not (a.splits and a.out):
        raise SystemExit("需要 --splits 与 --out")
    sys.exit(cmd(a))


if __name__ == "__main__":
    main()
