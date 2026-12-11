# 数据目录

```
data/
├── test.json                  # 20 个测试源 / 480 帧
├── images/                    # FF++ 帧（约 9.4GB）
├── test_frames/               # 480 张 FF++ 测试帧 + manifest
├── external/                  # 预留：外部数据 raw/frames/manifests
└── (标注在根目录 annotations/)
```

## `utils/data/`

| 脚本 | 作用 |
|---|---|
| `download_ffpp.py` / `download_data.sh` / `download_models.sh` | FF++ zip、Qwen 模型下载 |
| `prepare_data.py` | FF++ 抽帧、剔除测试源、重写 jsonl |
| `make_subset.py` | 每视频 cap 帧（cap8/cap4） |
| `make_balanced_subset.py` / `make_oversampled_subset.py` | 1:1 下采样 / 过采样 |
| `verify_data.py` | 样本数、测试源清零、图片存在性校验 |
| `regen_stage2_rag.py` | 用本地 Effort 库重生成 Stage2 报告 |
| `build_rft_data.py` | Stage1 + Stage2 + 冲突 RFT 混合数据 |
| `make_eval_data.py` | 检索结果 -> 评估 JSONL |

FKD 合并/审计/外部数据 adapter 在 `deepfake_RAG/fkd/`；KB 产物在 `knowledge_base/`。
