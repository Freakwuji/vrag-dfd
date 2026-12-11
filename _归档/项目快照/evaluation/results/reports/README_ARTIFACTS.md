# VRAG-DFD RFT 产物说明（2026-12-09）

## 模型
- 基座：Qwen2.5-VL-3B-Instruct
- 方法：RFT 混合 SFT（从 Stage2 checkpoint-6720 出发）
- 数据：Stage1 平衡视觉 8,464 + Stage2 平衡 F-CoT 2,558 + 冲突 RFT 390
- 训练：1 epoch，lr 1e-5，冻结 ViT，LoRA r=128，cap8，max_pixels=1M

## 评估（FF++ 20 源 / 480 帧）
| 协议 | Acc | 视频 AUC |
|---|---|---|
| 短问答（无 RAG） | 0.931 | 0.998 |
| RAG（CLIP k5） | 0.679 | 0.777 |
| RAG（Effort k5） | 0.808 | 0.934 |

## 分片还原
LoRA：
```bash
cat adapter_model.safetensors.part_* > adapter_model.safetensors
```

合并模型：
```bash
cat model-00001-of-00002.safetensors.part_* > model-00001-of-00002.safetensors
cat model-00002-of-00002.safetensors.part_* > model-00002-of-00002.safetensors
```
config/tokenizer 等小文件已在同目录，无需还原。

## 说明
- 训练 RAG 报告来自原仓库 `rag_anno.json`（作者 Effort 检索）；
- 评估用本地 CLIP/Effort 检索结果；
- 详细复现偏差见 `REPRO_PLAN.md`。
