#!/usr/bin/env bash
# 把最终 LoRA 合并成完整模型，供 eval.py 的 vLLM 直接加载。
# 用法：
#   ADAPTER=/root/autodl-tmp/output/stage_3_output/v*/checkpoint-* bash training/scripts/merge_final.sh
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
OUT=${OUT:-/root/autodl-tmp/output}
MODEL=${MODEL:-/root/autodl-tmp/models/qwen/Qwen2.5-VL-3B-Instruct}
ADAPTER=${ADAPTER:-}
MERGED=${MERGED:-$OUT/merged_stage3}

if [[ -z "$ADAPTER" ]]; then
  ADAPTER=$(ls -d "$OUT"/stage_3_output/v*/checkpoint-* 2>/dev/null | sort -V | tail -1 || true)
fi
if [[ -z "$ADAPTER" ]]; then
  echo "找不到 Stage 3 checkpoint，请用 ADAPTER=... 指定"
  exit 1
fi

swift export \
  --model "$MODEL" \
  --adapters "$ADAPTER" \
  --merge_lora true \
  --output_dir "$MERGED"

echo "[OK] 合并模型：$MERGED"
