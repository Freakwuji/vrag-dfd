# -*- coding: utf-8 -*-
"""数据契约校验（DA1.3 / B9）：split / manifest / fkd / fcot / results 的 schema 与外键。

为什么要有它：S7 的 B9 是「台账 schema 缺 evidence_id/fkd_entry_id/prompt_hash，
所谓"证据可定位"在数据层不可回溯」。这条靠人肉检查永远查不完，必须靠 lint。

用法：
  python contract_lint.py split    data/splits/split_v1.json
  python contract_lint.py manifest data/manifest.jsonl --fkd data/fkd/fkd_v1.jsonl
  python contract_lint.py fkd      data/fkd/fkd_v1.jsonl
  python contract_lint.py fcot     data/fcot/fcot_v1.jsonl --fkd data/fkd/fkd_v1.jsonl
  python contract_lint.py results  results/results.json
  python contract_lint.py --selftest
退出码 = FAIL 条数（0 = 通过）。
"""
import argparse, json, os, re, sys

ERRORS = []
WARNS = []


def err(msg):
    ERRORS.append(msg)


def warn(msg):
    WARNS.append(msg)


def jload(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def jlines(path):
    out = []
    with open(path, encoding="utf-8-sig") as f:
        for i, ln in enumerate(f, 1):
            ln = ln.strip()
            if not ln:
                continue
            try:
                out.append((i, json.loads(ln)))
            except json.JSONDecodeError as e:
                err("%s:%d JSON 解析失败：%s" % (os.path.basename(path), i, e))
    return out


def need(d, keys, where, allow_empty=()):
    """字段存在性 + 非空检查。allow_empty 里的键：必须存在，但允许为空。

    为什么需要 allow_empty：骨架类文件（如 FKD 的待标注条目）里某些字段
    **按设计就是空的**，等人工填。把它报到每一行会淹没真正的错误，
    所以由调用方声明"这些键允许空"，并把待办聚合成一条 WARN。
    """
    for k in keys:
        if k not in d:
            err("%s 缺字段 %s" % (where, k))
        elif d[k] in (None, "", [], {}) and k not in allow_empty:
            warn("%s 字段 %s 为空" % (where, k))


# ---------- split ----------

def lint_split(path):
    d = jload(path)
    need(d, ["protocol_id", "created", "train", "val", "test"], "split")
    # 两种 split 形态都要支持：
    #   · FF++ 型：按 video_id 组织，且 test.frames 必须是 480
    #   · 身份型：按身份键组织（id_column 存在），没有 video/frame 概念
    # 不区分就会对身份型 split 误报「train.videos 为空」「test.frames=None」，
    # 而误报多了等于没有 WARN，所以必须先判形态。
    ident_key = d.get("id_column") or d.get("id_type")
    key = "identities" if ident_key else "videos"
    tr = set(d.get("train", {}).get(key, []))
    va = set(d.get("val", {}).get(key, []))
    te = set(d.get("test", {}).get(key, []))
    if not tr:
        warn("split.train.%s 为空（骨架阶段可接受）" % key)
    for name, a, b in (("train/val", tr, va), ("train/test", tr, te), ("val/test", va, te)):
        inter = a & b
        if inter:
            err("split 泄漏：%s 交集 %d 个（例：%s）" % (name, len(inter), sorted(inter)[:3]))
    a = d.get("asserts", {})
    if a.get("test_train_disjoint") is not True:
        err("split.asserts.test_train_disjoint 不是 true")
    if a.get("train_val_disjoint") is not True:
        err("split.asserts.train_val_disjoint 不是 true")
    if not ident_key:
        if d.get("test", {}).get("frames") != 480:
            warn("split.test.frames = %r（协议要求 480）" % d.get("test", {}).get("frames"))
    if "sha256_16" not in d:
        warn("split 未登记 sha256_16（冻版后必填）")


# ---------- fkd ----------

FK_REQUIRED = ["fkd_id", "source_video", "label", "region", "artifact_desc"]


def lint_fkd(path, collect_ids=False):
    ids = set()
    labels = {}
    pending = 0
    pend_examples = []
    for ln, r in jlines(path):
        where = "fkd:%d" % ln
        # 先判断是否待标注：待标注条目 region/artifact_desc 按设计为空
        is_pending = (str(r.get("status") or "") == "pending-annotation") or (
            not str(r.get("region") or "").strip()
            and not str(r.get("artifact_desc") or "").strip())
        need(r, FK_REQUIRED, where,
             allow_empty=("region", "artifact_desc") if is_pending else ())
        fid = r.get("fkd_id")
        if fid in ids:
            err("%s fkd_id 重复：%s" % (where, fid))
        ids.add(fid)
        lab = r.get("label")
        if lab not in (0, 1, "0", "1", True, False):
            err("%s label 应为 0/1，实为 %r" % (where, lab))
        labels[str(lab)] = labels.get(str(lab), 0) + 1
        # 未标注条目（build_fkd.py 产出的骨架）不是缺陷，是待办：
        # 聚合报一条，避免 3 行/条 的噪音淹没真正的错误。
        if is_pending:
            pending += 1
            if len(pend_examples) < 2:
                pend_examples.append(fid)
            continue
        desc = str(r.get("artifact_desc") or "")
        if len(desc) < 4:
            warn("%s artifact_desc 过短（%r）——FKD 描述必须指向具体伪影" % (where, desc))
    if pending:
        warn("FKD 有 %d 条待人工标注（region/artifact_desc 为空，例 %s）"
             "—— 标注规程见 docs/annotation-guide.md；这些条目现在不能进 Stage-2"
             % (pending, ", ".join(pend_examples)))
    if len(ids) >= 100:
        n1 = labels.get("1", 0) + labels.get("True", 0)
        n0 = labels.get("0", 0) + labels.get("False", 0)
        if n0 and n1:
            ratio = n1 / n0
            if not (0.9 <= ratio <= 1.1):
                warn("FKD 真伪比 = %.2f（协议要求 0.9–1.1）" % ratio)
        elif not n0 or not n1:
            warn("FKD 只有单类（fake=%d real=%d）—— 1:1 配对未完成" % (n1, n0))
    if len(ids) < 17000:
        warn("FKD 条数 %d < 17,000（P1 验收线）" % len(ids))
    if collect_ids:
        return ids
    print("  FKD 条目 %d，唯一 id %d，标签分布 %s，待标 %d"
          % (len(ids), len(ids), labels, pending))


# ---------- fcot ----------

FCOT_REQUIRED = ["sample_id", "image_path", "label", "evidence_ids", "cot_type"]


def lint_fcot(path, fkd_path):
    fkd_ids = lint_fkd(fkd_path, collect_ids=True)
    types = {}
    n = 0
    miss = 0
    for ln, r in jlines(path):
        n += 1
        where = "fcot:%d" % ln
        need(r, FCOT_REQUIRED, where)
        ev = r.get("evidence_ids") or []
        if len(ev) != 5:
            err("%s evidence_ids 长度 %d（协议要求 5）" % (where, len(ev)))
        for e in ev:
            if e not in fkd_ids:
                miss += 1
                if miss <= 5:
                    err("%s evidence_id 在 FKD 中不存在：%s（外键断）" % (where, e))
        t = r.get("cot_type")
        types[t] = types.get(t, 0) + 1
    if miss > 5:
        err("... 共 %d 个 evidence_id 外键断" % miss)
    if n:
        t3 = types.get(3, 0) + types.get("3", 0) + types.get("Type-3", 0)
        share = t3 / n
        print("  F-CoT %d 条，类型分布 %s，Type-3 占比 %.1f%%" % (n, types, share * 100))
        if share < 0.20:
            err("Type-3 占比 %.1f%% < 20%%（P2 判据）" % (share * 100))
    else:
        err("F-CoT 为空")


# ---------- manifest ----------

MAN_REQUIRED = ["sample_id", "image_path", "label", "video_id", "evidence_ids"]


def lint_manifest(path, fkd_path=""):
    fkd_ids = lint_fkd(fkd_path, collect_ids=True) if fkd_path else None
    n = 0
    for ln, r in jlines(path):
        n += 1
        need(r, MAN_REQUIRED, "manifest:%d" % ln)
        if fkd_ids is not None:
            for e in (r.get("evidence_ids") or []):
                if e not in fkd_ids:
                    err("manifest:%d evidence_id 外键断：%s" % (ln, e))
    print("  manifest %d 条" % n)


# ---------- results ----------

RES_REQUIRED = ["exp", "arm", "dataset", "metric", "value", "n_videos", "seeds", "code_sha", "log", "ts"]
LEDGER_HINT = ["evidence_id", "fkd_entry_id", "prompt_hash"]


def lint_results(path):
    d = jload(path)
    rows = d.get("rows", d) if isinstance(d, dict) else d
    if not isinstance(rows, list):
        err("results.json 顶层应为 list 或 {'rows': [...]}")
        return
    for i, r in enumerate(rows):
        need(r, RES_REQUIRED, "results[%d]" % i)
        for h in LEDGER_HINT:
            if h not in r:
                warn("results[%d] 缺 %s（B9 建议字段）" % (i, h))
        if not str(r.get("log") or "").strip():
            err("results[%d] 没有 log 路径——数字无法追回日志" % i)
        try:
            float(r.get("value"))
        except (TypeError, ValueError):
            err("results[%d] value 不是数字：%r" % (i, r.get("value")))
    print("  results 行数 %d" % len(rows))


# ---------- selftest ----------

def _w(name, obj, lines=False):
    p = os.path.join(os.environ.get("TEMP", "."), "cl_" + name)
    with open(p, "w", encoding="utf-8") as f:
        if lines:
            for o in obj:
                f.write(json.dumps(o, ensure_ascii=False) + "\n")
        else:
            json.dump(obj, f, ensure_ascii=False)
    return p


def reset():
    del ERRORS[:]
    del WARNS[:]


def selftest():
    """每条用例都用 assert + 明确信息：回归时能直接看出是哪条坏了。"""
    # 1) 好 split → 0 err
    reset()
    p = _w("split_ok.json", {"protocol_id": "t", "created": "now",
                            "train": {"videos": ["a", "b"]}, "val": {"videos": ["c"]},
                            "test": {"videos": ["z"], "frames": 480},
                            "asserts": {"test_train_disjoint": True, "train_val_disjoint": True}})
    lint_split(p)
    assert not ERRORS, "好 split 被误报：%s" % ERRORS

    # 2) 泄漏 split → 必须报错（交集 + asserts 两项）
    reset()
    p = _w("split_bad.json", {"protocol_id": "t", "created": "now",
                             "train": {"videos": ["a", "z"]}, "val": {"videos": ["c"]},
                             "test": {"videos": ["z"], "frames": 480},
                             "asserts": {"test_train_disjoint": False, "train_val_disjoint": True}})
    lint_split(p)
    assert len(ERRORS) >= 2, "泄漏 split 漏报，只报了 %d 条：%s" % (len(ERRORS), ERRORS)
    assert any("泄漏" in e for e in ERRORS), "没报交集泄漏：%s" % ERRORS
    assert any("test_train_disjoint" in e for e in ERRORS), "没报 asserts 假：%s" % ERRORS

    # 3) 好 fkd → 无 dup 无 label 错
    reset()
    fkd_ok = [{"fkd_id": "f1", "source_video": "000_003", "label": 1,
               "region": "left_eyebrow", "artifact_desc": "边界模糊有重影"},
              {"fkd_id": "f2", "source_video": "000_004", "label": 0,
               "region": "all", "artifact_desc": "无异常伪影"}]
    p = _w("fkd_ok.jsonl", fkd_ok, lines=True)
    lint_fkd(p)
    assert not ERRORS, "好 fkd 被误报：%s" % ERRORS

    # 4) 坏 fkd（重复 id + label=2）→ 必须报错
    reset()
    p = _w("fkd_bad.jsonl", [{"fkd_id": "f1", "source_video": "a", "label": 1,
                             "region": "r", "artifact_desc": "xxxx"},
                            {"fkd_id": "f1", "source_video": "b", "label": 2,
                             "region": "r", "artifact_desc": "yyyy"}], lines=True)
    lint_fkd(p)
    assert len(ERRORS) >= 2, "坏 fkd 漏报，只报了 %d 条：%s" % (len(ERRORS), ERRORS)
    assert any("重复" in e for e in ERRORS), "没报重复 id：%s" % ERRORS
    assert any("label" in e for e in ERRORS), "没报 label 越域：%s" % ERRORS

    # 5) results 缺 log → 必须报错
    reset()
    p = _w("res_bad.json", [{"exp": "E4", "arm": "rag", "dataset": "ffpp", "metric": "video_auc",
                            "value": 0.9, "n_videos": 80, "seeds": [0, 1, 2],
                            "code_sha": "abc", "log": "", "ts": "2026-12-09"}])
    lint_results(p)
    assert any("log" in e for e in ERRORS), "results 缺 log 没报：%s" % ERRORS

    # 6) fcot 外键断 + Type-3 不足 → 必须报错
    reset()
    fkd_p = _w("fkd_ref.jsonl", [{"fkd_id": "k1", "source_video": "a", "label": 1,
                                  "region": "r", "artifact_desc": "边界模糊"},
                                 {"fkd_id": "k2", "source_video": "b", "label": 0,
                                  "region": "r", "artifact_desc": "无伪影"}], lines=True)
    fcot_rows = [{"sample_id": "s%d" % i, "image_path": "x.png", "label": i % 2,
                  "evidence_ids": ["k1", "k2", "k1", "k2", "GHOST"],
                  "cot_type": 1} for i in range(10)]
    fcot_p = _w("fcot_bad.jsonl", fcot_rows, lines=True)
    lint_fcot(fcot_p, fkd_p)
    assert any("外键断" in e for e in ERRORS), "外键断没报：%s" % ERRORS
    assert any("Type-3" in e for e in ERRORS), "Type-3 不足没报：%s" % ERRORS

    # 7) 待标注骨架 → 不许逐行刷 WARN，必须聚合成 1 条；但 FAIL 仍为 0
    reset()
    pend = [{"fkd_id": "p%d" % i, "source_video": "v%d" % (i // 10), "label": 1,
             "region": "", "artifact_desc": "", "status": "pending-annotation"}
            for i in range(50)]
    p = _w("fkd_pending.jsonl", pend, lines=True)
    lint_fkd(p)
    assert not ERRORS, "待标注骨架不该报错：%s" % ERRORS
    agg = [w for w in WARNS if "待人工标注" in w]
    assert len(agg) == 1, "待标注没聚合成 1 条，实际 %d 条：%s" % (len(agg), WARNS[:5])
    assert "50" in agg[0], "聚合条数不对：%s" % agg[0]
    # 非聚合型 WARN（空字段逐行报）必须为 0，否则噪音会淹没真错误
    per_row = [w for w in WARNS if "字段 region 为空" in w]
    assert not per_row, "仍逐行报空字段 %d 条（应被 allow_empty 抑制）" % len(per_row)

    # 8) 身份型 split 不得被按"视频型"误报（否则 WARN 变噪音）
    reset()
    ident = {"protocol_id": "t", "created": "2026-12-09", "id_column": "target_face",
             "train": {"identities": ["a", "b"], "n_images": 4},
             "val": {"identities": ["c"], "n_images": 2},
             "test": {"identities": ["d"], "n_images": 2, "frac": 0.25},
             "asserts": {"test_train_disjoint": True, "train_val_disjoint": True},
             "sha256_16": {"digest": "x"}}
    p = _w("split_ident.json", ident)
    lint_split(p)
    assert not ERRORS, "身份型 split 被误判为错：%s" % ERRORS
    assert not [w for w in WARNS if "videos" in w or "frames" in w], \
        "身份型 split 被按视频型误报：%s" % WARNS
    # 但身份重叠必须仍被抓到
    reset()
    ident2 = dict(ident, test={"identities": ["d", "a"], "n_images": 2})
    p2 = _w("split_ident_leak.json", ident2)
    lint_split(p2)
    assert any("泄漏" in e for e in ERRORS), "身份型 split 的泄漏没被抓到：%s" % ERRORS

    print("契约自测 8/8 通过（每条用 assert，回归能定位到具体哪条）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", nargs="?", choices=["split", "fkd", "fcot", "manifest", "results"])
    ap.add_argument("path", nargs="?", default="")
    ap.add_argument("--fkd", default="")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        sys.exit(selftest())
    if not (a.kind and a.path):
        raise SystemExit("用法：contract_lint.py <kind> <path> [--fkd ...]")
    if not os.path.exists(a.path):
        raise SystemExit("找不到文件: %s" % a.path)

    print("== 契约校验：%s ==" % a.kind)
    {"split": lambda: lint_split(a.path),
     "fkd": lambda: lint_fkd(a.path),
     "fcot": lambda: lint_fcot(a.path, a.fkd),
     "manifest": lambda: lint_manifest(a.path, a.fkd),
     "results": lambda: lint_results(a.path)}[a.kind]()

    for e in ERRORS:
        print("  FAIL " + e)
    for w in WARNS[:20]:
        print("  WARN " + w)
    if len(WARNS) > 20:
        print("  WARN ... 共 %d 条" % len(WARNS))
    print("—— FAIL=%d WARN=%d ——" % (len(ERRORS), len(WARNS)))
    sys.exit(len(ERRORS))


if __name__ == "__main__":
    main()
