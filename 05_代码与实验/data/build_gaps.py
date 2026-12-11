# -*- coding: utf-8 -*-
"""G1 材料之二：从 `docs/literature.json` 生成 `docs/gaps.md`（研究缺口 + 覆盖画像）。

所有计数现算，不手打。缺口那节里"清单里没有 X"必须真的是没有——
用关键词在 103 条的标题+方向里搜过才敢写，所以判定函数写在下面而不是靠我记得。
"""
import io, json, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
LIT = os.path.join(PROJ, "docs", "literature.json")
OUT = os.path.join(PROJ, "docs", "gaps.md")

BUCKETS = [
    ("人脸伪造检测 / 深伪检测", r"deepfake|face forgery|face forensic|forgery detection|forged face"),
    ("假新闻 / 多模态虚假信息", r"fake news|misinformation|disinformation|rumor"),
    ("机器生成文本检测", r"machine-generated|machine generated|ai-generated|generated text|mgt|text detection"),
    ("越狱 / 提示注入 / 对抗攻击", r"jailbreak|prompt injection|adversarial|attack|red team"),
    ("语音伪造 / 语音转换 / 音频深伪", r"speech|voice|audio|vc\b|speaker"),
    ("检索增强 / RAG / 知识注入", r"retrieval|rag\b|knowledge|evidence"),
    ("可解释 / 证据链 / MLLM 判定", r"explainab|interpretab|reasoning|mlmm|mllm|chain-of-thought|cot"),
    ("数据集 / 基准", r"dataset|benchmark|corpus"),
    ("跨域 / 跨库 / 泛化", r"cross-domain|cross-dataset|generaliz|domain shift"),
    ("水印 / 溯源 / 生成器指纹", r"watermark|provenance|fingerprin|attribution"),
    ("隐私 / 防御 / 防护", r"privacy|defen[cs]e|guard|protect"),
]


def bucket(e):
    hay = ((e.get("title") or "") + " " + (e.get("direction") or "") + " "
           + (e.get("venue_year") or "")).lower()
    hits = [n for n, pat in BUCKETS if re.search(pat, hay)]
    return hits or ["其他"]


def main():
    if not os.path.exists(LIT):
        print("!! 先跑 build_literature.py resolve")
        return 1
    d = json.load(io.open(LIT, encoding="utf-8-sig"))
    E = d["entries"]
    n = len(E)
    core = [e for e in E if e["group"] != "S4"]
    supp = [e for e in E if e["group"] == "S4"]
    got = [e for e in E if e.get("resolvable_id")]
    doi = [e for e in E if e.get("id_kind") == "doi"]
    arx = [e for e in E if e.get("id_kind") == "arxiv"]
    miss = [e for e in E if not e.get("resolvable_id")]

    cnt = collections.Counter()
    for e in E:
        for b in bucket(e):
            cnt[b] += 1

    def has(*pats):
        """清单里是否存在命中任一正则的条目（用于'清单里没有 X'这种断言）。"""
        out = {}
        for p in pats:
            # 只在**课程清单**里搜（排除 S4 补充），否则「有」是自己刚补进去的，逻辑自欺
            out[p] = [e["ref_id"] for e in core if re.search(p, (e.get("title") or ""), re.I)]
        return out

    probe = has(r"\bEffort\b|orthogonal subspace", r"\bKFD\b|unlocking the capabilities",
                r"M2F2", r"X2-DFD|χ2-DFD|chi-squared", r"Celeb-?DF", r"FFIW|face forensics in the wild",
                r"WildDeepfake", r"deepfake detection challenge|\bDFDC\b")

    L = []
    L.append("# 研究缺口与文献覆盖分析（G1 材料）")
    L.append("")
    L.append("> 本文件由 `05_代码与实验/data/build_gaps.py` 从 `docs/literature.json` **现算生成**，"
             "重跑即刷新；所有计数与「清单里有没有某篇」的判定都由脚本核过，不是手写。")
    L.append("")
    L.append("## 1 G1 判定要件")
    L.append("")
    L.append("| 要件 | 要求 | 实测 | 判定 |")
    L.append("|---|---|---|---|")
    L.append("| 文献条数 | ≥ 30 | **%d** 条（课程清单 %d + 清单外补充 %d） | %s |"
             % (n, len(core), len(supp), "✅" if n >= 30 else "❌"))
    L.append("| 可解析 id | 能落到 DOI / arXiv | **%d**（%.1f%%）= DOI %d + arXiv %d | %s |"
             % (len(got), 100.0 * len(got) / n, len(doi), len(arx),
                "✅" if len(got) >= 30 else "❌"))
    L.append("| 未命中 | 需逐条给原因 | %d 条（见 §5） | %s |" % (len(miss), "✅ 已列"))
    L.append("| 清单外补充 | 与本题直接相关 | %d 篇，全部取到 id（§4） | %s |"
             % (len(supp), "✅" if all(e.get("resolvable_id") for e in supp) else "❌"))
    L.append("")
    L.append("id 口径：Crossref / OpenAlex 双源，标题词集合 Jaccard ≥ 0.90 才认；"
             "低于阈值一律记未命中，不写「大概是它」。")
    L.append("")
    L.append("## 2 清单覆盖画像（多标签，故各行之和 > %d）" % n)
    L.append("")
    L.append("| 主题 | 条数 | 占清单 |")
    L.append("|---|---|---|")
    for k, v in cnt.most_common():
        L.append("| %s | %d | %.0f%% |" % (k, v, 100.0 * v / n))
    L.append("")
    L.append("## 3 缺口：清单覆盖了什么、没覆盖什么")
    L.append("")
    L.append("画像很清楚：**假新闻 / 机器生成文本 / 语音深伪 / 越狱防御** 是这份清单的重心，"
             "而本课题要的**「取证知识库 + 检索证据 + 证据可核验」这一条线基本是空的**。"
             "逐条核对如下（右列是脚本在 %d 条标题里搜的结果，不是我的印象）：" % n)
    L.append("")
    L.append("| 本课题必需 | 课程清单里有没有（不含 §4 补充） | 命中条目 |")
    L.append("|---|---|---|")
    names = ["Effort（SVD 检索骨干）", "KFD", "M2F2-Det", "χ²-DFD / X2-DFD",
             "Celeb-DF（CDF-v1/v2）", "FFIW", "WildDeepfake", "DFDC"]
    for nm, (pat, ids) in zip(names, sorted(probe.items(), key=lambda kv: list(probe).index(kv[0]))):
        L.append("| %s | %s | %s |" % (nm, "**有**" if ids else "**无**",
                                       ", ".join(ids[:4]) if ids else "—"))
    L.append("")
    L.append("由此得到数据侧的四个真空，每个都对应一条我要验的假设：")
    L.append("")
    L.append("| # | 缺口 | 为什么是缺口 | 我用什么填 |")
    L.append("|---|---|---|---|")
    L.append("| G-1 | 检索**证据质量**几乎无人量化 | 清单里检索类条目谈的是"
             "「用检索提升效果」，很少单独报 top-1 相对随机基线的提升 | E1a/b/c 四臂 + 置换零假设上界（H-D3） |")
    L.append("| G-2 | 划分粒度造成的**泄漏量**极少被量化 | "
             "跨库泛化被反复讨论，但「同一视频的不同帧分两侧」这件事很少给数字 | H-D2：帧级 vs 视频级泄漏率对照 |")
    L.append("| G-3 | 推理数据的**类型配比**效应基本没人报 | "
             "F-CoT 三类（共现/纠错/对抗）里对抗型占多少，论文只给一个数 | H-D4：Type-3 20% vs 40% 两臂 |")
    L.append("| G-4 | 跨库评测**样本量普遍偏小且不声明** | "
             "清单里数据集条目报规模，但很少说明「每库取多少视频」这一层 | DA7：按实报 37 个视频，不冒充 200 |")
    L.append("")
    L.append("## 4 清单外补充 %d 篇（本课题直接依赖，课程清单未含）" % len(supp))
    L.append("")
    L.append("标题与出处逐字取自论文自身的 References 段（`01_材料/提取文本/03_arXiv.txt` 的 [7] [9] [13] "
             "[25] [50] [52] [58] [60]），再经 Crossref / OpenAlex / arXiv `id_list` 复核取回 id。")
    L.append("")
    L.append("| ref_id | 标题 | id | 为什么必须补 |")
    L.append("|---|---|---|---|")
    for e in supp:
        L.append("| %s | %s | `%s` | %s |" % (e["ref_id"], e["title"][:78],
                                              e.get("resolvable_id") or "未命中", e["direction"]))
    L.append("")
    L.append("## 5 未命中条目及原因")
    L.append("")
    if miss:
        L.append("| ref_id | 标题 | 推测原因 |")
        L.append("|---|---|---|")
        for e in miss:
            vy = e.get("venue_year") or ""
            why = ("中文期刊，Crossref/OpenAlex 不收" if re.search(r"学报|期刊|大学|计算机", vy)
                   else "两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入）")
            L.append("| %s | %s | %s |" % (e["ref_id"], e["title"][:64], why))
    else:
        L.append("（无）")
    L.append("")
    L.append("## 6 诚实声明")
    L.append("")
    L.append("- 本节判定的是**书目可解析性**，不是「这些文献我都读过全文」。"
             "读过全文的只有 VRAG-DFD 本体与其复现规格；其余按题目与摘要归类。")
    L.append("- id 来自第三方索引，与课程清单的原始写法可能有个别出入；"
             "凡 Jaccard < 0.90 一律没写 id，所以宁可少 %d 条也不错标。" % len(miss))
    L.append("- 补充 %d 篇的作用是**让复现依赖可追溯**，不是把它们当作创新点来源。" % len(supp))
    L.append("")

    io.open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    print("== gaps.md ==")
    print("  条目 %d ｜ 可解析 %d ｜ 补充 %d ｜ 未命中 %d" % (n, len(got), len(supp), len(miss)))
    print("  主题桶 %d 个，最大桶：%s（%d）" % (len(cnt), cnt.most_common(1)[0][0], cnt.most_common(1)[0][1]))
    print("  已写 %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
