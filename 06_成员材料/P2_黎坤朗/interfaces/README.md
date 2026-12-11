# P2/P3/P4 接口与目录约定

> 2026-12-09。配套方案：`../docs/P2_FKD_PLAN.md`、`../docs/P3_RETRIEVAL_PLAN.md`、`../docs/P4_EVALUATION_PLAN.md`。
> 目的：后续三个人并行时，数据、检索、评估的文件放哪、字段长什么样、谁交给谁，先固定下来。

## 1. 目录预留

| 目录 | 负责人 | 用途 | 命名 |
|---|---|---|---|
| `data/external/raw/` | P2 | 外部数据集原始视频/压缩包（临时） | `<dataset>/...`，抽完帧可删 |
| `data/external/frames/` | P2 | 外部数据集派生帧 | `<dataset>/...` |
| `data/external/manifests/` | P2 | 下载/抽帧 manifest、校验和、license | `<dataset>_manifest.csv` |
| `data/annotations/` | P2 | 版本化标注 | `annotations_<version>.json` |
| `models/clip/` | P2 | 跨域 CLIP/SVD 权重 | `ckpt_<variant>.pth` |
| `knowledge_base/` | P2/P3 | 版本化 FKD（FAISS+metadata） | `kb-<dataset>-<version>/` |
| `knowledge_retrieval/rr-v1/` | P3 | reranker 模型/配置 | `rr-v1/` |
| `deepfake_RAG/results/` | P3 | 检索结果 | `<run_id>/retrieval.json` |
| `evaluation/results/eval/` | P4 | 评估输出 JSONL | `<run_id>/eval.jsonl` |
| `evaluation/results/metrics/` | P4 | 指标 JSON | `<run_id>/metrics.json` |
| `poisoning/results/` | P4 | 投毒配置/结果 | `<run_id>/config.json`、`results.jsonl` |
| `evaluation/results/faithfulness/` | P4 | 忠实度评分/报告 | `<run_id>/annotations.csv`、`report.md` |
| `configs/` | P3/P4 | 可复用配置模板 | `<name>.<version>.json` |
| `interfaces/` | 全员 | 契约/schema/示例 | 本目录 |

> 已有 `knowledge_base/ffpp_clip/`、`knowledge_base/ffpp_effort/`、`evaluation/results/eval/` 等路径；**新实验**用上表目录，不再往根目录堆文件。

## 2. 共享契约

Python 类型：`contracts.py`
JSON Schema：`schemas/`

| 契约 | Python | Schema | 生产者 → 消费者 |
|---|---|---|---|
| 标注记录 | `AnnotationRecord` | `annotation.schema.json` | P2 → P3/P4/P1 |
| KB 清单 | `KBManifest` | `kb_manifest.schema.json` | P2 → P3 |
| 检索结果 | `RetrievalResult` / `TopKItem` | `retrieval_result.schema.json` | P3 → P1/P4 |
| 评估输出 | `EvalRecord` | `eval_record.schema.json` | P1/P3 → P4 |
| 指标 | `MetricsResult` | `metrics.schema.json` | P4 |
| 投毒配置/结果 | `PoisonConfig` / `PoisonResult` | `poison_config.schema.json` / `poison_result.schema.json` | P3/P4 |
| 忠实度评分 | `FaithfulnessRating` | `faithfulness.schema.json` | P4 |
| run 元数据 | `RunManifest` | `run_manifest.schema.json` | 全员 |

## 3. 字段约定

### 3.1 标注（P2）

```json
{
  "image_path": "frames/df40/FaceSwap/0001/000.png",
  "label": "DF40-FaceSwap",
  "video_id": "df40:FaceSwap:0001",
  "source_id": "df40:FaceSwap:0001",
  "source_dataset": "df40",
  "manipulation_type": "FaceSwap",
  "annotation": "……",
  "annotation_source": "gemini",
  "guideline": "FS",
  "split": "train",
  "is_real": false
}
```

- `label` 保留原始写法；真伪统一用 `labels.py::label_to_real_fake`。
- `source_id` 跨数据集唯一；同一 `source_id` 不得跨 split。
- `source_dataset` ∈ `ffpp/df40/cdf/ffiw/dfdc/wdf/other`。

### 3.2 KB 清单（P2 → P3）

`knowledge_base/<version>/manifest.json`：

```json
{
  "version": "kb-ffpp-df40-v1",
  "backbone": "effort",
  "checkpoint": "models/clip/ckpt_ffpp_df40.pth",
  "feature_dim": 1024,
  "num_vectors": 20000,
  "label_stats": {"real": 10000, "fake": 10000},
  "source_stats": {"ffpp": 12000, "df40": 8000},
  "files": {
    "faiss_index": "faiss_index.bin",
    "metadata": "metadata.pkl",
    "metadata_readable": "metadata_readable.json",
    "stats": "stats.json"
  }
}
```

- 特征：1024-d，L2 normalize，`faiss.IndexFlatIP`。
- `metadata` 每条至少含 `image_path,label,video_id,annotation`；跨域加 `source_dataset,manipulation_type`。

### 3.3 检索结果（P3 → P1/P4）

`deepfake_RAG/results/<run_id>/retrieval.json`：

```json
{
  "query_image": "images/.../040.png",
  "predicted_label": "FF-real",
  "confidence": 0.6,
  "label_distribution": {"FF-real": 3, "FF-DF": 2},
  "k_used": 5,
  "top_k_results": [
    {
      "similarity": 0.83,
      "rerank_score": 0.91,
      "rank_before": 2,
      "rank_after": 1,
      "image_path": "images/.../x.png",
      "label": "FF-real",
      "video_id": "...",
      "annotation": "...",
      "source_dataset": "ffpp"
    }
  ]
}
```

- `similarity` 必须是原始余弦相似度；`rerank_score` 可空。
- `k_used` 记录自适应 k 的实际值。

### 3.4 评估输出（P1/P3 → P4）

每行一条 `EvalRecord`：

```json
{"id":0,"query_image":["images/.../040.png"],"label":"FAKE","verdict":"FAKE","y_label":1,"y_pred":0.87,"model_output":"<verdict>Fake</verdict>","reference":[],"rag_correct":true,"score_type":"continuous"}
```

- `y_pred` 优先连续分数；`verdict` 是文本解析结果。
- `query_image` 可以是 list（兼容旧输出）。

### 3.5 指标（P4）

`evaluation/results/metrics/<run_id>/metrics.json`：

```json
{
  "run": "stage2-v3-effort",
  "n": 480,
  "frame_auc": 0.84,
  "video_auc": 0.97,
  "acc": 0.80,
  "fake_recall": 0.93,
  "real_recall": 0.66,
  "eer": 0.21,
  "ap": 0.86,
  "ci": {"video_auc": [0.95, 0.99], "acc": [0.76, 0.83]},
  "score_type": "continuous",
  "group_by": "source_dataset"
}
```

- CI 按**源/视频** bootstrap，不按帧。
- 硬标签与连续分数用 `score_type` 区分。

## 4. 命名与版本

- 禁止覆盖：`kb-ffpp-v1`、`kb-ffpp-df40-v1`、`kb-cross-v1`、`clipsvd-*`、`rr-v1`、`adaptive-k-v1`、`poison-v1`、`faith-v1`。
- 每个 run 目录放 `manifest.json`（`RunManifest`），记录 owner/时间/数据/KB/模型/配置/代码版本。
- 失败/废弃 run 加 `_failed` 或 `_deprecated` 后缀，不删除，便于审计。

## 5. 交接检查清单

- [ ] P2 → P3：KB `manifest.json` 通过 `kb_manifest.schema.json`；`stats.json` 的 `feature_dim=1024`；源级无泄漏。
- [ ] P3 → P4：检索结果通过 `retrieval_result.schema.json`；有 `k_used`/`rerank_score`；`similarity` 是原始分数。
- [ ] P1 → P4：每条评估通过 `eval_record.schema.json`；`y_pred` 连续分数来源明确（logprob/检索分数）。
- [ ] P4：指标通过 `metrics.schema.json`；CI 按源/视频重采样；主表数字与 `evaluation/results/reports/EXPERIMENT_SUMMARY.md` 一致。
- [ ] 任何新字段：先加进 `contracts.py` + schema，再改生产/消费代码；只增不改。

## 6. 示例

- `examples/annotation.example.json`
- `examples/retrieval.example.json`
- `examples/eval_record.example.jsonl`
- `examples/metrics.example.json`
- `examples/poison.example.json`
- `examples/faithfulness.example.json`
