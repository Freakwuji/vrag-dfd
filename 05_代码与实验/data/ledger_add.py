# -*- coding: utf-8 -*-
"""台账写入器（DA8 / B9 / B11 / 硬约束 #2 #15）。

存在理由：硬约束 #2 说"每个数字必须能回到日志与代码"。靠人记是记不住的，
所以把这条规则做成**写不进去**：
  · 没有 log 路径、或 log 文件不存在 → 拒绝写入
  · 没有 code_sha、或不是 >=7 位十六进制 → 拒绝写入
  · 没有 seeds、或 seeds 为空 → 拒绝写入（单次运行也要写 [0]）
  · 没有声明 metric_variant → 拒绝写入（硬约束 #15：口径不明的数不可比）
  · value 超出该 metric 的合法区间 → 拒绝写入
  · 同 (exp, arm, dataset, metric, variant) 重复 → 拒绝写入（防止同臂刷数）

写入后任何时刻可用 `verify` 复核：所有 log 是否还在、sha 格式是否还合法。

用法：
  python ledger_add.py add --exp E4 --arm rag --dataset ffpp --metric video_auc \
      --variant "mw/mean-frame" --value 0.9123 --n-videos 80 --seeds 0,1,2 \
      --code-sha 3f9a1c2 --log logs/e4_rag.log
  python ledger_add.py list
  python ledger_add.py verify
  python ledger_add.py selftest
退出码：add 失败=1；verify 返回坏行数。
"""
import argparse, hashlib, json, os, re, sys, tempfile
from datetime import datetime

# 台账路径固定为**脚本自身位置**下的 results/，不随调用者 cwd 漂。
# 事故：从项目根跑 verify 时 cwd 相对路径解析不到文件，读成 0 行却报「全部通过」——
# 空台账得到绿勾比报错更危险。
_HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_LEDGER = os.path.join(_HERE, "results", "results.json")

# metric → 合法区间（None 表示不限制）
METRIC_RANGE = {
    "video_auc": (0.0, 1.0),
    "frame_auc": (0.0, 1.0),
    "top1": (0.0, 1.0),
    "top5": (0.0, 1.0),
    "accuracy": (0.0, 1.0),
    "f1": (0.0, 1.0),
    "kappa": (-1.0, 1.0),
    "raw_agreement": (0.0, 1.0),
    "type3_share": (0.0, 1.0),
}
REQUIRED = ["exp", "arm", "dataset", "metric", "metric_variant", "value",
            "n", "n_kind", "seeds", "code_sha", "log", "ts"]
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
# 日志头部的退出码标记（`exit=0` / `exit=1`）。无标记即视为「无法判断那次运行是否成功」。
EXIT_RE = re.compile(r"^\s*exit\s*=\s*(-?\d+)\s*$", re.M)


def load(path):
    if not os.path.exists(path):
        return {"schema": "results/v1", "rows": []}
    with open(path, encoding="utf-8-sig") as f:
        d = json.load(f)
    if isinstance(d, list):
        d = {"schema": "results/v1", "rows": d}
    d.setdefault("rows", [])
    return d


def save(path, d):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)


def infer_root(ledger_path):
    """由台账位置反推项目根：<root>/05_代码与实验/data/results/results.json → <root>。

    为什么要这样做：台账里 log 存的是**项目根相对路径**。若解析根默认取当前工作目录，
    在 data/ 下跑 verify 就会把 `_agent/runs/...` 解析成 `data/_agent/runs/...` 而报 7 行全坏——
    错的不是台账，是解析根。让台账自己决定根，调用者的 cwd 就不再影响结论。
    """
    d = os.path.abspath(os.path.dirname(str(ledger_path)))
    for _ in range(3):
        d = os.path.dirname(d)
    return d


def validate(row, root="."):
    """返回 (ok, problems[])。所有规则集中在这里，add 与 verify 共用。"""
    p = []
    for k in REQUIRED:
        if k not in row or row[k] in (None, "", []):
            p.append("缺字段 %s" % k)

    # code_sha
    sha = str(row.get("code_sha") or "")
    if sha and not SHA_RE.match(sha):
        p.append("code_sha 不合法（需 7–40 位小写十六进制）：%r" % sha)

    # seeds
    seeds = row.get("seeds")
    if seeds is not None and not isinstance(seeds, list):
        p.append("seeds 必须是列表（单次运行写 [0]）")
    elif isinstance(seeds, list) and len(seeds) == 0:
        p.append("seeds 为空")

    # log 必须真实存在
    log = str(row.get("log") or "")
    if log:
        lp = log if os.path.isabs(log) else os.path.join(root, log)
        if not os.path.exists(lp):
            p.append("log 文件不存在：%s（数字无法追溯，拒绝入账）" % log)
        else:
            # log 存在还不够：**退出码非 0 的运行产出的数字不许入账**。
            # 事故来源：H-D2 那行曾用一份 exit=2（argparse 报错）的日志成功入账，
            # 因为旧校验只查"文件在不在"。日志自带 `exit=N` 标记是本仓库的约定。
            try:
                with open(lp, encoding="utf-8", errors="replace") as f:
                    head = f.read(4000)
            except OSError as e:
                head = ""
                p.append("log 读不出来：%s（%s）" % (log, e))
            m = EXIT_RE.search(head)
            if m is None:
                p.append("log 里没有 `exit=` 标记：%s（无退出码的日志无法判断那次运行是否成功，"
                         "请在日志头部写入 exit=N）" % log)
            elif int(m.group(1)) != 0:
                p.append("log 记录的退出码 = %s ≠ 0：%s（那次运行失败了，其数字不入账）"
                         % (m.group(1), log))

    # metric_variant 必填且不许敷衍
    mv = str(row.get("metric_variant") or "").strip()
    if mv and len(mv) < 6:
        p.append("metric_variant 过短（%r）——必须写清口径，如 mw/mean-frame" % mv)

    # value 区间
    if "value" in row and row["value"] is not None:
        try:
            v = float(row["value"])
        except (TypeError, ValueError):
            p.append("value 不是数字：%r" % (row["value"],))
        else:
            rng = METRIC_RANGE.get(str(row.get("metric")))
            if rng and not (rng[0] <= v <= rng[1]):
                p.append("value=%s 超出 %s 的合法区间 %s" % (v, row.get("metric"), rng))
            if row.get("metric") in METRIC_RANGE and not rng:
                p.append("metric %r 没有登记合法区间（先往 METRIC_RANGE 加）" % row.get("metric"))

    # n
    try:
        n = int(row.get("n"))
        if n <= 0:
            p.append("n 必须 > 0")
    except (TypeError, ValueError):
        if "n" in row and row["n"] not in (None, ""):
            p.append("n 不是整数：%r" % (row.get("n"),))

    return (len(p) == 0), p


def key_of(row):
    return (str(row.get("exp")), str(row.get("arm")), str(row.get("dataset")),
            str(row.get("metric")), str(row.get("metric_variant")))


def cmd_add(a):
    path = a.ledger
    d = load(path)
    row = {
        "exp": a.exp, "arm": a.arm, "dataset": a.dataset,
        "metric": a.metric, "metric_variant": a.variant,
        "value": a.value, "n": a.n, "n_kind": a.n_kind,
        "seeds": [s.strip() for s in a.seeds.split(",") if s.strip()],
        "code_sha": a.code_sha, "log": a.log,
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "note": a.note,
    }
    # 可选：B9 建议的定位字段
    for f in ("evidence_id", "fkd_entry_id", "prompt_hash"):
        v = getattr(a, f, "")
        if v:
            row[f] = v

    ok, probs = validate(row, root=a.root)
    dup = [r for r in d["rows"] if key_of(r) == key_of(row)]
    if dup:
        probs.append("已存在同 (exp,arm,dataset,metric,variant) 的行（ts=%s）；如需替换先手工删除"
                     % dup[0].get("ts"))
        ok = False

    if not ok:
        print("== 拒绝写入 %s ==" % path)
        for x in probs:
            print("  FAIL " + x)
        print("  提示：先补日志/代码哈希，再入账。台账不是草稿本。")
        return 1

    if a.dry_run:
        print("== dry-run：校验通过，未写盘 ==")
        print("  " + json.dumps(row, ensure_ascii=False))
        return 0

    d["rows"].append(row)
    save(path, d)
    print("== 已入账 %s（共 %d 行）==" % (path, len(d["rows"])))
    print("  %s | %s | %s | %s(%s) = %s  n=%s %s  seeds=%s"
          % (row["exp"], row["arm"], row["dataset"], row["metric"],
             row["metric_variant"], row["value"], row["n"], row["n_kind"], row["seeds"]))
    return 0


def cmd_list(a):
    d = load(a.ledger)
    rows = d["rows"]
    if not rows:
        print("台账为空。先跑实验，再用 ledger_add.py add 入账。")
        return 0
    print("== 台账（%d 行）==" % len(rows))
    print("%-6s %-14s %-10s %-11s %-18s %8s %7s %-6s" %
          ("exp", "arm", "dataset", "metric", "variant", "value", "n", "seeds"))
    for r in rows:
        print("%-6s %-14s %-10s %-11s %-18s %8s %7s %-6s" %
              (r.get("exp", ""), r.get("arm", "")[:14], r.get("dataset", ""),
               r.get("metric", ""), str(r.get("metric_variant", ""))[:18],
               r.get("value"), r.get("n"), ",".join(map(str, r.get("seeds") or []))))
    return 0


def cmd_verify(a):
    if not os.path.exists(a.ledger):
        print("== 台账复核：文件不存在 ==")
        print("  台账路径 %s 不存在 —— 没有任何数字可复核，按失败处理" % a.ledger)
        return 1
    d = load(a.ledger)
    bad = 0
    print("== 台账复核（%d 行）==" % len(d["rows"]))
    if not d["rows"]:
        print("  —— 空台账：一行都没有，这不是「全部通过」 ——")
        print("  数字尚未入账；请确认这是预期状态，或先跑 log_and_ledger.py")
        return 0
    for i, r in enumerate(d["rows"]):
        ok, probs = validate(r, root=a.root)
        if not ok:
            bad += 1
            print("  [%d] %s/%s/%s" % (i, r.get("exp"), r.get("arm"), r.get("metric")))
            for x in probs:
                print("       FAIL " + x)
    if bad == 0:
        print("  全部通过：log 都在、sha 合法、seeds 非空、口径已声明")
    else:
        print("  坏行数 = %d" % bad)
    return bad


# ---------- 自测 ----------

def selftest():
    tmp = tempfile.mkdtemp(prefix="ledger_")
    ledger = os.path.join(tmp, "results", "results.json")
    log = os.path.join(tmp, "logs", "e4.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "w", encoding="utf-8") as f:
        f.write("exit=0\nepoch 1 loss 0.42\neval video_auc 0.9123\n")

    good = {"exp": "E4", "arm": "rag", "dataset": "ffpp", "metric": "video_auc",
            "metric_variant": "mw/mean-frame", "value": 0.9123, "n": 80,
            "n_kind": "videos", "seeds": ["0", "1", "2"], "code_sha": "3f9a1c2",
            "log": log, "ts": "2026-12-09T20:00:00+08:00"}
    ok, probs = validate(good, root=tmp)
    assert ok, probs

    # 1) 缺 log 文件
    bad = dict(good, log=os.path.join(tmp, "logs", "nope.log"))
    ok, probs = validate(bad, root=tmp)
    assert not ok and any("不存在" in x for x in probs), probs

    # 2) code_sha 不合法
    for s in ("", "XYZ123", "abc"):
        ok, probs = validate(dict(good, code_sha=s), root=tmp)
        assert not ok, (s, probs)

    # 3) seeds 为空/不是列表
    ok, probs = validate(dict(good, seeds=[]), root=tmp)
    assert not ok and any("seeds" in x for x in probs), probs
    ok, probs = validate(dict(good, seeds="0,1"), root=tmp)
    assert not ok and any("列表" in x for x in probs), probs

    # 4) 口径没声明 / 太短
    ok, probs = validate(dict(good, metric_variant=""), root=tmp)
    assert not ok
    ok, probs = validate(dict(good, metric_variant="auc"), root=tmp)
    assert not ok and any("过短" in x for x in probs), probs

    # 5) value 越界
    ok, probs = validate(dict(good, value=1.5), root=tmp)
    assert not ok and any("区间" in x for x in probs), probs
    ok, probs = validate(dict(good, value="abc"), root=tmp)
    assert not ok

    # 6) 端到端：写进去 → verify 通过 → 重复写被拒 → 日志被删后 verify 报坏
    def mkargs(dry=False):
        class _A:
            pass
        a = _A()
        a.ledger, a.root, a.dry_run = ledger, tmp, dry
        a.exp, a.arm, a.dataset = good["exp"], good["arm"], good["dataset"]
        a.metric, a.variant = good["metric"], good["metric_variant"]
        a.value, a.n, a.n_kind = good["value"], good["n"], good["n_kind"]
        a.seeds = ",".join(good["seeds"])
        a.code_sha, a.log, a.note = good["code_sha"], good["log"], "selftest"
        a.evidence_id = a.fkd_entry_id = a.prompt_hash = ""
        return a

    rc = cmd_add(mkargs())
    assert rc == 0, rc
    assert os.path.exists(ledger)

    _A2 = type("A2", (), {})
    v = _A2(); v.ledger, v.root = ledger, tmp
    assert cmd_verify(v) == 0, "刚写入应 verify=0"

    rc = cmd_add(mkargs())                  # 同键重复
    assert rc == 1, "重复行应被拒"

    os.remove(log)
    assert cmd_verify(v) == 1, "log 删除后应报 1 个坏行"

    # 8) 日志存在但那次运行**失败了** → 数字不许入账（事故回归：
    #    H-D2 那行曾拿一份 exit=2 的 argparse 报错日志成功入账）
    badlog = os.path.join(tmp, "logs", "failed.log")
    with open(badlog, "w", encoding="utf-8") as f:
        f.write("exit=2\nusage: xxx.py ... error: argument cmd: invalid choice\n")
    ok, probs = validate(dict(good, log=badlog), root=tmp)
    assert not ok and any("退出码" in x for x in probs), probs

    # 9) 日志没有 exit= 标记 → 无法判断成败，同样不许入账
    nolog = os.path.join(tmp, "logs", "nomark.log")
    with open(nolog, "w", encoding="utf-8") as f:
        f.write("epoch 1 loss 0.42\n")
    ok, probs = validate(dict(good, log=nolog), root=tmp)
    assert not ok and any("exit=" in x for x in probs), probs

    print("ledger_add 自测通过：")
    print("  1. 完整行 → 通过校验")
    print("  2. log 文件不存在 → 拒绝")
    print("  3. code_sha 空/非十六进制/过短 → 拒绝")
    print("  4. seeds 空或非列表 → 拒绝")
    print("  5. metric_variant 空或过短 → 拒绝")
    print("  6. value 越界或非数字 → 拒绝")
    print("  7. 端到端：写入→verify=0→重复被拒→删日志后 verify=1")
    print("  8. log 记着 exit=2（运行失败）→ 拒绝入账")
    print("  9. log 没有 exit= 标记 → 拒绝入账（无退出码即无法判断成败）")

    # 10) 空台账 / 台账不存在 都不得报「全部通过」
    empty = os.path.join(tmp, "results", "empty.json")
    with open(empty, "w", encoding="utf-8") as f:
        f.write('{"schema":"results/v1","rows":[]}')
    _E = type("E", (), {})
    e = _E(); e.ledger, e.root = empty, tmp
    assert cmd_verify(e) == 0, "空台账应 return 0（尚未入账属正常）"
    miss = _E(); miss.ledger, miss.root = os.path.join(tmp, "nope.json"), tmp
    assert cmd_verify(miss) == 1, "台账不存在必须判失败（否则空账拿绿勾）"

    # 11) 台账路径默认值不随 cwd 漂：必须落在脚本自身 results/ 下
    assert os.path.isabs(DEFAULT_LEDGER), DEFAULT_LEDGER
    assert os.path.dirname(DEFAULT_LEDGER) == os.path.join(_HERE, "results"), DEFAULT_LEDGER

    print("  10. 空台账 → 明说「空」，台账不存在 → 判失败（不放空账过关）")
    print("  11. 默认台账路径是绝对路径且固定在脚本旁（不随 cwd 漂）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="list",
                    choices=["add", "list", "verify", "selftest", ""])
    ap.add_argument("--ledger", default=DEFAULT_LEDGER)
    ap.add_argument("--root", default="",
                    help="log 相对路径的解析根；省略则由台账位置反推项目根"
                         "（results/results.json 往上 3 层），不再依赖调用者的 cwd")
    # add 用
    ap.add_argument("--exp", default=""); ap.add_argument("--arm", default="")
    ap.add_argument("--dataset", default=""); ap.add_argument("--metric", default="")
    ap.add_argument("--variant", default=""); ap.add_argument("--value", default=None)
    ap.add_argument("--n", default=None); ap.add_argument("--n-kind", default="videos")
    ap.add_argument("--seeds", default=""); ap.add_argument("--code-sha", default="")
    ap.add_argument("--log", default=""); ap.add_argument("--note", default="")
    ap.add_argument("--evidence-id", default=""); ap.add_argument("--fkd-entry-id", default="")
    ap.add_argument("--prompt-hash", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not a.root:
        a.root = infer_root(a.ledger)

    if a.cmd == "selftest":
        sys.exit(selftest())
    if a.cmd == "add":
        if a.value is not None:
            try:
                a.value = float(a.value)
            except ValueError:
                pass
        if a.n is not None:
            try:
                a.n = int(a.n)
            except ValueError:
                pass
        sys.exit(cmd_add(a))
    if a.cmd == "verify":
        sys.exit(cmd_verify(a))
    sys.exit(cmd_list(a))


if __name__ == "__main__":
    main()
