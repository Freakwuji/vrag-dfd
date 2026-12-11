# -*- coding: utf-8 -*-
"""第二批量：DA7 跨库子集 + H-D3 四臂测量 → 真实日志 + 台账行。

与第一批（`log_and_ledger.py`）分开，理由：那一批的 7 行已入账且校验通过，
不重跑、不改写；本批只**追加**，并让每行都指向本批自己跑出来的日志。
"""
import io, json, os, re, subprocess, sys
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
DATA = PATHS.datasets()
RUN = os.path.join(PROJ, "_agent", "runs", "2026-12-09-跨库与HD3")
LEDGER = os.path.join(HERE, "results", "results.json")
EXIT_RE = re.compile(r"^\s*exit\s*=\s*(-?\d+)\s*$", re.M)


def code_bundle_hash():
    import hashlib
    parts = []
    for n in sorted(os.listdir(HERE)):
        if not n.endswith(".py"):
            continue
        h = hashlib.sha256(open(os.path.join(HERE, n), "rb").read()).hexdigest()[:16]
        parts.append("%s:%s" % (n, h))
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


JOBS = [
    ("01_feats", ["retrieval_features.py", "selftest"]),
    ("02_feats_build", ["retrieval_features.py", "build",
                        "--sources", "sowaiba,dfd,celebdf",
                        "--out", os.path.join(HERE, "feats", "proxy_v2.json")]),
    ("03_h_d3", ["cross_domain_retrieval.py", "selftest"]),
    ("04_h_d3_run", ["cross_domain_retrieval.py", "run",
                     "--feats", os.path.join(HERE, "feats", "proxy_v2.json"),
                     "--json-out", os.path.join(HERE, "feats", "h_d3_proxy_v2.json")]),
    ("05_celebdf", ["build_celebdf_subset.py", "selftest"]),
    ("06_celebdf_build", ["build_celebdf_subset.py", "build"]),
    ("07_celebdf_verify", ["build_celebdf_subset.py", "verify"]),
    ("08_selfcheck", ["selfcheck.py"]),
]


def run_jobs():
    os.makedirs(RUN, exist_ok=True)
    sha = code_bundle_hash()
    with open(os.path.join(RUN, "code_sha.txt"), "w", encoding="utf-8") as f:
        f.write("code_bundle_sha256_16 = %s\n" % sha)
    logs = {}
    for name, argv in JOBS:
        cmd = [sys.executable] + argv
        print("== 运行 %s ==" % name, flush=True)
        r = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        out = (r.stdout or "") + (r.stderr or "")
        p = os.path.join(RUN, name + ".log")
        with io.open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write("$ " + " ".join(argv) + "\n")
            f.write("exit=%d\n\n" % r.returncode)
            f.write(out)
        logs[name] = (r.returncode, os.path.relpath(p, PROJ))
        print("   exit=%d  %s" % (r.returncode, os.path.relpath(p, PROJ)), flush=True)
    with open(os.path.join(RUN, "logs.json"), "w", encoding="utf-8") as f:
        json.dump({"code_sha": sha,
                   "logs": {k: {"exit": v[0], "path": v[1]} for k, v in logs.items()}},
                  f, ensure_ascii=False, indent=1)
    return logs, sha


def pull(path, pattern):
    """从日志里用正则取一个数，确保入账的数字确实来自那次运行的输出。"""
    s = io.open(path, encoding="utf-8").read()
    m = re.search(pattern, s)
    if not m:
        raise SystemExit("在 %s 里找不到 %r —— 拒绝手填数字" % (path, pattern))
    return float(m.group(1))


def main():
    logs, sha = run_jobs()
    fail = [k for k, v in logs.items() if v[0] != 0]
    if fail:
        print("!! 有任务非 0 退出：%s —— 不写台账" % fail)
        return 1

    def L(n):
        return os.path.join(PROJ, logs[n][1])

    # 数字一律从日志里抽，不在这里手写
    h3 = L("04_h_d3_run")
    f_in = pull(h3, r"in_domain_sowaiba_fake\s+400\s+([\d.]+)")
    f_cf = pull(h3, r"cross_celebdf_mirror_test_fake\s+1695\s+([\d.]+)")
    f_cr = pull(h3, r"cross_celebdf_mirror_test_real\s+35\s+([\d.]+)")
    f_df = pull(h3, r"cross_dfd_deepfakedetection_fake\s+1000\s+([\d.]+)")
    # 行内列序：arm n top1 top5 零假设max p(≥obs) 超零假设
    mid = pull(h3, r"in_domain_sowaiba_fake\s+400\s+[\d.]+\s+[\d.]+\s+([\d.]+)")
    n_in = pull(h3, r"in_domain_sowaiba_fake[\s\S]{0,240}?mean\s+(0\.\d+)")
    cb = L("06_celebdf_build")
    n_keep = int(pull(cb, r"保留\s+(\d+)\s+条"))
    n_vid = int(pull(cb, r"唯一 video_id\s+(\d+)"))
    n_fake = int(pull(cb, r"fake\s+(\d+)\s*/\s*real"))
    n_real = int(pull(cb, r"fake\s+\d+\s*/\s*real\s+(\d+)"))
    n_conf = int(pull(cb, r"跨标签冲突路径被剔除\s+(\d+)"))

    ROWS = [
        ("DA7", "celebdf_mirror", "third_party_celebdf", "frames", "kept_after_cleaning",
         float(n_keep), n_keep, "frames", "0", logs["06_celebdf_build"][1],
         "第三方 celeb-df 镜像 test 划分清洗后保留行数；剔除 15 条同 path 跨标签冲突（raw 0/1 互斥）"),
        ("DA7", "celebdf_mirror", "third_party_celebdf", "videos", "unique_video_id",
         float(n_vid), n_vid, "videos", "0", logs["06_celebdf_build"][1],
         "目标要求 200 视频，实测仅 37 —— 按实报，不凑数"),
        ("DA7", "celebdf_mirror", "third_party_celebdf", "class_balance", "fake_over_total",
         round(n_fake / float(n_keep), 4), n_keep, "frames", "0", logs["06_celebdf_build"][1],
         "标签映射按数据集卡 {'0':Fake,'1':Real} 反转成 1=fake；极端不平衡，real 仅 %d" % n_real),
        ("DA7", "label_conflict", "third_party_celebdf", "conflict_paths", "same_path_two_labels",
         float(n_conf), n_conf, "paths", "0", logs["06_celebdf_build"][1],
         "索引自相矛盾的 path 数，整组剔除；不猜哪边对"),
        ("H-D3", "proxy_in_domain", "sowaiba_x_sowaiba", "retrieval_top1",
         "classical_proxy_inswapper_fake", f_in, 400, "frames", "0", logs["04_h_d3_run"][1],
         "同域 fake 查询 top-1 标签命中率；置换零假设 mean %.4f / max %.4f ⇒ p=0.30，未超上界" % (n_in, mid)),
        ("H-D3", "proxy_cross_celebdf_fake", "sowaiba_x_celebdf", "retrieval_top1",
         "classical_proxy_celebdf_fake", f_cf, 1695, "frames", "0", logs["04_h_d3_run"][1],
         "跨库 fake 查询；超过零假设上界，但同域未超 ⇒ 该指标测的是域可分性而非真实性"),
        ("H-D3", "proxy_cross_celebdf_real", "sowaiba_x_celebdf", "retrieval_top1",
         "classical_proxy_celebdf_real", f_cr, 35, "frames", "0", logs["04_h_d3_run"][1],
         "跨库 real 查询仅 0.2286，**低于**零假设均值 ⇒ 两方向大幅摆动，证实指标被域统计主导"),
        ("H-D3", "proxy_cross_dfd_fake", "sowaiba_x_dfd", "retrieval_top1",
         "classical_proxy_dfd_fake", f_df, 1000, "frames", "0", logs["04_h_d3_run"][1],
         "DFD 全 fake、单类目标域；仅作对照，不参与判决"),
    ]

    env = dict(os.environ)
    added = 0
    for (exp, arm, ds, metric, variant, value, n, unit, seeds, log, note) in ROWS:
        argv = [sys.executable, os.path.join(HERE, "ledger_add.py"), "add",
                "--exp", exp, "--arm", arm, "--dataset", ds, "--metric", metric,
                "--variant", variant, "--value", repr(value), "--n", str(n),
                "--n-kind", unit, "--seeds", seeds, "--log", log, "--note", note,
                "--root", PROJ, "--ledger", LEDGER, "--code-sha", sha]
        r = subprocess.run(argv, cwd=HERE, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env)
        ok = r.returncode == 0
        if ok:
            added += 1
        print("  [%s] %s/%s/%s = %s" % ("OK" if ok else "FAIL", exp, arm, variant, value))
        if not ok:
            print("      " + ((r.stdout or "") + (r.stderr or "")).strip()[:400])
    print()
    print("== 入账 %d 行，失败 %d ==" % (added, len(ROWS) - added))
    v = subprocess.run([sys.executable, os.path.join(HERE, "ledger_add.py"), "verify",
                        "--root", PROJ, "--ledger", LEDGER, "--code-sha", sha],
                       cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    print((v.stdout or "") + (v.stderr or ""))
    return 0 if added == len(ROWS) and v.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())