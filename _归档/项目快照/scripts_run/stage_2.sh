#!/usr/bin/env bash
# Stage 2: 取证 SFT（Forensic SFT）。
# 论文：在 Stage 1 权重上继续 LoRA，lr 3e-5，5 epoch，freeze_vit=true，grad_accum=2。
# 注意：Stage 1 产出的 LoRA 权重在 $OUT/stage_1_output。需把 MODEL 指向
#       stage1 的 checkpoint（或后续用 merge_lora）。这里默认直接用基座，
#       真正串联时请设置：
#       MODEL=/root/autodl-tmp/models/qwen/Qwen2.5-VL-3B-Instruct \
#       ADAPTER=$OUT/stage_1_output/vx-xxx/checkpoint-xxx
#       然后加 --adapters "$ADAPTER"（见 README）。
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
MODEL=${MODEL:-/root/autodl-tmp/models/qwen/Qwen2.5-VL-3B-Instruct}
OUT=${OUT:-/root/autodl-tmp/output}
DATASET=${DATASET:-datasets/rag_finetune_data.jsonl}
ADAPTER=${ADAPTER:-}
BS=${BS:-1}
GA=${GA:-2}
EPOCHS=${EPOCHS:-5}
LR=${LR:-3e-5}
MAX_LEN=${MAX_LEN:-4096}
MAX_STEPS=${MAX_STEPS:-0}
GC=${GC:-true}
RESUME=${RESUME:-}
RESUME_ONLY_MODEL=${RESUME_ONLY_MODEL:-false}
SAVE_STEPS=${SAVE_STEPS:-70}
SAVE_TOTAL_LIMIT=${SAVE_TOTAL_LIMIT:-5}
MAX_PIXELS=${MAX_PIXELS:-1003520}
# 用 `-` 而非 `:-`，允许显式传空串来禁用 --system（改用逐样本 system message）
SYSTEM_PROMPT=${SYSTEM_PROMPT-scripts_run/prompts.txt}

cd "$DATA"
ARGS=()
if [[ "$MAX_STEPS" != "0" ]]; then ARGS+=(--max_steps "$MAX_STEPS"); fi
if [[ -n "$MAX_PIXELS" ]]; then ARGS+=(--max_pixels "$MAX_PIXELS"); fi
if [[ -n "$SYSTEM_PROMPT" ]]; then ARGS+=(--system "$SYSTEM_PROMPT"); fi
if [[ "$RESUME" == "auto" ]]; then
  RESUME=$(ls -d "$OUT"/stage_2_output/v*/checkpoint-* 2>/dev/null | sort -V | tail -1 || true)
  echo "[resume] auto -> ${RESUME:-无 checkpoint，从头开始}"
fi
if [[ -n "$RESUME" ]]; then
  # 同一阶段续训：checkpoint 已含 Stage1 的 LoRA，不再叠加 --adapters
  echo "[resume] 从 $RESUME 续训（resume_only_model=$RESUME_ONLY_MODEL）"
  ARGS+=(--resume_from_checkpoint "$RESUME")
  if [[ "$RESUME_ONLY_MODEL" == "true" ]]; then ARGS+=(--resume_only_model true); fi
elif [[ -n "$ADAPTER" ]]; then
  ARGS+=(--adapters "$ADAPTER")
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
  --freeze_vit true \
  --freeze_aligner false \
  --gradient_checkpointing "$GC" \
  --max_length "$MAX_LEN" \
  --eval_strategy no \
  --save_steps "$SAVE_STEPS" \
  --save_total_limit "$SAVE_TOTAL_LIMIT" \
  --logging_steps 10 \
  --output_dir "$OUT/stage_2_output" \
  --logging_dir "$OUT/stage_2_log" \
  --dataloader_num_workers 4 \
  "${ARGS[@]}"
