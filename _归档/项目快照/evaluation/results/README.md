# evaluation/results 目录说明

> 2026-12-09。评估结果与报告统一放这里，不再使用根目录 `output/`。

```
evaluation/results/
├── eval/
│   ├── zeroshot/               # 训练前 3B：norag / rag / clip_k5
│   ├── stage1/                 # Stage1 v2：短问答 / RAG / norep
│   ├── stage2_old/             # 旧 Stage2（CLIP 报告）
│   ├── stage3_grpo/            # Stage3 GRPO 试验（已弃用）
│   ├── rft/                    # RFT：RAG / 短问答
│   ├── stage2_v2_pilot/        # Stage2 v2 pilot：effort / shortqa / metrics
│   └── best_of_n/              # Best-of-N 结果
├── reports/                    # 主结果表/模型卡/数据说明
│   ├── EXPERIMENT_SUMMARY.md
│   ├── STAGE2_V2_RESULTS.md
│   ├── README_ARTIFACTS.md
│   ├── README_DATASET.md
│   └── README_STAGE2V2_MODEL.md
├── samples/                    # RFT 样例、F2F 对照图
├── metrics/                    # 预留：EER/AP/CI JSON（P4）
└── faithfulness/               # 预留：忠实度标注（P4）
```

## 约定

- 新评估 run 放 `eval/<stage>/<run_id>/`；指标放 `metrics/<run_id>/metrics.json`。
- 投毒结果放 `poisoning/results/`；忠实度放 `faithfulness/<run_id>/`。
- 主表数字只写 `reports/EXPERIMENT_SUMMARY.md`。
- 检索结果在 `deepfake_RAG/results/`；Effort 库在 `knowledge_base/ffpp_effort/`。
