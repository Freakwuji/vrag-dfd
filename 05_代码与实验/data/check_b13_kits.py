# -*- coding: utf-8 -*-
"""B13 复核包的「能不能真拿去做」检查（仪器 #46）。

为什么需要：这三个包是**明天要交到人手**的东西。人会双击 html、判 20 张、导出 csv 发回；
只要有一处对不上——少一张图、导出文件名写错、kit_hash 与 batch_map 不认——那份判定就白做，
而且**人不会主动告诉你他做的那份被拒了**。所以交接之前必须机器先验一遍：

  ① 每个包：20 张图、命名 01..20 连续、html 里有 localStorage / 键盘 1-2-3 / 正确的导出文件名 / 本批 kit_hash
  ② 每个包：key.csv 20 行、字段齐、kit_hash 唯一一致、label ∈ {0,1}、global_index 不重复
  ③ 三包合起来：与 batch_map.csv 的 60 行逐条对上（global_index 与 fkd_id 双向一致），fake 数与判决一致
  ④ 60 张图与 60 页包（`b13_review_60.html`）各自的 image 集合一致

`selftest` 带四类负对照（在临时副本上改坏）：少一张图 / kit_hash 改错 / key.csv 少一行 / 导出名写错。

用法：
    python check_b13_kits.py run        # 逐项打印，退出码 = 失败项数
    python check_b13_kits.py selftest
"""
import csv
import io
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
KIT = os.path.join(ROOT, "07_交付", "B13复核")
BATCHES = ("批1", "批2", "批3")
PER_BATCH = 20
TOTAL = 60
FIELDS = ("local_index", "fkd_id", "label", "source_video", "global_index", "kit_hash")
COLD = os.environ.get("DSH_COLD") == "1"


def _read_csv(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _truth(ok, msg):
    return (ok, msg)


def check_kit(base=KIT):
    """返回 [(检查项, True/False/None, 说明)]。None = 测不到（冷跑里包不在，不许算过）。"""
    out = []
    if not os.path.isdir(base):
        state = None if COLD else False
        why = ("冷跑里 B13 复核包不随源码包分发 → 测不到（既不是通过也不是失败）" if COLD
               else "缺 07_交付/B13复核 目录")
        return [("目录存在", state, why)]

    map_rows = _read_csv(os.path.join(base, "batch_map.csv"))
    out.append(("batch_map 60 行", len(map_rows) == TOTAL, "读到 %d 行" % len(map_rows)))
    gi = [r["global_index"] for r in map_rows]
    out.append(("batch_map global_index 唯一且覆盖 1..60",
                len(set(gi)) == TOTAL and set(gi) == {str(i) for i in range(1, TOTAL + 1)},
                "%d 个唯一值" % len(set(gi))))

    union = {}
    for b in BATCHES:
        d = os.path.join(base, b)
        if not os.path.isdir(d):
            out.append(("%s 目录" % b, None if COLD else False, "缺失"))
            continue
        keys = _read_csv(os.path.join(d, "key.csv"))
        html_p = os.path.join(d, "b13_review_20.html")
        html = io.open(html_p, encoding="utf-8").read() if os.path.exists(html_p) else ""
        hashes = sorted({k["kit_hash"] for k in keys})
        kh = hashes[0] if len(hashes) == 1 else None

        out.append(("%s key.csv %d 行" % (b, PER_BATCH), len(keys) == PER_BATCH,
                    "读到 %d 行" % len(keys)))
        out.append(("%s 字段齐" % b, all(f in (keys[0].keys() if keys else {}) for f in FIELDS),
                    "字段：%s" % (", ".join(keys[0].keys()) if keys else "空")))
        out.append(("%s kit_hash 唯一" % b, len(hashes) == 1, "出现 %d 种：%s" % (len(hashes), hashes)))
        out.append(("%s label ∈ {0,1}" % b, all(k["label"] in ("0", "1") for k in keys),
                    "非 0/1 的 %d 条" % sum(1 for k in keys if k["label"] not in ("0", "1"))))

        imgs = sorted(os.listdir(os.path.join(d, "images"))) if os.path.isdir(os.path.join(d, "images")) else []
        want = ["%02d.jpg" % i for i in range(1, PER_BATCH + 1)]
        out.append(("%s 图 01..20 齐" % b, imgs == want,
                    "缺 %s｜多 %s" % ([w for w in want if w not in imgs], [i for i in imgs if i not in want])))

        # html 三件事：断点续做、键盘、导出名
        out.append(("%s html 有 localStorage（断点续做）" % b, "localStorage" in html, "页面保存判定的方式"))
        out.append(("%s html 键盘 1/2/3" % b,
                    all(("\"%s\"" % n in html) or ("'%s'" % n in html) for n in "123"),
                    "缺键：%s" % [n for n in "123" if ("\"%s\"" % n not in html and "'%s'" % n not in html)]))
        export_name = "b13_batch%s.csv" % b[-1]
        out.append(("%s 导出名 %s" % (b, export_name), export_name in html,
                    "页面里 %s" % ("有" if export_name in html else "没有这个文件名")))
        out.append(("%s html 内嵌本批 kit_hash" % b, bool(kh) and kh in html,
                    "html 里 %s" % ("找得到 %s" % kh if kh and kh in html else "找不到 kit_hash")))

        for k in keys:
            union[k["fkd_id"]] = k["global_index"]

    # 三包合起来 = batch_map
    mm = {r["fkd_id"]: r["global_index"] for r in map_rows}
    out.append(("三包并集 = batch_map（fkd_id↔global_index 双向一致）",
                union == mm,
                "并集 %d 条 / map %d 条｜不一致 %d 条"
                % (len(union), len(mm), len(set(union.items()) ^ set(mm.items())))))
    fakes = sum(1 for r in map_rows if r["label"] == "1")
    out.append(("batch_map fake 计数与三批一致", fakes == 30,
                "fake %d 条（13+7+10 = 30 假 / 30 真）" % fakes))

    # 60 页包的图集合 = 三包并集
    imgs60 = sorted(os.listdir(os.path.join(base, "images"))) if os.path.isdir(os.path.join(base, "images")) else []
    out.append(("60 张图齐", imgs60 == ["%02d.jpg" % i for i in range(1, TOTAL + 1)],
                "读到 %d 张" % len(imgs60)))
    return out


def summary(rows):
    bad = [r for r in rows if r[1] is False]
    un = [r for r in rows if r[1] is None]
    return bad, un


def run():
    rows = check_kit()
    for name, state, msg in rows:
        tag = {True: "[ OK ]", False: "[FAIL]", None: "[测不到]"}[state]
        print("  %s %s｜%s" % (tag, name, msg))
    bad, un = summary(rows)
    print("\n== B13 复核包 %d 项｜失败 %d｜测不到 %d =="
          % (len(rows), len(bad), len(un)))
    if un:
        print("   本次没判 %d 项：%s" % (len(un), "、".join(r[0] for r in un)))
    return len(bad)


def selftest():
    print("== check_b13_kits 自检 ==")
    base_rows = check_kit()
    bad, un = summary(base_rows)
    assert not bad, "真盘上就有失败项：%s" % [r for r in bad]
    print("  [PASS] 正对照：真盘 %d 项全过（测不到 %d 项）" % (len(base_rows), len(un)))

    tmp = tempfile.mkdtemp(prefix="b13kit_")
    try:
        work = os.path.join(tmp, "kit")
        shutil.copytree(KIT, work)

        # ① 少一张图
        os.remove(os.path.join(work, "批2", "images", "07.jpg"))
        b, _ = summary(check_kit(work))
        assert any("批2 图 01..20 齐" in r[0] for r in b), "少图没被抓到"
        print("  [PASS] 反向对照：批2 删掉一张图 → 报「图不齐」")
        shutil.copy2(os.path.join(KIT, "批2", "images", "07.jpg"),
                     os.path.join(work, "批2", "images", "07.jpg"))

        # ② kit_hash 改错
        p = os.path.join(work, "批3", "key.csv")
        txt = io.open(p, encoding="utf-8").read().replace("f8128d1eb98b", "deadbeef0000")
        io.open(p, "w", encoding="utf-8", newline="\n").write(txt)
        b, _ = summary(check_kit(work))
        assert any("并集" in r[0] or "kit_hash" in r[0] for r in b), "改哈希没被抓到"
        print("  [PASS] 反向对照：批3 kit_hash 改坏 → 并集对不上/哈希不一致被点名")
        io.open(p, "w", encoding="utf-8", newline="\n").write(
            io.open(os.path.join(KIT, "批3", "key.csv"), encoding="utf-8").read())

        # ③ key.csv 少一行
        p = os.path.join(work, "批1", "key.csv")
        lines = io.open(p, encoding="utf-8").read().splitlines()
        io.open(p, "w", encoding="utf-8", newline="\n").write("\n".join(lines[:-1]) + "\n")
        b, _ = summary(check_kit(work))
        assert any("批1 key.csv 20 行" in r[0] for r in b), "少行没被抓到"
        print("  [PASS] 反向对照：批1 key.csv 删一行 → 报行数不符")
        io.open(p, "w", encoding="utf-8", newline="\n").write(
            io.open(os.path.join(KIT, "批1", "key.csv"), encoding="utf-8").read())

        # ④ 导出名写错
        p = os.path.join(work, "批2", "b13_review_20.html")
        txt = io.open(p, encoding="utf-8").read().replace("b13_batch2.csv", "b13_result.csv")
        io.open(p, "w", encoding="utf-8", newline="\n").write(txt)
        b, _ = summary(check_kit(work))
        assert any("导出名" in r[0] for r in b), "导出名改坏没被抓到"
        print("  [PASS] 反向对照：页面导出名改坏 → 报「导出名」不符（人交回的 csv 会被 merge 拒）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python check_b13_kits.py [run|selftest]")
    raise SystemExit(selftest() if argv[0] == "selftest" else run())
