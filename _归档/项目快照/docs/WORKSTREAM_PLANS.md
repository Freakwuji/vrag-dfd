# 三条工作流实施方案（索引）

> 2026-12-09。三条线的完整方案已拆分到独立文件；每个文件都包含「已有资产」「实施步骤」「验收产物」「接口协议」「联动关系」。
> **先读 [`CURRENT_ASSETS.md`](CURRENT_ASSETS.md)**：那里列了当前每个目录/脚本的真实状态。

| 工作流 | 负责人 | 方案文件 | 核心产出 |
|---|---|---|---|
| FKD 构建与改进 | P2 | [`分工二-知识库与数据.md`](分工二-知识库与数据.md) | DF40 增量 FKD（CLIP-LoRA vs SVD-Effort 对照，winner 交 P3）、两套权重、外部测试集、`FKD_REPORT.md` |
| 检索与重排序 | P3 | [`分工三-检索与重排序.md`](分工三-检索与重排序.md) | 检索 harness、reranker、自适应 top-k、`RETRIEVAL_REPORT.md` |
| 评估、分析与写作 | P4 | [`分工四-评估与投毒实验.md`](分工四-评估与投毒实验.md) | EER/AP/CI、忠实度评估、投毒实验（含投毒 FKD 构建）、`FINAL_REPORT.md` |

## 跨工作流总原则

1. 先保证数据与标签正确，再统一指标口径，然后做检索优化，最后做跨域/投毒。
2. 单卡 4090 排 GPU 队列：完整 Stage2 → P2 CLIP 微调 → Stage3 → P4 评估/投毒；P3 reranker 以 CPU 为主。
3. 数据契约、命名、接口以三份文件「接口协议」一节为准；禁止覆盖已有版本。
4. 所有数字只写进 `evaluation/results/reports/EXPERIMENT_SUMMARY.md`；数据版本写进 `FKD_REPORT.md`；检索结论写进 `RETRIEVAL_REPORT.md`。
5. 外部数据集只取子集、先授权、原始视频不重新分发；HF 只放派生帧/标注/脚本。

## 已有资产总览

- FF++ cap8 构建集 16,751 张、699 源；测试 20 源 / 480 帧；测试源已剔除。
- 当前 FKD 16,751 向量、SVD-CLIP `ckpt_best.pth`；检索/评估/训练脚本齐全。
- 已有基线：Stage1 v2、Stage2 pilot、RFT、纯检索、late fusion、Best-of-N 结果均在 `evaluation/results/`。
- HF 私有仓库：FF++ 数据分片、Stage2 pilot、RFT 权重；云端 4090 + conda `vrag`。
- 完整 Stage2 v3（10,880 条，2 epoch）正在训练，输出 `output/stage_2_output/v3-20261209-205530`。
