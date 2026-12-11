# B（P3 检索 / 重排）· 我的状态

> **只改这份文件。** 全局表由脚本从四份 `roles/*/STATUS.md` 现算。
> 状态取值：`未开始` / `进行中` / `待验收` / `已完成`。

## 我负责的任务

| 编号 | 任务 | 状态 | 更新日期 | 一句话进展 |
|---|---|---|---|---|
| B1 | 独立复算 H-D3「同库 − 跨库」差 | 进行中 | 2026-12-11 | CLIP 臂已复算通过（−23.35 pt，五格与台账一致）；blocknorm 臂待跑 |
| B2 | 核 §5.2 表述边界 | 未开始 | 2026-12-11 | 待逐条判「过 / 有异议」 |
| B3 | G2 会签 3 条 + 签字 | 未开始 | 2026-12-11 | 页已备：`07_交付/签字/04_B_检索重排.md` |

## 我的阻塞

| 卡在哪 | 需要谁 | 需要什么 | 提出日期 |
|---|---|---|---|
| B1 的 blocknorm 臂 | 自己 | 跑 `_agent/runs/2026-12-11-角色B复核/b_recheck_blocknorm.py`（约 15 秒） | 2026-12-11 |

## 我能给别人什么

- H-D3 两条复算读数（给 P2 入账、给 C 写正文）
- §5.2 表述的第三方确认（G2 签字的前提）

## 我自己跑过的验证命令

```powershell
cd 05_代码与实验/data
python cross_domain_retrieval.py run --feats feats/clip_v1.json --json-out feats/_b_recheck_clip.json
python "..\..\_agent\runs\2026-12-11-角色B复核\b_recheck_blocknorm.py"
python retrieval_features.py selftest
python render_g2_signoff.py verify
```
