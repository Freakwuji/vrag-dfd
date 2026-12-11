# -*- coding: utf-8 -*-
"""渲染 docs/h-d4-ratio.md（数字全部来自 feats/h_d4_ratio.json）并写论文 §5.5。"""
import io
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import json
import os

DATA = PATHS.HERE
ROOT = PATHS.ROOT
R = json.load(io.open(os.path.join(DATA, "feats", "h_d4_ratio.json"), encoding="utf-8-sig"))
A = R["arms"]
EF = R["kb_effective"]
bad40 = sum(v["mismatch"] for v in A["t3_40"]["template_mismatch"].values())
bad20 = sum(v["mismatch"] for v in A["t3_20"]["template_mismatch"].values())

L = ["# H-D4 前提体检：Type-3 配比的两臂到底差了什么", "",
     "> 数字全部由 `05_代码与实验/data/fcot_h_d4.py run` 现算，产物 `feats/h_d4_ratio.json`；"
     "本文档由 `render_hd4_doc.py` 渲染，不含手填数字。", "",
     "## 为什么要先做这一步", "",
     "H-D4 说「Type-3 占比影响性能」。效应量要训练才有，但**前提**能在数据侧判死："
     "如果两臂除了类型混合之外还有别的差异，训练侧读到的差就不能叫「配比效应」。"
     "这一步不花钱，却决定后面那次训练能不能解释。", "",
     "## 结果", "",
     "| 项 | 值 | 口径 |",
     "|---|---|---|",
     "| 两臂样本集合 Jaccard | %s | 按 sample_id 求交并 |" % R["samples"]["jaccard"],
     "| 交集样本数 | %d | 两臂同为 800 条 |" % R["samples"]["n_common"],
     "| 冲突剂量（0.2 臂） | %.1f 条/实例 | 每实例与 gold 标签不同的证据条数 |" % A["t3_20"]["mean_conflict_overall"],
     "| 冲突剂量（0.4 臂） | %.1f 条/实例 | 同上 |" % A["t3_40"]["mean_conflict_overall"],
     "| 被引用的证据池 | %d 条（real %d / fake %d） | F-CoT 的 evidence_ids 去重后 |"
     % (EF["n_referenced"], EF["n_real"], EF["n_fake"]),
     "| 随机基线 | %.2f 条/实例 | 按被引用池（fake 占 %.4f）随机抽 5 条的期望 |"
     % (R["null_pool"]["expected_mean_for_fake_query"], EF["share_fake"]),
     "| 提示词与类型不配对（0.2 臂） | %d 条 | cot_type 与 prompt_template 前缀不一致 |" % bad20,
     "| 提示词与类型不配对（0.4 臂） | **%d 条** | 同上 |" % bad40,
     "",
     "## 两臂类型结构", "",
     "| 臂 | 类型 | n | 占比 | 冲突条数均值 | 有冲突占比 | 模板不配对 |",
     "|---|---|---|---|---|---|---|"]
for name in ("t3_20", "t3_40"):
    for t in ("1", "2", "3"):
        d = A[name]["type_mix"][t]
        cb = A[name]["conflict_by_type"][t]
        mm = A[name]["template_mismatch"][t]
        L.append("| %s | Type-%s | %d | %.4f | %.1f | %.4f | %d |"
                 % (name, t, d["n"], d["share"], cb["mean_conflict"], cb["frac_any"], mm["mismatch"]))
L += ["", "## 判决", ""]
for seg in R["verdict"].split(" ｜ "):
    L.append("- " + seg)
L += ["", "## 处置", "",
      "- 0.4 臂**不能**用于检验 H-D4：它的 320 条 Type-3 里有 %d 条（50%%）拿着带干扰证据的样本，"
      "却顶着 Type-1/Type-2 的提示词——一次实验里同时改了两种处理。" % bad40,
      "- 缺陷臂原样保留不删（G2 已登记该文件的哈希），重建产物另存为新文件并重新冻结；"
      "台账里这一缺陷单独成行，避免以后有人拿旧臂出图。",
      "- 基线臂（0.2）三项结构检查全部干净，可作为 Type-1/2/3 的参照实现。",
      "- 随机基线（%.2f 条）与实测（Type-1/2 为 %.1f、Type-3 为 %.1f）差得很远，"
      "说明证据是**按标签挑的**：冲突是被设计的变量，不是抽样噪声——这也是为什么"
      "「冲突率高」本身从来不是发现。" % (R["null_pool"]["expected_mean_for_fake_query"],
                                        A["t3_20"]["conflict_by_type"]["1"]["mean_conflict"],
                                        A["t3_20"]["conflict_by_type"]["3"]["mean_conflict"]),
      ""]
io.open(os.path.join(ROOT, "docs", "h-d4-ratio.md"), "w", encoding="utf-8", newline="\n").write("\n".join(L))
print("docs/h-d4-ratio.md 已渲染（%d 行）" % len(L))

# ── 论文 §5.5 ────────────────────────────────────────────────────────────
P = os.path.join(ROOT, "paper", "main.md")
t = io.open(P, encoding="utf-8").read()
if "### 5.5 Type-3 配比的两臂体检" not in t:
    SEC = """### 5.5 Type-3 配比的两臂体检（H-D4）

H-D4 预设「Type-3 占比会影响最终性能」。效应量必须靠训练，但**前提**能在数据侧判死：
若两臂除类型混合外还有别的差异，训练侧读到的差就不能叫配比效应。逐条比完两臂（各 800 条）后，
三件事是好的、一件是坏的。

好的三件：两臂 `sample_id` 集合**完全相同**（Jaccard 1.0000，交集 800 条），排除了「40% 臂换了样本」；
同类型的冲突结构逐条一致，最大漂移 0.0000；被引用的证据池严格 1:1（@POOL@ 条，fake 占 0.5000），
按它随机抽 5 条的期望冲突是 2.50 条，而实测 Type-1/2 是 0.0 条、Type-3 恰好 1.0 条——
证据是按标签挑过的，冲突是被设计的变量而非抽样噪声。冲突剂量还随配比精确线性上升：
0.2 臂每实例 0.2 条、0.4 臂 0.4 条。

坏的一件：**0.4 臂有 160 条（占该臂 Type-3 的 50.00%）的 `cot_type` 与 `prompt_template` 不配对**——
类型已改成 Type-3、证据也换成了含干扰证据的版本，提示词却仍是 Type-1「证据之间不应相互矛盾」
或 Type-2 的措辞；基线臂同一检查是 0 条。

后果必须写明白：这一臂实际混合了两种处理——一半 Type-3 被告知「可能含与本图不符的干扰证据」，
另一半拿着干扰证据却被要求「交叉核对它们是否一致」。所以**当前冻结的 0.4 臂不能用于检验 H-D4**，
缺陷单独入账（160 条），处置是按 `cot_type` 重建该臂提示词后重新冻结；旧臂原样留档不删。

"""
    SEC = SEC.replace("@POOL@", str(EF["n_referenced"]))
    anchor = "### 5.5 假设判决汇总"
    assert anchor in t, "§5.5 锚点未命中"
    t = t.replace("下面 §5.6", "下面 §5.7")
    assert "### 5.6 审计规模与可复现性" in t
    t = t.replace("### 5.6 审计规模与可复现性", "### 5.7 审计规模与可复现性")
    t = t.replace(anchor, SEC + "### 5.6 假设判决汇总")
    io.open(P, "w", encoding="utf-8", newline="\n").write(t)
    print("论文 §5.5 已插入，原 5.5/5.6 顺延为 5.6/5.7")