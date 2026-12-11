#!/usr/bin/env bash
# 把每个阶段最新的 LoRA checkpoint 合并成独立完整模型，便于消融对比。
#
# ms-swift 训练结束不会额外保存 final 模型，阶段结果就是最后一个 checkpoint。
# 本脚本把 stage1/2/3 各自最后一个 checkpoint 合并到：
#   $OUT/artifacts/stage1   = Stage1 单独
#   $OUT/artifacts/stage2   = Stage1+Stage2（若用 --adapters 串联）
#   $OUT/artifacts/stage3   = Stage1+Stage2+Stage3
#
# 用法：
#   bash training/scripts/finalize_stages.sh              # 全部
#   STAGES="1" bash training/scripts/finalize_stages.sh   # 只固化 Stage1
#   STAGES="2 3" ...
set -euo pipefail

DATA=${DATA:-/root/autodl-tmp/VRAG-DFD-train}
OUT=${OUT:-/root/autodl-tmp/output}
MODEL=${MODEL:-/root/autodl-tmp/models/qwen/Qwen2.5-VL-3B-Instruct}
STAGES=${STAGES:-1 2 3}

mkdir -p "$OUT/artifacts"
for s in $STAGES; do
  CKPT=$(ls -d "$OUT"/stage_${s}_output/v*/checkpoint-* 2>/dev/null | sort -V | tail -1 || true)
  if [[ -z "$CKPT" ]]; then
    echo "[skip] stage$s：没有找到 checkpoint"
    continue
  fi
  DEST="$OUT/artifacts/stage${s}"
  echo "[finalize] stage$s: $CKPT -> $DEST"
  swift export \
    --model "$MODEL" \
    --adapters "$CKPT" \
    --merge_lora true \
    --output_dir "$DEST"
done
echo "[OK] 合并模型在 $OUT/artifacts/"
