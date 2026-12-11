#!/usr/bin/env bash
# 零样本评估一键脚本（在 AutoDL 网页终端 / SSH 中运行）。
#
# 前置：已把 upload_small.zip 上传到 /root/autodl-tmp/ 并解压到 VRAG-DFD-train。
# 用法（建议用 tmux 跑，避免网页断开中断）：
#   cd /root/autodl-tmp/VRAG-DFD-train
#   bash scripts_run/cloud_run_eval.sh
#
# 可选环境变量：
#   MODEL_TYPE=3b|7b        # 默认 3b
#   RETRIEVAL=...           # 默认 effort 检索结果
#   STYLE=rag|norag         # 默认 rag
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
MODEL_TYPE=${MODEL_TYPE:-3b}
RETRIEVAL=${RETRIEVAL:-deepfake_RAG/results/effort_k5.json}
STYLE=${STYLE:-rag}
OUT=/root/autodl-tmp/output

cd "$DATA"

echo "==================== [1/5] 安装环境 ===================="
bash scripts_run/setup_autodl.sh

echo "==================== [2/5] 下载 FF++ 数据 + 模型 ===================="
bash utils/data/download_data.sh "$MODEL_TYPE"

echo "==================== [3/5] 抽 480 张测试帧 ===================="
TRAIN_ROOT=$PWD FFPP_ZIP=/root/autodl-tmp/FaceForensics++_C23.zip \
  python utils/data/prepare_data.py test 8

echo "==================== [4/5] 零样本评估（$MODEL_TYPE, style=$STYLE） ===================="
MODEL=/root/autodl-tmp/models/Qwen2.5-VL-${MODEL_TYPE}-Instruct
RESULT=$OUT/eval_zeroshot_${MODEL_TYPE}_${STYLE}.jsonl
bash scripts_run/eval_single.sh

echo "==================== [5/5] 完成 ===================="
echo "结果文件: $RESULT"
echo "评估命令（复用）:"
echo "  MODEL=$MODEL RETRIEVAL=$RETRIEVAL RESULT=$RESULT bash scripts_run/eval_single.sh"
