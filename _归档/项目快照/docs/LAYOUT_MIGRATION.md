# 目录迁移映射（按原项目布局）

> 2026-12-10。代码已按原项目 `abigcatcat/VRAG-DFD` 的顶层结构迁移；旧文档里的路径按下表替换。

| 旧路径 | 新路径 |
|---|---|
| `pipeline/config.py` | `deepfake_RAG/config.py` |
| `pipeline/labels.py` | `deepfake_RAG/labels.py` |
| `pipeline/metrics.py` | `deepfake_RAG/metrics.py` |
| `pipeline/run.py` | `deepfake_RAG/demo.py` |
| `knowledge_retrieval/rag/rag.py` | `deepfake_RAG/multimodal_rag.py` |
| `knowledge_retrieval/rag/effort_detector.py` | `deepfake_RAG/effort_detector.py` |
| `knowledge_retrieval/retrieval_detector.py` | `deepfake_RAG/retrieval_detector.py` |
| `knowledge_retrieval/retrieval_only.py` | `deepfake_RAG/retrieval_only.py` |
| `knowledge_retrieval/reranker.py` | `deepfake_RAG/reranker.py` |
| `knowledge_retrieval/results/*` | `deepfake_RAG/results/*` |
| `knowledge_build/clip_finetune/train_effort.py` | `deepfake_RAG/train_effort.py` |
| `knowledge_build/clip_finetune/train_clip_lora.py` | `deepfake_RAG/train_clip_lora.py` |
| `knowledge_build/clip_finetune/run.sh` / `setup.sh` / `requirements.txt` | `deepfake_RAG/` 同名文件 |
| `knowledge_build/build_db/build_db.py` | `deepfake_RAG/build_db.py` |
| `knowledge_build/fkd/*` | `deepfake_RAG/fkd/*` |
| `knowledge_build/annotation/prompts.py` | `utils/prompt.py` |
| `evaluation/scripts/*.py` / `*.sh` | `scripts_run/` 同名文件 |
| `evaluation/scripts/get_metric.py` | `utils/get_metric.py` |
| `training/scripts/stage1.sh` | `scripts_run/stage_1.sh` |
| `training/scripts/stage2.sh` | `scripts_run/stage_2.sh` |
| `training/scripts/stage3.sh` | `scripts_run/stage_3.sh` |
| `training/scripts/run_all.sh` 等 | `scripts_run/` 同名文件 |
| `training/prompts/*.txt` | `scripts_run/prompts*.txt` |
| `training/setup/setup_autodl.sh` | `scripts_run/setup_autodl.sh` |
| `training/setup/requirements-train.txt` | `scripts_run/requirements-train.txt` |
| `training/plugin.py` | `scripts_run/plugin.py` |
| `data/scripts/make_eval_data.py` | `utils/process.py` |
| `data/scripts/build_rft_data.py` | `utils/make_rag_data.py` |
| `data/scripts/*`（其余） | `utils/data/*` |
| `data/annotations_all.json` | `annotations/annotations_all.json` |
| `data/annotations_build.json` | `annotations/annotations_build.json` |
| `knowledge_retrieval/results/*` | `deepfake_RAG/results/*` |

保留为项目资产的目录：`data/images/`、`models/`、`knowledge_base/`、`evaluation/results/`、`poisoning/`、`docs/`、`interfaces/`、`configs/`、`tools/`、`packages/`。
