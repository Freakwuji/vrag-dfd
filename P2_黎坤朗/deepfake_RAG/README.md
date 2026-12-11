# Phase 1: Deepfake RAG

复现原项目 `deepfake_RAG/` 的检索/建库入口。

| 文件 | 作用 |
|---|---|
| `config.py` | 路径、检索骨干、top-k、检测阈值 |
| `demo.py` | CLI：build-db / retrieve / detect / evaluate |
| `multimodal_rag.py` | FeatureExtractor + FAISS + RAGSystem |
| `effort_detector.py` | SVD-CLIP EffortDetector（1024-d） |
| `retrieval_detector.py` / `retrieval_only.py` | 纯检索 top-k 投票 |
| `reranker.py` | P3 reranker（占位） |
| `train_effort.py` / `train_clip_lora.py` | SVD-Effort / CLIP-LoRA 训练 |
| `build_db.py` | 提特征 + 建 FAISS |
| `fkd/` | FKD 合并/审计/外部数据 adapter（占位） |
| `results/` | 示例检索结果 |

```bash
python deepfake_RAG/demo.py build-db
python deepfake_RAG/demo.py retrieve --retrieval data/test.json --k 5
python deepfake_RAG/demo.py detect
python deepfake_RAG/demo.py evaluate --input deepfake_RAG/results/detector_output.jsonl
```

原始 FKD：`knowledge_base/ffpp_effort/`（SVD-Effort）、`knowledge_base/ffpp_clip/`（纯 CLIP，历史）。
