# -*- coding: utf-8 -*-
"""第三批量：把派生量与审计规模入账。

为什么必须单列一批：
  `check_paper.py` 会比对结果段里**每一个 ≥10 的整数**和**每一个带小数的数**。
  "17 件仪器""208 条断言""0.5673 的绝对摆动""−17.50 个百分点"这些若不入账，
  机械门会判 UNTRACED_NUMBER。把它们当实验数字一样登记，才是"数字只有一条来源"。

数字来源：`paper_numbers.json`（由 `paper_numbers.py` 现算），**不在此处手写**。
"""
import io, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
RUN = os.path.join(PROJ, "_agent", "runs", "2026-12-09-论文对账")
LEDGER = os.path.join(HERE, "results", "results.json")
PN = os.path.join(HERE, "results", "paper_numbers.json")


def code_bundle_hash():
    import hashlib
    parts = []
    for n in sorted(os.listdir(HERE)):
        if n.endswith(".py"):
            h = hashlib.sha256(open(os.path.join(HERE, n), "rb").read()).hexdigest()[:16]
            parts.append("%s:%s" % (n, h))
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def run(name, argv):
    os.makedirs(RUN, exist_ok=True)
    r = subprocess.run([sys.executable] + argv, cwd=HERE, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    p = os.path.join(RUN, name + ".log")
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("$ " + " ".join(argv) + "\n")
        f.write("exit=%d\n\n" % r.returncode)
        f.write((r.stdout or "") + (r.stderr or ""))
    print("  %-14s exit=%d  %s" % (name, r.returncode, os.path.relpath(p, PROJ)))
    return r.returncode, os.path.relpath(p, PROJ)


def main():
    print("== 跑来源脚本 ==")
    e1, l_stat = run("01_audit_stats", ["audit_stats.py"])
    e2, l_num = run("02_paper_numbers", ["paper_numbers.py"])
    if e1 or e2:
        print("!! 来源脚本非 0 退出，不写台账")
        return 1
    sha = code_bundle_hash()
    io.open(os.path.join(RUN, "code_sha.txt"), "w", encoding="utf-8", newline="\n") \
        .write("code_bundle_sha256_16 = %s\n" % sha)

    pn = json.load(io.open(PN, encoding="utf-8-sig"))
    d = pn["derived"]
    au = pn["audit"]

    ROWS = [
        ("AUDIT", "instruments", "data_pipeline", "count", "selfcheck_registered",
         float(au["instruments"]), au["instruments"], "instruments", l_stat,
         "已验证仪器数（selfcheck 登记条目）；连续 5 次全 0 退出"),
        ("AUDIT", "assertions", "data_pipeline", "count", "assert_lines_in_data_scripts",
         float(au["assertions"]), au["assertions"], "assertions", l_stat,
         "数据目录 21 个脚本里行首 assert 的条数；只增不减"),
        ("AUDIT", "trace_files", "data_pipeline", "count", "trace_md_table_rows",
         float(au["trace_files"]), au["trace_files"], "files", l_stat,
         "docs/trace.md 登记文件数；make_trace --verify 需一致"),
        ("AUDIT", "frozen_artifacts", "data_pipeline", "count", "ledger_frozen_entries",
         float(au["frozen_artifacts"]), au["frozen_artifacts"], "files", l_stat,
         "台账 frozen 数组长度；check_paper 会逐个重算 sha256 比对"),
        ("H-D3", "swing", "sowaiba_x_celebdf", "top1_swing", "abs_fake_minus_real",
         round(d["swing"], 4), 1730, "queries", l_num,
         "跨库 fake 臂与 real 臂 top-1 之差的绝对值；用于说明指标被域统计主导"),
        ("H-D3", "drop_pt_dfd", "sowaiba_x_dfd", "drop_pt", "in_domain_minus_cross",
         round(d["drop_pt_dfd"], 2), 1400, "queries", l_num,
         "同域 − 跨库(DFD)，单位百分点；**方向为负**，不得写成「跨域检索未退化」"),
    ]

    print()
    print("== 入账 ==")
    ok = 0
    for (exp, arm, ds, metric, variant, value, n, nkind, log, note) in ROWS:
        argv = [os.path.join(HERE, "ledger_add.py"), "add",
                "--exp", exp, "--arm", arm, "--dataset", ds, "--metric", metric,
                "--variant", variant, "--value", repr(value), "--n", str(n),
                "--n-kind", nkind, "--seeds", "deterministic", "--log", log,
                "--note", note, "--root", PROJ, "--ledger", LEDGER,
                "--code-sha", sha]
        r = subprocess.run([sys.executable] + argv, cwd=HERE, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
        good = r.returncode == 0
        ok += 1 if good else 0
        print("  [%s] %s/%s/%s = %s" % ("OK" if good else "FAIL", exp, arm, variant, value))
        if not good:
            print("      " + ((r.stdout or "") + (r.stderr or "")).strip()[:300])
    print()
    print("== 入账 %d 行，失败 %d ==" % (ok, len(ROWS) - ok))
    v = subprocess.run([sys.executable, os.path.join(HERE, "ledger_add.py"), "verify",
                        "--root", PROJ, "--ledger", LEDGER], cwd=HERE,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print((v.stdout or "") + (v.stderr or ""))
    return 0 if ok == len(ROWS) and v.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
