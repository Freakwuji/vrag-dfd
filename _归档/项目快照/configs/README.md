# 配置模板

这些是 P3/P4 的**模板**，复制成不带 `.example` 的文件后再改：

- `reranker_rr-v1.example.json`：reranker 特征顺序、目标、top-50 → top-k。
- `adaptive_k_v1.example.json`：自适应 top-k 策略与阈值。
- `poison_corpus_label_flip.example.json`：语料投毒示例。
- `run_manifest.example.json`：每个 run 的元数据模板（`RunManifest`）。

约定：
- 特征顺序一旦用于训练，推理必须用同一份配置。
- 配置里写 `version`，并与输出目录、`manifest.json` 对应。
- 不要覆盖已用于正式结果的配置；新实验用新版本号。
