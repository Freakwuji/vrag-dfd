# 项目结构快照

这是 VRAG-LLM-DFD 的代码/文档/配置快照，用于理解项目结构。

## 未包含（已在资产包单独分发）

| 内容 | 原因 | 对应资产包 |
|---|---|---|
| `models/` | 模型权重太大（约 8.7GB） | `models_clip.zip`、`models_qwen.zip` |
| `data/images/` | FF++ 图片约 9.4GB | `data_images.zip` |
| `data/test_frames/` | 480 帧测试集约 326MB | `data_test_frames.zip` |
| `knowledge_base/` | FKD 约 208MB | `knowledge_base.zip` |
| `annotations/*.json` | 标注约 42MB | `annotations.zip` |
| `.env` / `.hf_cache/` | 密钥/缓存 | 不发送 |

## 目录速览

- `deepfake_RAG/`：检索、建库、训练、reranker、demo
- `scripts_run/`：三段训练脚本、评估脚本、`retrieval_eval.py`、`metrics_ext.py`
- `utils/`：prompt、数据准备、指标、process
- `docs/`：分工二/三/四、复现方案、rubric
- `interfaces/`：契约与 JSON Schema
- `configs/`：reranker/adaptive/poison 模板
- `poisoning/`：投毒 harness
- `evaluation/`：评估脚本与已有结果
- `annotations/`、`data/`、`models/`、`knowledge_base/`：仅保留 README/占位，数据见资产包
- `ms-swift/`：训练数据 JSON 与脚本说明

## 怎么用

1. 先读自己分工文档开头的「0. 负责人与交接」。
2. 需要跑实验时，把对应资产包解压到项目根目录（保持 `models/`、`data/`、`knowledge_base/` 结构）。
3. 大文件不要放进 git；用共享盘/网盘分发。
