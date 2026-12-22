# -*- coding: utf-8 -*-
"""B13 复核包的**回收端**：把复核人发回的 b13_judgments.csv 并成可入账的数字。

用法：
    python ingest_b13_judgments.py selftest          # 自检（含正/负对照，按 instrument-log (bb)）
    python ingest_b13_judgments.py run JUICE.csv     # 真跑
    python ingest_b13_judgments.py run X.csv --write # 同时把结果写成 results/b13_judgments_<时间>.json
    python ingest_b13_judgments.py merge 批1.csv 批2.csv 批3.csv   # 3 批 × 20 张合并（按 kit_hash 认批）

口径（写死，别事后改）：
- 每行 index,is_fake；index 1..60 唯一；is_fake ∈ {1=伪造, 0=真, -1=看不出}
- accuracy      = 判对 / 已判（「看不出」不计入分子分母，但单独报数）
- detect_rate   = 伪造图里被判「伪造」的比例（「看不出」算没检出）
- false_alarm   = 真图里被判「伪造」的比例
- human_verified = accuracy（这是**人工结论与金标的一致率**，不是模型指标）
- 少于 60 行 → 拒绝（不许部分判定冒充整体）
"""
import csv
import io
import json
import os
import sys

DATA = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(DATA, "..", ".."))
KIT = os.path.join(ROOT, "07_交付", "B13复核")
KEY = os.path.join(KIT, "key.csv")
N = 60


def load_key(path=KEY):
    rows = {}
    kit_hash = None
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            rows[int(r["盲编号"])] = {"fkd_id": r["fkd_id"], "label": int(r["label"]),
                                      "video": r["source_video"], "path": r["path"]}
            kit_hash = (r.get("kit_hash") or kit_hash)
    if len(rows) != N:
        raise SystemExit(f"key.csv 应有 {N} 行，实际 {len(rows)}")
    return rows, kit_hash


def read_judgments(path, key, kit_hash=None, allow_no_hash=False):
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        fields = {c.strip() for c in (rd.fieldnames or [])}
        need = {"index", "is_fake"}
        if not need.issubset(fields):
            raise SystemExit(f"表头不对：{rd.fieldnames}，应为 index,is_fake")
        got = {}
        for r in rd:
            # 第 40 轮：这一页的「摆法指纹」。换过顺序以后，旧页面导出的 csv 里那 60 个 index
            # 对应的是**别的图**——照旧收下来，detect 会算在错的图上，而且从数字上看不出来。
            if kit_hash:
                got_hash = (r.get("kit_hash") or "").strip()
                if got_hash and got_hash != kit_hash:
                    raise SystemExit(f"这份 csv 是**另一版页面**导出的（kit_hash {got_hash} ≠ 当前 {kit_hash}）："
                                     "那一版的 index 与现在的图不是同一批，不许并。请用当前的 b13_review_60.html 重导")
                if not got_hash and not allow_no_hash:
                    raise SystemExit("这份 csv 没有 kit_hash 列，无法确认它出自当前这版页面；"
                                     "确认是手填/旧工具产出、且序号确实对应当前 key.csv 再加 --allow-no-hash")
            i = r["index"].strip()
            v = r["is_fake"].strip()
            if not i.isdigit():
                raise SystemExit(f"index 不是数字：{i!r}")
            i = int(i)
            if i < 1 or i > N:
                raise SystemExit(f"index 越界：{i}")
            if i in got:
                raise SystemExit(f"index 重复：{i}")
            if v == "":
                raise SystemExit(f"#{i} 没判（空值）；要么判，要么整行删掉重来")
            if v not in ("1", "0", "-1"):
                raise SystemExit(f"#{i} 取值非法：{v!r}，只接受 1/0/-1")
            if i not in key:
                raise SystemExit(f"#{i} 不在 key.csv 里")
            got[i] = int(v)
    if len(got) != N:
        raise SystemExit(f"只收到 {len(got)}/{N} 行判定；不许用部分判定冒充整体")
    return got


def summarize(judg, key):
    judged = [i for i, v in judg.items() if v != -1]
    uns = N - len(judged)
    correct = sum(1 for i in judged if judg[i] == key[i]["label"])
    fakes = [i for i in range(1, N + 1) if key[i]["label"] == 1]
    reals = [i for i in range(1, N + 1) if key[i]["label"] == 0]
    detect = sum(1 for i in fakes if judg[i] == 1) / len(fakes)
    fa = sum(1 for i in reals if judg[i] == 1) / len(reals)
    # 分视频看有没有「整支视频全判错」的聚集（这是标注可疑的信号）
    bad_videos = {}
    for i in judged:
        if judg[i] != key[i]["label"]:
            bad_videos[key[i]["video"]] = bad_videos.get(key[i]["video"], 0) + 1
    return {"n_total": N, "n_judged": len(judged), "n_unsure": uns,
            "accuracy": round(correct / max(1, len(judged)), 4),
            "detect_rate": round(detect, 4), "false_alarm": round(fa, 4),
            "wrong_videos": len(bad_videos)}


def run(path, write=False, allow_no_hash=False):
    key, kit_hash = load_key()
    s = summarize(read_judgments(path, key, kit_hash, allow_no_hash), key)
    print(json.dumps(s, ensure_ascii=False, indent=2))
    print(f"读法：{s['n_judged']}/{N} 张已判（看不出 {s['n_unsure']}）；"
          f"人工判对率 {s['accuracy']:.4f}；伪造检出 {s['detect_rate']:.4f}；真图误报 {s['false_alarm']:.4f}；"
          f"判错的图分布在 {s['wrong_videos']} 支视频上"
          + ("（>3 支就要怀疑是全脸替换类难例，不是随手判错）" if s["wrong_videos"] > 3 else ""))
    if write:
        out = os.path.join(DATA, "results", "b13_judgments_%s.json"
                           % __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M"))
        io.open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(s, ensure_ascii=False, indent=2) + "\n")
        print("已写", out)
    return s


# ── 分批合并（第 55 轮）：3 批 × 20 张 ─────────────────────────────────────────
BATCH_MAP = os.path.join(KIT, "batch_map.csv")


def load_batch_map(path=BATCH_MAP):
    """{(batch, local_index): global_index}  与  {kit_hash: batch}"""
    if not os.path.exists(path):
        raise SystemExit("缺 07_交付/B13复核/batch_map.csv：先跑 build_b13_batches.py run")
    m, byhash = {}, {}
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            b, li, gi = int(r["batch"]), int(r["local_index"]), int(r["global_index"])
            m[(b, li)] = gi
            byhash[r["kit_hash"]] = b
    if len(m) != N:
        raise SystemExit(f"batch_map 应有 {N} 行，实际 {len(m)}")
    return m, byhash


def read_batch_csv(path, bmap, byhash):
    """返回 {global_index: is_fake}，并返回识别出的批次号。"""
    with io.open(path, encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        need = {"index", "is_fake", "kit_hash"}
        if not need.issubset({c.strip() for c in (rd.fieldnames or [])}):
            raise SystemExit(f"{os.path.basename(path)} 表头不对：{rd.fieldnames}，应含 index,is_fake,kit_hash")
        got, batch = {}, None
        for r in rd:
            kh = (r.get("kit_hash") or "").strip()
            if kh not in byhash:
                raise SystemExit(f"{os.path.basename(path)} 的 kit_hash {kh!r} 不属于任何一批："
                                 "要么是旧版页面导出，要么文件串了，不许并")
            b = byhash[kh]
            if batch is None:
                batch = b
            elif batch != b:
                raise SystemExit(f"{os.path.basename(path)} 里混了两批的 kit_hash（批{batch} 与 批{b}）：一份 csv 只能是一批")
            i = r["index"].strip()
            if not i.isdigit():
                raise SystemExit(f"index 不是数字：{i!r}")
            li = int(i)
            if (b, li) not in bmap:
                raise SystemExit(f"批{b} 的 index 越界：{li}（应为 1..{N // 3}）")
            v = r["is_fake"].strip()
            if v == "":
                raise SystemExit(f"批{b} #{li} 没判（空值）")
            if v not in ("1", "0", "-1"):
                raise SystemExit(f"批{b} #{li} 取值非法：{v!r}")
            gi = bmap[(b, li)]
            if gi in got:
                raise SystemExit(f"全局 #{gi} 被判了两次（批{b} #{li} 与另一批重复）—— 是不是同一批交了两份？")
            got[gi] = int(v)
    return got, batch


def merge_run(paths, partial=False, write=False):
    key, kit_hash = load_key()
    bmap, byhash = load_batch_map()
    merged, batches = {}, []
    for p in paths:
        got, b = read_batch_csv(p, bmap, byhash)
        clash = set(got) & set(merged)
        if clash:
            raise SystemExit(f"批{b} 与已读入的批次在全局序号上冲突：{sorted(clash)[:5]}")
        merged.update(got)
        batches.append(b)
    if len(set(batches)) != len(batches):
        raise SystemExit(f"同一批收到了两份（{batches}）：合并会让它的判定覆盖另一份")
    if len(merged) < N and not partial:
        raise SystemExit(f"只收到 {len(merged)}/{N} 行（批次 {sorted(batches)}）；"
                         f"缺的批次：{sorted(set(range(1, len(set(batches)) + 4)) - set(batches))}。"
                         "要么补齐，要么加 --partial 只看已判部分（不会写结果文件）")
    s = summarize(merged, key) if len(merged) == N else _partial_summary(merged, key)
    print(json.dumps(s, ensure_ascii=False, indent=2))
    print("批次：" + "、".join("批%d" % b for b in sorted(batches))
          + ("｜已判 %d/%d" % (s["n_judged"], N) if len(merged) < N else ""))
    if write:
        if len(merged) < N:
            raise SystemExit("部分判定不许写成结果文件（--write 与 --partial 不能同时用）")
        out = os.path.join(DATA, "results", "b13_judgments_%s.json"
                           % __import__("datetime").datetime.now().strftime("%Y%m%d_%H%M"))
        io.open(out, "w", encoding="utf-8", newline="\n").write(
            json.dumps(s, ensure_ascii=False, indent=2) + "\n")
        print("已写", out)
    return s


def _partial_summary(judg, key):
    """只按已判的格子算，并把「还差多少」写在明面上——不给任何可能被当成总数的数。"""
    judged = [i for i, v in judg.items() if v != -1]
    fakes = [i for i in judged if key[i]["label"] == 1]
    reals = [i for i in judged if key[i]["label"] == 0]
    correct = sum(1 for i in judged if judg[i] == key[i]["label"])
    return {"n_total": N, "n_judged": len(judged), "n_unsure": len(judg) - len(judged),
            "partial": True,
            "accuracy_judged": round(correct / max(1, len(judged)), 4),
            "detect_rate_judged": round(sum(1 for i in fakes if judg[i] == 1) / max(1, len(fakes)), 4),
            "false_alarm_judged": round(sum(1 for i in reals if judg[i] == 1) / max(1, len(reals)), 4),
            "note": "部分判定：以上都只是已判格子上的读数，不得当作 60 张的结论"}


def selftest():
    key, kit_hash = load_key()
    if not kit_hash:
        raise SystemExit("key.csv 里没有 kit_hash 列：先把复核包重出一遍（build_b13_kit.py）")
    tmp = os.path.join(os.environ.get("TEMP", "."), "b13_selftest")
    os.makedirs(tmp, exist_ok=True)
    cases = []

    def mk(name, values, header="index,is_fake,kit_hash", kh=None):
        p = os.path.join(tmp, name)
        kh = kit_hash if kh is None else kh
        with io.open(p, "w", encoding="utf-8", newline="") as f:
            f.write(header + "\n")
            for i, v in enumerate(values, 1):
                f.write(f"{i},{v},{kh}\n" if "kit_hash" in header else f"{i},{v}\n")
        return p

    def expect_ok(name, path, pred, allow_no_hash=False):
        s = run(path, allow_no_hash=allow_no_hash)
        ok = pred(s)
        cases.append((name, ok))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: acc={s['accuracy']} det={s['detect_rate']} fa={s['false_alarm']}")

    def expect_fail(name, path, allow_no_hash=False):
        try:
            run(path, allow_no_hash=allow_no_hash)
            cases.append((name, False))
            print(f"  [FAIL] {name}: 竟然没被拒")
        except SystemExit as e:
            cases.append((name, True))
            print(f"  [PASS] {name}: 拒绝 → {e}")

    for p in (os.path.join(tmp, n) for n in os.listdir(tmp)):
        os.remove(p)
    perfect = mk("perfect.csv", [key[i]["label"] for i in range(1, N + 1)])
    inverted = mk("inverted.csv", [1 - key[i]["label"] for i in range(1, N + 1)])
    short = mk("short.csv", [key[i]["label"] for i in range(1, N)])
    badval = mk("badval.csv", [0] * (N - 1) + [2])
    old_kit = mk("old_kit.csv", [key[i]["label"] for i in range(1, N + 1)], kh="000000000000")
    no_hash = mk("no_hash.csv", [key[i]["label"] for i in range(1, N + 1)], header="index,is_fake")
    print("自检（正/负对照）：")
    expect_ok("全对 → accuracy 1.0", perfect,
              lambda s: s["accuracy"] == 1.0 and s["detect_rate"] == 1.0 and s["false_alarm"] == 0.0)
    expect_ok("全反 → accuracy 0.0", inverted,
              lambda s: s["accuracy"] == 0.0 and s["detect_rate"] == 0.0)
    expect_fail("只有 59 行", short)
    expect_fail("取值 2", badval)
    # 第 40 轮：摆法指纹的两条负对照（旧版页面导出的 csv 必须被拒，否则算在错的图上）
    expect_fail("旧版页面的 csv（kit_hash 对不上）", old_kit)
    expect_fail("没有 kit_hash 列的 csv（默认不收）", no_hash)
    expect_ok("没有 kit_hash 但显式放行 → 照常算", no_hash,
              lambda s: s["accuracy"] == 1.0, allow_no_hash=True)
    # ── 分批合并的负对照（第 55 轮）──
    bmap, byhash = load_batch_map()
    print("分批合并用例：")
    paths = []
    for b in (1, 2, 3):
        p = os.path.join(tmp, "b13_batch%d.csv" % b)
        with io.open(p, "w", encoding="utf-8", newline="") as f:
            f.write("index,is_fake,kit_hash\n")
            for (bb, li), gi in sorted(bmap.items()):
                if bb == b:
                    f.write("%d,%d,%s\n" % (li, key[gi]["label"], [h for h, x in byhash.items() if x == b][0]))
        paths.append(p)
    s_ok = merge_run(paths)
    cases.append(("三批齐 → accuracy 1.0", s_ok["accuracy"] == 1.0))
    print("  [%s] 三批齐 → accuracy %.4f" % ("PASS" if s_ok["accuracy"] == 1.0 else "FAIL", s_ok["accuracy"]))
    for name, call in (
            ("同一批交两份 → 拒", lambda: merge_run([paths[0], paths[0]])),
            ("只交两批 → 拒", lambda: merge_run(paths[:2])),
            ("kit_hash 不属于任何一批 → 拒",
             lambda: merge_run([mk("bad_kit.csv", [0] * (N // 3), kh="ffffffffffff")]))):
        try:
            call()
            cases.append((name, False))
            print("  [FAIL] %s：竟然没被拒" % name)
        except SystemExit as e:
            cases.append((name, True))
            print("  [PASS] %s → %s" % (name, str(e)[:60]))
    s_part = merge_run(paths[:2], partial=True)
    cases.append(("两批 + --partial → 只报已判", s_part.get("partial") and s_part["n_judged"] == 2 * (N // 3)))
    print("  [%s] 两批 + --partial → 已判 %d/%d（标注 partial）"
          % ("PASS" if s_part.get("partial") else "FAIL", s_part["n_judged"], N))

    passed = sum(1 for _, ok in cases if ok)
    print(f"自检 {passed}/{len(cases)} 通过（摆法指纹 {kit_hash}）")
    return passed == len(cases)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("run", "selftest", "merge"):  # 第 77 轮：原来漏了 merge，导致文档写的三批并账入口直接退 2
        print(__doc__)
        raise SystemExit(2)
    if sys.argv[1] == "selftest":
        raise SystemExit(0 if selftest() else 1)
    if sys.argv[1] == "merge":
        csvs = [a for a in sys.argv[2:] if not a.startswith("--")]
        if not csvs:
            raise SystemExit("用法: python ingest_b13_judgments.py merge 批1.csv 批2.csv 批3.csv [--write|--partial]")
        merge_run(csvs, partial="--partial" in sys.argv, write="--write" in sys.argv)
        raise SystemExit(0)
    raise SystemExit(0 if run(sys.argv[2], "--write" in sys.argv) else 1)
