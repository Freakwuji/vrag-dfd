# 检测流水线（演示）

- `run.py`：统一 CLI，`build-db / retrieve / detect / evaluate`；可选 `build-llm-data / infer`。
- `config.py`：路径、检索骨干、检测阈值。
- `labels.py`：标签归一化。
- `metrics.py`：帧/视频 AUC + Acc。

```bash
python deepfake_RAG/demo.py retrieve --retrieval data/test.json --k 5
python deepfake_RAG/demo.py detect --weighting similarity --threshold 0.6
python deepfake_RAG/demo.py evaluate --input deepfake_RAG/results/detector_output.jsonl
```
