# 评估脚本

| 脚本 | 作用 |
|---|---|
| `eval.py` | vLLM RAG 评估（四段式 + `<verdict>`） |
| `eval_stage1.py` | vLLM 短问答评估（logprob P(Fake)） |
| `best_of_n_eval.py` | Best-of-N / pass@N / 多数票 |
| `get_metric.py` | 旧版 AUC/Acc 指标 |
| `reparse_rag_text.py` | 严格 `<verdict>` 文本解析、LOOP 处理 |
| `fix_stage1_labels.py` | 修正旧 Stage1 输出 label |
| `retrieval_eval.py` | P3 检索 harness（占位） |
| `metrics_ext.py` | P4 EER/AP/CI（占位） |
| `eval_local_cpu.py` | 本机 CPU transformers 评估 |
| `eval_single.sh` / `cloud_run_eval.sh` / `cloud_setup_eval.sh` | 单卡/云端评估一键 |

输出约定：评估 JSONL 放 `evaluation/results/eval/<run_id>/`，指标放 `evaluation/results/metrics/<run_id>/`。
