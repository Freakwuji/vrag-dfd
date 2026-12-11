# 投毒实验

- `poison.py`：语料投毒（错误标签/annotation）、证据投毒（翻转 top-k）、查询投毒（JPEG/模糊/噪声）。
- `results/`：配置与结果（JSONL/JSON），格式见 `interfaces/schemas/poison_*.schema.json`。
- 配置模板：`configs/poison_corpus_label_flip.example.json`。
- 防御对照：reranker、相似度阈值、标签一致性、provenance、late fusion。
