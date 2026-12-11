# utils

| 文件 | 作用 |
|---|---|
| `get_metric.py` | AUC/Acc 指标 |
| `process.py` | 检索结果 -> 评估 JSONL（原 `make_eval_data.py`） |
| `make_rag_data.py` | 构建 RFT 混合 SFT 数据 |
| `prompt.py` | 四类伪造指南 + REAL 指南（原仓库 `utils/prompt.py`） |
| `rag_prompt.py` | 原仓库 RAG/F-CoT prompt（如需要） |
| `data/` | 抽帧/子集/下载/校验脚本 |

原始 `utils/get_metric.py` 兼容 CLI：`python utils/get_metric.py --results <jsonl>`。
