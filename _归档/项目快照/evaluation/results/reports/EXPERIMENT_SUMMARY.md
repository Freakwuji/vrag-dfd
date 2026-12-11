# VRAG-DFD 复现：权重清单、评估协议与结果汇总

> 日期：2026-12-09。测试集：FF++ 20 个源 / 480 帧（源级从训练集剔除）。
> 所有数值只代表 FF++ 同分布测试，**不可与论文的 CDF/DFDC/FFIW/WDF 跨数据集数值直接比较**。

---

## 1. 模型权重清单

| 权重 | 位置 | 大小 | 状态 |
|---|---|---|---|
| **训练前基座** Qwen2.5-VL-3B-Instruct | 本机 `models/qwen/Qwen2.5-VL-3B-Instruct`；云端 `/root/autodl-tmp/models/` | 7.1GB | 可用（非训练产出，可从 HF/ModelScope 重新下载） |
| Stage1 v1（1 epoch，1:4，cap8） | — | — | **已删除**，仅保留评估结果 |
| Stage1 v2（3 epoch，1:1，cap8） | — | — | **已删除**，仅保留评估结果 |
| Stage2（旧，CLIP 报告，2 epoch，cap8） | — | — | **checkpoint 已删除**，仅保留评估结果 |
| **Stage2 v2 pilot**（验证版：Effort 报告 + 1:1 下采样，2,558 条，2 epoch） | HF 私有：`Surko2609/VRAG-DFD-Stage2v2-pilot-3B-lora-20261209` / `...-pilot-3B-merged-20261209` / `...-pilot-3B-checkpoint-2558-20261209` | 1.2GB / 7.0GB / 3.7GB | ✅ 已上传 HF；云端副本已删除（腾空间给完整版） |
| **Stage2 完整版**（Effort 报告 + Real 过采样 1:1，10,880 条，2 epoch） | 云端 `output/stage_2_output/v3-20261209-205530` | 训练中 | ⏳ 2026-12-09 20:55 启动，ETA ~8.5h |
| Stage3 cp400（GRPO 试验，**已弃用**） | — | — | **checkpoint/合并已删除**，仅保留负面评估结果 |
| **RFT LoRA adapter** | 云端 `/root/rft_export/lora`；HF `Surko2609/VRAG-DFD-RFT-3B-lora-20261209` | 1.3GB | ✅ 可用 |
| **RFT 合并模型** | 云端 `/root/merged_rft`；HF `Surko2609/VRAG-DFD-RFT-3B-merged-20261209` | 7.1GB | ✅ 可用（私有仓库） |
| RFT checkpoint（含优化器） | 云端 `.../checkpoint-5706`；HF `Surko2609/VRAG-DFD-RFT-3B-checkpoint-5706-20261209` | 3.97GB | 仅续训需要（adapter + optimizer + scheduler + RNG + trainer state） |

> HF 仓库为**私有**；分享需改 public 或加 collaborator。token 已暴露在对话中，建议使用后轮换。
> 评估结果与报告同时在 HF LoRA 仓库 `results/` 和百度网盘 `我的应用数据/bypy/VRAG-DFD/results_20261209/`。

---

## 2. 评估协议

### 2.1 短问答（视觉基线，无 RAG）
- system：`prompts_stage1.txt`（“判断 Real/Fake”）；
- user：`Is the pictured face real or manipulated? Answer Verdict: FAKE/REAL`；
- 解析 `Verdict: Real/Fake`；AUC 用生成位置 **P(Fake) 连续分数**（logprobs）。
- 目的：衡量纯视觉能力。

### 2.2 RAG 三段式（论文主协议）
- system：`prompts.txt`（三段式 + 核对 RAG 噪声）；
- user：图片 + top-5 检索报告（相似度 + 邻居 annotation）；
- 输出：四段式 F-CoT + `<verdict>`；
- 解析：文本正则 `<verdict>\s*(Real|Fake)`；**重复退化（LOOP）按无效计**；
- 检索来源必须标注：**CLIP k5** 或 **Effort k5**（两者不可混比）。

### 2.3 纯检索基线
- 每条查询取 top-k 邻居，`fake_vote_fraction = 非 FF-real 邻居占比` 作为连续分数；
- 不做任何模型推理。

### 2.4 Late Fusion
- `score = w · visual_P(Fake) + (1−w) · retrieval_fake_fraction`；
- w 在测试集上网格搜索（偏乐观）；保守可用固定 `w=0.6`。

### 2.5 Best-of-N
- 每样本生成 N=4 条（T=1.0）；
- `pass@N`：至少一条判对（oracle）；
- `majority`：多数票（可部署）。

---

## 3. 结果表

| 模型 / 方法 | 协议 | 检索 | Acc | FAKE | REAL | 帧 AUC | 视频 AUC |
|---|---|---|---|---|---|---|---|
| 训练前 3B | 短问答 | — | 0.500 | 0.8% | 99.2% | 0.511 | 0.451 |
| 训练前 3B | RAG | Effort | 0.602 | 45.6% | 74.8% | 0.602 | 0.694 |
| 训练前 3B | RAG | CLIP | 0.523 | 40.4% | 64.1% | 0.549 | 0.590 |
| Stage1 v1（1ep，1:4） | 短问答 | — | 0.500 | 100% | 0% | 0.500 | 0.500 |
| **Stage1 v2（3ep，1:1）** | 短问答 | — | **0.933** | 94.2% | 92.5% | 0.933 | **0.980** |
| Stage1 v2 | RAG（排除 LOOP） | CLIP | 0.915 | 82.4% | 97.1% | 0.925 | 0.983 |
| Stage2（旧） | RAG | CLIP | 0.588 | 67.5% | 50.0% | 0.588 | 0.637 |
| **Stage2 v2 pilot** | **RAG（严格解析）** | **Effort** | **0.796** | **92.9%** | **66.3%** | **0.839** | **0.974** |
| **Stage2 v2 pilot** | **短问答** | — | **0.860** | **77.5%** | **94.6%** | **0.956** | **0.973** |
| Stage3 cp400 | RAG | CLIP | 0.594 | 68.3% | 50.4% | 0.594 | 0.644 |
| RFT | RAG | CLIP | 0.679 | 80.8% | 55.0% | 0.679 | 0.778 |
| **RFT** | RAG | **Effort** | **0.808** | 85.8% | 75.8% | 0.808 | **0.934** |
| **RFT** | 短问答（连续分数） | — | 0.931 | 91.7% | 94.6% | 0.984 | **0.998** |
| 纯检索 kNN | — | Effort | 0.763 | 73.8% | 78.8% | 0.819 | 0.868 |
| 纯检索 kNN | — | CLIP k5 | 0.581 | 61.7% | 54.6% | 0.642 | 0.661 |
| 纯检索 kNN | — | CLIP k10 | 0.571 | 60.0% | 54.2% | 0.637 | 0.662 |
| **Late Fusion（RFT 视觉 + Effort）** | fusion | Effort | 0.940 | 92.9% | 95.0% | 0.982 | **0.999** |
| Best-of-N cp400（N=4，多数票） | RAG | CLIP | 0.600 | 61.3% | 58.8% | — | — |
| Best-of-N cp400（pass@4） | RAG | CLIP | 0.719 | 71.7% | 72.1% | — | — |
| 冲突样本 RFT 生成（N=4） | RAG | 作者报告 | pass@4=0.494 / majority=0.281 | — | — | — | — |

> 注：Stage1 v1 的「全判 Fake」是 1 epoch + 1:4 不平衡导致的多数类坍缩；Stage1 v2 用 1:1 平衡修正。
> Stage2 v2 pilot 的 Acc 用严格文本解析；帧 AUC 0.839 来自原始 logprob 连续分数；视频 AUC 硬标签为 0.9725；格式合规 480/480，LOOP 0。
> pilot 是 **2,558 条 1:1 下采样**的验证版；完整 Stage2 用 10,880 条（5,440 real 过采样 + 5,440 fake）正在训练，结果尚未计入本表。
> RFT 与 RAG 多数票一致率：CLIP 81.9%，Effort 87.5%；Stage2 为 88.5%。
> **Stage3 不使用 GRPO**：cp400 仅作“单卡 GRPO 无效”的负面记录；Stage3 方案改为 **RFT/DPO**。

---

## 4. 关键结论

1. **视觉能力**：Stage1 v2 短问答 0.933/0.980；旧 Stage2 的 RAG SFT 把它破坏到 0.588/0.637；Stage2 v2 pilot（Effort 报告 + 1:1 下采样）恢复到 0.796/0.974，短问答仍有 0.860/0.973；RFT 混合 Stage1 数据后短问答 0.931/0.998。
2. **RAG 使用**：Stage2 v2 pilot 与 RFT 均 480/480 输出完整四段式；pilot + Effort 视频 AUC 0.974，**超过纯检索 0.868**；RFT + Effort 为 0.934。
3. **Stage2 v2 pilot 的偏置**：RAG 正确时 Acc 0.902，RAG 错误时仅 0.456；114 条冲突样本中 **62 条（54.4%）仍盲信错误 RAG**，REAL 召回被压到 66.3%。视频 AUC 虽高，决策层仍缺少冲突拒绝能力，这是 Stage3（RFT/DPO）的主要目标。
4. **检索来源决定上限**：同一 RFT 模型，CLIP 报告 0.778 vs Effort 报告 0.934；本地 Effort 标签准确率仅 56–58%，是 RAG 信号的主要噪声源。
5. **late fusion 优于让模型读标签**：0.999 vs RAG 0.934（Effort）；但 w 在测试集上调过，正式报告建议固定 w=0.6。
6. **GRPO 已弃用**：NUM_GEN=2 时 74% 的 group 奖励方差为 0，Stage3 cp400 无提升；**Stage3 改用 RFT/DPO**（RFT + Effort 已达 0.934），不再使用 GRPO。

---

## 5. 重要偏差与限制

- 评估只在 **FF++ 20 源**，不是论文的跨数据集五基准；
- Stage1/2/3 的**源视频有重叠**（Stage2∩Stage1=522/523；Stage3∩Stage2=523/523），不是论文严格划分；
- 训练 RAG 报告来自作者 `rag_anno.json`，评估用本地 CLIP/Effort，**来源不一致**；
- 未做 Albumentations、cap8 代替 80k 密集帧、3B 代替 7B、单卡 24GB；
- Stage1 v1/v2、旧 Stage2、Stage3 的权重已删除；**Stage2 v2 pilot 权重只在 HF**（云端副本已删，腾空间给完整版）；完整 Stage2 正在训练；可复现权重有 pilot + RFT + 基座。
