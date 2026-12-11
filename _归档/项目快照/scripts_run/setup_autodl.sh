#!/usr/bin/env bash
# AutoDL 单卡环境准备。
# 建议镜像：pytorch:2.7.1-py310-cuda12.1；数据盘挂载在 /root/autodl-tmp。
# 用法：bash scripts_run/setup_autodl.sh
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
cd "$DATA"

echo "==================== [1/3] 安装 ms-swift 3.9.0 ===================="
pip install --upgrade pip
pip install "ms-swift==3.9.0"

echo "==================== [2/3] 安装论文 pinned 依赖 ===================="
echo "[note] 镜像自带的 torch 2.8.x 会被降级到论文锁定的 2.7.1（vllm 0.10.1.1 要求），属于预期行为。"
pip install -r scripts_run/requirements-train.txt

echo "==================== [3/3] 校验 ===================="
swift --help >/dev/null
python - <<'PY'
import torch, transformers, trl, peft
print("torch       ", torch.__version__, "| cuda:", torch.cuda.is_available())
print("transformers", transformers.__version__)
print("trl         ", trl.__version__)
print("peft        ", peft.__version__)
try:
    import vllm
    print("vllm        ", vllm.__version__)
except Exception as e:
    print("vllm import failed:", e)
PY
echo "[OK] 环境就绪。"
