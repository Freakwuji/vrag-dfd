# VRAG-DFD 复现方案与偏差说明

> 对照论文 *VRAG-DFD: Verifiable Retrieval-Augmentation for MLLM-based Deepfake Detection*
> （`2604.13660v3.pdf`，原仓库 `D:/VRAG-DFD`）。
> 本文记录：我们实际怎么复现、与论文有哪些出入、为什么这样取舍、以及当前结果。

---

## 1. 复现目标与范围

- **目标**：复现论文的三阶段训练链路
  **Stage-1 视觉对齐 → Stage-2 取证 SFT → Stage-3 批判性偏好/RFT**，
  并验证「检索证据 + 可验证推理」对深度伪造检测的作用。
- **Stage-3 明确不使用 GRPO**：改用 **RFT（rejection sampling fine-tuning）** 或 **DPO**，
  原因见 §4 第 11 条。
- **不包含**：论文的跨数据集 SOTA 数值复刻（需要 CDF-v1/v2、FFIW、DFDC、WDF 等外部测试集），
  以及为「Stage-1 未见视频」重新生成 F-CoT 标注。

---

## 2. 论文的三阶段配置（Table 2 + Sec. 3.4 / A.2）

| 阶段 | 目标 | 数据 | epoch | lr | batch | 训练参数 |
|---|---|---|---|---|---|---|
| Stage-1 | Foundational Visual Alignment | FF++ 2,500 视频全部帧（~80k），无 RAG/F-CoT | **3** | 5e-5 | **512** | LoRA r=128 α=256 作用于 **ViT+Aligner+LLM**；Albumentations 增强 |
| Stage-2 | Critical Reasoning SFT | 1,000 个 **Stage-1 未见**视频，每视频 9 帧 = 9,000 条，F-CoT + top-5 RAG | **2** | 3e-5 | **64** | 冻结 ViT，LoRA Aligner+LLM；无增强 |
| Stage-3 | Autonomous Reasoning RL (GRPO，**论文用、本复现不用**) | Stage-1/2 未见数据 | **1** | 1e-6 | **32** | β=0.001；冲突奖励 + 格式奖励 |

> 注意：以上是**论文**的 Stage-3（GRPO）。本复现**明确不使用 GRPO**，Stage-3 改为
> RFT/DPO（见 §3 与 §4 第 11 条）。

- **基座**：Qwen2.5-VL（主实验 7B；消融含 3B / InternVL3-8B）。
- **检索**：k=5，FKD 为 1:1 平衡库（8k 真 + 8k 假），Gemini 2.5 Pro 生成专业标注。
- **F-CoT**：三段式 `<Preliminary Visual Analysis>` / `<RAG Reference Information Analysis>` /
  `<Fusion, Reasoning, and Decision>` + `<Answer>`（代码里为 `<verdict>`）。
  Type-1 交叉验证、Type-2 证据纠错、Type-3 拒绝误导。
- **评估**：严格跨数据集，CDF-v1、CDF-v2、FFIW、DFDC、WDF 的 AUC；
  Table 8 还给了 Stage-1 在 w/o RAG 与 w/ RAG 下的对比（RAG 平均 +8.16）。

---

## 3. 我们的复现配置（务实路线）

| 项 | 取值 |
|---|---|
| 基座 | **Qwen2.5-VL-3B-Instruct**（单卡 4090 24GB） |
| 检索骨干 | SVD-Effort（`models/clip/ckpt_best.pth` + `knowledge_base/ffpp_effort`） |
| 训练框架 | ms-swift 3.9.0 + torch 2.7.1+cu128 + vllm 0.10.1.1 + transformers 4.56.2 |
| 数据 | 仓库发布的三份 jsonl，剔除 20 个测试源后：Stage1 85,131 / Stage2 8,772 / Stage3 8,783；cap8 子集 21,320 / 6,719 / 7,584 |
| Stage-1 | cap8；v2 使用 **1:1 平衡子集 8,464**；**3 epoch**；lr 5e-5；BS1×GA8（有效 8）；`max_pixels=1003520`；无 Albumentations |
| Stage-2 | v1：cap8 6,719（CLIP 报告）；**v2 pilot：Effort 报告 + 1:1 下采样 2,558 条**；**完整版：10,880 条（5,440 real 过采样 + 5,440 fake）**；**2 epoch**；lr 3e-5；BS1×GA2；冻结 ViT；`max_pixels=1003520` |
| Stage-3 | cap8 7,584；**不使用 GRPO**。**RFT**：用 Stage2 模型生成 N=4，筛选正确+格式合规的 CoT 再 SFT；**或 DPO**：用冲突样本构造 chosen/rejected 偏好对 |
| 评估 | **FF++ 20 个源 / 480 帧**（源级剔除测试源），不是论文的五个外部集 |

### Stage-3 替代方案（明确不使用 GRPO）

**方案 A：RFT（rejection sampling fine-tuning，推荐）**
1. 用 Stage2 模型在**训练集** prompt 上生成 N=4 条 F-CoT（重点覆盖 `rag_correct=false` 的冲突样本）；
2. 按「`<verdict>` 正确 + 四段格式合规」筛选；
3. 从 Stage1 v2 或 Stage2 出发，用「筛选出的正确 CoT + Stage1 平衡视觉数据（少量）」做 SFT；
4. 冻结 ViT、LoRA r=128、1–2 epoch、lr 1e-5。

**方案 B：DPO（偏好优化）**
1. 用冲突样本构造 `chosen`（正确拒绝 RAG 的 CoT）/ `rejected`（盲信 RAG 的 CoT）对；
2. `swift rlhf --rlhf_type dpo`，LoRA、冻结 ViT、1 epoch、lr 5e-7~1e-6；
3. 参考模型约束可降低灾难性遗忘。

> 两者都不需要 vLLM server、NUM_GEN、β 等 GRPO 组件；单卡 24GB 可跑。

---

## 4. 与论文的出入及原因（重点）

| # | 维度 | 论文 | 本复现 | 原因 | 影响 |
|---|---|---|---|---|---|
| 1 | 模型规模 | 7B | **3B** | 单卡 4090 24GB，7B 训练/RL 显存与时间压力大 | 上限更低；论文消融中 3B 也显著低于 7B |
| 2 | 训练数据量 | Stage1 ~80k 全帧 | **cap8 21k**（平衡后 8.5k） | 50GB 数据盘 + 单卡时间；全量抽帧 47.7GB 已接近盘上限 | 视觉多样性下降；Stage1 v1 曾因此+训练不足坍缩 |
| 3 | Stage-1 类别分布 | 1:4（FF++ 原始） | v1 1:4；**v2 1:1** | v1 全判 FAKE，平衡采样是务实修复 | 偏离论文数据分布；FF++ 测试上更均衡 |
| 4 | Stage-1 数据增强 | Albumentations（HFlip / JPEG / HSV） | **未做** | ms-swift 3.9.0 无原生支持；离线增强需额外 10GB+ 磁盘或改数据管道 | 鲁棒性/抗过拟合弱于论文 |
| 5 | batch size | 512 / 64 / 32（多卡全局） | 有效 8 / 2 / 1–2 | 单卡 24GB | 梯度噪声更大、训练动力学不同，性能通常更低 |
| 6 | 阶段数据划分 | Stage2/3 用 Stage-1 未见的 1,000 视频；Stage3 再用未见数据 | **仓库 jsonl 源视频大量重叠**：Stage1∩Stage2 = 522/523；Stage2∩Stage3 = 523/523 | 仓库发布数据未落实论文的严格划分；为未见视频重生成 F-CoT 需 Gemini 2.5 Pro 标注流水线与 FKD，仓库未提供 | **跨阶段泄漏**；结果偏乐观，不能与论文严格设置对比 |
| 7 | Stage-2/3 标注来源 | 论文用 Gemini 2.5 Pro 生成 F-CoT（3 类） | **直接使用仓库 `rag_anno.json` 派生数据** | 仓库未开放标注生成代码，只有 prompt | 监督质量取决于作者数据，无法复现其标注过程 |
| 8 | RAG 证据来源 | 论文 FKD（作者构建，1:1） | 旧 Stage2/Stage3 训练用**作者预生成的报告**；**Stage2 v2 pilot/完整版用本地 SVD-Effort 报告训练+评估** | 旧数据把 top-5 报告写死；v2 用同一本地库重新生成 | 旧 Stage2/RFT 训练/评估分布不完全一致；v2 已对齐 |
| 9 | 评估数据集 | CDF-v1/v2、FFIW、DFDC、WDF（跨数据集 AUC） | **FF++ 20 源**（同数据集、源级剔除） | 无外部数据集；下载/授权成本高 | **数值不可与论文 Table 1/8 直接比较**；本复现的 0.98 属于同分布，会明显高于论文跨数据集数值 |
| 10 | Stage-1 评估协议 | Table 8：w/o 与 w/ RAG，五个外部集 | 短问答（无 RAG）+ RAG（文本解析） | 与 9 相同 | 同样不可直接对比；但可验证链路与相对趋势 |
| 11 | Stage-3 方案 | **GRPO**（NUM_GEN=4，独立 vLLM server，4 卡） | **不使用 GRPO**；改用 **RFT**（生成 N=4、筛正确 CoT 再 SFT）或 **DPO**（冲突样本偏好对） | 单卡 24GB 下 GRPO NUM_GEN=2 出现 **74% group 奖励零方差**，无有效学习信号；RFT/DPO 单卡可行 | 避免无效 RL；RFT+Effort 已验证 0.934 |
| 12 | 训练精度/并行 | 8 卡 + DeepSpeed zero2 | 单卡，无 DeepSpeed | 硬件限制 | 无法复现多卡吞吐与 batch 规模 |
| 13 | `<verdict>` 解析 | `eval.py` token 级 logprob 解析 | Stage1 v2 输出 `<verdict> Fake</verdict>`（带空格）导致 token 解析错位；改用**文本解析**并对训练前/后统一重算 | 解析器对空格/分词敏感 | 指标口径已统一；LOOP 样本按无效计 |
| 14 | Stage-1 输出退化 | 论文未提及 | v2 在长三段式 prompt 下出现 **93/480 重复 "Fake"**（贪心解码循环） | Stage1 只学短问答，长 CoT 为分布外 | 已用严格解析排除；Stage2 的 F-CoT 监督应修复 |
| 15 | 复现基座版本 | 论文未给全套依赖 | torch 2.7.1 / vllm 0.10.1.1 / ms-swift 3.9.0 / transformers 4.56.2 | 对齐仓库 requirements | 环境本身与论文兼容 |

---

## 5. 当前结果（FF++ 20 源，480 帧）

| 方法 | Acc | FAKE | REAL | 帧 AUC | 视频 AUC |
|---|---|---|---|---|---|
| 纯检索 Effort kNN | — | — | — | 0.819 | 0.868 |
| 纯检索 CLIP kNN | — | — | — | 0.642 | 0.661 |
| 训练前 3B，无 RAG | 0.500 | 0.8% | 99.2% | 0.511 | 0.451 |
| 训练前 3B + RAG（文本解析） | 0.602 | 45.6% | 74.8% | 0.602 | 0.694 |
| Stage1 v1（1 epoch，1:4，cap8） | 0.500 | 100% | 0% | 0.500 | 0.500 |
| **Stage1 v2（3 epoch，1:1，cap8）短问答** | **0.933** | 94.2% | 92.5% | 0.933 | **0.980** |
| **Stage1 v2 + RAG（排除 93 LOOP）** | **0.915** | 82.4% | 97.1% | 0.925 | **0.983** |
| Stage2 + RAG（旧，CLIP 报告） | 0.588 | 67.5% | 50.0% | 0.588 | 0.637 |
| **Stage2 v2 pilot + RAG（Effort 报告）** | **0.796** | 92.9% | 66.3% | **0.839** | **0.974** |
| **Stage2 v2 pilot 短问答** | **0.860** | 77.5% | 94.6% | **0.956** | **0.973** |
| Stage3 cp400 + RAG（CLIP，**GRPO 试验，已弃用**） | 0.594 | 68.3% | 50.4% | 0.594 | 0.644 |
| RFT + RAG（CLIP） | 0.679 | 80.8% | 55.0% | 0.679 | 0.778 |
| **RFT + RAG（Effort）** | **0.808** | 85.8% | 75.8% | 0.808 | **0.934** |
| **RFT 短问答** | **0.931** | 91.7% | 94.6% | 0.984 | **0.998** |

> 说明：这些是 FF++ 同分布（测试源未参与训练）数值，**不能与论文的跨数据集 AUC 直接比较**。
> Stage1 v2 已证明「平衡采样 + 3 epoch」能修掉 v1 的多数类坍缩，且格式可恢复。
> Stage2 v2 **pilot** 用 2,558 条下采样子集、Effort 报告训练/评估，与旧 Stage2 的 CLIP 报告不可直接比；pilot 视频 AUC 更高，但 REAL 召回更低、更偏 FAKE。完整 Stage2 用 10,880 条，正在训练。
> **Stage3 不再使用 GRPO**；RFT 是当前有效的替代。完整结果见 `evaluation/results/reports/EXPERIMENT_SUMMARY.md`。

---

## 6. 剩余步骤

1. ✅ **Stage-2 v2 pilot 已完成**：本地 Effort 报告 + 1:1 下采样（2,558 条），2 epoch、lr 3e-5、冻结 ViT；RAG(Effort) Acc 0.796 / 视频 AUC 0.974，短问答 0.860/0.973。相比旧 Stage2（0.588/0.637）质变，但更偏 FAKE（REAL 66.3%），冲突样本 54.4% 仍盲信错误 RAG。**完整 Stage2（10,880 条，2 epoch）正在训练**，输出 `output/stage_2_output/v3-20261209-205530`，ETA ~8.5h。
2. **Stage-3（不使用 GRPO）**：从 **Stage2 v2** 出发，优先 **RFT**（N=4 生成 + 正确 CoT 筛选 + SFT），约 3–9 小时；**DPO** 用冲突样本构造 chosen/rejected 作对照，约 6–8 小时。
3. **评估**：用同一文本解析在 FF++ 20 源上对比
   训练前 0.694 → Stage1 0.983 → Stage2 → Stage3(RFT/DPO)；
   重点看格式合规、LOOP 比例、FAKE/REAL 召回。
4. **可选**：补 Stage-1 的 Albumentations 离线增强；补 CLIP/Effort 检索对照；7B 复现。

---

## 7. 结论与可信度

- **链路已完整复现**：数据构建 → 三阶段训练 → RAG 推理评估，均可在单卡跑通。
- **可复现的部分**：训练/推理流程、阶段间格式演化、RAG vs 无 RAG 的相对趋势。
- **不可直接复现的部分**：论文的跨数据集 SOTA 数值（缺外部测试集）、严格阶段划分（仓库数据重叠）、
  Gemini 标注流水线、8 卡 batch 规模。
- **因此**：本复现适合回答「RAG + 训练是否有效、各阶段如何演化」，
  不适合声称「复现了论文 Table 1/8 的具体数字」。
