# 当前项目资产清单（P2/P3/P4 共用）

> **目录变更**：代码已按原项目布局迁移；本文中的旧路径按 [`LAYOUT_MIGRATION.md`](LAYOUT_MIGRATION.md) 替换。

> 2026-12-10。**这是三份施工方案的唯一目录依据**；写方案前先看这张表。
> 状态说明：✅ 已存在可用；🟡 已存在但是占位/需补；⬜ 待生成（方案里的目标产物）。

## 1. 目录与状态

| 路径 | 状态 | 里面有什么/用来做什么 |
|---|---|---|
| `knowledge_base/ffpp_effort/` | ✅ | FF++ FKD，16,751 向量，SVD-Effort 特征（现有最佳检索来源） |
| `knowledge_base/ffpp_clip/` | ✅ | FF++ FKD，16,751 向量，纯 CLIP 特征（**本轮不用于对照**） |
| `knowledge_base/ffpp_df40_effort/` | ⬜ | P2 对照候选：FF+++DF40 + SVD-Effort 特征 |
| `knowledge_base/ffpp_df40_clip_lora/` | ⬜ | P2 对照候选：FF+++DF40 + CLIP-LoRA 特征 |
| `deepfake_RAG/` | ✅ | `train_effort.py`、`effort_detector.py`、`run.sh`、`setup.sh`、`requirements.txt` |
| `deepfake_RAG/build_db.py` | ✅ | 当前只支持 Effort；P2 要扩展 `--backbone {effort,clip_lora}` 与 `--clip_model`，并写 `manifest.json` |
| `deepfake_RAG/fkd/download_external.py` | 🟡 | 占位；运行会提示 TODO，需要实现数据集 adapter |
| `deepfake_RAG/fkd/build_fkd.py` | 🟡 | 占位；需要实现多标注合并/1:1/版本化 FKD |
| `deepfake_RAG/fkd/audit_labels.py` | 🟡 | 占位；需要实现标签审计/泄漏/近重复 |
| `utils/prompt.py` | ✅ | 原仓库四种伪造指南 + REAL 指南（DF/FS/F2F/NT） |
| `deepfake_RAG/README_ANNOTATION.md` | ✅ | 标注生成说明 |
| `deepfake_RAG/multimodal_rag.py` | ✅ | `FeatureExtractor`（clip/effort）、FAISS `IndexFlatIP`、`query_similar_images()` |
| `deepfake_RAG/effort_detector.py` | ✅ | SVD-CLIP 模型，1024-d pooler |
| `deepfake_RAG/retrieval_detector.py` | ✅ | 纯检索 top-k 投票（count/similarity） |
| `deepfake_RAG/retrieval_only.py` | ✅ | 纯检索基线入口，打印 AUC/Acc |
| `deepfake_RAG/reranker.py` | 🟡 | 占位；`train`/`score` 子命令需要实现 |
| `deepfake_RAG/results/` | ✅ | `clip_k5.json`、`effort_k5.json`、`clip_k10.json`、`detector_output.jsonl` |
| `deepfake_RAG/demo.py` | ✅ | CLI：build-db / retrieve / detect / evaluate |
| `deepfake_RAG/config.py` | ✅ | 路径、检索骨干、top-k、检测阈值 |
| `deepfake_RAG/labels.py` | ✅ | 标签归一化；**缺 `DF40-real`** |
| `deepfake_RAG/metrics.py` | ✅ | 帧/视频 AUC、Acc |
| `scripts_run/` | ✅ | `stage_1.sh`、`stage_2.sh`、`stage_3.sh`（GRPO 已弃用）、`run_all.sh`、`run_cap8.sh`、`finalize_stages.sh`、`merge_final.sh` |
| `scripts_run/prompts*.txt` | ✅ | 三段式/短问答/无 RAG prompt |
| `scripts_run/setup_autodl.sh`、`requirements-train.txt` | ✅ | 云端环境 |
| `docs/` | ✅ | 本目录；复现方案/交接/分工/P2-P4 方案 |
| `scripts_run/eval.py` | ✅ | vLLM RAG 评估（三段式 + `<verdict>`） |
| `scripts_run/eval_stage1.py` | ✅ | 短问答评估（logprob P(Fake)） |
| `scripts_run/best_of_n_eval.py` | ✅ | Best-of-N |
| `utils/get_metric.py` | ✅ | 旧版 AUC/Acc |
| `scripts_run/reparse_rag_text.py` | ✅ | 严格 `<verdict>` 文本解析 |
| `scripts_run/retrieval_eval.py` | 🟡 | 占位；检索 harness 需要实现 |
| `scripts_run/metrics_ext.py` | 🟡 | 占位；EER/AP/CI 需要实现 |
| `scripts_run/eval_local_cpu.py` | ✅ | 本机 CPU transformers 评估 |
| `evaluation/results/eval/` | ✅ | 已有 zeroshot/stage1/stage2_old/stage3_grpo/rft/stage2_v2_pilot/best_of_n |
| `evaluation/results/reports/` | ✅ | `EXPERIMENT_SUMMARY.md`、`STAGE2_V2_RESULTS.md`、`README_*` |
| `evaluation/results/metrics/` | ⬜ | 预留；P4 指标 JSON 放这里 |
| `evaluation/results/faithfulness/` | ⬜ | 预留；P4 忠实度标注放这里 |
| `poisoning/poison.py` | 🟡 | 占位；投毒 harness 需要实现 |
| `poisoning/results/` | ⬜ | 预留；P4 投毒结果放这里 |
| `models/clip/ckpt_best.pth` | ✅ | 现有 SVD-Effort 提取器权重（0.85MB，只含残差+head） |
| `models/clip/clip-vit-large-patch14/` | ✅ | 纯 CLIP 原模型（本地 1.6GB） |
| `models/clip/ckpt_ffpp_df40.pth` | ⬜ | P2 新训练的 SVD-Effort 提取器权重；与 `ffpp_df40_effort` 同源 |
| `models/clip/clip_lora_ffpp_df40/` | ⬜ | P2 CLIP-LoRA adapter |
| `models/clip/clip_lora_ffpp_df40_merged/` | ⬜ | P2 CLIP-LoRA 合并后的完整 CLIP（供建库/提特征） |
| `models/qwen/Qwen2.5-VL-3B-Instruct/` | ✅ | 本地 Qwen 基座 |
| `annotations/annotations_build.json` | ✅ | FF++ 建库标注 16,751 条，含 `annotation` |
| `annotations/annotations_all.json` | ✅ | 全量标注（含测试源） |
| `data/test.json` | ✅ | FF++ 20 源 / 480 帧测试集 |
| `data/images/` | ✅ | 17,231 张 FF++ 帧，约 9.4GB |
| `data/test_frames/` | ✅ | 480 张 FF++ 测试帧 + manifest |
| `data/external/{raw,frames,manifests}/` | ⬜ | 预留；P2 放 DF40/外部测试集 |
| `data/external/test/` | ⬜ | 预留；P2 放 CDF/FFIW/DFDC/WDF 测试集 |
| `annotations/annotations_df40.json` | ⬜ | P2 放 DF40 标注；合并版 `annotations_ffpp_df40.json` |
| `utils/data/` | ✅ | `prepare_data.py`、`make_subset.py`、`make_balanced_subset.py`、`make_oversampled_subset.py`、`verify_data.py`、`regen_stage2_rag.py`、`download_*.py/sh`；`utils/process.py`/`make_rag_data.py` 在 `utils/` 根 |
| `interfaces/contracts.py` + `interfaces/schemas/` | ✅ | 标注/FKD/检索/评估/指标/投毒/忠实度字段契约 |
| `configs/` | ✅ | reranker/adaptive-k/poison/run manifest 模板 |
| `tools/upload/` | ✅ | HF 上传/ssh/打包（历史路径，运行前需改） |


## 1.1 检索默认值（P3 必看）

| 入口 | 默认骨干 | 默认库/输出 | 说明 |
|---|---|---|---|
| `deepfake_RAG/config.py` | `effort` | `knowledge_base/ffpp_effort`、`deepfake_RAG/results/effort_k5.json` | 已改为 Effort；P2 winner 出来后改成 winner 的库/权重（Effort 或 CLIP-LoRA） |
| `deepfake_RAG/demo.py retrieve` | 用 config | 同上 | 现在默认走 SVD-Effort |
| `deepfake_RAG/multimodal_rag.py` 的 `FeatureExtractor`/`RAGSystem` | `clip` | 需要显式传 `backbone="effort"` | 直接调用库时不要漏 |
| `scripts_run/retrieval_eval.py` | `effort` | 由 `--kb` 指定 | P3 正式评估用这条 |

> 纯 CLIP 只用于历史/排查，不进入 P3 正式结果。

## 2. 关键「不在项目里」的东西

| 东西 | 现在在哪 | 怎么恢复 |
|---|---|---|
| 纯 CLIP `openai/clip-vit-large-patch14` | `models/clip/clip-vit-large-patch14/`（项目内，1.6GB） | 已就位；`deepfake_RAG/config.py` 默认指向它 |
| 原始 FF++ zip | 备份 `D:/vrag_backup/raw_data/` | 需要重抽帧时再恢复 |
| 旧 `paper_repro/`、`output/` | 备份 `D:/vrag_backup/` | 不需要，当前结构已替代 |

## 3. 当前「占位脚本」的准确接口

以下脚本已经存在，但运行会打印 TODO；负责人要按这些参数实现：

```bash
# P2
python deepfake_RAG/fkd/download_external.py --dataset df40 --out data/external --max-videos 300 --frames-per-video 8
python deepfake_RAG/fkd/build_fkd.py --inputs A.json B.json --out data/annotations/annotations_ffpp_df40.json --version ffpp_df40 --real-fake 1:1
python deepfake_RAG/fkd/audit_labels.py --annotations X.json --image-root . --out data/annotations/audit

# P3
python deepfake_RAG/reranker.py train --train per_query.jsonl --config configs/reranker_rr-v1.example.json --out deepfake_RAG/rr-v1
python deepfake_RAG/reranker.py score --input effort_k5.json --model deepfake_RAG/rr-v1 --out effort_k5_rr.json
python scripts_run/retrieval_eval.py --kb KB --queries data/test.json --k 3,5,10 --backbone effort --out DIR

# P4
python scripts_run/metrics_ext.py --input eval.jsonl --out metrics.json --bootstrap 1000 --group-by source_dataset
python poisoning/poison.py --config configs/poison_corpus_label_flip.example.json --kb KB --queries test.jsonl --out poisoning/results/poison-v1 --defense none
```

> 注意：`retrieval_eval.py` 当前**没有** `--adaptive-config` 参数；P3 要自己加，或先输出检索结果后在脚本里按 `configs/adaptive_k_v1.example.json` 过滤。
> 注意：`build_db.py` 当前**没有** `--backbone` 参数，只支持 Effort；P2 只需用 Effort，不要写 `--backbone clip`。
> 注意：`train_effort.py` 里 `FrameDataset` 仍写死 `0 if label == "FF-real" else 1`，P2 必须改成 `label_to_real_fake()`，否则 `DF40-real` 会被当 fake。
