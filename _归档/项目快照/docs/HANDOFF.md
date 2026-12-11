# VRAG-DFD 复现 · 交接状态（2026-12-09）

> 新会话接手时，先读本文件 + `evaluation/results/reports/EXPERIMENT_SUMMARY.md`。

## 环境
- 云端：AutoDL RTX 4090 24GB，conda env `vrag`
- torch 2.7.1+cu128 / vllm 0.10.1.1 / ms-swift 3.9.0 / transformers 4.56.2
- 项目目录：`/root/autodl-tmp/VRAG-DFD-train`
- SSH 连接信息见当前对话（密码不写进文件）；HF token 也在对话里，**用后轮换**

## 已完成
1. 数据：FF++ cap8（Stage1 21,320 / Stage2 6,719 / Stage3 7,584），测试 480 帧，测试源已剔除。
2. Stage1 v1（1ep，1:4）：全判 Fake，AUC 0.5。
3. Stage1 v2（3ep，1:1 平衡）：短问答 Acc 0.933 / 视频 AUC 0.980。
4. 旧 Stage2（2ep，cap8，CLIP 报告）：RAG(CLIP) 0.588/0.637；把视觉能力带偏。
5. **Stage2 v2 pilot**（验证版：Effort 报告 + 1:1 **下采样**，2,558 条）：
   - RAG(Effort) Acc **0.796** / FAKE 92.9% / REAL 66.3% / 帧 AUC 0.839 / 视频 AUC **0.974**
   - 短问答 Acc 0.860 / 视频 AUC 0.973
   - 四段式 480/480 合规，LOOP 0
   - 冲突样本：RAG 正确 Acc 0.902，RAG 错误 Acc 0.456；54.4% 仍盲信错误 RAG
   - **完整 Stage2（v3）**：全部 5,440 fake + Real 过采样到 5,440，共 10,880 条，2 epoch，2026-12-09 20:55 启动，输出 `output/stage_2_output/v3-20261209-205530`，ETA ~8.5h
6. Stage3 GRPO（400 步）：**已弃用**（NUM_GEN=2，74% group 零方差）；Stage3 改用 **RFT/DPO**，不再使用 GRPO。
7. RFT（从 Stage2 ckpt 出发，混合 Stage1 视觉 + Stage2 平衡 F-CoT + 冲突 RFT）：
   - 短问答 Acc 0.931 / 视频 AUC 0.998
   - RAG(CLIP) 视频 AUC 0.778
   - RAG(Effort) 视频 AUC **0.934**
   - 四段式输出 480/480 合规
8. 其他评估：纯检索 Effort 0.868 / CLIP 0.661；late fusion 0.999；Best-of-N pass@4 0.719。

## 产物
- 本机文档：`evaluation/results/reports/EXPERIMENT_SUMMARY.md`、`evaluation/results/reports/STAGE2_V2_RESULTS.md`、`docs/REPRO_PLAN.md`
- HF 私有仓库：
  - `Surko2609/VRAG-DFD-Stage2v2-pilot-3B-lora-20261209`（pilot adapter 1.3GB + results/，13 文件）
  - `Surko2609/VRAG-DFD-Stage2v2-pilot-3B-merged-20261209`（pilot 合并 7.0GB，17 文件）
  - `Surko2609/VRAG-DFD-Stage2v2-pilot-3B-checkpoint-2558-20261209`（pilot checkpoint 3.7GB，11 文件）
  - `Surko2609/VRAG-DFD-RFT-3B-lora-20261209`（LoRA 1.3GB + results/）
  - `Surko2609/VRAG-DFD-RFT-3B-merged-20261209`（合并 7.1GB）
  - `Surko2609/VRAG-DFD-RFT-3B-checkpoint-5706-20261209`（checkpoint 3.97GB，含 optimizer/scheduler/RNG，可续训）
- 百度网盘：`我的应用数据/bypy/VRAG-DFD/results_20261209/`（仅小文件；大模型上传失败）
- 云端权重：
  - 完整 Stage2 v3：`/root/autodl-tmp/output/stage_2_output/v3-20261209-205530`（训练中）
  - RFT：`/root/merged_rft`（7.1GB）、`/root/rft_export/lora`（1.3GB）、`.../checkpoint-5706`
  - pilot 云端副本已删除，权重在 HF `...-pilot-...` 三个私有仓库
- 云端评估输出：`evaluation/results/eval/stage2_v2_pilot/effort_raw.jsonl`、`evaluation/results/eval/stage2_v2_pilot/effort.jsonl`、`evaluation/results/eval/stage2_v2_pilot/shortqa.jsonl`

## 重要限制
- 评估仅在 FF++ 20 源，非论文跨数据集五基准；
- Stage1 v1/v2、旧 Stage2、Stage3 权重已删除；Stage2 v2 pilot 权重在 HF；完整 Stage2 v3 训练中；
- Stage1/2/3 源视频重叠（522/523、523/523），非论文严格划分；
- 旧 Stage2/RFT 的训练 RAG 来自作者 `rag_anno.json`，评估用本地 CLIP/Effort，来源不一致；**Stage2 v2 已用本地 Effort 训练+评估，来源对齐**；
- 未做 Albumentations、cap8 代替 80k、3B 代替 7B、单卡 24GB；
- **Stage3 不使用 GRPO**：改用 RFT/DPO；GRPO 结果仅作“单卡无效”的负面记录。

## 可选的下一步（Stage3 不使用 GRPO）
1. ✅ Stage2 v2 pilot 已完成（0.796/0.974）；**完整 Stage2 v3 训练中**（10,880 条，2 epoch，ETA ~8.5h）；训练完评估后再决定 Stage3 起点；
2. **RFT**：Stage2 生成 N=4 + 正确 CoT 筛选 + SFT（已有 RFT 结果 0.808/0.934，可作对照）；
3. **DPO**：重点用冲突样本构造 chosen（拒绝错误 RAG）/rejected（盲信 RAG）偏好对；
4. 固定 late fusion w=0.6 出正式表；
5. ✅ Stage2 v2 pilot 已上传 HF（`...-pilot-...` 三个私有仓库，已校验文件大小）；
6. 收尾归档，停止 AutoDL 实例。
