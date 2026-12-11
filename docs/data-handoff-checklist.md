# 数据侧交付核对表

> 由 `05_代码与实验/data/render_handoff.py` **现算生成**：文件大小与 sha256_16 每次重跑都重算，
> 「状态」只有四态（已交付 / 部分交付 / 未测 / 不可判定），不允许模糊表述。

| 交付项 | 盘上文件（大小 + 现算哈希） | 状态 | 依据 |
|---|---|---|---|
| 冻结划分（video 级不重叠） | `split_v1_ffpp.json` 8.7 KB `782e9d1bde339f9d`<br>`split_v1_video_level.json` 0.6 KB `278443fb3d2bdf29`<br>`split_v1_frame_level.json` 0.6 KB `eca8ad9d63022dc9` | 已交付 | id R-03/R-04/R-05 冻结；泄漏率 0.00 vs 1.00 见 `docs/h-d2-leak.md` |
| FKD 取证知识库骨架 | `fkd_v1_sowaiba_400pairs.jsonl` 177.7 KB `61f04ccc9f6c7f7a` | 部分交付（骨架，标注 0%） | 800 条 1:1 骨架已冻；`region`/`artifact_desc` 待人工标注，见 `docs/da4-handoff.md` |
| F-CoT 三类指令数据（两臂） | `fcot_v1.jsonl` 433.0 KB `89af97655fc74a14`<br>`fcot_v1_t3_40.jsonl` 466.9 KB `2ae1b1a9f58fb801` | 部分交付（`cot_text` 待生成） | T3 20% 主臂 + 40% 对照臂已冻；`cot_text` 需 A 侧模型，见 `docs/da5-fcot.md` |
| 检索特征（代理骨干） | `proxy_v2.json` 9253.1 KB `ac3dd64f18f573c0`<br>`h_d3_proxy_v2.json` 2.4 KB `fdf7ad18464f2339`<br>`proxy_celebdf_full.json` 26116.4 KB `9c5c61840b1cbef6` | 已交付（代理口径） | 321 维经典描述子；**不是** CLIP-LoRA/Effort，数字按代理口径引用（N4） |
| 跨库子集 | `celebdf_subset_v1.csv` 1141.9 KB `d33f9cc83369b65a`<br>`split_v1_celebdf.json` 1.3 KB `d8055437c75233dd` | 部分交付（37 视频，未达 200） | 第三方 celeb-df 镜像，fake 占比 0.9837；来源未确认，不称 CDF-v2 |
| H-D2 效应侧仪器 | `h_d2_leak_auc.py` 15.3 KB `21ee657e296fe627` | 未测（数据不具备条件） | 7 条断言含负对照；候选池逐个核过不合格，见 `docs/h-d2-leak.md` 第 6 节 |
| H-D3 检索退化测量 | `h_d3_proxy_v2.json` 2.4 KB `fdf7ad18464f2339` | 不可判定（仪器不具备判定力） | 零假设未越过；需真检索骨干权重，见 `docs/h-d3-verdict.md` |
| 文献与缺口（G1） | `literature.json` 69.8 KB `7f45cc58d8f00703`<br>`gaps.md` 5.7 KB `99740c3a73a172aa` | 已交付 | 103 条 / 可解析 id 99；缺口由脚本现算 |
| 实验协议 v2（G2） | `03-experiments-proto-v2.md` 9.1 KB `b5a9dfa7328ed3f7` | 内容齐备，待 3 人会签 | 冻结清单 7 文件三方核对一致；不做清单 10 条；判决规则 7 条 |

## 台账与冻结

| 项 | 值 |
|---|---|
| 台账行数 | 38 |
| 冻结产物 | 12 |
| 本表列出的冻结文件：台账有登记**且**现算哈希与登记值一致 | 7 / 7 |

未命中项：无
