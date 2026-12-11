#!/usr/bin/env bash
# 顺序跑三段训练。
# 用法：
#   bash training/scripts/run_all.sh                 # 全量
#   SMOKE=1 bash training/scripts/run_all.sh         # 冒烟：1 epoch / 20 步 / bs1
#   MODEL=/root/autodl-tmp/models/Qwen2.5-VL-7B-Instruct bash training/scripts/run_all.sh
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)

if [[ "${SMOKE:-0}" == "1" ]]; then
  export EPOCHS=1 MAX_STEPS=20 BS=1 GA=1 NUM_GEN=2
fi

# 续训：RESUME=auto 每个阶段各自找最新 checkpoint；
# 也可用 S1_RESUME / S2_RESUME / S3_RESUME 精确指定某一阶段。
if [[ "${RESUME:-}" == "auto" ]]; then AUTO_RESUME=1; else AUTO_RESUME=${AUTO_RESUME:-0}; fi

echo "==== Stage 1 / 3：视觉对齐 ===="
export DATASET="${S1_DATASET:-datasets/stage1_train.jsonl}"
if [[ "$AUTO_RESUME" == "1" ]]; then export RESUME=auto; else export RESUME="${S1_RESUME:-}"; fi
bash "$HERE/stage_1.sh"

echo "==== Stage 2 / 3：取证 SFT ===="
export DATASET="${S2_DATASET:-datasets/rag_finetune_data.jsonl}"
if [[ "$AUTO_RESUME" == "1" ]]; then export RESUME=auto; else export RESUME="${S2_RESUME:-}"; fi
# 串联 Stage 1 的 LoRA：取最新 checkpoint 作为 --adapters
if [[ -z "${ADAPTER:-}" ]]; then
  LATEST=$(ls -d "$OUT"/stage_1_output/v*/checkpoint-* 2>/dev/null | sort -V | tail -1 || true)
  if [[ -n "$LATEST" ]]; then export ADAPTER="$LATEST"; fi
fi
bash "$HERE/stage_2.sh"

echo "==== Stage 3 / 3：GRPO ===="
export DATASET="${S3_DATASET:-datasets/rag_grpo_data.jsonl}"
if [[ "$AUTO_RESUME" == "1" ]]; then export RESUME=auto; else export RESUME="${S3_RESUME:-}"; fi
if [[ -z "${ADAPTER:-}" ]]; then
  LATEST=$(ls -d "$OUT"/stage_2_output/v*/checkpoint-* 2>/dev/null | sort -V | tail -1 || true)
  if [[ -n "$LATEST" ]]; then export ADAPTER="$LATEST"; fi
fi
bash "$HERE/stage_3.sh"
