#!/usr/bin/env bash
# 一键入口：环境准备 + SVD 训练 + 云端建库 + 输出要下载的文件位置
# 用法：bash run.sh
# 可改环境变量：EPOCHS / BATCH_SIZE（如 EPOCHS=3 bash run.sh）
set -euo pipefail
cd "$(dirname "$0")"

echo "==================== [1/4] 环境准备 ===================="
bash setup.sh

export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HOME="${HF_HOME:-/root/autodl-tmp/hf_cache}"

echo ""
echo "==================== [2/4] SVD 训练 ===================="
python train_effort.py \
  --device cuda \
  --epochs "${EPOCHS:-10}" \
  --batch_size "${BATCH_SIZE:-32}" \
  --num_workers 8

echo ""
echo "==================== [3/4] 云端建库（FAISS） ===================="
python build_db.py --device cuda --batch_size "${BATCH_SIZE:-32}"

echo ""
echo "==================== [4/4] 完成 ===================="
echo "需下载回本机的两个产物："
echo "  1) 权重  ckpt_best.pth            -> 本机 models/clip/ckpt_best.pth"
echo "  2) 库    deepfake_rag_database/   -> 本机 knowledge_base/ffpp_effort/"
echo ""
ls -la ../models/clip/ckpt_best.pth
ls -la ../knowledge_base/ffpp_effort/
echo ""
echo "下载完成后可删除云端 zip 与解压目录，释放空间："
echo "  rm -f /root/autodl-tmp/svd_train_autodl.zip && rm -rf /root/autodl-tmp/svd_train_autodl"
