#!/usr/bin/env bash
# 在云端等待 Stage2 v3 训练结束后，自动合并 + Effort RAG 评估 + 短问答评估。
# 用法（云端）：
#   TRAIN_PID=729729 bash eval_stage2_v3_when_done.sh
set -euo pipefail

source /root/miniconda3/etc/profile.d/conda.sh
conda activate vrag
cd /root/autodl-tmp/VRAG-DFD-train

TRAIN_PID=${TRAIN_PID:-729729}
OUT=/root/autodl-tmp/output/stage_2_output/v3-20261209-205530
MERGED=/root/autodl-tmp/merged_stage2_v3
MARK=/root/autodl-tmp/STAGE2_V3_EVAL_DONE

rm -f "$MARK"
echo "[watch] start $(date)"
echo "[watch] waiting for PID $TRAIN_PID"

while kill -0 "$TRAIN_PID" 2>/dev/null; do
  sleep 60
done

echo "[watch] training process ended $(date)"

if ! grep -q '10880/10880' "$OUT/logging.jsonl"; then
  echo "[watch] training did not reach 10880/10880; skip eval"
  exit 2
fi

CKPT=$(ls -d "$OUT"/checkpoint-* 2>/dev/null | sort -V | tail -1)
echo "[watch] latest checkpoint: $CKPT"

# 只保留最终 checkpoint，腾出合并空间
for c in "$OUT"/checkpoint-*; do
  if [ "$c" != "$CKPT" ]; then
    rm -rf "$c"
  fi
done

df -h /root/autodl-tmp | tail -1

echo "[watch] merging -> $MERGED $(date)"
rm -rf "$MERGED"
swift export \
  --model /root/autodl-tmp/models/Qwen2.5-VL-3B-Instruct \
  --adapters "$CKPT" \
  --merge_lora true \
  --output_dir "$MERGED"

echo "[watch] merge done $(date)"

echo "[watch] RAG Effort eval $(date)"
python paper_repro/eval/eval.py \
  --input_jsonl datasets/test_eval_effort.jsonl \
  --output_jsonl output/stage2_v3_effort_raw.jsonl \
  --model_path "$MERGED" \
  --system_prompt paper_repro/prompts.txt \
  --max_new_tokens 1024 \
  --vllm_batch_size 16 \
  --logprobs_top_k 10

python paper_repro/eval/reparse_rag_text.py \
  output/stage2_v3_effort_raw.jsonl \
  output/stage2_v3_effort.jsonl

python paper_repro/eval/get_metric.py \
  --results output/stage2_v3_effort.jsonl \
  > output/stage2_v3_effort_metrics.txt 2>&1

echo "[watch] RAG eval done $(date)"

echo "[watch] short QA eval $(date)"
python paper_repro/eval/eval_stage1.py \
  --model_path "$MERGED" \
  --input_jsonl datasets/test_eval_stage1.jsonl \
  --output_jsonl output/stage2_v3_shortqa.jsonl \
  --system_prompt paper_repro/prompts_stage1.txt \
  --max_new_tokens 16 \
  --batch 16

python paper_repro/eval/get_metric.py \
  --results output/stage2_v3_shortqa.jsonl \
  > output/stage2_v3_shortqa_metrics.txt 2>&1

echo "[watch] short QA done $(date)"
touch "$MARK"
echo "[watch] ALL DONE $(date)"
