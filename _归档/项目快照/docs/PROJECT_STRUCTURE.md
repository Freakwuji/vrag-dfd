# 项目目录结构与代码用途

> 2026-12-10。代码按原项目 `abigcatcat/VRAG-DFD` 的顶层结构组织；旧路径见 `LAYOUT_MIGRATION.md`。

## 顶层结构

```
VRAG-LLM-DFD/
├── annotations/              # FF++ 标注
│   ├── annotations_all.json
│   ├── annotations_build.json
│   └── README.md
├── asset/                    # README/示例图
├── deepfake_RAG/             # Phase 1：FKD + 检索 + CLIP 训练
│   ├── config.py
│   ├── demo.py               # build-db / retrieve / detect / evaluate
│   ├── multimodal_rag.py     # FeatureExtractor + FAISS + RAGSystem
│   ├── effort_detector.py    # SVD-CLIP
│   ├── train_effort.py
│   ├── train_clip_lora.py    # 占位
│   ├── build_db.py
│   ├── retrieval_detector.py
│   ├── retrieval_only.py
│   ├── reranker.py           # 占位
│   ├── fkd/                  # FKD 合并/审计/外部数据 adapter（占位）
│   └── results/              # 示例检索结果
├── ms-swift/                 # 训练数据/脚本占位（实际用已安装 ms-swift）
│   ├── datasets_jsons/README.md
│   └── scripts_run/README.md
├── scripts_run/              # 训练/评估/合并/prompt
│   ├── stage_1.sh / stage_2.sh / stage_3.sh
│   ├── run_all.sh / run_cap8.sh
│   ├── finalize_stages.sh / merge_final.sh
│   ├── eval.py / eval_stage1.py / best_of_n_eval.py
│   ├── reparse_rag_text.py / retrieval_eval.py / metrics_ext.py
│   ├── eval_single.sh / cloud_run_eval.sh / cloud_setup_eval.sh
│   ├── setup_autodl.sh / requirements-train.txt
│   ├── prompts.txt / prompts_stage1.txt / prompts_norag.txt
│   └── plugin.py
├── utils/                    # 指标/数据处理/prompt
│   ├── get_metric.py
│   ├── process.py            # 检索结果 -> 评估 JSONL
│   ├── make_rag_data.py      # RFT 混合 SFT
│   ├── prompt.py             # 四类伪造指南
│   ├── rag_prompt.py
│   └── data/                 # 抽帧/子集/下载/校验
├── data/                     # images/、test.json、external/（项目资产）
├── models/                   # qwen/、clip/（项目资产）
├── knowledge_base/           # ffpp_clip / ffpp_effort / future（FKD）
├── evaluation/results/       # eval/、reports/、samples/、metrics/、faithfulness/
├── poisoning/                # 投毒实验
├── docs/                     # 方案/交接/结构/迁移映射
├── interfaces/               # 字段契约/schema
├── configs/                  # 配置模板
├── tools/                    # 上传/打包/远程脚本
├── packages/                 # 分工代码包
├── requirements.txt
└── .env.example
```

## 代码入口

| 文件 | 作用 |
|---|---|
| `deepfake_RAG/demo.py` | Phase 1 CLI |
| `deepfake_RAG/config.py` | 路径/骨干/top-k/阈值 |
| `deepfake_RAG/multimodal_rag.py` | 特征 + FAISS + RAGSystem |
| `deepfake_RAG/effort_detector.py` | SVD-CLIP 1024-d |
| `deepfake_RAG/train_effort.py` / `train_clip_lora.py` | 检索骨干训练 |
| `deepfake_RAG/build_db.py` | 建 FKD |
| `deepfake_RAG/retrieval_detector.py` / `retrieval_only.py` | 纯检索投票 |
| `deepfake_RAG/reranker.py` | P3 重排（占位） |
| `scripts_run/stage_1.sh` / `stage_2.sh` / `stage_3.sh` | 三段训练 |
| `scripts_run/eval.py` / `eval_stage1.py` | RAG / 短问答评估 |
| `scripts_run/reparse_rag_text.py` | 严格 verdict 解析 |
| `scripts_run/setup_autodl.sh` | 环境 |
| `utils/get_metric.py` | AUC/Acc |
| `utils/process.py` | 检索结果 -> 评估数据 |
| `utils/make_rag_data.py` | RFT 数据 |
| `utils/prompt.py` | 四类指南 |

## 关键资产

| 资产 | 路径 |
|---|---|
| FF++ 建库标注 | `annotations/annotations_build.json`（16,751） |
| FF++ 全量标注 | `annotations/annotations_all.json`（17,231） |
| FF++ 480 测试 | `data/test.json` |
| FF++ 帧 | `data/images/` |
| Effort FKD | `knowledge_base/ffpp_effort/` |
| CLIP FKD（历史） | `knowledge_base/ffpp_clip/` |
| SVD-Effort 权重 | `models/clip/ckpt_best.pth` |
| Qwen 基座 | `models/qwen/Qwen2.5-VL-3B-Instruct/` |
| 主结果表 | `evaluation/results/reports/EXPERIMENT_SUMMARY.md` |

## 典型命令

```bash
python deepfake_RAG/demo.py build-db
python deepfake_RAG/demo.py retrieve --retrieval data/test.json --k 5
python deepfake_RAG/demo.py detect --weighting similarity
python deepfake_RAG/demo.py evaluate --input deepfake_RAG/results/detector_output.jsonl

bash scripts_run/stage_1.sh
ADAPTER=/path/to/stage1/checkpoint bash scripts_run/stage_2.sh
python scripts_run/eval.py --model_path ... --input_jsonl ...
python scripts_run/reparse_rag_text.py ...
python utils/get_metric.py --results ...
```

## 迁移

旧的角色目录（`deepfake_RAG/`、`deepfake_RAG/`、`deepfake_RAG/`、`training/`、`scripts_run/`、`utils/data/`）已按原项目布局迁移，映射见 `docs/LAYOUT_MIGRATION.md`。
