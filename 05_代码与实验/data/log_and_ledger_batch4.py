# -*- coding: utf-8 -*-
"""第四批量：把表 2 的每个单元格都入账。

为什么：表 2 有 4 臂 × 4 个量（top-1 / top-5 / 零假设均值 / 零假设上界）。
之前只入了 top-1，结果段一贴全表，机械门就会把 top-5 与零假设列判成
UNTRACED_NUMBER。**发表出去的每一个单元格都得在台账里**，这才是 S8 的本意，
而不是"把没入账的格子删掉"。

数字来源：`feats/h_d3_proxy_v2.json`（原始测量），经 `paper_numbers.py` 转发。
"""
import io, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
RUN = os.path.join(PROJ, "_agent", "runs", "2026-12-09-论文对账")
LEDGER = os.path.join(HERE, "results", "results.json")
PN = os.path.join(HERE, "results", "paper_numbers.json")

QUANT = [("top5", "retrieval_top5", 4),
         ("null_mean", "null_mean", 4),
         ("null_max", "null_max", 4),
         ("p", "p_ge_observed", 3)]


def code_bundle_hash():
    import hashlib
    parts = []
    for n in sorted(os.listdir(HERE)):
        if n.endswith(".py"):
            h = hashlib.sha256(open(os.path.join(HERE, n), "rb").read()).hexdigest()[:16]
            parts.append("%s:%s" % (n, h))
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def main():
    pn = json.load(io.open(PN, encoding="utf-8-sig"))
    arms = pn["h_d3"]
    sha = code_bundle_hash()
    # 来源日志用第三批已经落盘的 paper_numbers 运行日志
    log = os.path.join("_agent", "runs", "2026-12-09-论文对账", "02_paper_numbers.log")
    if not os.path.exists(os.path.join(PROJ, log)):
        raise SystemExit("来源日志不存在：%s" % log)

    rows = []
    for arm, t in arms.items():
        for key, metric, nd in QUANT:
            rows.append(("H-D3", arm, "sowaiba_x_target", metric,
                         "classical_proxy_%s" % arm, round(t[key], nd),
                         t["n"], "queries", log,
                         "表 2 单元格：%s 臂的 %s；零假设为 20 次标签置换的上界口径" % (arm, metric)))

    print("== 入账 %d 行（表 2 剩余单元格）==" % len(rows))
    ok = 0
    for (exp, arm, ds, metric, variant, value, n, nkind, lg, note) in rows:
        argv = [os.path.join(HERE, "ledger_add.py"), "add",
                "--exp", exp, "--arm", arm, "--dataset", ds, "--metric", metric,
                "--variant", variant, "--value", repr(value), "--n", str(n),
                "--n-kind", nkind, "--seeds", "0", "--log", lg, "--note", note,
                "--root", PROJ, "--ledger", LEDGER, "--code-sha", sha]
        r = subprocess.run([sys.executable] + argv, cwd=HERE, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        good = r.returncode == 0
        ok += 1 if good else 0
        print("  [%s] %-36s %-12s = %s" % ("OK" if good else "FAIL", arm, metric, value))
        if not good:
            print("      " + ((r.stdout or "") + (r.stderr or "")).strip()[:300])
    print()
    print("== 入账 %d 行，失败 %d ==" % (ok, len(rows) - ok))
    v = subprocess.run([sys.executable, os.path.join(HERE, "ledger_add.py"), "verify",
                        "--root", PROJ, "--ledger", LEDGER], cwd=HERE,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print((v.stdout or "") + (v.stderr or ""))
    return 0 if ok == len(rows) and v.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
