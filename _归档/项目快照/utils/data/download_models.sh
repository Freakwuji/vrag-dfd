#!/usr/bin/env bash
# Qwen2.5-VL 权重下载（ModelScope 国内直连，无需代理）。
# 用法：
#   bash utils/data/download_models.sh 3b
#   bash utils/data/download_models.sh 7b
#   bash utils/data/download_models.sh both
set -euo pipefail

MODELS_DIR=${MODELS_DIR:-/root/autodl-tmp/models}
mkdir -p "$MODELS_DIR"
pip install -q modelscope

what=${1:-3b}
if [[ "$what" == "3b" || "$what" == "both" ]]; then
  modelscope download --model Qwen/Qwen2.5-VL-3B-Instruct \
    --local_dir "$MODELS_DIR/Qwen2.5-VL-3B-Instruct"
fi
if [[ "$what" == "7b" || "$what" == "both" ]]; then
  modelscope download --model Qwen/Qwen2.5-VL-7B-Instruct \
    --local_dir "$MODELS_DIR/Qwen2.5-VL-7B-Instruct"
fi
echo "[OK] 模型目录：$MODELS_DIR"
