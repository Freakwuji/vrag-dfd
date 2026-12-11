#!/usr/bin/env bash
# 环境准备：学术加速 + 国内镜像 + 装依赖 + 预下载 CLIP 权重
set -euo pipefail

# AutoDL 学术加速（非 AutoDL 平台会静默跳过）
source /etc/network_turbo >/dev/null 2>&1 || true

# HuggingFace 走国内镜像；缓存放数据盘，避免塞满系统盘
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HOME="${HF_HOME:-/root/autodl-tmp/hf_cache}"
mkdir -p "$HF_HOME"

echo "[setup] 安装依赖 ..."
pip install --upgrade pip
pip install -r requirements.txt

echo "[setup] 预下载 CLIP 权重（首次较慢，之后训练不再联网）..."
python - <<'PY'
from transformers import CLIPModel
CLIPModel.from_pretrained("openai/clip-vit-large-patch14")
print("[setup] CLIP 权重就绪")
PY

echo "[setup] 全部就绪。"
