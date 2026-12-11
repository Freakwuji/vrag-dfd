# -*- coding: utf-8 -*-
"""从「配对真/假 + 身份字段」的 metadata 构建 identity 级 split（DA2/DA3 真实版）。

为什么需要这个而不是 data_tools.py split：
  那个命令靠遍历目录 + 文件名正则拿 video_id；本数据集的身份在 CSV 字段里
  （target_face = 图里那张脸属于谁，source_identity = 假图里被贴上去的那张脸）。

**两条泄漏通道**（关键）：
  1. target_face 通道：同一张脸出现在 train 与 test → 经典身份泄漏。
  2. source_identity 通道：test 里的假图用了 train 里某个人的脸作为「原料」。
     这条几乎没人查，但模型可能学到"这张脸 → 一定是假的"的捷径，
     从而在 test 上虚高。本工具把两条都算出来并分别报。

输出：
  · split 契约 JSON（与 data_tools.py / contract_lint.py 同一格式）
  · per-image manifest（image_path, label, identity, video_id, evidence 占位）
  · 两条通道的泄漏量化 + 判决

用法：
  python build_split_identity.py --meta meta.csv --out splits/split_v1.json \
      --manifest manifest.jsonl --test-frac 0.2 --seed 0
  python build_split_identity.py --selftest
"""
import argparse, csv, json, os, random, sys
from collections import defaultdict

def load_meta(path):
    """读 metadata。支持两种布局：

    · **宽表（配对）**：一列 `fake_file` + 一列 `real_file`，一行 = 一对
    · **长表（逐图）**：一列 `image_path` + 一列 `label`（0/1 或 REAL/FAKE），一行 = 一张图

    两种都要有身份列（见 `ident_cols`）。返回 `(rows, layout)`。
    """
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit("metadata 为空：%s" % path)
    cols = set(rows[0])
    if {"fake_file", "real_file"}.issubset(cols):
        return rows, "wide"
    if {"image_path", "label"}.issubset(cols):
        return rows, "long"
    raise SystemExit("无法识别布局：需要 (fake_file+real_file) 或 (image_path+label)，实际列 %s"
                     % sorted(cols))


def norm_label(v):
    s = str(v).strip().upper()
    if s in ("1", "FAKE", "TRUE"):
        return 1
    if s in ("0", "REAL", "FALSE"):
        return 0
    raise SystemExit("label 无法识别：%r" % v)


def ident_cols(rows):
    """自动识别身份列（不同数据集命名不同）。"""
    cands = ["target_face", "target", "identity", "person", "subject"]
    have = list(rows[0])
    tgt = next((c for c in cands if c in have), None)
    src = next((c for c in ["source_identity", "source", "source_face"] if c in have), None)
    return tgt, src


def build(rows, test_frac=0.2, seed=0, min_imgs_per_id=2, layout="wide"):
    tgt_col, src_col = ident_cols(rows)
    if not tgt_col:
        raise SystemExit("找不到身份列，无法做 identity 级划分（现有列 %s）" % list(rows[0]))

    # 每个身份出现多少次（作为 target）
    by_id = defaultdict(list)
    for r in rows:
        by_id[str(r[tgt_col])].append(r)
    ids = sorted(k for k, v in by_id.items() if len(v) >= min_imgs_per_id)
    dropped = sorted(set(by_id) - set(ids))
    if not ids:
        raise SystemExit("可用身份为 0（%d 个身份都没有 ≥%d 张图）——拒绝产出空 split"
                         % (len(by_id), min_imgs_per_id))

    rnd = random.Random(seed)
    rnd.shuffle(ids)
    n_test = max(1, int(round(len(ids) * test_frac)))
    n_val = max(1, int(round(len(ids) * 0.1)))
    test_ids = sorted(ids[:n_test])
    val_ids = sorted(ids[n_test:n_test + n_val])
    train_ids = sorted(ids[n_test + n_val:])

    def imgs(sel):
        out = []
        for i in sel:
            for r in by_id[i]:
                if layout == "wide":
                    out.append({"image_path": r["real_file"], "label": 0,
                                "identity": i, "video_id": i, "source_identity": ""})
                    out.append({"image_path": r["fake_file"], "label": 1,
                                "identity": i, "video_id": i,
                                "source_identity": str(r.get(src_col, "")) if src_col else ""})
                else:
                    out.append({"image_path": r["image_path"], "label": norm_label(r["label"]),
                                "identity": i, "video_id": str(r.get("video_id") or i),
                                "source_identity": str(r.get(src_col, "")) if src_col else ""})
        return out

    train_i, val_i, test_i = imgs(train_ids), imgs(val_ids), imgs(test_ids)

    doc = {
        "protocol_id": "data-protocol-v1.2",
        "created": "",
        "seed": seed,
        "id_level": True,
        "id_column": tgt_col,
        "source_column": src_col or "",
        "test": {"identities": test_ids, "n_identities": len(test_ids),
                 "n_images": len(test_i), "frac": test_frac},
        "val": {"identities": val_ids, "n_identities": len(val_ids), "n_images": len(val_i)},
        "train": {"identities": train_ids, "n_identities": len(train_ids),
                  "n_images": len(train_i)},
        "asserts": {
            "test_train_disjoint": not (set(test_ids) & set(train_ids)),
            "train_val_disjoint": not (set(train_ids) & set(val_ids)),
            "test_val_disjoint": not (set(test_ids) & set(val_ids)),
        },
        "dropped_identities": dropped[:50],
        "n_dropped": len(dropped),
    }

    # 第二条通道：test 假图的 source_identity 是否出现在 train 身份里
    train_set = set(train_ids) | set(val_ids)
    leak2 = [x for x in test_i if x["label"] == 1 and x["source_identity"] in train_set]
    doc["source_channel"] = {
        "test_fakes": sum(1 for x in test_i if x["label"] == 1),
        "test_fakes_with_source_in_train": len(leak2),
        "rate": (len(leak2) / max(1, sum(1 for x in test_i if x["label"] == 1))),
        "examples": [x["image_path"] for x in leak2[:5]],
    }
    return doc, train_i, val_i, test_i


def judge(doc):
    a = doc["asserts"]
    probs = []
    if not a["test_train_disjoint"]:
        probs.append("target_face 通道泄漏：test ∩ train 非空")
    if not a["train_val_disjoint"]:
        probs.append("train ∩ val 非空")
    if not a["test_val_disjoint"]:
        probs.append("test ∩ val 非空")
    if doc["source_channel"]["rate"] >= 0.05:
        probs.append("source_identity 通道泄漏率 %.1f%% ≥5%% —— 需报告，不能与干净口径混用"
                     % (doc["source_channel"]["rate"] * 100))
    return ("PASS" if not probs else "WARN"), probs


def cmd(args):
    rows, layout = load_meta(args.meta)
    doc, tr, va, te = build(rows, args.test_frac, args.seed, args.min_imgs, layout)
    doc["layout"] = layout
    if args.created:
        doc["created"] = args.created
    verd, probs = judge(doc)
    doc["leak_audit"] = {"verdict": verd, "problems": probs}

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)

    print("== identity 级划分 ==")
    print("  metadata 行数 %d | 身份总数 %d | 可用（≥%d 图）%d | 丢弃 %d"
          % (len(rows), len({str(r[doc["id_column"]]) for r in rows}),
             args.min_imgs, doc["train"]["n_identities"] + doc["val"]["n_identities"] + doc["test"]["n_identities"],
             doc["n_dropped"]))
    print("  train: %3d 身份 / %5d 图" % (doc["train"]["n_identities"], len(tr)))
    print("  val  : %3d 身份 / %5d 图" % (doc["val"]["n_identities"], len(va)))
    print("  test : %3d 身份 / %5d 图  (held out %.0f%%)"
          % (doc["test"]["n_identities"], len(te), args.test_frac * 100))
    sc = doc["source_channel"]
    print("  [通道1 target_face] test∩train=%s  test∩val=%s"
          % (not doc["asserts"]["test_train_disjoint"], not doc["asserts"]["test_val_disjoint"]))
    print("  [通道2 source_identity] test 假图 %d 张，其中原料脸曾在 train/val 出现 %d 张 = %.1f%%"
          % (sc["test_fakes"], sc["test_fakes_with_source_in_train"], sc["rate"] * 100))
    print("  判决：%s" % verd)
    for p in probs:
        print("    WARN " + p)

    if args.manifest:
        with open(args.manifest, "w", encoding="utf-8") as f:
            for split, arr in (("train", tr), ("val", va), ("test", te)):
                for x in arr:
                    rec = {"sample_id": "%s:%s" % (split, x["image_path"]),
                           "image_path": x["image_path"], "label": x["label"],
                           "video_id": x["video_id"], "split": split,
                           "source_identity": x["source_identity"],
                           "evidence_ids": []}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print("  manifest（%d 行）→ %s" % (len(tr) + len(va) + len(te), args.manifest))
    print("  split → %s" % args.out)
    return 0 if verd == "PASS" else 0       # WARN 不阻断，但要报告


def selftest():
    import tempfile
    tmp = tempfile.mkdtemp(prefix="splitid_")
    # 构造：12 个身份，每人 3 对；其中故意让 test 的某张假图原料来自 train 身份
    rows = []
    k = 0
    for i in range(12):
        for j in range(3):
            rows.append({"id": str(k),
                         "fake_file": "fake/f_%02d_%d.jpg" % (i, j),
                         "real_file": "real/r_%02d_%d.jpg" % (i, j),
                         "source_identity": "id_%02d" % ((i + 5) % 12),
                         "target_face": "id_%02d" % i,
                         "method": "swapper"})
            k += 1
    p = os.path.join(tmp, "meta.csv")
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    out = os.path.join(tmp, "split.json")
    man = os.path.join(tmp, "man.jsonl")
    class A: pass
    a = A()
    a.meta, a.out, a.manifest = p, out, man
    a.test_frac, a.seed, a.min_imgs, a.created = 0.25, 0, 2, "2026-12-09"
    rc = cmd(a)
    assert rc == 0
    doc = json.load(open(out, encoding="utf-8"))
    # 1) 身份级不重叠
    tr = set(doc["train"]["identities"]); va = set(doc["val"]["identities"]); te = set(doc["test"]["identities"])
    assert not (tr & te) and not (tr & va) and not (te & va), (tr & te)
    # 2) 三个集合覆盖全部 12 个身份
    assert len(tr | va | te) == 12, len(tr | va | te)
    # 3) 身份级不重叠 → 通道1 必为 False/False
    assert doc["asserts"]["test_train_disjoint"] is True
    assert doc["asserts"]["test_val_disjoint"] is True
    # 4) 通道2 必须被量化出来（本构造里 source = (i+5)%12，几乎必有交集）
    sc = doc["source_channel"]
    assert sc["test_fakes"] > 0, sc
    assert 0.0 <= sc["rate"] <= 1.0, sc
    # 5) manifest 行数 = 三集合图数之和
    n = sum(1 for _ in open(man, encoding="utf-8"))
    expect = doc["train"]["n_images"] + doc["val"]["n_images"] + doc["test"]["n_images"]
    assert n == expect, (n, expect)
    # 6) 严格版：把 min_imgs 提到 4 → 12 个身份全被丢弃，应报错退出行为由调用方处理
    a.min_imgs = 4
    try:
        build(rows, 0.25, 0, 4)
        raise AssertionError("身份全丢弃时应抛 SystemExit")
    except SystemExit:
        pass

    print("build_split_identity 自测通过：")
    print("  1. 身份级三集合两两不重叠，且并集 = 12（无身份丢失）")
    print("  2. 通道1（target_face）必然干净 = True/True")
    print("  3. 通道2（source_identity）被量化：%d 张 test 假图 / 泄漏率 %.1f%%"
          % (sc["test_fakes"], sc["rate"] * 100))
    print("  4. manifest 行数 = 三集合图数之和（%d）" % n)
    print("  5. 可用身份为 0 时抛 SystemExit（不会静默产出空 split）")

    # 6) 长表布局（逐图 + label）必须也能跑，且结论一致
    long_rows = []
    for r in rows:
        long_rows.append({"image_path": r["real_file"], "video_id": "p" + r["id"],
                          "label": "REAL", "target_face": r["target_face"],
                          "source_identity": r["source_identity"]})
        long_rows.append({"image_path": r["fake_file"], "video_id": "p" + r["id"],
                          "label": 1, "target_face": r["target_face"],
                          "source_identity": r["source_identity"]})
    p_long = os.path.join(tmp, "long.csv")
    with open(p_long, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(long_rows[0]))
        w.writeheader(); w.writerows(long_rows)
    got_rows, got_layout = load_meta(p_long)
    assert got_layout == "long", got_layout
    d2, tr2, va2, te2 = build(got_rows, 0.25, 0, 2, "long")
    assert not ({i["identity"] for i in tr2} & {i["identity"] for i in te2}), "长表划分身份重叠"
    # 长表下每组的真/假都在同一侧
    side = {}
    for name, arr in (("train", tr2), ("val", va2), ("test", te2)):
        for x in arr:
            side.setdefault(x["identity"], set()).add(name)
    assert all(len(v) == 1 for v in side.values()), "长表划分撕裂了同人配对"
    # 只含 image_path+label+身份的长表也能被认出来
    assert len(tr2) + len(va2) + len(te2) == 72, len(tr2) + len(va2) + len(te2)

    print("  6. 长表布局（逐图 + REAL/FAKE）跑通：身份不重叠且同人真/假不撕裂，共 %d 图"
          % (len(tr2) + len(va2) + len(te2)))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="", choices=["", "selftest"])
    ap.add_argument("--meta", default=""); ap.add_argument("--out", default="")
    ap.add_argument("--manifest", default="")
    ap.add_argument("--test-frac", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--min-imgs", type=int, default=2)
    ap.add_argument("--created", default="")
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    if not (a.meta and a.out):
        raise SystemExit("需要 --meta 与 --out")
    sys.exit(cmd(a))


if __name__ == "__main__":
    main()
