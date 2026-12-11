# -*- coding: utf-8 -*-
"""第五批量：仪器集合扩到 18 件后重新登记（修正以新行落账，不改旧行）。"""
import io, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
RUN = os.path.join(PROJ, "_agent", "runs", "2026-12-09-论文对账")
LEDGER = os.path.join(HERE, "results", "results.json")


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
    print("  %-22s exit=%d" % (name, r.returncode))
    return r.returncode, os.path.relpath(p, PROJ), r.stdout or ""


def main():
    e1, l_stat, out = run("03_audit_stats_v2", ["audit_stats.py"])
    e2, l_st, out2 = run("04_paper_numbers_selftest", ["paper_numbers.py", "selftest"])
    if e1 or e2:
        print("!! 来源脚本非 0 退出，不写台账")
        return 1
    import re
    m = re.search(r"仪器数\s+instruments\s+=\s+(\d+)", out)
    if not m:
        return 1
    n_inst = int(m.group(1))
    sha = code_bundle_hash()

    argv = [os.path.join(HERE, "ledger_add.py"), "add",
            "--exp", "AUDIT", "--arm", "instruments", "--dataset", "data_pipeline",
            "--metric", "count", "--variant", "selfcheck_registered_v2",
            "--value", repr(float(n_inst)), "--n", str(n_inst),
            "--n-kind", "instruments", "--seeds", "deterministic",
            "--log", l_stat,
            "--note", "第二轮实测：上一版 %d 件，新增 paper_numbers 一件（渲染器本身也要自检），"
                      "故为 %d 件；自检见 %s" % (n_inst - 1, n_inst,
                                                os.path.basename(l_st)),
            "--root", PROJ, "--ledger", LEDGER, "--code-sha", sha]
    r = subprocess.run([sys.executable] + argv, cwd=HERE, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    print("  [%s] AUDIT/instruments/selfcheck_registered_v2 = %d"
          % ("OK" if r.returncode == 0 else "FAIL", n_inst))
    if r.returncode:
        print("      " + ((r.stdout or "") + (r.stderr or "")).strip()[:300])
    v = subprocess.run([sys.executable, os.path.join(HERE, "ledger_add.py"), "verify",
                        "--root", PROJ, "--ledger", LEDGER], cwd=HERE,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print((v.stdout or "") + (v.stderr or ""))
    return 0 if r.returncode == 0 and v.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
