# VRAG-DFD FF++ cap8 数据

用于在换卡/换实例后重建训练环境。下载到 `/root/autodl-tmp/VRAG-DFD-train` 即可。

## 内容
- `images/deepfakes_detection_datasets/FaceForensics++/...`
  - cap8 训练帧（每个视频 8 帧）+ 测试集 480 帧；
- `datasets/`
  - `stage1_train_cap8.jsonl`（21,320）
  - `rag_finetune_data_cap8.jsonl`（6,719）
  - `rag_grpo_data_cap8.jsonl`（7,584）
  - `stage1_train_cap8_bal.jsonl`（8,464，1:1 平衡）
  - `rag_finetune_data_cap8_bal.jsonl`（2,558）
  - `retrieval_results_effort.json`、`retrieval_results_clip_k5.json`、`retrieval_results_clip_k10.json`
  - `test.json`、`_manifest_cap8.json`、`_test_manifest.json`
- `training/` + `evaluation/`：训练/评估脚本

## 用法
```bash
# 下载到训练根目录
hf download Surko2609/VRAG-DFD-FFpp-cap8-20261209 --repo-type dataset \
  --local-dir /root/autodl-tmp/VRAG-DFD-train

cd /root/autodl-tmp/VRAG-DFD-train
# 解压图片分片 + 数据/脚本
for f in images_parts/*.tar; do tar xf "$f"; done
tar xf datasets_and_scripts.tar
# 训练（示例）
MODEL=/root/autodl-tmp/models/qwen/Qwen2.5-VL-3B-Instruct \
DATASET=datasets/stage1_train_cap8_bal.jsonl \
BS=1 GA=8 EPOCHS=3 GC=true FREEZE_VIT=false \
SAVE_TOTAL_LIMIT=2 SAVE_STEPS=200 MAX_PIXELS=1003520 \
bash scripts_run/stage_1.sh
```

jsonl 里的图片是相对路径 `images/...`，训练脚本会 `cd` 到根目录，可直接解析。
