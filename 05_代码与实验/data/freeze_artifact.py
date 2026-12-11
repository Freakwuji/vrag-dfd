# -*- coding: utf-8 -*-
"""冻版工具（仪器 #49）：把「冻结」从手改 `results.json` 变成一条命令。

为什么需要：`frozen` 数组此前**没有工具**——只能手改 JSON。手改的后果不是格式错，而是
「你以为冻了」。第 65 轮要给主臂 F-CoT 链补冻版，才发现没有入口：这正好也是 B5
（预注册未真冻结）在工程层的根。

规矩（都写进 selftest 的负对照）：
  · 只允许冻项目根下的文件（防把别人的东西冻进来）
  · 同路径同 sha → 幂等（不写盘、不重复）
  · 同路径不同 sha → **拒写**，必须显式 `--replace` 并写新 note（改内容要留痕）
  · 冻之前先在盘上重算，`bytes` 与 `sha256_16` 都由盘上实测填，不接受命令行传入

用法：
    python freeze_artifact.py add --path 05_代码与实验/data/fcot/x.jsonl --note "说明"
    python freeze_artifact.py add ... --replace
    python freeze_artifact.py list
    python freeze_artifact.py selftest
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")


def sha16(path):
    h = hashlib.sha256()
    n = 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            n += len(chunk)
    return h.hexdigest()[:16], n


def _rel(path, root=ROOT):
    ap = os.path.abspath(path)
    if not ap.startswith(os.path.abspath(root)):
        raise AssertionError("拒绝：%s 不在项目根下" % ap)
    return os.path.relpath(ap, root)


def add(rel_path, note, replace=False, ledger=LEDGER, root=ROOT):
    ap = os.path.join(root, rel_path)
    if not os.path.exists(ap):
        raise AssertionError("拒绝：盘上没有 %s" % rel_path)
    if not str(note or "").strip():
        raise AssertionError("拒绝：note 不能为空（冻版必须写清这是什么）")
    rel = _rel(ap, root)
    key = rel.replace("/", "\\")
    s16, nbytes = sha16(ap)
    d = json.load(io.open(ledger, encoding="utf-8-sig"))
    fr = d.setdefault("frozen", [])
    for e in fr:
        if e.get("path") == key:
            if e.get("sha256_16") == s16:
                return "幂等", e
            if not replace:
                raise AssertionError("拒绝：%s 已冻结为 %s，盘上是 %s —— 改内容要 --replace 并写明原因"
                                     % (rel, e.get("sha256_16"), s16))
            e.update({"sha256_16": s16, "bytes": nbytes, "note": note})
            io.open(ledger, "w", encoding="utf-8", newline="\n").write(
                json.dumps(d, ensure_ascii=False, indent=2) + "\n")
            return "改冻", e
    entry = {"path": key, "sha256_16": s16, "bytes": nbytes, "note": note}
    fr.append(entry)
    io.open(ledger, "w", encoding="utf-8", newline="\n").write(
        json.dumps(d, ensure_ascii=False, indent=2) + "\n")
    return "新冻", entry


def run():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["add", "list", "selftest"])
    ap.add_argument("--path")
    ap.add_argument("--note", default="")
    ap.add_argument("--replace", action="store_true")
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    if a.cmd == "list":
        d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
        for e in d.get("frozen", []):
            print("  %-64s %s %10d  %s" % (e["path"], e["sha256_16"], e["bytes"], e["note"][:30]))
        print("共 %d 件" % len(d.get("frozen", [])))
        return 0
    if not a.path:
        raise SystemExit("add 需要 --path（项目根相对路径）")
    state, e = add(a.path, a.note, a.replace)
    print("[%s] %s  %s  %d 字节" % (state, e["path"], e["sha256_16"], e["bytes"]))
    return 0


def selftest():
    print("== freeze_artifact 自检 ==")
    tmp = tempfile.mkdtemp(prefix="freeze_")
    try:
        root = os.path.join(tmp, "proj")
        os.makedirs(os.path.join(root, "data", "results"))
        os.makedirs(os.path.join(root, "data", "x"))
        led = os.path.join(root, "data", "results", "results.json")
        io.open(led, "w", encoding="utf-8").write(json.dumps({"rows": [], "frozen": []}))
        f = os.path.join(root, "data", "x", "a.txt")
        io.open(f, "w", encoding="utf-8", newline="\n").write("alpha\n")

        state, e = add("data/x/a.txt", "测试用文件", ledger=led, root=root)
        assert state == "新冻" and e["sha256_16"] == sha16(f)[0] and e["bytes"] == 6, (state, e)
        print("  [PASS] 正对照：新冻一个文件 → sha/bytes 由盘上实测填（%s）" % e["sha256_16"])

        state, _ = add("data/x/a.txt", "测试用文件", ledger=led, root=root)
        assert state == "幂等"
        n_after = len(json.load(io.open(led, encoding="utf-8"))["frozen"])
        assert n_after == 1, "幂等写重了"
        print("  [PASS] 正对照：同路径同 sha → 幂等（不重复入账）")

        io.open(f, "w", encoding="utf-8", newline="\n").write("beta\n")
        try:
            add("data/x/a.txt", "改了内容", ledger=led, root=root)
            raise AssertionError("改了内容竟允许覆盖")
        except AssertionError as ex:
            assert "已冻结为" in str(ex)
        print("  [PASS] 反向对照：内容变了却不带 --replace → 拒写")
        state, e = add("data/x/a.txt", "改冻：测负对照", replace=True, ledger=led, root=root)
        assert state == "改冻" and e["sha256_16"] == sha16(f)[0]
        print("  [PASS] 正对照：带 --replace 才能改冻，并留下新 note")

        try:
            add("../outside.txt", "越界", ledger=led, root=root)
            raise AssertionError("越界路径竟允许")
        except AssertionError as ex:
            assert "不在项目根下" in str(ex) or "盘上没有" in str(ex)
        print("  [PASS] 反向对照：项目根外的路径 → 拒绝")

        try:
            add("data/x/a.txt", "  ", replace=True, ledger=led, root=root)
            raise SystemExit("自检失败：空 note 竟被允许")
        except AssertionError as ex:
            assert "note" in str(ex)
        print("  [PASS] 反向对照：note 为空 → 拒绝（冻版必须写清这是什么）")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
