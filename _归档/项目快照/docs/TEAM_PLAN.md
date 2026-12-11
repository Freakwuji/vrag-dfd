# VRAG-DFD 复现 · 后续计划与 3 人分工

> 2026-12-09。配套阅读：`HANDOFF.md`、`EXPERIMENT_SUMMARY.md`。
> **P2/P3/P4 三条工作流的详细实施方案见 `WORKSTREAM_PLANS.md`（索引），分别对应 `分工二-知识库与数据.md`、`分工三-检索与重排序.md`、`分工四-评估与投毒实验.md`。**

## 0. 当前状态（起点）

- **Stage1 v2 已恢复**：短问答 Acc 0.929 / 视频 AUC 0.989；LoRA/merged/checkpoint 已上传 HF。
- **Stage2 v2 pilot 已完成**：Effort 报告 + 1:1 **下采样**（2,558 条），2 epoch；RAG(Effort) Acc 0.796 / 视频 AUC 0.974，短问答 0.860/0.973；480/480 四段式合规，冲突样本 54.4% 仍盲信错误 RAG；pilot 权重已上传 HF（`...-pilot-...`）。
- **完整 Stage2 训练中**：5,440 real（过采样）+ 5,440 fake = 10,880 条，2 epoch，2026-12-09 20:55 启动，ETA ~8.5h。
- **RFT 已有**：短问答 0.931/0.998；RAG Effort 0.808/0.934；三份权重已在 HF。
- **数据**：FF++ cap8 图片 + datasets 在云端/F 盘；HF 数据集分片上传中。
- **已知缺口**：
  1. Stage1/2/3 源视频重叠，非论文严格划分；
  2. 缺 CDF-v1/v2、FFIW、DFDC、WDF 外部评估；
  3. **GRPO 已弃用**：单卡 NUM_GEN=2 无有效学习信号；Stage3 改用 RFT/DPO。

## 1. 目标分层

| 层级 | 目标 | 判定 |
|---|---|---|
| **必须** | 打通 Stage1→2→3、训练/评估检索对齐、拿到可解释结果 | 三阶段均有权重 + 统一协议评估表 |
| **应该** | 严格源级划分 + 外部四/五数据集评估 | 与论文 Table 1/8 可对比 |
| **加分** | 消融、late fusion、Best-of-N、定性样例 | 论文级消融表 |

## 2. 阶段计划

### Phase 0：Stage2 v2 pilot 收尾（已完成；完整版已启动）
- ✅ Stage2 v2 pilot 训练完成（2h00m，checkpoint-2558）；
- ✅ Effort 报告 + 严格 `<verdict>` 解析评估：Acc 0.796 / FAKE 92.9% / REAL 66.3% / 帧 AUC 0.839 / 视频 AUC 0.974；短问答 0.860/0.973；
- ✅ 与 Stage1（0.929/0.989）、旧 Stage2 CLIP（0.588/0.637）、RFT+Effort（0.808/0.934）对比；
- 决策：pilot 只作 go/no-go；**已按完整 Stage2 方案补跑**（10,880 条，2 epoch，ETA ~8.5h），完成后重新评估，再进 Stage3 的 RFT/冲突 DPO。

### Phase 1：完整链路 + Stage3 方案（2–4 天）
- **Stage2 正式版（进行中）**：过采样 Real 到 1:1（10,880 条），2 epoch，约 9h；2026-12-09 20:55 启动（P1）。
- **Stage3 二选一（明确不使用 GRPO）**：
  1. **RFT（推荐）**：用 Stage2 生成 N=4，筛选正确 + 格式合规的 CoT 再 SFT，单卡 ~6–9h；
  2. **DPO（对照）**：用冲突样本构造 chosen/rejected 对，单卡 ~6–8h。
- 外部数据准备（P2）：CDF-v1/v2、FFIW、DFDC、WDF 的下载/格式转换。

### Phase 2：严格数据划分（4–7 天）
- 按源重新划分：Stage1 2,500 视频；Stage2/3 用 1,000 未见视频；Stage3 再用未见帧；
- 为未见视频重生成 F-CoT 标注（Gemini/LLM 流水线，论文 prompt）与 FKD；
- 在严格划分上重训 Stage2/3；
- 外部数据集评估。

### Phase 3：消融与论文结果（1–2 周）
- 消融轴：CLIP vs Effort、k=3/5/10、RAG vs 无 RAG、**Stage3 方案（RFT/DPO）**、late fusion 权重、Best-of-N、阶段消融；
- 误差分析 + 定性样例（四段式报告）；
- 结果表 + 复现报告。

### Phase 4：交付（2–3 天）
- 代码包（`training/` + `evaluation/` + 环境脚本）、数据说明、HF 模型/数据仓库、README；
- 复现报告（含偏差与限制）；
- 清理 AutoDL 实例与 token。

## 3. 重新设计的分工（4 人）

### 3.1 角色定义（按工作流，不按阶段）

**P1 — 训练与推理工程（Model & Inference）**
- 模型生命周期：Stage1/2/3、**RFT/DPO** 训练（**不使用 GRPO**）；GPU 环境、显存/吞吐、checkpoint/续训/合并；HF 模型仓库。
- 推理集成：reranker 插件、置信度校准钩子、投毒实验的推理变体。
- **不负责**：KB 内容与标注、指标定义、论文写作。

**P2 — 知识库与数据（Knowledge Base & Data）**
- FKD：FF++ / DF40、源级去重与划分、Gemini 取证 annotation 生成；外部数据（CDF/FFIW/DFDC/WDF）仅作测试集。
- 外部数据集：CDF-v1/v2、FFIW、DFDC、WDF 的下载、格式转换、源级去重。
- 数据打包、HF 数据集仓库、KB 版本管理。
- **不负责**：模型训练、检索算法、最终指标与报告。

**P3 — 检索与重排序（Retrieval & Reranking）**
- 检索骨干选择、自适应 top-k、reranker 训练/评估。
- 置信度校准（温度/Platt）的算法与拟合；retrieval precision@k。
- KB 投毒集构造（离线/输入）。
- **不负责**：模型训练、最终报告。

**P4 — 评估、分析与写作（Evaluation & Writing）**
- 协议与指标：AUC/Acc/EER/AP、ECE/Brier、Best-of-N、late fusion。
- 解释忠实度人工评估、投毒鲁棒性指标、误差分析、消融表、复现报告。
- **不负责**：模型训练、数据标注、检索算法。

### 3.2 RACI（R=执行，Acc=最终拍板，C=被咨询）

| 工作流 | R | Acc | C |
|---|---|---|---|
| 源级划分 / 防泄漏 | P2 | P4 | P3 |
| DF40 增量 FKD | P2 | P1 | P3 |
| F-CoT / 取证 annotation 生成 | P2 | P4 | P1 |
| 检索骨干 / 自适应 top-k | P3 | P1 | P4 |
| Reranker 训练与集成 | P3 | P1 | P4 |
| 置信度校准（温度/Platt） | P3 | P4 | P1 |
| Stage1/2/3、RFT/DPO 训练 | P1 | P2 | P4 |
| EER/AP/ECE/Brier | P4 | P1 | P3 |
| 解释忠实度人工评估 | P4 | P2 | P3 |
| 检索投毒鲁棒性 | P3 | P1 | P4 |
| 报告 / 交付 | P4 | P1 | P2 |

### 3.3 接口与约定

- **数据 JSONL**：`{id, messages, images, label, solution}`；KB metadata：`{image_path, label, annotation, video_id}`；检索报告：`{similarity, image_path, label, annotation}`。
- **评估输出**：`{id, query_image, label, verdict, y_label, y_pred, model_output}`。
- **命名**：`stage1-v2`、`stage2-effort-bal-v1`、`rft-mix-v1`、`kb-ffpp+df40-v1`、`rr-v1`、`cal-v1`；禁止覆盖。
- **同步**：周一计划、周四复盘；任务板以 `HANDOFF.md` 的“下一步”为准；数字只写进 `EXPERIMENT_SUMMARY.md`。
- **依赖链**：P2（KB/数据）→ P3（检索/reranker）→ P1（训练/推理）→ P4（评估/报告）；P4 的指标口径需在 P1/P3 动手前确定。

### 3.4 当前一周排期

| Day | P1 训练/推理 | P2 知识库/数据 | P3 检索/重排 | P4 评估/写作 |
|---|---|---|---|---|
| 1 | ✅ Stage2 v2 已评估（0.796/0.974）；准备 RFT/冲突 DPO | 确认 HF 数据分片；外部数据集清单 | 检索基线 precision@5 | 补 Stage1/Stage2 v2 结果；加 EER/AP |
| 2 | 决定放大 Stage2；准备 RFT/DPO | 下载 CDF/FFIW/DFDC 并转格式 | 构造 reranker 数据/原型 | 搭外部评估 harness |
| 3 | 集成 reranker/校准钩子 | DF40 子集筛选与 annotation schema | reranker 训练 | ECE/Brier 指标 |
| 4 | GPU 支持 DF40 annotation | DF40 annotation pilot | 自适应 top-k + 投毒集 | 投毒指标 + 忠实度 rubric |
| 5 | 汇总权重与实验 | KB `kb-v1` 与源划分 | 检索报告 `rr-v1` | 周报 + 下周决策 |

## 4. 关键决策点

| 决策 | 选项 | 建议 |
|---|---|---|
| Stage3 方案 | **RFT / DPO（不使用 GRPO）** | 先用 RFT，DPO 作对照 |
| 数据划分 | 严格重标注 / 接受重叠 | 先接受重叠出结果；并行做重标注 |
| 评估数据集 | 外部五基准 / 仅 FF++ | 必须补外部，否则不能与论文对比 |
| 检索骨干 | Effort / CLIP | 以 Effort 为准，CLIP 作消融 |

## 5. 风险

1. **重标注成本**：未见视频的 F-CoT 需要 Gemini 2.5 Pro 或等价模型，API 额度/成本未知；
2. **外部数据授权**：CDF/DFDC 等下载与许可；
3. **算力**：GRPO 已弃用；RFT/DPO 单卡可行，但 RFT 生成阶段依赖 vLLM；
4. **检索噪声**：本地 Effort 标签准确率 56–58%，是 RAG 上限；
5. **时间**：4 人并行约 2 周可到“完整复现 + 外部评估”，严格划分再 +1 周。
