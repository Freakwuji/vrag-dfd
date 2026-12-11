#!/usr/bin/env bash
# Stage 1: 视觉对齐（Visual Alignment）。
# 论文：Qwen2.5-VL-7B，8 卡，LoRA r=128/α=256 all-linear，lr 5e-5，5 epoch，
#       freeze_vit=false，freeze_aligner=false，per_device_bs=8，zero2。
# 本脚本：单卡默认，bs/GA/lr 可用环境变量覆盖。
# 用法：bash scripts_run/stage_1.sh
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
MODEL=${MODEL:-/root/autodl-tmp/models/qwen/Qwen2.5-VL-3B-Instruct}
OUT=${OUT:-/root/autodl-tmp/output}
DATASET=${DATASET:-datasets/stage1_train.jsonl}
BS=${BS:-1}
GA=${GA:-8}
EPOCHS=${EPOCHS:-5}
LR=${LR:-5e-5}
MAX_LEN=${MAX_LEN:-2048}
MAX_STEPS=${MAX_STEPS:-0}
FREEZE_VIT=${FREEZE_VIT:-false}
GC=${GC:-true}
RESUME=${RESUME:-}
RESUME_ONLY_MODEL=${RESUME_ONLY_MODEL:-false}
SAVE_STEPS=${SAVE_STEPS:-300}
SAVE_TOTAL_LIMIT=${SAVE_TOTAL_LIMIT:-5}
MAX_PIXELS=${MAX_PIXELS:-1003520}

cd "$DATA"
ARGS=()
if [[ "$MAX_STEPS" != "0" ]]; then ARGS+=(--max_steps "$MAX_STEPS"); fi
if [[ -n "$MAX_PIXELS" ]]; then ARGS+=(--max_pixels "$MAX_PIXELS"); fi
if [[ "$RESUME" == "auto" ]]; then
  RESUME=$(ls -d "$OUT"/stage_1_output/v*/checkpoint-* 2>/dev/null | sort -V | tail -1 || true)
  echo "[resume] auto -> ${RESUME:-无 checkpoint，从头开始}"
fi
if [[ -n "$RESUME" ]]; then
  echo "[resume] 从 $RESUME 续训（resume_only_model=$RESUME_ONLY_MODEL）"
  ARGS+=(--resume_from_checkpoint "$RESUME")
  if [[ "$RESUME_ONLY_MODEL" == "true" ]]; then ARGS+=(--resume_only_model true); fi
fi

swift sft \
  --model "$MODEL" \
  --model_type qwen2_5_vl \
  --template qwen2_5_vl \
  --train_type lora \
  --lora_rank 128 \
  --lora_alpha 256 \
  --target_modules all-linear \
  --dataset "$DATASET" \
  --torch_dtype bfloat16 \
  --num_train_epochs "$EPOCHS" \
  --per_device_train_batch_size "$BS" \
  --gradient_accumulation_steps "$GA" \
  --learning_rate "$LR" \
  --weight_decay 0.01 \
  --warmup_ratio 0.05 \
  --freeze_vit "$FREEZE_VIT" \
  --freeze_aligner false \
  --gradient_checkpointing "$GC" \
  --max_length "$MAX_LEN" \
  --eval_strategy no \
  --save_steps "$SAVE_STEPS" \
  --save_total_limit "$SAVE_TOTAL_LIMIT" \
  --logging_steps 10 \
  --output_dir "$OUT/stage_1_output" \
  --logging_dir "$OUT/stage_1_log" \
  --system scripts_run/prompts_stage1.txt \
  --dataloader_num_workers 4 \
  "${ARGS[@]}"
