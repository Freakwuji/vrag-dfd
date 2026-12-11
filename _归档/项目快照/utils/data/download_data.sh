#!/usr/bin/env bash
# 云端一键下载全部数据：FF++ 视频 zip + Qwen 模型。
# 全程国内直连（hf-mirror + ModelScope），无需代理。
# 用法：
#   bash utils/data/download_data.sh 3b        # 3B 模型 + FF++ 数据
#   bash utils/data/download_data.sh 7b
#   bash utils/data/download_data.sh both
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
MODELS_DIR=${MODELS_DIR:-/root/autodl-tmp/models}
what=${1:-3b}

echo "==================== [1/2] FF++ 数据 ===================="
python utils/data/download_ffpp.py

echo "==================== [2/2] Qwen 模型 ===================="
mkdir -p "$MODELS_DIR"
pip install -q modelscope
if [[ "$what" == "3b" || "$what" == "both" ]]; then
  modelscope download --model Qwen/Qwen2.5-VL-3B-Instruct \
    --local_dir "$MODELS_DIR/Qwen2.5-VL-3B-Instruct"
fi
if [[ "$what" == "7b" || "$what" == "both" ]]; then
  modelscope download --model Qwen/Qwen2.5-VL-7B-Instruct \
    --local_dir "$MODELS_DIR/Qwen2.5-VL-7B-Instruct"
fi

echo "[OK] 数据就绪：FF++ 在 /root/autodl-tmp/FaceForensics++_C23.zip，模型在 $MODELS_DIR"
