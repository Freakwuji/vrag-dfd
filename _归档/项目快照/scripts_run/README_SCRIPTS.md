# 训练入口

| 脚本 | 作用 |
|---|---|
| `stage1.sh` | Stage1 视觉对齐（LoRA r=128，lr 5e-5，不冻 ViT） |
| `stage2.sh` | Stage2 取证 SFT（lr 3e-5，冻 ViT，`--adapters` 接 Stage1） |
| `stage3.sh` | Stage3 GRPO（**DEPRECATED**；改用 RFT/DPO） |
| `run_all.sh` / `run_cap8.sh` | 顺序跑三段 / cap8 版 |
| `finalize_stages.sh` / `merge_final.sh` | 分阶段/最终 LoRA 合并 |
| `setup_autodl.sh` / `requirements-train.txt` | 云端环境 |
| `plugin.py` | GRPO reward 插件（历史） |

推荐命令：

```bash
bash scripts_run/stage_1.sh
ADAPTER=/root/autodl-tmp/output/stage_1_output/.../checkpoint-3174 \
  bash scripts_run/stage_2.sh
# Stage3 用 RFT/DPO，不跑 stage3.sh
```
