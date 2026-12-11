# -*- coding: utf-8 -*-
"""论文表格渲染器：表 1/2/3/5/6 的正文块由本脚本生成，并与 `paper/main.md` 逐字节比对。

为什么必须这样（硬约束 #2 / #11）：
  「手写报告里的数字，而不从 stats 文件渲染」是伪造信号。所以：
  1. 表格文本由本脚本产出（源：台账 + 原始测量 JSON + 盘上文件字节数）；
  2. `--check` 模式把每个块拿去正文里找，找不到就非 0 退出。
     —— 手改正文里的一个数字，这个检查立刻炸。
  表 4（假设判决）是文字判断、不含数字，不纳入渲染。

用法：
  python paper_numbers.py             # 打印 + 写 results/paper_numbers.{md,json}
  python paper_numbers.py --check     # 校验正文与渲染结果一致（run_gate 会调）
"""
import io
import json
import os, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
LEDGER = os.path.join(HERE, "results", "results.json")
H3 = os.path.join(HERE, "feats", "h_d3_proxy_v2.json")
PAPER = os.path.join(PROJ, "paper", "main.md")
OUT_MD = os.path.join(HERE, "results", "paper_numbers.md")
OUT_JSON = os.path.join(HERE, "results", "paper_numbers.json")


def f(x, nd=4):
    return ("%." + str(nd) + "f") % x


class _Led(object):
    """按 (exp, arm, variant) 取行，但**撞键必须炸**。

    台账的写入侧唯一键是 (exp, arm, dataset, metric, variant)；本索引故意只用三个字段，
    因为调用方只关心"哪一臂的哪个口径"。代价是同一 (exp, arm, variant) 下可能有
    top1 / top5 / null_max 多行——旧的 dict 推导式会静默取最后一行，读错数看不出来。
    真实事故：H-D3 四臂各有 4 行同 variant，任何一次 3 元组读取都可能拿到 null_max 当 top1。
    所以这里改成撞键即抛，宁可报错也不静默读错。
    """

    def __init__(self, rows):
        self.rows = rows
        self.idx = {}
        for r in rows:
            self.idx.setdefault((r["exp"], r["arm"], r["metric_variant"]), []).append(r)

    def get4(self, exp, arm, variant, metric):
        """四元组取行：同 (exp, arm, variant) 下按 metric 区分（top1/top5/null_max…）。"""
        hit = [r for r in self.idx.get((exp, arm, variant), []) if r["metric"] == metric]
        if not hit:
            raise KeyError("台账里没有 %s" % ((exp, arm, variant, metric),))
        if len(hit) > 1:
            raise KeyError("台账键 %s 命中 %d 行" % ((exp, arm, variant, metric), len(hit)))
        return hit[0]

    def __getitem__(self, k):
        hit = self.idx.get(k)
        if not hit:
            raise KeyError("台账里没有 %s" % (k,))
        if len(hit) > 1:
            raise KeyError("台账键 %s 命中 %d 行（%s），口径不够唯一"
                           % (k, len(hit), "/".join(sorted(x["metric"] for x in hit))))
        return hit[0]


def load_ledger():
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    return _Led(d.get("rows", [])), d


def audit():
    r = subprocess.run([sys.executable, os.path.join(HERE, "audit_stats.py")],
                       cwd=HERE, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("audit_stats 失败：" + (r.stdout + r.stderr)[-400:])
    out = {}
    for k, pat in (("instruments", r"仪器数\s+instruments\s+=\s+(\d+)"),
                   ("assertions", r"断言数\s+assertions\s+=\s+(\d+)"),
                   ("trace_files", r"trace 覆盖文件\s+trace_files\s+=\s+(\d+)"),
                   ("frozen_artifacts", r"冻结产物\s+frozen_artifacts\s+=\s+(\d+)")):
        m = re.search(pat, r.stdout)
        if not m:
            raise SystemExit("audit_stats 输出里找不到 %s" % k)
        out[k] = int(m.group(1))
    return out


def celebdf_counts():
    """子集 CSV 的标签分布（权威来源：文件本身，不是台账里的比例）。"""
    import csv
    p = os.path.join(HERE, "splits", "celebdf_subset_v1.csv")
    n = {0: 0, 1: 0}
    with io.open(p, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            n[int(row["label"])] += 1
    return n[0], n[1]      # real, fake（label 1 = fake）


def h3_arms(led, prefix="blocknorm_"):
    """表 2 的四臂统计，口径 = **每族等权归一化**（blocknorm）。

    为什么不是 321 维原口径：原口径把五族拼成一条向量后只做一次 L2，各族能量极不均衡
    （通道统计族单族能量 ≈ 最小族的 1577 倍），同域臂被压到零假设以内，判决前提不成立。
    口径切换属"修实现缺陷"，不是"挑好看的数"——三个修好的口径方向一致，见 `feats/h_d3_ablation.json`。
    """
    SHORT = {"in_domain_sowaiba_fake": "in",
             "cross_celebdf_mirror_test_fake": "celebdf_fake",
             "cross_celebdf_mirror_test_real": "celebdf_real",
             "cross_dfd_deepfakedetection_fake": "dfd_fake"}
    out = {}
    for arm, s in SHORT.items():
        g = lambda m: led.get4("H-D3", arm, prefix + s, m)
        base = g("top1")
        nm, nmax = g("null_mean")["value"], g("null_max")["value"]
        out[arm] = {"n": int(base["n"]), "top1": base["value"],
                    "top5": g("top5")["value"],
                    "null": {"mean": nm, "max": nmax, "p_ge_obs": g("p_ge_obs")["value"]},
                    "above_null": bool(base["value"] > nmax)}
    return out


def build_tables():
    led, raw = load_ledger()
    au = audit()
    arms = h3_arms(led)          # 表 2 口径：每族等权归一化（见 h3_arms 的说明）

    order = ["in_domain_sowaiba_fake", "cross_celebdf_mirror_test_fake",
             "cross_celebdf_mirror_test_real", "cross_dfd_deepfakedetection_fake"]
    label = {
        "in_domain_sowaiba_fake": "同域（Sowaiba→Sowaiba）",
        "cross_celebdf_mirror_test_fake": "跨库（Sowaiba→celeb-df 镜像，fake）",
        "cross_celebdf_mirror_test_real": "跨库（Sowaiba→celeb-df 镜像，real）",
        "cross_dfd_deepfakedetection_fake": "跨库（Sowaiba→DFD，fake）",
    }
    T = {k: {"n": arms[k]["n"], "top1": arms[k]["top1"], "top5": arms[k]["top5"],
             "null_mean": arms[k]["null"]["mean"], "null_max": arms[k]["null"]["max"],
             "p": arms[k]["null"]["p_ge_obs"], "above": arms[k]["above_null"]}
         for k in order}

    h2 = {k: led[("H-D2", k, v)] for k, v in
          (("video_level", "video_level_split"), ("frame_level", "frame_level_split"),
           ("delta", "frame_minus_video"))}
    da7 = {"kept": led[("DA7", "celebdf_mirror", "kept_after_cleaning")],
           "videos": led[("DA7", "celebdf_mirror", "unique_video_id")],
           "balance": led[("DA7", "celebdf_mirror", "fake_over_total")],
           "conflict": led[("DA7", "label_conflict", "same_path_two_labels")]}
    kept = int(da7["kept"]["value"])
    bal = da7["balance"]["value"]
    n_real, n_fake = celebdf_counts()          # 直接数 CSV，不从比例反推

    blocks = []

    b = []
    b.append("表 1 划分泄漏：视频级与帧级对照")
    b.append("")
    b.append("| 划分方式 | 测试帧数 | 泄漏率 | 口径 |")
    b.append("|---|---|---|---|")
    b.append("| 官方视频级 | %d | %s | 测试帧的源视频是否出现在训练/验证集 |"
             % (h2["video_level"]["n"], f(h2["video_level"]["value"], 2)))
    b.append("| 帧级随机 | %d | %s | 同一批帧改按帧随机划分 |"
             % (h2["frame_level"]["n"], f(h2["frame_level"]["value"], 2)))
    b.append("| Δ（帧级 − 视频级） | %d | %s | 分母为可映射帧总数 |"
             % (h2["delta"]["n"], f(h2["delta"]["value"], 2)))
    blocks.append("t1"); b1 = "\n".join(b)

    b = []
    b.append("表 2 H-D3 四臂跨库检索：代理骨干（每族等权归一化）与真骨干 CLIP 对照，k=5")
    b.append("")
    b.append("| 查询臂 | n | top-1 | top-5 | 零假设均值 | 零假设上界 | p(≥观测) | 超零假设 | CLIP top-1 |")
    b.append("|---|---|---|---|---|---|---|---|---|")
    SHORT2 = {"in_domain_sowaiba_fake": "in", "cross_celebdf_mirror_test_fake": "celebdf_fake",
              "cross_celebdf_mirror_test_real": "celebdf_real",
              "cross_dfd_deepfakedetection_fake": "dfd_fake"}
    for k in order:
        t = T[k]
        b.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s |"
                 % (label[k], t["n"], f(t["top1"]), f(t["top5"]),
                    f(t["null_mean"]), f(t["null_max"]), f(t["p"], 3),
                    "是" if t["above"] else "否",
                    f(led[("DA6", k, "clip_top1_" + SHORT2[k])]["value"])))
    b2 = "\n".join(b)

    b = []
    b.append("表 5 跨库子集实况")
    b.append("")
    b.append("| 项 | 值 | 口径 |")
    b.append("|---|---|---|")
    b.append("| 清洗后帧数 | %d | 剔除同路径跨标签冲突后 |" % kept)
    b.append("| 唯一 video_id | %d | 目标写 200，按实报 |" % int(da7["videos"]["value"]))
    b.append("| fake 帧 / real 帧 | %d / %d | 直接从子集 CSV 数 label 列 |" % (n_fake, n_real))
    b.append("| fake 占比 | %s | fake/(real+fake) |" % f(n_fake / float(kept)))
    b.append("| 同路径跨标签冲突 | %d | 索引自相矛盾，整组剔除 |"
             % int(da7["conflict"]["value"]))
    b3 = "\n".join(b)

    # 表 5：判决是文字，但依据里的数字仍然从台账取
    d5 = {"t3_20": led[("DA5", "main_t3_20", "share_t3_20pct_main_arm")],
          "t3_40": led[("DA5", "control_t3_40", "share_t3_40pct_control_arm")]}
    b = []
    b.append("表 6 四条数据侧假设的判决")
    b.append("")
    b.append("| 假设 | 判决 | 依据 | 缺什么 |")
    b.append("|---|---|---|---|")
    hd1 = lambda arm, var: led[("H-D1", arm, var)]["value"]
    b.append("| H-D1 维度难度差异 | **成立（难度不同），成因不可归因** | 三档 AUC %s / %s / %s；"
             "inswapper 未越上界（p=%s），另两维 p=%s；两两差三个区间都不含 0 | "
             "需同来源下的多维度伪造数据（换脸/唇形/重演）才能把维度与来源分开 |"
             % (f(hd1("inswapper", "hd1_auc_inswapper")), f(hd1("wavtolip", "hd1_auc_wavtolip")),
                f(hd1("faceswap", "hd1_auc_faceswap")), f(hd1("inswapper", "hd1_p_inswapper"), 3),
                f(hd1("wavtolip", "hd1_p_wavtolip"), 3)))
    b.append("| H-D2 帧级划分高估 | 机制成立（表 1）；效应未测 | 泄漏率 %s → %s；候选池已逐个核过，全部不具备判定条件 | 需单标签视频的原始视频序列 |"
             % (f(h2["video_level"]["value"], 2), f(h2["frame_level"]["value"], 2)))
    # H-D3 的判决依据全部现取台账（每族等权口径 = 表 2 主口径）
    gi = lambda arm, var, m: led.get4("H-D3", arm, var, m)["value"]
    h3_in = gi("in_domain_sowaiba_fake", "blocknorm_in", "top1")
    h3_in_null = gi("in_domain_sowaiba_fake", "blocknorm_in", "null_max")
    h3_dfd = gi("cross_dfd_deepfakedetection_fake", "blocknorm_dfd_fake", "top1")
    h3_dp = led[("H-D3-ABL", "drop_pt_dfd", "blocknorm_in_minus_cross")]["value"]
    h3_real = gi("cross_celebdf_mirror_test_real", "blocknorm_celebdf_real", "top1")
    h3_real_mean = gi("cross_celebdf_mirror_test_real", "blocknorm_celebdf_real", "null_mean")
    h3_dry_z = led[("DRY", "cross_celebdf_mirror_test_real", "dry_z_celebdf_real")]["value"]
    b.append("| H-D3 跨域检索退化 | **不成立（方向相反）**；real 侧无区分力 | "
             "同域 %s 越过上界 %s ⇒ 前提成立、可判；跨域 DFD %s 反而高于同域（%s pt）；"
             "同一目标域 real 臂 %s，p=1.000、落在零假设内（随机骨干同尺寸也能低到 %s sd） | "
             "需 real 样本量更大的目标域，才能判 real 侧是骨干性质还是样本量 |"
             % (f(h3_in), f(h3_in_null), f(h3_dfd), f(h3_dp, 2), f(h3_real), f(h3_dry_z, 2)))
    g4 = lambda arm, var: led[("H-D4", arm, var)]["value"]
    b.append("| H-D4 Type-3 配比效应 | **前提不成立：两臂并非只差配比** | 两臂同为 800 条样本（Jaccard %s），"
             "同类型冲突结构最大漂移 0.0000；但 40%% 臂有 %d 条提示词与类型不配对（基线臂 %d 条），"
             "冲突剂量随配比线性上升：%s → %s 条/实例 | 按 cot_type 重建该臂提示词并重新冻结，"
             "之后才谈训练侧噪声曲线 |"
             % (f(g4("arms", "hd4_jaccard_samples")), int(g4("t3_40", "hd4_tmpl_mismatch_t3_40")),
                int(g4("t3_20", "hd4_tmpl_mismatch_t3_20")), f(g4("t3_20", "hd4_conflict_t3_20"), 1),
                f(g4("t3_40", "hd4_conflict_t3_40"), 1)))
    b4 = "\n".join(b)

    b = []
    b.append("表 7 审计规模")
    b.append("")
    b.append("| 项 | 值 | 来源 |")
    b.append("|---|---|---|")
    b.append("| 已验证仪器 | %d | `selfcheck.py` 登记条目 |" % au["instruments"])
    b.append("| 冻结产物 | %d | 台账 `frozen` 数组 |" % au["frozen_artifacts"])
    b5 = "\n".join(b)

    b = []
    b.append("表 8 冻结产物清单")
    b.append("")
    b.append("| 文件 | 字节 | sha256_16 |")
    b.append("|---|---|---|")
    for e in raw.get("frozen", []):
        b.append("| `%s` | %d | `%s` |"
                 % (e["path"].replace("\\", "/"), e["bytes"], e["sha256_16"]))
    b6 = "\n".join(b)

    # 表 8：特征族消融。数值走台账（exp=H-D3-ABL），不走测量 JSON——
    # 机械门只认台账；渲染器直接读 JSON 会让"表里有数、台账没有"在门里炸。
    # 同一 (手臂,变体) 下 top-1 与上界各自的 metric 名不同；且早前几批写入时
    # metric 用过 top1_in / retrieval_top1 两种写法，所以一律走 get4 显式指定 metric。
    # key -> (变体后缀, 可能的 metric 名按写入批次）
    MT = {"in": ("top1", ("top1_in", "retrieval_top1")),
          "in_null": ("null_in", ("top1_in_null_max", "null_max")),
          "dfd": ("top1_dfd", ("top1_dfd", "retrieval_top1")),
          "dfd_null": ("null_dfd", ("top1_dfd_null_max", "null_max")),
          "real": ("top1_real", ("top1_real", "retrieval_top1")),
          "real_null": ("null_real", ("top1_real_null_max", "null_max"))}
    ab = {}
    for fam in ("full", "lbp", "fft", "sharp", "no_chan", "blocknorm", "blocknorm_no_chan"):
        ab[fam] = {}
        for key, (suffix, mets) in MT.items():
            variant = "%s_%s" % (fam, suffix)
            for m in mets:
                try:
                    ab[fam][key] = led.get4("H-D3-ABL", fam, variant, m)["value"]
                    break
                except KeyError:
                    continue
            if key not in ab[fam]:
                raise KeyError("表 3 取不到 %s / %s（变体 %s）" % (fam, key, variant))
    # 注意：循环变量千万别叫 f——模块级的格式化函数 f() 会被这条赋值遮蔽成局部名，
    # 于是函数开头所有 f(...) 调用都炸成 UnboundLocalError（真踩过）。
    dims = {}
    # 变体名两种写法：单族用 <族>_family_dim_of_321，整条配置用 <tag>_dim_of_321
    for fam2, var in (("lbp", "lbp_family_dim_of_321"), ("fft", "fft_family_dim_of_321"),
                      ("sharp", "sharp_family_dim_of_321"), ("hsv", "hsv_family_dim_of_321"),
                      ("chan", "chan_family_dim_of_321"), ("no_chan", "no_chan_dim_of_321"),
                      ("blocknorm", "blocknorm_dim_of_321"),
                      ("blocknorm_no_chan", "blocknorm_no_chan_dim_of_321")):
        dims[fam2] = int(led[("H-D3-ABL", "dim", var)]["value"])
    DIM_ALL = int(led[("H-D3-ABL", "dim", "total_concat_dim")]["value"])

    b = []
    b.append("表 3 特征族消融：检索力来自哪一族（同一检索协议）")
    b.append("")
    b.append("| 参与检索的特征族 | 维度 | 同域 top-1 | 零假设上界 | 跨域 DFD top-1 | 零假设上界 | 跨库 real top-1 | 零假设上界 |")
    b.append("|---|---|---|---|---|---|---|---|")
    b.append("| 全量拼接（原口径：整条一次 L2） | %d | %s | %s | %s | %s | %s | %s |"
             % (DIM_ALL, f(ab["full"]["in"]), f(ab["full"]["in_null"]),
                f(ab["full"]["dfd"]), f(ab["full"]["dfd_null"]), f(ab["full"]["real"]),
                f(ab["full"]["real_null"])))
    for fam, name in (("lbp", "仅 LBP 纹理"), ("fft", "仅径向功率谱"), ("sharp", "仅锐度统计"),
                      ("no_chan", "去掉通道统计（其余四族一次 L2）"),
                      ("blocknorm", "每族等权（表 2 主口径）"),
                      ("blocknorm_no_chan", "每族等权 + 去掉通道统计")):
        b.append("| %s | %d | %s | %s | %s | %s | %s | %s |"
                 % (name, dims[fam], f(ab[fam]["in"]), f(ab[fam]["in_null"]),
                    f(ab[fam]["dfd"]), f(ab[fam]["dfd_null"]), f(ab[fam]["real"]),
                    f(ab[fam]["real_null"])))
    b7 = "\n".join(b)

    swing = abs(T["cross_celebdf_mirror_test_fake"]["top1"]
                - T["cross_celebdf_mirror_test_real"]["top1"])
    d_dfd = (T["in_domain_sowaiba_fake"]["top1"]
             - T["cross_dfd_deepfakedetection_fake"]["top1"]) * 100.0
    sat = all(T[k]["top5"] == 1.0 for k in order)

    # 表 4：真骨干 × 真库的四格（读数来自 exp_real_backbone_retrieval.py 的输出 json）
    rb_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results",
                           "real_backbone_retrieval.json")
    rb = json.load(io.open(rb_path, encoding="utf-8"))
    NAME = {"effort": "Effort（CLIP ViT-L/14 + SVD 残差）", "clip_l14": "纯净 CLIP ViT-L/14 视觉塔"}
    b = []
    b.append("表 4 真骨干 × 真库：检索式判定的四格（FF++ c23 测试 480 帧，k=1）")
    b.append("")
    b.append("| 查询特征 | 检索库 | 同源 | top-1 | AUC | 假召回 | 真召回 |")
    b.append("|---|---|---|---|---|---|---|")
    for c in rb["cells"]:
        b.append("| %s | %s | %s | %s | %s | %s | %s |"
                 % (NAME[c["query"]], c["lib"], "是" if c["same_source"] else "否",
                    f(c["top1_acc"]), f(c["auc"]), f(c["recall_fake"]), f(c["recall_real"])))
    t8 = "\n".join(b)

    derived = {"swing": round(swing, 4), "drop_pt_dfd": round(d_dfd, 2),
               "top5_saturated": sat}
    return {"t1": b1, "t2": b2, "t3": b3, "t4": b4, "t5": b5, "t6": b6, "t7": b7,
            "t8": t8}, {
        "h2": {k: {"n": v["n"], "value": v["value"]} for k, v in h2.items()},
        "h_d3": T, "derived": derived,
        "da7": {k: {"n": v["n"], "value": v["value"]} for k, v in da7.items()},
        "audit": au}


def main():
    tables, obj = build_tables()
    text = "\n\n".join(tables[k] for k in TABLE_KEYS)
    io.open(OUT_MD, "w", encoding="utf-8", newline="\n").write(text + "\n")
    json.dump(obj, io.open(OUT_JSON, "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=1)
    return _cli_tail(tables, obj, text)

TABLE_KEYS = ("t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8")


def _find_caption(lines, caption):
    """按「表 N」定位表注行，而不是整行逐字比。

    原来要求正文里出现**完全相同**的表注行才替换，于是渲染器一改表注措辞，
    sync 就找不到旧块、正文停留在旧表格，而 --check 立刻炸——
    报错是对的，但定位方式让"改个表注"变成一次手工粘贴（手工填数正是硬约束 #2 禁止的）。
    """
    m = re.match(r"^\s*(表\s*\d+)", caption)
    if not m:
        return None
    want = m.group(1).replace(" ", "")
    hits = [i for i, l in enumerate(lines)
            if re.match(r"^\s*表\s*\d+", l) and re.match(r"^\s*(表\s*\d+)", l).group(1).replace(" ", "") == want]
    if len(hits) > 1:
        raise SystemExit("正文里出现多个「%s」表注（行 %s），无法确定替换哪一个"
                         % (m.group(1), [i + 1 for i in hits]))
    return hits[0] if hits else None


def sync_blocks(lines, tables, keys=TABLE_KEYS):
    """把渲染块填进正文。两条路径都幂等：①占位标记 ②按「表 N」定位整块。"""
    changed = []
    for k in keys:
        blk = tables[k].split("\n")
        mk = "<!--%s-->" % k.upper()
        if mk in lines:
            lines[lines.index(mk):lines.index(mk) + 1] = blk
            changed.append(k.upper() + "(标记)")
            continue
        i = _find_caption(lines, blk[0])
        if i is None:
            print("  !! 正文里既无标记也无表注：%s" % blk[0])
            continue
        j = i + 1
        while j < len(lines) and (lines[j].strip() == "" or lines[j].lstrip().startswith("|")):
            j += 1
        # 替换区把表后的空行一起吃掉了，而 blk 末尾没有空行 →
        # 表行会紧贴下一段正文（真踩过：表 3 后面直接接「两件事同时成立」）。
        tail = [""] if (j >= len(lines) or lines[j].strip() != "") else []
        old_seg = lines[i:j]
        lines[i:j] = blk + tail
        # 只在真的改了才报"替换"——否则 sync 的输出永远是"七张表全换了"，
        # 而这个输出是我判断"这次改动到底动没动正文"的唯一凭据。
        changed.append(k.upper() + ("(替换)" if old_seg != blk + tail else "(已一致)"))
    return lines, changed


def _cli_tail(tables, obj, text):
    if "--sync" in sys.argv:
        lines = io.open(PAPER, encoding="utf-8").read().split("\n")
        lines, changed = sync_blocks(lines, tables)
        io.open(PAPER, "w", encoding="utf-8", newline="\n").write("\n".join(lines))
        print("== 已同步正文 ==")
        for c in changed:
            print("  " + c)
        return 0

    if "--check" in sys.argv:
        if not os.path.exists(PAPER):
            print("找不到正文：%s" % PAPER)
            return 2
        body = io.open(PAPER, encoding="utf-8").read()
        miss = [k for k, v in tables.items() if v not in body]
        print("== 表格渲染一致性（正文 vs 脚本渲染） ==")
        for k in TABLE_KEYS:
            print("  %-3s %s" % (k.upper(), "一致" if k not in miss else "**正文与渲染不符**"))
        if miss:
            print()
            for k in miss:
                print("  ---- 期望块 %s ----" % k.upper())
                print(tables[k])
            print("  -> 正文里被手改过，或渲染后未同步粘贴")
            return 1
        print("  -> 全部一致：正文数字与台账/测量文件同源")
        return 0

    d = obj["derived"]
    au = obj["audit"]
    print("== 论文数字（全部现算） ==")
    for k, t in obj["h_d3"].items():
        print("  %-38s n=%-5d top1=%.4f top5=%.4f null_mean=%.4f null_max=%.4f p=%.3f 超=%s"
              % (k, t["n"], t["top1"], t["top5"], t["null_mean"], t["null_max"],
                 t["p"], t["above"]))
    print("  派生：swing=%.4f  drop_pt_dfd=%.2f  top5_saturated=%s"
          % (d["swing"], d["drop_pt_dfd"], d["top5_saturated"]))
    print("  审计：仪器 %d ｜ 断言 %d ｜ trace %d ｜ 冻结 %d"
          % (au["instruments"], au["assertions"], au["trace_files"], au["frozen_artifacts"]))
    print()
    print("  已写 %s" % OUT_MD)
    print("  已写 %s" % OUT_JSON)
    print()
    print(text)
    return 0


def ledger_values():
    """把台账里出现过的所有数值收成集合（含字符串里的第一个数），口径与机械门一致。"""
    raw = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    vals = set()

    def walk(x):
        if isinstance(x, bool):
            return
        if isinstance(x, (int, float)):
            vals.add(float(x))
        elif isinstance(x, str):
            for tok in re.findall(r"-?\d+(?:\.\d+)?", x):
                vals.add(float(tok))
        elif isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(raw)
    return vals


def interesting(tok):
    """需要追溯的数字：带小数，或绝对值 >= 10 的整数（与机械门口径一致）。"""
    return ("." in tok) or abs(float(tok)) >= 10


def selftest():
    print("== paper_numbers 自检 ==")
    tables, obj = build_tables()
    lv = ledger_values()

    def traced(tok):
        v = float(tok)
        for cand in (v, v * 100.0, v / 100.0):
            for l in lv:
                if abs(cand - l) <= max(5e-4, abs(l) * 0.006):
                    return True
        return False

    keys = TABLE_KEYS
    assert all(k in tables for k in keys), "渲染缺表"
    print("  [PASS] %d 张表都渲染出来：%s" % (len(keys), ", ".join(k.upper() for k in keys)))

    caps = [tables[k].split("\n")[0] for k in keys]
    nums = sorted(int(re.match(r"^表 (\d+) ", c).group(1)) for c in caps)
    assert nums == list(range(1, len(nums) + 1)), "表号不连续：%s" % nums
    print("  [PASS] 表号连续：%s" % nums)

    toks = []
    for k in keys:
        for line in tables[k].split("\n")[1:]:
            if not line.lstrip().startswith("|"):
                continue
            # 只查「纯数字单元格」：sha256_16、路径、文件名里的数字不是数值证据
            for cell in line.split("|")[1:-1]:
                c = cell.strip().strip("`")
                if not re.fullmatch(r"-?\d+(?:\.\d+)?", c):
                    continue
                if interesting(c):
                    toks.append((k, c))
    bad = [(k, t) for k, t in toks if not traced(t)]
    assert not bad, "渲染出的数字追不回台账：%s" % bad[:6]
    print("  [PASS] 渲染表格里的 %d 个可追溯数字全部在台账中" % len(toks))

    # 幂等：同一份数据渲染两次必须逐字节相同（否则 sync 会产生重号）
    t2, _ = build_tables()
    assert t2 == tables, "渲染不幂等"
    print("  [PASS] 渲染幂等（两次结果逐字节相同）")

    # 占位标记机制：填充后正文里不得再留任何标记
    if os.path.exists(PAPER):
        body = io.open(PAPER, encoding="utf-8").read()
        left = re.findall(r"<!--T\d+-->", body)
        assert not left, "正文仍有未填充的占位标记：%s" % left
        assert all(tables[k] in body for k in keys), "正文表格与渲染不一致"
        # 以「表 N」开头的正文句子会被机械门当成第二个表注（真踩过）：
        # 除了规范表注之外，不允许任何行以 `表 N` 开头。
        caps = {t.split("\n")[0] for t in tables.values()}
        stray = [l for l in body.split("\n")
                 if re.match(r"^\s*表\s*\d+\s", l) and l.strip() not in caps]
        assert not stray, "存在会被误判成表注的正文行：%s" % stray[:3]
        print("  [PASS] 正文全部表与渲染一致、无残留标记、无以「表 N」开头的正文行")
    else:
        print("  [SKIP] 正文不存在，跳过一致性断言")

    # sync 的定位方式：表注措辞变了也必须找到旧块并整块换掉
    # （真踩过：渲染器改了表注，sync 说"没找到"，正文留着旧表格，只能手工粘数字）
    fake = ["前言", "", "表 2 旧表注措辞", "", "| 查询臂 | n |", "|---|---|", "| 旧行 | 1 |", "", "后记"]
    out, ch = sync_blocks(list(fake), tables, keys=("t2",))
    assert "T2(替换)" in ch, "改了表注后 sync 没定位到表 2：%s" % ch
    body2 = "\n".join(out)
    assert tables["t2"] in body2, "sync 后正文仍与渲染不符"
    assert "旧行" not in body2, "旧表行没被清掉"
    out2, ch2 = sync_blocks(out, tables, keys=("t2",))
    assert out2 == out, "sync 不幂等（第二次又改了正文）"
    assert body2.index("表 2") < body2.index("后记"), "替换位置跑偏"
    print("  [PASS] sync 按「表 N」定位：改表注也能整块替换、幂等、不吃掉表后正文")

    # 撞键索引：同一 (exp, arm, variant) 有两行时必须抛，不能静默取一行
    led2 = _Led([{"exp": "X", "arm": "a", "metric_variant": "v", "metric": "top1", "value": 1},
                 {"exp": "X", "arm": "a", "metric_variant": "v", "metric": "top5", "value": 2}])
    try:
        led2[("X", "a", "v")]
        raise AssertionError("撞键索引没抛异常——这正是旧版静默读错数的地方")
    except KeyError:
        pass
    led3 = _Led([{"exp": "X", "arm": "a", "metric_variant": "v1", "metric": "top1", "value": 1}])
    assert led3[("X", "a", "v1")]["value"] == 1
    print("  [PASS] 台账索引：唯一键可读、撞键必抛")

    n = 6 + (1 if os.path.exists(PAPER) else 0)
    print("  自检 %d 条断言全部通过" % (n + 1))
    return 0


if __name__ == "__main__":
    if "selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(main())
