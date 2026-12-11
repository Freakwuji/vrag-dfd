# 后续工作目录与接口预留

> 2026-12-10。代码已按原项目布局迁移；旧路径映射见 `LAYOUT_MIGRATION.md`。

## 1. 当前目录

```
annotations/         # FF++ 标注
asset/               # README/示例图
deepfake_RAG/        # Phase 1：config/demo/multimodal_rag/effort_detector/训练/建库/fkd/results
ms-swift/            # 训练数据/脚本占位（实际用已安装 ms-swift）
scripts_run/         # stage_1/2/3、eval、merge、prompts、setup
utils/               # get_metric/process/make_rag_data/prompt/rag_prompt + data/
data/                # images/、test.json、external/
models/              # qwen/、clip/
knowledge_base/      # ffpp_effort、ffpp_clip、future
evaluation/results/  # eval/、reports/、samples/、metrics/、faithfulness/
poisoning/           # 投毒实验
docs/                # 方案/交接/结构
interfaces/          # 契约/schema
configs/             # 模板
tools/               # 上传/打包/远程
packages/            # 分工代码包
```

## 2. 预留位置

| 内容 | 位置 |
|---|---|
| DF40/跨域标注 | `annotations/annotations_df40.json`、`annotations/annotations_ffpp_df40.json` |
| FKD 构建/审计/adapter | `deepfake_RAG/fkd/` |
| CLIP-LoRA/Effort 训练 | `deepfake_RAG/train_clip_lora.py`、`train_effort.py` |
| 建库/manifest | `deepfake_RAG/build_db.py` |
| 检索结果 | `deepfake_RAG/results/` |
| reranker/adaptive-k | `deepfake_RAG/reranker.py` + `configs/` |
| 评估脚本 | `scripts_run/` |
| 评估结果 | `evaluation/results/eval/`、`reports/`、`metrics/`、`faithfulness/` |
| 投毒 | `poisoning/` + `poisoning/results/` |

## 3. 接口

- Python 类型：`interfaces/contracts.py`
- JSON Schema：`interfaces/schemas/`
- 示例：`interfaces/examples/`
- 交接清单：`interfaces/README.md`

核心字段：

| 交接 | 字段 |
|---|---|
| P2 → P3 | KB `manifest.json`：version/backbone/checkpoint/clip_base/feature_dim/num_vectors/files |
| P3 → P4 | `query_image`、`top_k_results[similarity,rerank_score,label,...]`、`k_used` |
| P1 → P4 | `id/query_image/label/verdict/y_label/y_pred/model_output` |
| P4 | `frame_auc/video_auc/acc/fake_recall/real_recall/eer/ap/ci` |

## 4. 命名

- `ffpp_effort`、`ffpp_df40_effort`、`ffpp_df40_clip_lora`
- `rr-v1`、`adaptive-k-v1`、`cal-v1`
- `poison-v1`、`faith-v1`
- 禁止覆盖；失败/废弃加 `_failed`/`_deprecated`。

## 5. 新增文件规则

1. 新脚本放到 `deepfake_RAG/`、`scripts_run/`、`utils/` 对应位置，写清输入/输出/依赖。
2. 新 FKD 放 `knowledge_base/<version>/`；检索结果放 `deepfake_RAG/results/`；评估结果放 `evaluation/results/`。
3. 新字段先改 `interfaces/contracts.py` + schema，再改生产和消费代码；只增不改。
4. 所有数字只进 `evaluation/results/reports/EXPERIMENT_SUMMARY.md`。
