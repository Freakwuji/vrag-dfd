# -*- coding: utf-8 -*-
"""数据侧工具（stdlib only）：清点 / 重叠核查 / 划分 / FKD 抽检 / 冻版哈希。

对应决策：P1（抽检≥85%）、P4（按源留出+按视频划分+重叠剔除）、P7（冻版哈希）。

用法：
  python data_tools.py inventory  -c config.json
  python data_tools.py overlap    -c config.json
  python data_tools.py split      -c config.json --out data/splits/split_v1.json
  python data_tools.py fkd-audit  -c config.json -n 50 --out docs/fkd-audit.csv
  python data_tools.py freeze     -c config.json --files data/fkd/fkd_v1.jsonl --out docs/trace-data.md

config.json 见 config.example.json；所有路径支持 Windows 中文路径。
"""
import argparse, csv, hashlib, json, os, random, re, sys
from collections import Counter, defaultdict

# ---------- 通用 ----------

def load_cfg(p):
    with open(p, encoding="utf-8-sig") as f:   # 兼容 PowerShell 写出的 BOM
        return json.load(f)


def walk_files(root, exts):
    for dirpath, _, names in os.walk(root):
        for n in names:
            if os.path.splitext(n)[1].lower() in exts:
                yield os.path.join(dirpath, n)


def video_id(path, pattern):
    """从文件名里抽 video_id；抽不到就退回父目录名（FF++ 常见两种命名都兼容）。"""
    for cand in (os.path.basename(path), os.path.basename(os.path.dirname(os.path.abspath(path)))):
        m = re.search(pattern, cand)
        if m:
            return m.group(0)
    return None


def sha256_16(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()[:16]


def embed_hash(path):
    """把 sha256_16 写进 JSON 自身（避免"哈希只活在 docs 里"）。

    循环依赖的解法：哈希算的是**把 sha256_16 置空后**的规范化序列化。
    这样任何人拿到文件都能复算：清空该字段 → 序列化 → 取前 16 位 → 应等于文件里写的值。
    只处理 .json；jsonl 与二进制不动。
    """
    if not path.lower().endswith(".json"):
        return None
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if not isinstance(doc, dict):
        return None
    if "sha256_16" not in doc:
        return None                       # 不认识这个字段的 JSON 不去动它
    probe = dict(doc)
    probe["sha256_16"] = {}
    canon = json.dumps(probe, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canon.encode("utf-8")).hexdigest()[:16]
    doc["sha256_16"] = {"digest": digest, "scope": "canonical-json-minus-this-field"}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return digest


def verify_embed(path):
    """复算嵌入的哈希；返回 (ok, 存的, 算的)。"""
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    stored = (doc.get("sha256_16") or {})
    stored = stored.get("digest") if isinstance(stored, dict) else None
    probe = dict(doc)
    probe["sha256_16"] = {}
    canon = json.dumps(probe, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    calc = hashlib.sha256(canon.encode("utf-8")).hexdigest()[:16]
    return (stored == calc, stored, calc)


# ---------- inventory ----------

def cmd_inventory(cfg):
    print("== 数据清点 ==")
    for name, spec in cfg["datasets"].items():
        root, exts = spec["root"], tuple(spec["exts"])
        if not os.path.isdir(root):
            print("  %-12s 缺失: %s" % (name, root))
            continue
        files = list(walk_files(root, exts))
        total = sum(os.path.getsize(p) for p in files)
        print("  %-12s files=%-7d size=%.1f MB  %s" % (name, len(files), total / 1e6, root))
    for name, p in cfg.get("jsonl", {}).items():
        if not os.path.exists(p):
            print("  %-12s 缺失: %s" % (name, p))
            continue
        with open(p, encoding="utf-8-sig") as f:
            n = sum(1 for line in f if line.strip())
        print("  %-12s lines=%-7d %.1f MB  %s" % (name, n, os.path.getsize(p) / 1e6, p))


# ---------- overlap ----------

def cmd_overlap(cfg):
    pat = cfg["video_id_regex"]
    test = set()
    for t in cfg["split"]["test_lists"]:
        with open(t, encoding="utf-8-sig") as f:
            for line in f:
                v = video_id(line.strip(), pat)
                if v:
                    test.add(v)
    train_dirs = cfg["split"]["train_dirs"]
    train = set()
    for d in train_dirs:
        for p in walk_files(d, tuple(cfg["split"]["train_exts"])):
            v = video_id(p, pat)
            if v:
                train.add(v)
    inter = sorted(test & train)
    print("== 重叠核查（P4 硬断言）==")
    print("  test_videos=%d  train_videos=%d  overlap=%d" % (len(test), len(train), len(inter)))
    if inter:
        print("  !! 非空，前 20 个:", inter[:20])
        print("  处置：剔除重叠视频（保留 test），并在 docs/data-overlap.md 写“已剔 N 个”")
        return 1
    print("  OK：交集为空，可进下一步")
    return 0


# ---------- split ----------

def cmd_split(cfg, out, seed=0):
    pat = cfg["video_id_regex"]
    vids = set()
    for d in cfg["split"]["train_dirs"]:
        for p in walk_files(d, tuple(cfg["split"]["train_exts"])):
            v = video_id(p, pat)
            if v:
                vids.add(v)
    test = set()
    for t in cfg["split"]["test_lists"]:
        with open(t, encoding="utf-8") as f:
            test |= {video_id(l.strip(), pat) for l in f if video_id(l.strip(), pat)}
    pool = sorted(vids - test)
    rnd = random.Random(seed)
    rnd.shuffle(pool)
    n_val = max(1, int(len(pool) * cfg["split"]["val_ratio"]))
    val, train = pool[:n_val], pool[n_val:]
    doc = {
        "protocol_id": cfg["protocol_id"],
        "created": cfg.get("created", ""),
        "seed": seed,
        "video_id_regex": pat,
        "test": {"source": "holdout sources", "frames": cfg["split"]["test_frames"],
                 "listed_in": cfg["split"]["test_lists"]},
        "train": {"videos": train, "n_videos": len(train)},
        "val": {"videos": val, "n_videos": len(val)},
        "asserts": {"test_train_disjoint": not (set(train) & test),
                    "train_val_disjoint": not (set(train) & set(val))},
    }
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("== 划分完成（P4）==")
    print("  train=%d val=%d test_reserved=%d → %s" % (len(train), len(val), len(test), out))
    assert doc["asserts"]["test_train_disjoint"], "test/train 重叠！"
    assert doc["asserts"]["train_val_disjoint"], "train/val 重叠！"


# ---------- fkd audit（双人双盲，P1 v1.1）----------

AUDIT_COLS = ["item_id", "source_video", "image_path", "region", "artifact_desc",
              "region_ok", "desc_specific", "artifact_exists", "note"]
DIM_COLS = ["region_ok", "desc_specific", "artifact_exists"]


def _load_jsonl(p):
    rows = []
    with open(p, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def cmd_fkd_audit(cfg, n, outdir, seed=0):
    """产出两张**行序不同、各自盲填**的抽检表 + 一份只有主试看的 key。

    盲法要点：A/B 两份行序不同（不同 seed 洗牌），且都不含 fkd_id，
    标注者之间看不到对方的答案；item_id 是两份之间唯一的连接键。
    """
    rows = _load_jsonl(cfg["jsonl"]["fkd"])
    rnd = random.Random(seed)
    pick = rnd.sample(rows, min(n, len(rows)))
    os.makedirs(outdir, exist_ok=True)

    def write_sheet(path, ordered, tag):
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow([c if c not in DIM_COLS else c + "(1/0)" for c in AUDIT_COLS])
            for i, r in enumerate(ordered, 1):
                w.writerow([i, r.get("source_video", ""), r.get("image_path", ""),
                            r.get("region", ""), r.get("artifact_desc", ""), "", "", "", ""])
        return path

    # 先给 pick 一个稳定 item_id（按 fkd_id 排序后编号），A/B 共用同一编号
    pick_sorted = sorted(pick, key=lambda r: str(r.get("fkd_id", "")))
    key_path = os.path.join(outdir, "fkd-audit_key.csv")
    with open(key_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "fkd_id", "label"])
        for i, r in enumerate(pick_sorted, 1):
            w.writerow([i, r.get("fkd_id", ""), r.get("label", "")])

    # A 用原序；B 用另一个 seed 洗牌（两份行序不同 = 减少"照着抄"的可能）
    order_b = list(range(len(pick_sorted)))
    random.Random(seed + 10007).shuffle(order_b)
    pa = write_sheet(os.path.join(outdir, "fkd-audit_A.csv"), pick_sorted, "A")
    pb = write_sheet(os.path.join(outdir, "fkd-audit_B.csv"), [pick_sorted[i] for i in order_b], "B")

    print("== FKD 抽检（P1 v1.1：双人双盲 + κ）==")
    print("  总量 = %d，抽取 = %d" % (len(rows), len(pick_sorted)))
    print("  标注者 A 表 : %s" % pa)
    print("  标注者 B 表 : %s   （行序与 A 不同）" % pb)
    print("  主试 key    : %s   （只给主试，别发给标注者）" % key_path)
    print("  下一步：两人各自盲填 region_ok/desc_specific/artifact_exists →")
    print("         python data_tools.py fkd-merge --a %s --b %s --out merged.csv" % (pa, pb))
    print("         python label_audit.py --csv merged.csv --json-out docs/fkd-audit.json")


def cmd_fkd_merge(pa, pb, out):
    """把 A/B 两张盲表按 item_id 连接成 label_audit 认识的宽表。"""
    def read(p):
        with open(p, encoding="utf-8-sig", newline="") as f:
            return {row["item_id"].strip(): row for row in csv.DictReader(f)}

    A, B = read(pa), read(pb)
    only_a, only_b = sorted(set(A) - set(B)), sorted(set(B) - set(A))
    if only_a or only_b:
        raise SystemExit("A/B 的 item_id 不一致：仅A有 %s 仅B有 %s" % (only_a[:5], only_b[:5]))

    merged, n_filled = [], 0
    for iid in sorted(A, key=lambda s: int(s) if s.isdigit() else 0):
        ra, rb = A[iid], B[iid]
        row = {"item_id": iid, "source_video": ra.get("source_video", ""),
               "region": ra.get("region", ""), "artifact_desc": ra.get("artifact_desc", "")}
        complete = True
        for d in DIM_COLS:
            va = (ra.get(d + "(1/0)") or "").strip()
            vb = (rb.get(d + "(1/0)") or "").strip()
            row[d + "_A"] = va
            row[d + "_B"] = vb
            if va == "" or vb == "":
                complete = False
        if complete:
            n_filled += 1
        merged.append(row)

    cols = ["item_id", "source_video", "region", "artifact_desc"] + \
           [d + s for d in DIM_COLS for s in ("_A", "_B")]
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(merged)
    print("== A/B 合并 ==")
    print("  条目 = %d，三维度两人都填完的 = %d" % (len(merged), n_filled))
    if n_filled < len(merged):
        print("  !! 有 %d 条未填完，label_audit 会要求补齐（缺一人无法算 κ）" % (len(merged) - n_filled))
        print("     fkd-merge 只合并不补齐；两边都填完再重跑本命令")
    print("  → %s" % out)
    print("  下一步： python label_audit.py --csv %s" % out)


# ---------- freeze ----------

def cmd_freeze(files, out, note=""):
    lines = ["# 数据冻版记录（P7）", ""]
    if note:
        lines += ["> %s" % note, ""]
    lines += ["| 文件 | sha256_16 | 大小(MB) | mtime |", "|---|---|---|---|"]
    for p in files:
        if not os.path.exists(p):
            print("  缺失:", p); continue
        import datetime as _dt
        mt = _dt.datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")
        lines.append("| `%s` | `%s` | %.1f | %s |"
                     % (os.path.basename(p), sha256_16(p), os.path.getsize(p) / 1e6, mt))
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("== 冻版（P7）==")
    print("  写入 %s（%d 个文件）" % (out, len(files)))
    print("  提醒：升版请改名 v2，并通知 A/C")


def _selftest():
    """端到端自测：抽检（双盲）→ 模拟两人填写 → 合并 → 交给 label_audit 算 κ。"""
    import subprocess, tempfile
    here = os.path.dirname(os.path.abspath(__file__))
    tmp = tempfile.mkdtemp(prefix="dt_selftest_")

    # 1) 造 8 条 FKD
    fkd = os.path.join(tmp, "fkd_v1.jsonl")
    with open(fkd, "w", encoding="utf-8") as f:
        for i in range(8):
            f.write(json.dumps({
                "fkd_id": "f%02d" % i, "source_video": "000_%03d" % i,
                "image_path": "D:/ffpp/000_%03d/frame1.png" % i,
                "label": i % 2, "region": "left_eyebrow",
                "artifact_desc": "边界模糊，可见重影 %d" % i}, ensure_ascii=False) + "\n")
    cfg = {"protocol_id": "selftest", "video_id_regex": r"\d{3}_\d{3}",
           "datasets": {}, "jsonl": {"fkd": fkd},
           "split": {"test_lists": [], "test_frames": 480, "train_dirs": [],
                     "train_exts": [], "val_ratio": 0.1}}

    outdir = os.path.join(tmp, "audit")
    cmd_fkd_audit(cfg, 8, outdir, seed=0)
    pa = os.path.join(outdir, "fkd-audit_A.csv")
    pb = os.path.join(outdir, "fkd-audit_B.csv")
    pk = os.path.join(outdir, "fkd-audit_key.csv")
    for p in (pa, pb, pk):
        assert os.path.exists(p), "缺文件 %s" % p

    # 2) 盲法断言：两张表都不许出现 fkd_id
    for p in (pa, pb):
        head = open(p, encoding="utf-8-sig").readline()
        assert "fkd_id" not in head, "盲表泄漏 fkd_id：%s" % head
        assert "label" not in head.lower(), "盲表泄漏 label：%s" % head

    # 3) 盲法断言：A/B 行序不同（否则等于可对抄）
    def order(p):
        with open(p, encoding="utf-8-sig", newline="") as f:
            return [r["source_video"] for r in csv.DictReader(f)]
    oa, ob = order(pa), order(pb)
    assert set(oa) == set(ob), "A/B 条目集合不一致"
    assert oa != ob, "A/B 行序完全相同 → 盲法失效"
    n = len(oa)

    # 4) 模拟两人填写：B 在 2 条上与 A 不同（用来验证 κ 能反映分歧）
    def fill(path, prefer_index, flip):
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        cols = list(rows[0].keys())
        for j, r in enumerate(rows):
            v = "1"
            if j in flip:
                v = "0"
            for d in DIM_COLS:
                r[d + "(1/0)"] = v
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    fill(pa, 0, set())
    fill(pb, 1, {0, 1})          # B 在前两行（按其自身行序）判 0

    merged = os.path.join(tmp, "merged.csv")
    cmd_fkd_merge(pa, pb, merged)
    with open(merged, encoding="utf-8-sig", newline="") as f:
        mrows = list(csv.DictReader(f))
    assert len(mrows) == n, (len(mrows), n)
    for d in DIM_COLS:
        assert d + "_A" in mrows[0] and d + "_B" in mrows[0], mrows[0].keys()

    # 5) 交给 label_audit（真跑子进程，验证两件仪器能对接）
    r = subprocess.run([sys.executable, os.path.join(here, "label_audit.py"),
                        "--csv", merged, "--iters", "200"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    assert "== 标注质量审计" in out, out[-500:]
    assert "artifact" in out and "kappa" in out, out[-500:]

    print("data_tools 自测通过：")
    print("  ① 抽检产出 A/B/key 三件，条目 %d" % n)
    print("  ② 盲表不含 fkd_id / label（盲法成立）")
    print("  ③ A/B 行序不同（不可对抄）")
    print("  ④ 合并得到 %d 行 × %d 列，含 *_A/*_B" % (len(mrows), len(mrows[0])))
    print("  ⑤ 合并表能被 label_audit.py 直接消费（两件仪器对接成功）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="", choices=["inventory", "overlap", "split",
                                                           "fkd-audit", "fkd-merge", "freeze", "verify-hash",
                                                           "selftest", ""])
    ap.add_argument("-c", "--config", default="config.json")
    ap.add_argument("-n", type=int, default=100)
    ap.add_argument("--out", default="")
    ap.add_argument("--outdir", default="")
    ap.add_argument("--a", default="")
    ap.add_argument("--note", default="")
    ap.add_argument("--b", default="")
    ap.add_argument("--files", nargs="*", default=[])
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--embed", action="store_true",
                    help="把 sha256_16 写进 JSON 文件自身（可复算：清空该字段后规范化序列化）")
    ap.add_argument("--verify", action="store_true",
                    help="复算并核对 JSON 里嵌入的 sha256_16")
    a = ap.parse_args()

    if a.cmd == "selftest":
        sys.exit(_selftest())
    if a.cmd == "fkd-merge":
        if not (a.a and a.b):
            raise SystemExit("需要 --a <A表> --b <B表> [--out merged.csv]")
        cmd_fkd_merge(a.a, a.b, a.out or "fkd-audit_merged.csv"); return
    if a.cmd == "freeze":                      # freeze 不需要 config
        if not a.files:
            raise SystemExit("需要 --files <文件...> [--out docs/trace-data.md]")
        if a.embed:
            for p in a.files:
                d = embed_hash(p)
                if d:
                    print("  embed %s → %s" % (os.path.basename(p), d))
        cmd_freeze(a.files, a.out or "docs/trace-data.md", a.note); return
    if a.cmd == "verify-hash":
        bad = 0
        for p in a.files:
            ok, stored, calc = verify_embed(p)
            print("  %-40s %s  存的=%s  算的=%s"
                  % (os.path.basename(p), "OK " if ok else "MISMATCH", stored, calc))
            bad += 0 if ok else 1
        print("—— 不一致 %d / %d ——" % (bad, len(a.files)))
        sys.exit(bad)

    cfg = load_cfg(a.config)
    if a.cmd == "inventory":
        cmd_inventory(cfg)
    elif a.cmd == "overlap":
        sys.exit(cmd_overlap(cfg))
    elif a.cmd == "split":
        cmd_split(cfg, a.out or "data/splits/split_v1.json", a.seed)
    elif a.cmd == "fkd-audit":
        cmd_fkd_audit(cfg, a.n, a.outdir or a.out or "docs/audit", a.seed)
    elif a.cmd == "freeze":
        cmd_freeze(a.files, a.out or "docs/trace-data.md")


if __name__ == "__main__":
    main()
