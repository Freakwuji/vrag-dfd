#!/usr/bin/env bash
# 单卡评估：检索结果 -> eval jsonl -> vLLM 推理 -> AUC/Acc。
# 前置：已用 utils/data/prepare_data.py test 抽出测试帧；
#       MODEL 指向合并了 LoRA 的完整模型目录（见 merge_final.sh）。
# 用法：
#   MODEL=/root/autodl-tmp/output/merged_stage3 bash scripts_run/eval_single.sh
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
OUT=${OUT:-/root/autodl-tmp/output}
MODEL=${MODEL:-$OUT/merged_stage3}
RETRIEVAL=${RETRIEVAL:-deepfake_RAG/results/effort_k5.json}
EVAL_JSONL=${EVAL_JSONL:-datasets/test_eval.jsonl}
RESULT=${RESULT:-$OUT/test_predictions.jsonl}
BATCH=${BATCH:-4}
STYLE=${STYLE:-rag}
SYSTEM_PROMPT=${SYSTEM_PROMPT:-}

cd "$DATA"
echo "==== [1/3] 生成 eval 数据（style=$STYLE） ===="
python utils/process.py --input "$RETRIEVAL" --output "$EVAL_JSONL" --style "$STYLE"

ARGS=()
if [[ -n "$SYSTEM_PROMPT" ]]; then ARGS+=(--system_prompt "$SYSTEM_PROMPT"); fi

echo "==== [2/3] vLLM 推理 ===="
python scripts_run/eval.py \
  --model_path "$MODEL" \
  --input_jsonl "$EVAL_JSONL" \
  --output_jsonl "$RESULT" \
  --vllm_batch_size "$BATCH" \
  --max_new_tokens 1024 \
  --logprobs_top_k 10 \
  "${ARGS[@]}"

echo "==== [3/3] 指标 ===="
python utils/get_metric.py --results "$RESULT"
