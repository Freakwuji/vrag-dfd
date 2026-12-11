# Stage2 v2 pilot 评估结果（验证版，2026-12-09）

> 这是 2,558 条 1:1 **下采样**的 pilot，**不是完整 Stage2**。完整版使用 10,880 条（5,440 real 过采样 + 5,440 fake），2 epoch，2026-12-09 20:55 启动，结果出来后另行更新。

## 配置

- 起点：Stage1 v2 `checkpoint-3174`
- 数据：`datasets/rag_finetune_data_cap8_effort_bal.jsonl`（2,558 条，本地 Effort 报告，1:1 平衡）
- 训练：2 epoch，lr 3e-5，BS1×GA2，冻结 ViT，LoRA r=128 α=256，`max_pixels=1003520`
- 最终 checkpoint：`checkpoint-2558`（2h00m，train_loss 0.559，token_acc 0.851）
- 合并模型：已上传 HF（云端副本已删，见文末）

## 主协议：RAG + Effort（严格 `<verdict>` 解析）

| 指标 | 数值 |
|---|---|
| Acc | **0.7958**（382/480） |
| FAKE 召回 | **92.92%**（223/240） |
| REAL 召回 | **66.25%**（159/240） |
| 帧 AUC（logprob 连续分数） | **0.8386** |
| 视频 AUC（logprob） | **0.9738** |
| 视频 AUC（硬标签） | 0.9725 |
| 四段式合规 | 480/480 |
| LOOP | 0 |

## 短问答（无 RAG）

| 指标 | 数值 |
|---|---|
| Acc | 0.8604（413/480） |
| FAKE 召回 | 77.50%（186/240） |
| REAL 召回 | 94.58%（227/240） |
| 帧 AUC | 0.9560 |
| 视频 AUC | 0.9725 |

## 冲突样本分析

- RAG 报告正确：366/480（76.25%），此时 Acc **0.9016**
- RAG 报告错误：114/480（23.75%），此时 Acc **0.4561**
- 114 条冲突中：**62 条（54.4%）盲信错误 RAG**，52 条拒绝
- 错误构成：REAL→FAKE 81 条，FAKE→REAL 17 条
- 模型与 RAG verdict 总体一致率：81.67%

## 对比

| 模型 | Acc | FAKE | REAL | 帧 AUC | 视频 AUC |
|---|---|---|---|---|---|
| Stage1 v2 短问答 | 0.933 | 94.2% | 92.5% | 0.933 | 0.980 |
| 旧 Stage2 RAG（CLIP） | 0.588 | 67.5% | 50.0% | 0.588 | 0.637 |
| RFT RAG（Effort） | 0.808 | 85.8% | 75.8% | 0.808 | 0.934 |
| **Stage2 v2 RAG（Effort）** | **0.796** | **92.9%** | **66.3%** | **0.839** | **0.974** |

## 文件

- `evaluation/results/eval/stage2_v2_pilot/effort_raw.jsonl`：原始输出（logprob）
- `evaluation/results/eval/stage2_v2_pilot/effort.jsonl`：严格文本解析后
- `evaluation/results/eval/stage2_v2_pilot/shortqa.jsonl`：短问答输出
- `evaluation/results/eval/stage2_v2_pilot/metrics.txt`、`evaluation/results/eval/stage2_v2_pilot/shortqa_metrics.txt`：指标日志

## HF 私有仓库（已改名标注 pilot）

- LoRA：`Surko2609/VRAG-DFD-Stage2v2-pilot-3B-lora-20261209`（1.23GB，含 `results/`）
- 合并模型：`Surko2609/VRAG-DFD-Stage2v2-pilot-3B-merged-20261209`（7.01GB，可直接加载）
- Checkpoint：`Surko2609/VRAG-DFD-Stage2v2-pilot-3B-checkpoint-2558-20261209`（3.70GB，含 optimizer，可续训）

云端 pilot 副本已删除，腾出空间给完整 Stage2（`output/stage_2_output/v3-20261209-205530`）。

## 结论

Stage2 v2 pilot 相比旧 Stage2 是质变（视频 AUC 0.637 → 0.974），说明训练/评估检索分布对齐后，RAG SFT 能学会四段式并利用 Effort 证据。但模型明显偏 FAKE（REAL 66.3%），且在 RAG 错误时仍有 54.4% 盲信错误证据，冲突拒绝能力不足。Stage3 应优先用冲突样本做 RFT/DPO；完整 Stage2（10,880 条）正在训练，用于确认放大数据量能否改善 REAL 召回/校准。
