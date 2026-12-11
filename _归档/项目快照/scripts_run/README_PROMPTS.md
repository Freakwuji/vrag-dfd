# Prompt 模板

| 文件 | 用途 | 使用位置 |
|---|---|---|
| `prompts.txt` | 三段式 RAG / F-CoT system prompt | Stage2/RFT 训练、`eval/eval.py`、`build_rft_data.py` |
| `prompts_stage1.txt` | 短问答 system prompt | Stage1、`eval/eval_stage1.py` |
| `prompts_norag.txt` | 无 RAG 对照 prompt | 无 RAG 评估 |

训练/评估必须使用同一份 prompt；改 prompt 视为新版本，需在 run manifest 里记录。
