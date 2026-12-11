# VRAG-DFD 论文三段训练复现包

对应原仓库 `D:/VRAG-DFD` 的 Phase 2（MLLM Training & Evaluation）：
**Stage 1 视觉对齐 → Stage 2 取证 SFT → Stage 3 RFT/DPO**（论文用 GRPO，本复现已弃用）。
训练框架为 ms-swift 3.9.0，基座 Qwen2.5-VL（论文 7B，本包兼容 3B）。

## 目录导航

```
scripts_run/
├── README.md          # 本文件
├── scripts/           # stage1/2/3、run_all、run_cap8、finalize、merge
├── prompts/           # prompts.txt / prompts_stage1.txt / prompts_norag.txt
├── setup/             # setup_autodl.sh、requirements-train.txt
└── plugin.py          # ms-swift GRPO reward 插件（历史）
```

---

## 1. 三段训练的超参（来自原仓库脚本）

| 阶段 | 数据 | 样本 | LoRA | lr | epoch | 其他 |
|---|---|---|---|---|---|---|
| Stage 1 视觉对齐 | `stage1_train.jsonl` | 85,131（剔测试源后） | r=128, α=256, all-linear | 5e-5 | 5 | freeze_vit=false, max_len=2048 |
| Stage 2 取证 SFT | `rag_finetune_data.jsonl` | 8,772 | 同上 | 3e-5 | 5 | freeze_vit=true, grad_accum=2 |
| Stage 3（论文 GRPO；本复现不用） | `rag_grpo_data.jsonl` | 8,783 | 同上 | 1e-6 | 2 | num_generations=4, T=1.0, beta=0.001 |

> 注：上表 Stage 3 是论文的 GRPO 配置；本复现因单卡 `NUM_GEN=2` 出现 74% group 奖励零方差，Stage 3 改为 **RFT/DPO**，详见 `docs/REPRO_PLAN.md`。
> Stage 3 奖励：`final_meta_reward`（权重 1.0）+ `multi_format`（权重 0.25）。

---

## 2. 本机已完成的准备

- 从 `FaceForensics++_C23.zip` 抽出训练集真正引用的 **88,749 帧 / 2,866 个视频**，放到
  `F:/VRAG-DFD-train/images/`（原分辨率 PNG，约 47.7GB）。
- 三份训练 jsonl 已**剔除 20 个测试源**（防泄漏），图片改为相对路径 `images/...`，放在
  `F:/VRAG-DFD-train/datasets/`。
- 完整 manifest 在 `datasets/_manifest.json`，可续跑。
- 已抽 **480 张测试帧**（`datasets/_test_manifest.json`）。
- 已生成 cap8 / cap4 子集（`datasets/*_cap8.jsonl`、`*_cap4.jsonl`），5 类均衡。
- 已打包 `upload_small.zip`（datasets + 代码，约 23MB），供 AutoDL 上传。

> 泄漏说明：原仓库训练数据里混入了全部测试源（stage1 100%），直接训练再在
> `data/test.json` 上评估会虚高。本包已按「源视频」整源剔除，训练/测试零源重叠。

---

## 3. 上传到 AutoDL

## 数据获取（推荐：全部云端下载，只传一个小包）

**唯一需要上传的**：`upload_small.zip`（24MB，含脚本 + 训练 jsonl + 检索结果 + test.json）。
FF++ 数据与模型全部在云端下载（国内直连，无需代理）：

```bash
cd /root/autodl-tmp
unzip -q upload_small.zip -d VRAG-DFD-train
cd VRAG-DFD-train

# 下载 FF++ 视频 zip（hf-mirror 多线程，17.8GB）+ Qwen 模型（ModelScope）
bash utils/data/download_data.sh 3b      # 或 7b / both
```

然后抽帧（数据盘建议 ≥100GB；只有 50GB 时用 `cap8` 模式）：

```bash
FFZIP=/root/autodl-tmp/FaceForensics++_C23.zip

# 全量：88,749 训练帧 + 480 测试帧，约 47.7GB
TRAIN_ROOT=$PWD FFPP_ZIP=$FFZIP python utils/data/prepare_data.py extract 8
TRAIN_ROOT=$PWD FFPP_ZIP=$FFZIP python utils/data/prepare_data.py test 8

# 或只抽 cap8：33,145 帧（含 480 测试帧），约 18GB，50GB 小盘够用
TRAIN_ROOT=$PWD FFPP_ZIP=$FFZIP python utils/data/prepare_data.py cap8 8
```

其他备选：
- **只做零样本评估**：`FFZIP` 下载后只跑 `prepare_data.py test 8`（抽 480 张测试帧）。
- **传已抽好的图片**：`upload_eval_only.zip`（326MB）或整体传 `images/`，云端不抽帧。

建议：跑全量/7B 时数据盘 **≥100GB**；只有 50GB 时用 `cap8` 模式 + 3B，并设
`SAVE_TOTAL_LIMIT=2`。

---

## 4. 云端环境

建议镜像：`PyTorch 2.8.0 + Python 3.10/3.12 + CUDA 12.x`（setup 会降级到 torch 2.7.1）。

```bash
cd /root/autodl-tmp/VRAG-DFD-train
bash scripts_run/setup_autodl.sh          # 装 ms-swift 3.9.0 + pinned 依赖
```

---

## 5. 训练

```bash
cd /root/autodl-tmp/VRAG-DFD-train

# 冒烟：1 epoch / 20 步，确认数据路径与显存
SMOKE=1 bash scripts_run/run_all.sh

# 全量（3B 单卡 24GB 默认：bs1 / GA8 / NUM_GEN2 / vLLM 0.35）
bash scripts_run/run_all.sh
```

显存预设：

| 显存 | 模型 | Stage1/2 | Stage3 |
|---|---|---|---|
| 24GB | 3B | BS=1, GA=8, grad_ckpt | NUM_GEN=2, VLLM_MEM=0.35 |
| 48GB | 3B | BS=2, GA=4 | NUM_GEN=4, VLLM_MEM=0.45 |
| 48GB | 7B | BS=1, GA=8 | NUM_GEN=2, VLLM_MEM=0.30（偏紧） |
| **96GB (H20)** | 3B | BS=8, GA=1 | NUM_GEN=4, VLLM_MEM=0.5 |
| **96GB (H20)** | 7B | BS=4, GA=2 | NUM_GEN=4, VLLM_MEM=0.5 |

> H20 显存大、带宽高但 FP16 算力约 A100 一半，训练墙钟会慢一些；建议先 `SMOKE=1` 验证。
> Stage 3 默认 `ATTN_IMPL=flash_attn`，装不上时用 `ATTN_IMPL=sdpa`。
> 96GB 显存下可设 `GC=false` 关闭梯度检查点，训练约快 20–25%（三个脚本都支持）。

覆盖示例：
```bash
BS=2 GA=4 bash scripts_run/stage_1.sh
# NUM_GEN=4 VLLM_MEM=0.45 bash scripts_run/stage_3.sh  # 历史 GRPO，不推荐；Stage3 用 RFT/DPO
FREEZE_VIT=true bash scripts_run/stage_1.sh   # 24GB 显存不够时冻结视觉塔
```
> Stage 3 已显式设置 `--vllm_max_lora_rank 128`（与 LoRA rank 对齐），否则 vLLM 默认 16 会报错。

**Stage 串联**：`run_all.sh` 会自动把上一阶段的最后一个 checkpoint 通过 `--adapters` 传给下一阶段。
也可以先合并 LoRA 再训练：
```bash
swift export --model $MODEL --adapters $OUT/stage_1_output/v*/checkpoint-* \
  --merge_lora true --output_dir $OUT/merged_stage1
# 然后 MODEL=$OUT/merged_stage1 bash scripts_run/stage_2.sh
```

---

## 5.5 缩减训练集（可选，显著省时间）

同一视频的相邻帧高度冗余。`make_subset.py` 按「每视频均匀抽 cap 帧」缩减，**类别与方法比例不变**：

```bash
python utils/data/make_subset.py --stage1-cap 8 --stage2-cap 8 --stage3-cap 8
# 生成 datasets/stage1_train_cap8.jsonl 等
```

| 方案 | Stage 1 | Stage 2 | Stage 3 | 3B 单卡合计（全 epoch） |
|---|---|---|---|---|
| 全量 | 85,131 | 8,772 | 8,783 | ~95–130h |
| cap8 | 21,320 (25%) | 6,719 (77%) | 7,584 (86%) | ~48–66h |
| cap4 | 10,660 (13%) | 3,360 (38%) | 3,792 (43%) | ~24–33h |

- **Stage 1 最该减**：32 帧/视频几乎完全冗余，cap4–8 对视觉对齐几乎无损。
- **Stage 2/3 不建议低于 cap4**：它们承载「检索→核验→决策」行为，样本太少会影响 Stage 3 的奖励信号。
- 传给 `run_all.sh`：
  ```bash
  S1_DATASET=datasets/stage1_train_cap8.jsonl \
  S2_DATASET=datasets/rag_finetune_data_cap8.jsonl \
  S3_DATASET=datasets/rag_grpo_data_cap8.jsonl \
  bash scripts_run/run_all.sh
  ```

## 5.6 断点续训

ms-swift 的 SFT 和 GRPO 都支持从 checkpoint 续训（底层是 HuggingFace Trainer 的
`resume_from_checkpoint`），会恢复**权重、优化器、scheduler、RNG、global step**。

```bash
# 方式一：自动找每个阶段自己的最新 checkpoint
RESUME=auto bash scripts_run/run_all.sh

# 方式二：只续某一阶段
S2_RESUME=/root/autodl-tmp/output/stage_2_output/v0-xxx/checkpoint-140 \
  bash scripts_run/run_all.sh

# 方式三：直接跑单阶段
RESUME=/root/autodl-tmp/output/stage_1_output/v0-xxx/checkpoint-3000 \
  bash scripts_run/stage_1.sh
```

两种恢复强度：

| 模式 | 行为 | 适用场景 |
|---|---|---|
| 默认（`RESUME_ONLY_MODEL=false`） | 完整恢复优化器/scheduler/RNG/step | 同卡、同 batch、同超参续训 |
| `RESUME_ONLY_MODEL=true` | 只加载权重，不恢复优化器/RNG | 换卡、改 batch、改 GPU 数后续训 |

注意事项：
- checkpoint 位置：`$OUT/stage_1_output/v*/checkpoint-*`（Stage2/3 同理）。
- 长跑建议把存盘调密：`SAVE_STEPS=50 bash ...`；默认 300 / 70 / 281。
- `save_total_limit` 会滚动删除旧 checkpoint（Stage1/2=5，Stage3=10）。
- 若在写 checkpoint 中途被中断，该目录可能不完整，改用前一个 checkpoint。
- 不要和 `SMOKE=1` 同时用 `RESUME=auto`。
- Stage2/3 续训时脚本会自动忽略 `--adapters`，避免重复叠加 LoRA。

## 5.7 中间结果与消融

ms-swift 训练结束**不会额外保存 final 模型**，每个阶段的最后一个 checkpoint 就是该阶段的结果。
checkpoint 在 `$OUT/stage_X_output/v*/checkpoint-*`，由 `save_total_limit` 保留：

- Stage1/2 默认保留最近 5 个，Stage3 保留 10 个；
- `SAVE_TOTAL_LIMIT=0` 表示不限（做 epoch 级消融时用）。

**固化每个阶段**（把 LoRA 合并成独立完整模型）：

```bash
bash scripts_run/finalize_stages.sh
# $OUT/artifacts/stage1 = Stage1 单独
# $OUT/artifacts/stage2 = Stage1+Stage2（用 --adapters 串联时）
# $OUT/artifacts/stage3 = Stage1+Stage2+Stage3
```

**逐阶段评估**：

```bash
MODEL=$OUT/artifacts/stage1 RESULT=$OUT/eval_stage1.jsonl bash scripts_run/eval_single.sh
MODEL=$OUT/artifacts/stage2 RESULT=$OUT/eval_stage2.jsonl bash scripts_run/eval_single.sh
MODEL=$OUT/artifacts/stage3 RESULT=$OUT/eval_stage3.jsonl bash scripts_run/eval_single.sh
```

**常用消融轴**：

| 轴 | 做法 |
|---|---|
| 训练阶段 | stage1 / stage2 / stage3 artifacts 对比 |
| 数据规模 | `S1_DATASET=datasets/stage1_train_cap{4,8}.jsonl` 或全量 |
| 检索骨干 | `RETRIEVAL=datasets/retrieval_results_effort.json`（或 CLIP 版结果） |
| 奖励设计 | `REWARD_FUNCS` / `REWARD_WEIGHTS` / `BETA` |
| 采样 | `NUM_GEN` / `TEMPERATURE` |
| 模型规模 | `MODEL=...3B` vs `...7B` |

**注意**：

- 每个实验用**独立的 `OUT`**（例如 `OUT=/root/autodl-tmp/output/exp/cap8_3b`），否则 checkpoint
  会堆在同一目录，难以区分。
- 合并模型占磁盘：3B ≈ 6–7GB/个，7B ≈ 15GB/个。磁盘紧张时用 `STAGES="1"` 分批合并、
  评估后删除。
- 阶段 checkpoint 是**累计的**：用 `--adapters` 串联时，Stage2 的 checkpoint 已包含 Stage1 的 LoRA。

## 5.8 有 RAG / 无 RAG 对比

三种口径，按成本从低到高：

**A. 推理时消融（推荐，最便宜）** —— 同一个 Stage3 模型，只把 prompt 里的检索报告置空：

```bash
MODEL=$OUT/artifacts/stage3 STYLE=rag RESULT=$OUT/eval_rag.jsonl \
  bash scripts_run/eval_single.sh
MODEL=$OUT/artifacts/stage3 STYLE=norag RESULT=$OUT/eval_norag.jsonl \
  bash scripts_run/eval_single.sh
```

对比帧级/视频级 AUC。这隔离出「检索证据」在推理时的贡献，模型和输出格式完全一致。

**B. 换系统提示词的真正无 RAG** —— 更接近「没有 RAG 的检测器」，但模型训练时见过
RAG 模板，属于分布外，解读要谨慎：

```bash
MODEL=$OUT/artifacts/stage3 STYLE=norag \
  SYSTEM_PROMPT=scripts_run/prompts_norag.txt \
  RESULT=$OUT/eval_norag_sys.jsonl bash scripts_run/eval_single.sh
```

**C. 训练时就无 RAG（最严谨，也最贵）** —— 把 Stage2/3 训练数据里的
`[Retrieval Report ...]` 段删掉，重新训练一次，再用 `STYLE=norag` 评估。需要额外一次
训练；预算有限时可以用 **Stage1-only 模型** 作为「无 RAG 训练」的代理基线。

两个现成基线（不用训练）：
- 纯检索 kNN：`retrieval_only.py`（本机实测帧级 0.64 / 视频级 0.66，Effort 骨干可得 0.82 / 0.87）
- API 无 RAG：`infer_norag.py`（结果在 `output/llm_output_norag.jsonl`）

推荐对比表：

| 方法 | 是否训练 | 推理是否用 RAG | 指标 |
|---|---|---|---|
| 纯检索 kNN | 否 | 检索本身 | 已有 |
| Stage1 only | 是 | 否 | 待测 |
| Stage3 + 无 RAG | 是 | 否（报告置空） | 待测 |
| Stage3 + RAG | 是 | 是 | 待测 |

## 6. 评估

`eval.py` 用 vLLM 的 **logprobs** 计算 Real/Fake 的连续概率，AUC 是有意义的（不是硬标签）。

```bash
cd /root/autodl-tmp/VRAG-DFD-train

# 1) 抽 480 张测试帧到同一 images/ 树
TRAIN_ROOT=$PWD FFPP_ZIP=/root/autodl-tmp/FaceForensics++_C23.zip \
  python utils/data/prepare_data.py test 8

# 2) 检索结果放 datasets/retrieval_results_effort.json（本机 output/ 已有，直接上传）
#    若没有，就在本机用 SVD-Effort 库跑一次 run.py retrieve/_run_artifacts_rag.py

# 3) 合并 LoRA
ADAPTER=$OUT/stage_3_output/v*/checkpoint-* bash scripts_run/merge_final.sh

# 4) 评估（单卡）
MODEL=$OUT/merged_stage3 bash scripts_run/eval_single.sh
```

评估集务必用**与训练零源重叠**的测试源（本包已保证）。

---

## 7. 与原论文的差异（如实记录）

1. 单卡替代 8 卡：`per_device_bs`、`grad_accum` 按显存缩放，**总 batch 可能小于论文**。
2. 3B 替代 7B（3B 跑通后再换 7B）。
3. Stage 3 用 `vllm_mode=colocate` 替代独立 vLLM server，`num_generations` 在 24GB 上降为 2。
4. 图片为 FF++ C23 视频抽帧得到的 PNG，与原仓库标注帧号一致；测试源已从训练集剔除。
