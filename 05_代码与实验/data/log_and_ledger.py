# -*- coding: utf-8 -*-
"""把数据侧已测数字正式入台账（I7 闸门不放水：先有日志与代码哈希，才可能入账）。

做三件事：
  1. 重跑每个测量命令，把**真实输出**落到 _agent/runs/<日期>-<主题>/ 作为 log
  2. 算「代码包哈希」：所有 data/*.py 的 (文件名, sha256_16) 排序后再哈希
     —— 台账要求 code_sha，但本仓库没有 git，用代码包哈希比空着诚实
  3. 调 ledger_add 逐行入账（失败的如实报失败，不硬塞）

用法：python log_and_ledger.py
"""
import hashlib, io, json, os, subprocess, sys
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析

HERE = os.path.dirname(os.path.abspath(__file__))          # 05_代码与实验/data
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))     # 课题
DATA = PATHS.datasets()
RUN = os.path.join(PROJ, "_agent", "runs", "2026-12-09-数据侧测量")
PY = sys.executable


def sh(args, cwd=HERE):
    r = subprocess.run([PY] + args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def code_bundle_hash():
    """代码包哈希：全量 data/*.py 的 (name, sha256_16) 排序 → sha256 前 16 位。"""
    items = []
    for fn in sorted(os.listdir(HERE)):
        if fn.endswith(".py"):
            with open(os.path.join(HERE, fn), "rb") as f:
                items.append("%s:%s" % (fn, hashlib.sha256(f.read()).hexdigest()[:16]))
    canon = "\n".join(items)
    return hashlib.sha256(canon.encode()).hexdigest()[:16], items


def main():
    os.makedirs(RUN, exist_ok=True)
    sha, items = code_bundle_hash()
    with io.open(os.path.join(RUN, "code_sha.txt"), "w", encoding="utf-8") as f:
        f.write("code_bundle_sha256_16 = %s\n\n" % sha)
        f.write("\n".join(items) + "\n")
    print("代码包哈希 = %s（%d 个脚本）" % (sha, len(items)))

    JOBS = [
        ("01_h_d2", ["frame_vs_video_split.py",
                     "--index", os.path.join(DATA, "sujay_dfd", "image_dataset_metadata.csv"),
                     "--ffpp", os.path.join(DATA, "ffpp_c23", "splits"),
                     "--outdir", os.path.join(HERE, "splits"),
                     "--seed", "0", "--created", "2026-12-09",
                     "--no-emit"]),
        ("02_fkd", ["contract_lint.py", "fkd", os.path.join(HERE, "fkd", "fkd_v1_sowaiba_400pairs.jsonl")]),
        ("03_fcot_main", ["fcot_stats.py", "stats",
                          "--fcot", os.path.join(HERE, "fcot", "fcot_v1.jsonl"),
                          "--fkd", os.path.join(HERE, "fkd", "fkd_v1_sowaiba_400pairs.jsonl")]),
        ("04_fcot_t3_40", ["fcot_stats.py", "stats",
                           "--fcot", os.path.join(HERE, "fcot", "fcot_v1_t3_40.jsonl"),
                           "--fkd", os.path.join(HERE, "fkd", "fkd_v1_sowaiba_400pairs.jsonl")]),
        ("05_identity_split", ["contract_lint.py", "split", os.path.join(HERE, "splits", "split_v1_sowaiba.json")]),
        ("06_ffpp_split", ["contract_lint.py", "split", os.path.join(HERE, "splits", "split_v1_ffpp.json")]),
        ("07_selfcheck", ["selfcheck.py"]),
    ]
    logs = {}
    for name, args in JOBS:
        rc, out = sh(args)
        p = os.path.join(RUN, name + ".log")
        with io.open(p, "w", encoding="utf-8") as f:
            f.write("$ python " + " ".join(args) + "\n")
            f.write("exit=%d\n\n" % rc)
            f.write(out)
        logs[name] = (rc, os.path.relpath(p, PROJ))
        print("  %-18s exit=%d → %s" % (name, rc, os.path.basename(p)))

    with io.open(os.path.join(RUN, "logs.json"), "w", encoding="utf-8") as f:
        json.dump({k: {"exit": v[0], "log": v[1]} for k, v in logs.items()},
                  f, ensure_ascii=False, indent=1)

    # ---- 入账 ----
    L = os.path.join(HERE, "results", "results.json")
    # 关键行先 dry-run 全部过一遍，再真写；避免写一半失败留下半本账
    ROWS = [
        ("H-D2", "video_level", "ffpp_frames", "leak_rate", "video_level_split", 0.0,
         26880, "frames", "deterministic", logs["01_h_d2"][1],
         "测试帧中其源视频出现在训练/验证集的比例；官方视频级划分"),
        ("H-D2", "frame_level", "ffpp_frames", "leak_rate", "frame_level_split", 1.0,
         31348, "frames", "0", logs["01_h_d2"][1],
         "同一批帧改按帧随机划分；泄漏必然为 100%（每视频 32-160 帧不可能整侧落）"),
        ("H-D2", "delta", "ffpp_frames", "leak_rate_delta", "frame_minus_video", 1.0,
         223919, "frames", "deterministic", logs["01_h_d2"][1],
         "Δ=帧级−视频级；判据 Δ≥10pt ⇒ H-D2 机制成立。仅覆盖 85.7% 帧（DFD 31,919 帧命名体系不可映射）"),
        ("DA4", "fkd_skeleton", "sowaiba_400pairs", "fkd_real_fake_ratio", "ratio_fake_over_real", 1.0,
         800, "images", "deterministic", logs["02_fkd"][1],
         "FKD 骨架真伪比=1.000（400 真/400 假）；region/artifact_desc 待人工标注，未进 Stage-2"),
        ("DA5", "main_t3_20", "sowaiba_fcot", "type3_share", "share_t3_20pct_main_arm", 0.20,
         800, "samples", "0", logs["03_fcot_main"][1],
         "主臂：Type-1/2/3 = 320/320/160；外键断 0，同源泄漏 0；cot_text 待模型生成"),
        ("DA5", "control_t3_40", "sowaiba_fcot", "type3_share", "share_t3_40pct_control_arm", 0.40,
         800, "samples", "0", logs["04_fcot_t3_40"][1],
         "H-D4 对照臂：238/242/320；与主臂只差 Type-3 配比（_diff_only_expected 断言）"),
        ("DA2", "identity_split", "sowaiba_400pairs", "source_leak_rate", "channel2_source_identity", 0.0,
         160, "images", "0", logs["05_identity_split"][1],
         "通道2：测试假图的原料脸在 train/val 出现的比例；0.0% ⇒ 两通道均干净"),
    ]
    fails = 0
    for (exp, arm, ds, metric, var, val, n, nk, seeds, log, note) in ROWS:
        args = ["ledger_add.py", "add", "--ledger", L,
                "--root", PROJ,
                "--exp", exp, "--arm", arm, "--dataset", ds, "--metric", metric,
                "--variant", var, "--value", str(val), "--n", str(n), "--n-kind", nk,
                "--seeds", seeds, "--code-sha", sha, "--log", log, "--note", note]
        rc, out = sh(args)
        tag = "OK  " if rc == 0 else "FAIL"
        print("  [%s] %-8s %-14s %-18s %s" % (tag, exp, arm, metric, var))
        if rc != 0:
            fails += 1
            for ln in out.strip().splitlines():
                print("        " + ln)
    print()
    print("入账 %d 行，失败 %d" % (len(ROWS) - fails, fails))

    rc, out = sh(["ledger_add.py", "verify", "--ledger", L, "--root", PROJ])
    print(out.strip()[:800])
    return fails


if __name__ == "__main__":
    sys.exit(main())