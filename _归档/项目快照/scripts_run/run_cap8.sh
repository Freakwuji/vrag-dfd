#!/usr/bin/env bash
# 用 cap8 子集跑完整三段训练（配合只传 cap8 图片的精简包）。
# 用法：
#   MODEL=/root/autodl-tmp/models/qwen/Qwen2.5-VL-3B-Instruct GC=false \
#     bash training/scripts/run_cap8.sh
#   RESUME=auto ... bash training/scripts/run_cap8.sh   # 断点续训
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)

export S1_DATASET=datasets/stage1_train_cap8.jsonl
export S2_DATASET=datasets/rag_finetune_data_cap8.jsonl
export S3_DATASET=datasets/rag_grpo_data_cap8.jsonl

exec bash "$HERE/run_all.sh"
