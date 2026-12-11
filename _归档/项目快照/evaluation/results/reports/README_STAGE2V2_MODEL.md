---
license: apache-2.0
base_model: Qwen/Qwen2.5-VL-3B-Instruct
tags:
  - deepfake-detection
  - retrieval-augmented-generation
  - qwen2.5-vl
  - lora
  - stage2
---

# VRAG-DFD Stage2 v2 pilot（验证版，Qwen2.5-VL-3B）

> **Pilot / 验证版**：本权重用 2,558 条 1:1 **下采样**子集训练，用于验证「Effort 报告 + 平衡」能否修掉旧 Stage2 的坍缩，**不是完整 Stage2**。完整 Stage2 使用全部 5,440 fake + Real 过采样到 5,440（10,880 条），另行发布。

Stage-2 取证 SFT 权重：在 Stage-1 v2 视觉对齐模型上，用**本地 SVD-Effort 检索报告 + 1:1 平衡**数据训练，学习三段式 F-CoT 与 `<verdict>` 输出。

## 训练配置

- 基座：`Qwen/Qwen2.5-VL-3B-Instruct`
- 起点：Stage-1 v2 `checkpoint-3174`
- 数据：`rag_finetune_data_cap8_effort_bal.jsonl`（2,558 条；Effort top-k 报告；真实:伪造 1:1）
- 2 epoch，lr 3e-5，per-device batch 1 × grad accumulation 2
- 冻结 ViT，LoRA r=128 / α=256，`max_pixels=1003520`
- 最终 checkpoint：`checkpoint-2558`（训练 2h00m，train_loss 0.559，token_acc 0.851）

## 评估（FF++ 20 源 / 480 帧，源级剔除测试源）

主协议：RAG + Effort top-5，三段式 system prompt，严格 `<verdict>` 文本解析。

| 协议 | Acc | FAKE 召回 | REAL 召回 | 帧 AUC | 视频 AUC |
|---|---|---|---|---|---|
| RAG + Effort | **0.7958** | **92.92%** | **66.25%** | **0.8386** | **0.9738** |
| 短问答（无 RAG） | 0.8604 | 77.50% | 94.58% | 0.9560 | 0.9725 |

- 四段式格式合规 480/480，LOOP 0。
- 冲突样本：RAG 正确时 Acc 0.902；RAG 错误时 Acc 0.456；114 条冲突中 54.4% 仍盲信错误 RAG。
- 这些是 FF++ 同分布数值，**不可与论文的 CDF/DFIW/DFDC/WDF 跨数据集数值直接比较**。

## 文件

- `adapter_model.safetensors` / `adapter_config.json`：LoRA adapter
- `checkpoint-2558-*`：完整训练 checkpoint（含 optimizer，可续训）
- `merged-*`：合并后的完整模型（7.1GB，可直接 vLLM/transformers 加载）
- `results/`：评估输出与指标日志

## 使用（LoRA）

```python
from transformers import Qwen2_5_VLForConditionalGeneration, AutoProcessor
from peft import PeftModel

base = Qwen2_5_VLForConditionalGeneration.from_pretrained(
    "Qwen/Qwen2.5-VL-3B-Instruct", torch_dtype="bfloat16", device_map="auto"
)
model = PeftModel.from_pretrained(base, "Surko2609/VRAG-DFD-Stage2v2-3B-lora-20261209")
processor = AutoProcessor.from_pretrained("Surko2609/VRAG-DFD-Stage2v2-3B-lora-20261209")
```

## 限制

- 只在 FF++ 同分布上评估，未做 CDF-v1/v2、FFIW、DFDC、WDF 外部评估；
- 训练/评估数据来自本地 Effort 库，标签准确率约 56–58%，RAG 证据本身有噪声；
- 模型偏 FAKE（REAL 召回 66.3%），冲突拒绝能力不足，Stage-3 需要 RFT/DPO 修正。
