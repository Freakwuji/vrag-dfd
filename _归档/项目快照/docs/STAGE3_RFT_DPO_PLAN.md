# Stage3 方案：RFT / DPO 具体施工计划

> 2026-12-10。基于当前结果设计；**不要从失败的 Stage2 v3 出发**。
> 先读 [`CURRENT_ASSETS.md`](CURRENT_ASSETS.md)。

## 0. 当前结论

| 模型 | RAG(Effort) Acc | REAL 召回 | 视频 AUC | 短问答 Acc | 短问答视频 AUC |
|---|---|---|---|---|---|
| Stage2 v2 pilot | 0.796 | 66.3% | 0.974 | 0.860 | 0.973 |
| Stage2 v3 完整版 | **0.665** | **45.4%** | **0.836** | **0.500（全 Real）** | **0.508** |
| RFT（已有） | 0.808 | 75.8% | 0.934 | 0.931 | 0.998 |

**结论**：
- v3 完整版失败，只作负面消融，不作为 Stage3 起点；
- **RFT 以 Stage2 v2 pilot 为起点**；
- DPO 作为对照，也从 Stage2 v2 pilot 出发；
- 如果 RFT/DPO 都不如已有 RFT，保留已有 RFT 作为最终 Stage3。

---

## 1. 开始前：磁盘与模型准备

### 1.1 删除失败的 v3 大文件（腾空间）

当前数据盘只剩约 5GB；v3 已失败，保留评估结果即可。

```bash
rm -rf /root/autodl-tmp/merged_stage2_v3
rm -rf /root/autodl-tmp/output/stage_2_output/v3-20261209-205530/checkpoint-10880
```

> 如果还想保留 v3 checkpoint 作审计，先打包 adapter 再删；不要保留 7GB merged。

### 1.2 下载 Stage2 pilot 合并模型

HF 私有仓库：
`Surko2609/VRAG-DFD-Stage2v2-pilot-3B-merged-20261209`

```bash
export HF_ENDPOINT=https://hf-mirror.com
source /etc/network_turbo 2>/dev/null

python - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="Surko2609/VRAG-DFD-Stage2v2-pilot-3B-merged-20261209",
    local_dir="/root/autodl-tmp/merged_stage2_pilot",
    token="<HF_TOKEN>",
)
PY
```

检查：
```bash
ls /root/autodl-tmp/merged_stage2_pilot
df -h /root/autodl-tmp | tail -1
```

> 如果磁盘不够：先删 v3 的 merged + checkpoint，再下载 pilot（7GB）。

---

## 2. RFT 方案（主方案）

### 2.1 一句话

让 Stage2 pilot 对训练题生成 N=4 条 CoT，只保留「判对 + 格式完整」的，再混入 Stage1 视觉数据和冲突样本做 1 epoch SFT。

### 2.2 生成候选

**输入**：`datasets/rag_finetune_data_cap8_effort_bal.jsonl`（2,558 条，Effort 报告，1:1）
**模型**：`/root/autodl-tmp/merged_stage2_pilot`
**N**：4，T=0.8，top_p=0.95，max_tokens=1024

```bash
cd /root/autodl-tmp/VRAG-DFD-train
source /root/miniconda3/etc/profile.d/conda.sh && conda activate vrag

python paper_repro/eval/best_of_n_eval.py \
  --model_path /root/autodl-tmp/merged_stage2_pilot \
  --input_jsonl datasets/rag_finetune_data_cap8_effort_bal.jsonl \
  --output_jsonl output/rft_v4_candidates.jsonl \
  --n 4 --temperature 0.8 --top_p 0.95 --max_tokens 1024 \
  --system_prompt paper_repro/prompts.txt
```

输出每行：
```json
{"id":..., "label":"FAKE", "verdicts":["FAKE","REAL",...], "completions":["...", ...]}
```

### 2.3 过滤 + 混合数据

新建 `paper_repro/build_rft_v4.py`（或改 `build_rft_data.py`），规则：

1. 对每条 prompt，从 4 条 completion 里挑：
   - 包含完整三段式 + `<verdict>`；
   - `<verdict>` 与真标签一致；
   - 不包含 >20 次 "fake"（LOOP）；
2. 每条 prompt 最多保留 1 条；优先最短或 logprob 最高的；
3. 冲突样本（`rag_correct=false`）单独标记，**重复 ×2**，让模型多学「拒绝错误 RAG」；
4. 混合：
   - 过滤后的 RFT CoT（约 1,500–2,000 条）
   - `datasets/stage1_train_cap8_bal.jsonl`（Stage1 视觉，建议取 3,000–4,000 条，避免过长）
   - `datasets/rag_finetune_data_cap8_effort_bal.jsonl`（Stage2 平衡数据，全量 2,558）
5. 输出：`datasets/rft_v4_sft.jsonl`

**数据量目标**：6,000–8,000 条；1 epoch；不要 10 万级。

**注意**：pilot 偏 FAKE，过滤后可能 FAKE 偏多；按标签配额抽，保证 FAKE:REAL 接近 1:1。

### 2.4 SFT 训练

用现有 `paper_repro/stage2.sh`，把 `MODEL` 指向 pilot merged，`DATASET` 指向新数据：

```bash
cd /root/autodl-tmp/VRAG-DFD-train
source /root/miniconda3/etc/profile.d/conda.sh && conda activate vrag

MODEL=/root/autodl-tmp/merged_stage2_pilot \
DATASET=datasets/rft_v4_sft.jsonl \
OUT=/root/autodl-tmp/output \
EPOCHS=1 \
LR=1e-5 \
BS=1 \
GA=4 \
FREEZE_VIT=true \
GC=true \
SAVE_STEPS=500 \
SAVE_TOTAL_LIMIT=1 \
MAX_PIXELS=1003520 \
bash paper_repro/stage2.sh
```

> `stage2.sh` 会写到 `$OUT/stage_2_output`；从 merged pilot 出发时不要加 `ADAPTER`。

**时间**：6–8k 条、1 epoch，4090 约 2–4 小时。

### 2.5 合并 + 评估

```bash
# 合并最新 checkpoint
ADAPTER=$(ls -d /root/autodl-tmp/output/stage_2_output/v*/checkpoint-* | sort -V | tail -1)
bash paper_repro/merge_final.sh   # 按脚本实际参数传 ADAPTER/OUTPUT

# 或直接 swift export
swift export \
  --model /root/autodl-tmp/merged_stage2_pilot \
  --adapters "$ADAPTER" \
  --merge_lora true \
  --output_dir /root/autodl-tmp/merged_rft_v4
```

评估：
```bash
python paper_repro/eval/eval.py \
  --input_jsonl datasets/test_eval_effort.jsonl \
  --output_jsonl output/eval_rft_v4_effort_raw.jsonl \
  --model_path /root/autodl-tmp/merged_rft_v4 \
  --system_prompt paper_repro/prompts.txt \
  --max_new_tokens 1024 --vllm_batch_size 16 --logprobs_top_k 10

python paper_repro/eval/reparse_rag_text.py \
  output/eval_rft_v4_effort_raw.jsonl output/eval_rft_v4_effort.jsonl

python paper_repro/eval/get_metric.py --results output/eval_rft_v4_effort.jsonl

python paper_repro/eval/eval_stage1.py \
  --model_path /root/autodl-tmp/merged_rft_v4 \
  --input_jsonl datasets/test_eval_stage1.jsonl \
  --output_jsonl output/eval_rft_v4_shortqa.jsonl \
  --system_prompt paper_repro/prompts_stage1.txt \
  --max_new_tokens 16 --batch 16
```

### 2.6 RFT 验收

- RAG Effort Acc ≥ **0.80**；
- REAL 召回 ≥ **75%**；
- 视频 AUC ≥ **0.93**（目标接近/超过已有 RFT 0.934）；
- 短问答 Acc ≥ **0.90**、视频 AUC ≥ **0.98**（不能像 v3 一样坍缩）；
- 冲突样本（RAG 错误）Acc ≥ **0.55**，盲信 RAG 比例 ≤ 45%；
- 480/480 四段式，LOOP 0。

---

## 3. DPO 方案（对照）

### 3.1 一句话

用同一批 RFT 候选，构造「同一张图 + 同一份 RAG 报告」的 chosen/rejected 对：chosen 是判对且格式完整的 CoT，rejected 是判错或盲信错误 RAG 的 CoT；用 DPO 让模型更偏向 chosen。

### 3.2 构造偏好对

新建 `paper_repro/build_dpo_pairs.py`，输入 `output/rft_v4_candidates.jsonl`：

对每条 prompt：
1. 把 4 条 completion 分成：
   - 正确：verdict == label，格式完整，非 LOOP；
   - 错误：verdict != label，格式完整；
2. 如果同时有正确和错误，选：
   - `chosen` = 正确的里最短/最规范的一条；
   - `rejected` = 错误的里最完整的一条（尤其是盲信 RAG 的）；
3. 重点保留 `rag_correct=false` 的冲突样本；
4. 输出 `datasets/dpo_v4_pairs.jsonl`，目标 500–1,500 对。

**ms-swift DPO 格式**（先跑 10 条冒烟确认）：
```json
{
  "messages": [
    {"role": "system", "content": "..."},
    {"role": "user", "content": "<image> ... RAG 报告 ..."}
  ],
  "images": ["..."],
  "chosen": {"role": "assistant", "content": "<三段式...><verdict>Fake</verdict>"},
  "rejected": {"role": "assistant", "content": "<三段式...><verdict>Real</verdict>"}
}
```

> 如果 ms-swift 3.9 的 DPO 需要 `prompt/chosen/rejected` 而不是 `messages`，按 `swift rlhf --help` 和官方示例改；先用 10 条确认字段。

### 3.3 DPO 训练

```bash
cd /root/autodl-tmp/VRAG-DFD-train
source /root/miniconda3/etc/profile.d/conda.sh && conda activate vrag

swift rlhf \
  --rlhf_type dpo \
  --model /root/autodl-tmp/merged_stage2_pilot \
  --train_type lora \
  --lora_rank 128 \
  --lora_alpha 256 \
  --target_modules all-linear \
  --dataset datasets/dpo_v4_pairs.jsonl \
  --torch_dtype bfloat16 \
  --num_train_epochs 1 \
  --per_device_train_batch_size 1 \
  --gradient_accumulation_steps 4 \
  --learning_rate 5e-7 \
  --beta 0.1 \
  --freeze_vit true \
  --gradient_checkpointing true \
  --max_length 4096 \
  --max_pixels 1003520 \
  --save_steps 200 \
  --save_total_limit 1 \
  --output_dir /root/autodl-tmp/output/stage3_dpo_v4_output \
  --system paper_repro/prompts.txt
```

**注意**：
- 参考模型（reference）必须固定为 Stage2 pilot；如果 `swift rlhf` 默认用 base，需加 `--ref_model`/`--ref_adapters`（按 3.9 帮助确认），否则 beta 语义不对；
- 先 10 条数据冒烟，确认字段和显存；
- 1 epoch，不要多轮。

**时间**：500–1,500 对，4090 约 3–5 小时。

### 3.4 DPO 验收

- RAG Effort Acc ≥ **0.80**；
- 冲突样本 Acc ≥ **0.55**，盲信 RAG 比例 ≤ 45%；
- 短问答不坍缩：Acc ≥ **0.85**，视频 AUC ≥ **0.95**；
- 与 RFT 比：如果 DPO 只在冲突样本更好、整体略低，可作为「冲突拒绝」消融，不一定要替换 RFT。

---

## 4. 两个方案怎么选

| 维度 | RFT | DPO |
|---|---|---|
| 数据 | 正确 CoT 做 SFT | chosen/rejected 对 |
| 训练信号 | 只学“对的” | 同时远离“错的” |
| 已有证据 | 已验证 0.808/0.934 | 未跑过 |
| 风险 | 只学正确样本，可能仍偏 FAKE | 对构造质量敏感；参考模型/β 要调 |
| 建议 | **先跑，主方案** | RFT 不够好再跑，作对照 |

**执行顺序**：
1. 跑 RFT v4；
2. 评估；如果达到验收，直接作为最终 Stage3；
3. 如果 RFT 仍偏 FAKE / 冲突差，再跑 DPO v4；
4. 两者都失败 → 保留已有 RFT（0.808/0.934）作为最终 Stage3，v4 作负面消融。

---

## 5. 评估与对比表

统一用：
- `datasets/test_eval_effort.jsonl`（480，Effort 报告）；
- 严格 `<verdict>` 解析；
- 原始 logprob 算帧 AUC；
- 短问答 `datasets/test_eval_stage1.jsonl`；
- 冲突子集：`rag_correct=false`，看 Acc 和「盲信 RAG 比例」。

结果表至少包含：

| 模型 | RAG Acc | FAKE | REAL | 帧 AUC | 视频 AUC | 短问答 Acc | 短问答 AUC | 冲突 Acc |
|---|---|---|---|---|---|---|---|---|
| Stage2 pilot | 0.796 | 92.9% | 66.3% | 0.839 | 0.974 | 0.860 | 0.973 | 0.456 |
| Stage2 v3 | 0.665 | 87.5% | 45.4% | 0.672 | 0.836 | 0.500 | 0.508 | — |
| RFT 已有 | 0.808 | 85.8% | 75.8% | 0.808 | 0.934 | 0.931 | 0.998 | — |
| RFT v4 | ? | ? | ? | ? | ? | ? | ? | ? |
| DPO v4 | ? | ? | ? | ? | ? | ? | ? | ? |

> 帧 AUC 用 raw y_pred（logprob）算；不要用 reparse 后的 0/1 硬标签算帧 AUC。

---

## 6. 时间与磁盘

| 阶段 | 时间 | 磁盘 |
|---|---|---|
| 删 v3 + 下载 pilot | 20–40 min | 需要 ~7GB |
| RFT 生成 N=4（2,558 题） | 1–2h | 候选 ~100MB |
| RFT 数据构建 | 10 min | 50MB |
| RFT SFT 1 epoch | 2–4h | checkpoint 3.7GB |
| RFT 合并 + 评估 | 1h | merged 7GB |
| DPO 数据 + 训练 | 3–5h | checkpoint 3.7GB |

**磁盘策略**：
- 先删 v3 merged + checkpoint（约 10.8GB）；
- RFT 评估完，删 RFT checkpoint，只留 merged；
- 跑 DPO 前，删 RFT merged（若已评估完），腾 7GB；
- 不要同时保留 v3、RFT、DPO 三份 7GB merged。

---

## 7. 风险与止损

| 风险 | 处理 |
|---|---|
| pilot 偏 FAKE，RFT 过滤后仍偏 FAKE | 按标签配额抽；冲突样本 ×2；加 Stage1 视觉数据 |
| RFT 生成 pass@4 太低 | 先看 `best_of_n_eval` 的 pass@N；低于 0.6 就换 Stage1 起点或降低过滤门槛 |
| DPO 字段/参考模型不对 | 先 10 条冒烟；确认 `swift rlhf --help` 的 `ref_model`/`beta` |
| 短问答再次坍缩 | 强制混入 Stage1 视觉数据；验收卡 ≥0.90 |
| 磁盘不够 | 按第 6 节顺序删旧 merged/checkpoint |
| 都不如已有 RFT | 保留已有 RFT，v4 写负面消融，不硬上 |

---

## 8. 最终交付

- `datasets/rft_v4_sft.jsonl`
- `datasets/dpo_v4_pairs.jsonl`
- RFT/DPO LoRA + merged 模型
- 评估 JSONL + metrics
- `docs/STAGE3_RFT_DPO_REPORT.md`（结果、对比、结论）
