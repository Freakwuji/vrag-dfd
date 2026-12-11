#!/usr/bin/env bash
# ⚠️ DEPRECATED：Stage3 GRPO 已弃用（单卡 NUM_GEN=2 时 74% group 奖励零方差，无学习信号）。
#    Stage3 改用 RFT 或 DPO，见 docs/REPRO_PLAN.md「Stage-3 替代方案」。
#    本脚本仅保留作历史记录，不建议再运行。
#
# Stage 3: 批判性强化学习（GRPO）。
# 论文：4 卡 + vLLM server，lr 1e-6，2 epoch，num_generations=4，T=1.0，
#       reward = final_meta_reward(1.0) + multi_format(0.25)，beta=0.001。
# 本脚本：单卡 colocate vLLM（--vllm_mode colocate）。
# 24GB 显存建议 NUM_GEN=2、VLLM_MEM=0.35；48GB 可用 NUM_GEN=4、VLLM_MEM=0.45。
# 用法：bash scripts_run/stage_3.sh
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
MODEL=${MODEL:-/root/autodl-tmp/models/qwen/Qwen2.5-VL-3B-Instruct}
OUT=${OUT:-/root/autodl-tmp/output}
DATASET=${DATASET:-datasets/rag_grpo_data.jsonl}
ADAPTER=${ADAPTER:-}
BS=${BS:-1}
GA=${GA:-1}
EPOCHS=${EPOCHS:-2}
NUM_GEN=${NUM_GEN:-2}
VLLM_MEM=${VLLM_MEM:-0.35}
VLLM_MAX_LEN=${VLLM_MAX_LEN:-4096}
MAX_STEPS=${MAX_STEPS:-0}
GC=${GC:-true}
FREEZE_VIT=${FREEZE_VIT:-true}
ATTN_IMPL=${ATTN_IMPL:-flash_attn}
RESUME=${RESUME:-}
RESUME_ONLY_MODEL=${RESUME_ONLY_MODEL:-false}
SAVE_STEPS=${SAVE_STEPS:-281}
SAVE_TOTAL_LIMIT=${SAVE_TOTAL_LIMIT:-10}
MAX_PIXELS=${MAX_PIXELS:-1003520}
REWARD_FUNCS=${REWARD_FUNCS:-final_meta_reward multi_format}
REWARD_WEIGHTS=${REWARD_WEIGHTS:-1.0 0.25}
TEMPERATURE=${TEMPERATURE:-1.0}
BETA=${BETA:-0.001}
MAX_COMPLETION=${MAX_COMPLETION:-1024}
VLLM_ENFORCE_EAGER=${VLLM_ENFORCE_EAGER:-false}
VLLM_MAX_SEQS=${VLLM_MAX_SEQS:-256}

cd "$DATA"
ARGS=()
if [[ "$MAX_STEPS" != "0" ]]; then ARGS+=(--max_steps "$MAX_STEPS"); fi
if [[ -n "$MAX_PIXELS" ]]; then ARGS+=(--max_pixels "$MAX_PIXELS"); fi
if [[ "$RESUME" == "auto" ]]; then
  RESUME=$(ls -d "$OUT"/stage_3_output/v*/checkpoint-* 2>/dev/null | sort -V | tail -1 || true)
  echo "[resume] auto -> ${RESUME:-无 checkpoint，从头开始}"
fi
if [[ -n "$RESUME" ]]; then
  # 同一阶段续训：checkpoint 已含 Stage2 的 LoRA，不再叠加 --adapters
  echo "[resume] 从 $RESUME 续训（resume_only_model=$RESUME_ONLY_MODEL）"
  ARGS+=(--resume_from_checkpoint "$RESUME")
  if [[ "$RESUME_ONLY_MODEL" == "true" ]]; then ARGS+=(--resume_only_model true); fi
elif [[ -n "$ADAPTER" ]]; then
  ARGS+=(--adapters "$ADAPTER")
fi

swift rlhf \
  --rlhf_type grpo \
  --model "$MODEL" \
  --model_type qwen2_5_vl \
  --train_type lora \
  --lora_rank 128 \
  --lora_alpha 256 \
  --external_plugins scripts_run/plugin.py \
  --reward_funcs $REWARD_FUNCS \
  --reward_weights $REWARD_WEIGHTS \
  --dataset "$DATASET" \
  --torch_dtype bfloat16 \
  --num_train_epochs "$EPOCHS" \
  --per_device_train_batch_size "$BS" \
  --gradient_accumulation_steps "$GA" \
  --learning_rate 1e-6 \
  --weight_decay 0.01 \
  --warmup_ratio 0.05 \
  --freeze_vit "$FREEZE_VIT" \
  --freeze_aligner false \
  --gradient_checkpointing "$GC" \
  --use_vllm true \
  --vllm_mode colocate \
  --vllm_gpu_memory_utilization "$VLLM_MEM" \
  --vllm_max_model_len "$VLLM_MAX_LEN" \
  --vllm_enforce_eager "$VLLM_ENFORCE_EAGER" \
  --vllm_max_num_seqs "$VLLM_MAX_SEQS" \
  --vllm_max_lora_rank 128 \
  --num_generations "$NUM_GEN" \
  --temperature "$TEMPERATURE" \
  --max_completion_length "$MAX_COMPLETION" \
  --attn_impl "$ATTN_IMPL" \
  --beta "$BETA" \
  --num_iterations 1 \
  --log_completions true \
  --eval_strategy no \
  --save_steps "$SAVE_STEPS" \
  --save_total_limit "$SAVE_TOTAL_LIMIT" \
  --logging_steps 10 \
  --output_dir "$OUT/stage_3_output" \
  --logging_dir "$OUT/stage_3_log" \
  --system scripts_run/prompts.txt \
  --dataloader_num_workers 4 \
  --report_to none \
  "${ARGS[@]}"
