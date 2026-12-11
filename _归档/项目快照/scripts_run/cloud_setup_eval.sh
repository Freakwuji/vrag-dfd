#!/usr/bin/env bash
# 云端干净环境（NVIDIA）：conda py3.10 + torch 2.7.1 + vLLM 0.10.1.1。
# 系统自带的 MUSA torch 会被忽略（新建独立 conda env）。
set -euo pipefail

source /root/miniconda3/etc/profile.d/conda.sh
unset MUSA_HOME || true
export PATH=/root/miniconda3/bin:$PATH

DATA=/root/autodl-tmp/VRAG-DFD-train
cd /root/autodl-tmp
unzip -oq upload_small.zip -d "$DATA"

if ! conda env list | grep -qE '^vrag\s'; then
  conda create -n vrag python=3.10 -y
fi
conda activate vrag

pip install --upgrade pip -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install torch==2.7.1 torchvision==0.22.1 -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install vllm==0.10.1.1 transformers==4.56.2 tokenizers==0.22.1 \
  qwen-vl-utils==0.0.11 scikit-learn==1.7.2 pillow accelerate \
  -i https://pypi.tuna.tsinghua.edu.cn/simple

python -c "import torch, transformers; print('torch', torch.__version__, torch.cuda.is_available()); print('tf', transformers.__version__)"
python -c "import vllm; print('vllm', vllm.__version__)"
echo SETUP_DONE
