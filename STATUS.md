# STATUS · 全局状态（机器生成，不要手改）

> 生成命令：`python build_status_views.py run`。数字来自台账与签字页，状态来自四份 `roles/*/STATUS.md`。

## 项目读数

| 项 | 读数 |
|---|---|
| 台账 | **381 行** |
| 审计仪器 | **60 件** |
| 冻结产物 | **19 件** |
| H-D4 效应行 | **0 / 6** |
| B13 已判 | **60 / 60** |
| G2 已签 | **0 / 4** |

## 四个人各自的状态

| 角色 | 已完成 | 待验收 | 进行中 | 未开始 | 我的阻塞 | 文件 |
|---|---|---|---|---|---|---|
| A | 0 | 0 | 0 | 3 | 0 | `roles/A/STATUS.md` |
| B | 0 | 0 | 1 | 2 | 1 | `roles/B/STATUS.md` |
| C | 0 | 0 | 0 | 4 | 1 | `roles/C/STATUS.md` |
| D | 0 | 0 | 0 | 4 | 1 | `roles/D/STATUS.md` |

**完成度：0 / 14 条**（按 `roles/*/STATUS.md` 的声明；与盘上实测的差距见 `TASKS.md` 顶部缺口表）。

## 三张表在哪

| 表 | 文件 | 谁维护 |
|---|---|---|
| 任务表 | `TASKS.md` | 机器生成；人改 `roles/X/STATUS.md` |
| 阻塞表 | `BLOCKERS.md` | 机器生成；人在 `roles/X/STATUS.md` 登记 |
| 决策表 | `DECISIONS.md` | C 维护，只追加 |
