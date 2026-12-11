# VRAG-LLM-DFD

按原项目 `abigcatcat/VRAG-DFD` 的目录布局组织：

```
VRAG-LLM-DFD/
├── annotations/              # FF++ 标注（all / build）
├── asset/                    # README/示例图
├── deepfake_RAG/             # Phase 1：FKD、特征、FAISS、检索、CLIP 训练
├── ms-swift/                 # 三段训练数据/脚本占位（实际用已安装 ms-swift）
├── scripts_run/              # 三段训练、评估、合并、prompt
├── utils/                    # 指标、数据处理、prompt、数据准备
├── data/                     # images/、test.json、external/（项目资产）
├── models/                   # qwen/、clip/（项目资产）
├── knowledge_base/           # ffpp_clip / ffpp_effort / future（FKD）
├── evaluation/results/       # 评估结果与报告
├── poisoning/                # 投毒实验
├── docs/                     # 项目文档/方案/交接
├── interfaces/               # P2/P3/P4 字段契约
├── configs/                  # reranker/adaptive-k/poison/run manifest 模板
├── tools/                    # 上传/打包/远程脚本
├── requirements.txt
└── .env.example
```

## Phase 1：Deepfake RAG

```bash
# 建库
python deepfake_RAG/demo.py build-db

# 检索
python deepfake_RAG/demo.py retrieve --retrieval data/test.json --k 5

# 纯检索投票
python deepfake_RAG/demo.py detect --weighting similarity --threshold 0.6

# 指标
python deepfake_RAG/demo.py evaluate \
  --input deepfake_RAG/results/detector_output.jsonl
```

| 文件 | 作用 |
|---|---|
| `deepfake_RAG/config.py` | 路径/检索骨干/top-k/阈值 |
| `deepfake_RAG/demo.py` | build-db / retrieve / detect / evaluate CLI |
| `deepfake_RAG/multimodal_rag.py` | FeatureExtractor + FAISS + RAGSystem |
| `deepfake_RAG/effort_detector.py` | SVD-CLIP EffortDetector（1024-d） |
| `deepfake_RAG/train_effort.py` / `train_clip_lora.py` | SVD-Effort / CLIP-LoRA 训练 |
| `deepfake_RAG/build_db.py` | 提特征 + 建 FAISS |
| `deepfake_RAG/retrieval_detector.py` / `retrieval_only.py` | 纯检索 top-k 投票 |
| `deepfake_RAG/reranker.py` | P3 reranker（占位） |

## Phase 2：MLLM 训练与评估

```bash
# 环境
bash scripts_run/setup_autodl.sh

# 三段训练
bash scripts_run/stage_1.sh
ADAPTER=/path/to/stage1/checkpoint bash scripts_run/stage_2.sh
# Stage3 用 docs/STAGE3_RFT_DPO_PLAN.md（RFT/DPO；GRPO 已弃用）

# 评估
python scripts_run/eval.py \
  --model_path /path/to/merged \
  --input_jsonl datasets/test_eval_effort.jsonl \
  --output_jsonl evaluation/results/eval/run.jsonl

python scripts_run/reparse_rag_text.py \
  evaluation/results/eval/run.jsonl \
  evaluation/results/eval/run_text.jsonl

python scripts_run/eval_stage1.py ...   # 短问答
```

训练数据在原项目 `ms-swift/datasets_jsons/`；本项目的对应文件在云端
`/root/autodl-tmp/VRAG-DFD-train/datasets/`（见 `ms-swift/datasets_jsons/README.md`）。

## 资产

| 资产 | 路径 |
|---|---|
| FF++ 建库标注（16,751） | `annotations/annotations_build.json` |
| FF++ 全量标注（17,231） | `annotations/annotations_all.json` |
| FF++ 480 测试 | `data/test.json`；帧在 `data/test_frames/` |
| FF++ 帧 | `data/images/` |
| Effort FKD | `knowledge_base/ffpp_effort/` |
| CLIP FKD（历史） | `knowledge_base/ffpp_clip/` |
| SVD-Effort 权重 | `models/clip/ckpt_best.pth` |
| 纯 CLIP 原模型 | `models/clip/clip-vit-large-patch14/` |
| Qwen 基座 | `models/qwen/Qwen2.5-VL-3B-Instruct/` |
| 主结果表 | `evaluation/results/reports/EXPERIMENT_SUMMARY.md` |

## 文档

- [docs/README.md](docs/README.md)：文档索引
- [docs/PROJECT_STRUCTURE.md](docs/PROJECT_STRUCTURE.md)：结构说明
- [docs/LAYOUT_MIGRATION.md](docs/LAYOUT_MIGRATION.md)：旧路径 → 原项目布局映射
- [docs/分工二-知识库与数据.md](docs/分工二-知识库与数据.md)
- [docs/分工三-检索与重排序.md](docs/分工三-检索与重排序.md)
- [docs/分工四-评估与投毒实验.md](docs/分工四-评估与投毒实验.md)
- [docs/STAGE3_RFT_DPO_PLAN.md](docs/STAGE3_RFT_DPO_PLAN.md)
