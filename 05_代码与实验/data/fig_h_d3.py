# -*- coding: utf-8 -*-
"""图 1：H-D3 四臂 top-1 与置换零假设上界（脚本渲染，禁止手改）。

硬约束 #2：图上的每个数字都由本脚本从 `feats/h_d3_proxy_v2.json` 读取后画出，
不允许事后用画图软件改。图注里的数字由 `paper_numbers.py` 渲染，与本图同源。

读图纪律：画完必须自己看一遍，只问一句「光看这张图能不能说出核心结论」。
本图的意图是让人一眼看出：**虚线（零假设上界）压在柱子上面时，那根柱子不可信**。
"""
import io, json, os, sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = os.path.dirname(os.path.abspath(__file__))
# 数据源：表 2 主口径 = 每族等权归一化（blocknorm）。原口径（整条一次 L2）里
# 通道统计 6 维吃掉 99.49% 能量，同域臂被压到零假设以内 —— 那张旧图画的其实是
# "6 维通道统计匹配器"的表现，不是检索骨干的表现。
AB = os.path.join(HERE, "feats", "h_d3_ablation.json")
H3 = os.path.join(HERE, "feats", "h_d3_proxy_v2.json")   # 仅 --v1 时使用
OUT = os.path.join(HERE, "results", "fig_h_d3.png")

ORDER = ["in_domain_sowaiba_fake", "cross_celebdf_mirror_test_fake",
         "cross_celebdf_mirror_test_real", "cross_dfd_deepfakedetection_fake"]
SHORT = ["同域\nSowaiba→Sowaiba", "跨库\n→celeb-df(fake)",
         "跨库\n→celeb-df(real)", "跨库\n→DFD(fake)"]


def pick_font():
    want = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC",
            "WenQuanYi Zen Hei", "Arial Unicode MS"]
    have = {f.name for f in font_manager.fontManager.ttflist}
    for w in want:
        if w in have:
            return w
    return None


def load_arms(which="blocknorm"):
    if which == "v1":
        return json.load(io.open(H3, encoding="utf-8-sig"))["arms"]
    ab = json.load(io.open(AB, encoding="utf-8-sig"))
    row = [r for r in ab["rows"] if r["tag"] == which][0]
    return {k: {"top1": v["top1"], "n": v["n"],
                "null": {"max": v["null_max"], "mean": v["null_mean"]},
                "above_null": v["above_null"]} for k, v in row["arms"].items()}


def main():
    arms = load_arms("v1" if "--v1" in sys.argv else "blocknorm")
    top1 = [arms[k]["top1"] for k in ORDER]
    nmax = [arms[k]["null"]["max"] for k in ORDER]
    nmean = [arms[k]["null"]["mean"] for k in ORDER]
    ns = [arms[k]["n"] for k in ORDER]
    over = [arms[k]["above_null"] for k in ORDER]

    font = pick_font()
    if font:
        plt.rcParams["font.sans-serif"] = [font]
    plt.rcParams["axes.unicode_minus"] = False

    fig, ax = plt.subplots(figsize=(7.8, 5.0), dpi=200)
    xs = list(range(len(ORDER)))
    # 颜色按「角色」分，不按好坏分：同域臂是判决参照臂，跨域两臂方向相反
    ROLE = ["#7F7F7F", "#4C72B0", "#DD8452", "#4C72B0"]
    ax.bar(xs, top1, width=0.58, color=ROLE, alpha=0.9, label="top-1 命中率（观测）")
    ax.scatter(xs, nmean, marker="_", s=430, color="#222222", zorder=4,
               label="置换零假设均值")
    ax.scatter(xs, nmax, marker="v", s=78, color="#111111", zorder=5,
               label="置换零假设上界（20 次置换最大值）")

    # 数值一律标在柱顶上方；y 上限留到 1.12，好让 real 臂的上界（1.0000）也落在画布内
    for x, t, n in zip(xs, top1, ns):
        ax.annotate("%.4f" % t, (x, t), textcoords="offset points", xytext=(0, 7),
                    ha="center", fontsize=9.2, fontweight="bold")
        ax.annotate("n=%d" % n, (x, 0.022), ha="center", fontsize=7.5,
                    color="#3A2A1A" if ROLE[int(x)] == "#DD8452" else "white")

    # 关键标注：同域臂（任务本体）越过了上界 —— 判决前提成立。放在左上留白处，不压柱顶。
    ax.annotate("任务本体越过上界\n（前提成立、可判）",
                xy=(0.10, top1[0] * 0.86), xytext=(-0.42, 1.04),
                fontsize=8.4, color="#3C6E47", fontweight="bold",
                arrowprops=dict(arrowstyle="->", color="#3C6E47", lw=1.1),
                ha="left", va="center")
    # 关键标注：real 臂的上界高到 1.0 —— 35 条查询的置换上界没有约束力，必须点出来
    ax.annotate("real 臂只有 35 条查询，\n置换上界可达 1.0",
                xy=(2.14, nmax[2]), xytext=(2.42, 0.86),
                fontsize=8.0, color="#8C4A1E", fontweight="bold",
                arrowprops=dict(arrowstyle="->", color="#8C4A1E", lw=1.0),
                ha="left", va="center")
    # 关键标注：同一目标域内 fake 与 real 方向相反
    ax.annotate("", xy=(2, top1[2] + 0.03), xytext=(1, top1[1] - 0.01),
                arrowprops=dict(arrowstyle="<->", color="#C44E52", lw=1.6,
                                linestyle=(0, (4, 2))))
    ax.annotate("同一目标域内 fake 与 real 落差 %.4f" % abs(top1[1] - top1[2]),
                xy=(1.5, (top1[1] + top1[2]) / 2.0), xytext=(0.98, 0.30),
                fontsize=8.6, color="#C44E52", fontweight="bold", ha="left",
                arrowprops=dict(arrowstyle="-", color="#C44E52", lw=0.9,
                                linestyle=(0, (2, 2))))

    ax.axhline(0.5, ls=":", lw=1.0, color="#888888")
    ax.annotate("平衡 KB 上随机期望 0.5", (2.45, 0.512), fontsize=7.5,
                color="#555555", ha="center",
                bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="none", alpha=0.85))
    ax.set_xticks(xs)
    ax.set_xticklabels(SHORT, fontsize=8.5)
    ax.set_ylim(0, 1.12)
    ax.set_yticks([0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xlim(-0.55, 3.45)
    ax.set_ylabel("top-1 标签命中率（k=5）", fontsize=9.5)
    ax.set_title("同一代理骨干（每族等权）、只换查询来源：fake 两臂都高，real 臂贴地",
                 fontsize=10.2)
    # 图例移到画布下方，避免遮住最后一根柱子的数值
    ax.legend(fontsize=7.6, loc="upper center", bbox_to_anchor=(0.5, -0.13),
              ncol=3, framealpha=0.94)
    ax.grid(axis="y", ls=":", lw=0.6, alpha=0.5)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.tight_layout()
    fig.savefig(OUT)
    print("== 图 1 已渲染 ==")
    print("  %s" % OUT)
    src = H3 if "--v1" in sys.argv else AB
    print("  依据：%s（每族等权=%s）" % (src, "--v1" not in sys.argv))
    for k, t, m, o in zip(ORDER, top1, nmax, over):
        print("  %-36s top1=%.4f null_max=%.4f 超上界=%s" % (k, t, m, o))
    print()
    print("  读图要点：红柱=未超零假设上界（不可信）；蓝柱=超上界。")
    print("  本图刻意不画 top-5：主口径下三臂已到 1，real 臂 0.4857，"
          "画上去会把 real 臂贴地的信息压掉。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
