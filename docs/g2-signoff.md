# G2 会签页：冻结产物与划分协议（一页）

> 生成方式：`python render_g2_signoff.py`（哈希与文件数由脚本从台账 `frozen` 数组现算，
> 且写盘前已逐个在盘上重算比对；**本文里没有一个是手抄的数字**。）

## 0. 签这份东西意味着什么

签署 = 你确认下面 **19 个文件**的字节（sha256 前 16 位）就是你验收的那一版，此后训练、评测、写报告都只引用这一版；要改就必须显式重冻结并留记录。

## 1. 被冻结的产物（19 个，逐条含盘上实测哈希）

| # | 文件 | sha256_16（台账 = 盘上） | 字节数 | 是什么 |
|---|---|---|---|---|
| 1 | `05_代码与实验\data\splits\split_v1_ffpp.json` | `782e9d1bde339f9d` | 8,914 | FF++ 官方视频级划分（含内嵌自证哈希） |
| 2 | `05_代码与实验\data\splits\split_v1_sowaiba.json` | `7cd28d7b61b7b90b` | 7,700 | Sowaiba 配对集划分 |
| 3 | `05_代码与实验\data\splits\split_v1_video_level.json` | `278443fb3d2bdf29` | 604 | H-D2 视频级对照 |
| 4 | `05_代码与实验\data\splits\split_v1_frame_level.json` | `eca8ad9d63022dc9` | 590 | H-D2 帧级对照 |
| 5 | `05_代码与实验\data\splits\split_v1_identity.json` | `28ba5ca36f179273` | 2,583 | 配对集 identity 级划分 |
| 6 | `05_代码与实验\data\splits\split_v1_celebdf.json` | `d8055437c75233dd` | 1,323 | DA7 跨库子集划分 |
| 7 | `05_代码与实验\data\fkd\fkd_v1_sowaiba_400pairs.jsonl` | `61f04ccc9f6c7f7a` | 182,000 | FKD 取证知识库骨架（800 条 1:1） |
| 8 | `05_代码与实验\data\fcot\fcot_v1.jsonl` | `89af97655fc74a14` | 443,360 | F-CoT 主臂（T3=20%） |
| 9 | `05_代码与实验\data\fcot\fcot_v1_t3_40.jsonl` | `2ae1b1a9f58fb801` | 478,080 | F-CoT 对照臂（T3=40%） |
| 10 | `05_代码与实验\data\splits\celebdf_subset_v1.csv` | `d33f9cc83369b65a` | 1,169,261 | DA7 跨库子集索引（行级自证） |
| 11 | `05_代码与实验\data\feats\proxy_v2.json` | `ac3dd64f18f573c0` | 9,475,203 | 代理骨干特征（3 域 3530 条 × 321 维） |
| 12 | `05_代码与实验\data\feats\h_d3_proxy_v2.json` | `fdf7ad18464f2339` | 2,415 | H-D3 四臂测量结果 |
| 13 | `05_代码与实验\data\fkd\visual_audit_raw_12.jsonl` | `5f99e9cbc78355f7` | 3,021 | B13 目视抽检原始回答（视觉模型逐条记录，含 vision_model） |
| 14 | `05_代码与实验\data\fkd\fkd_visual_audit_summary.json` | `d76b378d4b76ff66` | 1,379 | B13 目视抽检聚合（一致率/假阳/Fisher/逐类判决） |
| 15 | `05_代码与实验\data\fkd\fkd_v1_sowaiba_400pairs_annotated_v2.jsonl` | `7d7b0a547326115a` | 469,620 | FKD 标注版 v2（2 条抬为 visual-confirmed-partial） |
| 16 | `05_代码与实验\data\fkd\fkd_v1_sowaiba_400pairs_annotated.jsonl` | `b8c2175e07f10b70` | 469,600 | FKD 800 条先验标注版（region/artifact_desc 已填，含 annotation_source） |
| 17 | `05_代码与实验\data\fcot\fcot_v1_t3_40_fix.jsonl` | `051b195c56000bc6` | 480,796 | H-D4 修复臂（提示词按 cot_type 重建，改写 160 条） |
| 18 | `05_代码与实验\data\fcot\fcot_v1_t3_40_fix_cot.jsonl` | `d0df43180865580d` | 2,645,097 | F-CoT 证据接地链（800 条，4000 处引用逐字接地，cot_source=evidence-grounded-template-v2） |
| 19 | `05_代码与实验\data\fcot\fcot_v1_cot.jsonl` | `5fd2e11c44ce69be` | 2,582,104 | F-CoT 主臂证据接地链（T3=20%，800 条，320/320/160，4000 处引用逐字接地） |

核对命令（任一人跑一次即可，结果贴回 PROGRESS.md 的 G2 段）：

```powershell
cd 05_代码与实验/data
python render_g2_signoff.py verify     # 只核对，不写文档
python ledger_add.py verify                    # 台账自证：log 存在、sha 合法、口径已声明
```

## 2. 每人要确认什么（不签会卡住的东西写在最后）

| 角色 | 必须确认的三件事 | 怎么自己验 | 不签的后果 |
|---|---|---|---|
| **A 训练/推理工程** | ① train/val/test 在 **video 级**互不重叠，可以直接拿去训练；② 特征文件 `feats/proxy_v2.json` 与 `feats/h_d3_proxy_v2.json` 的哈希与本表一致——否则你机器上跑出的数字与本组不可比；③ 冻结产物路径在你机器上能解析（表里都是项目根相对路径） | `python render_g2_signoff.py verify` + `python retrieval_features.py selftest` | H-D4 噪声曲线与任何训练结果都没有可信的分母；你训练出来的 AUC 无人敢引 |
| **C 评测/分析/写作** | ① 口径表（分母、n 与 n−1、单/双侧检验）与论文 §5 使用的一致；② H-D1…H-D4 四条判决文字与表 5 一致，且没有无检验支撑的「显著」二字；③ B13 目视抽检的两条确认项（`fkd_be60c266` / `fkd_71dd9cb8`）——建议亲眼看这两张图再签 | `python audit_doc_consistency.py run` + `python ledger_add.py verify` | 报告里的结论无人担保；答辩被问「这句话谁确认过」时没有答案 |
| **D 系统/交付** | ① `docs/trace.md` 能对全部文件 verify 通过（文件数见 `docs/trace.md` 末行）；② 在干净检出上 `run_gate.py --strict` 能跑通，不依赖本机遗留状态；③ `07_交付/源码包.zip` 与本表冻结文件一一对应（包内 `SHA256SUMS.txt` 逐条核） | `python ledger_add.py verify` + `python render_g2_signoff.py verify` | 交付物无法重现，「我们本地能跑」成为唯一证据——这是最容易被推翻的一条 |
| **B 检索/重排** | ① 检索骨干固定为 CLIP ViT-B/32，重排只吃冻结特征 `feats/proxy_v2.json`——换骨干/换特征后本组的检索排名与你不具可比性；② 特征口径已钉死：6 维特征族 + Blocknorm 归一化（§5.2.1 那段「先修口径」）；不得退回未归一化版本，也不得与 z-score 版混着报；③ H-D3 的主判据是「同库 vs 跨库」的**差**；它与 H-D2 的视频级泄漏指标**不得混谈**——后者 0.00 说明划分干净，不说明检索好 | `python retrieval_features.py selftest` + `python render_g2_signoff.py verify` | H-D3 的跨库检索数字没有复核人；B/D 两节的检索段不能标注「经复核」，答辩时被问「跨库检索谁验的」只能沉默 |
| **数据侧（本人，已签）** | 以上全部已自证；另担保：FKD 的 `region`/`artifact_desc` **只有 2 条经过目视确认**，其余是方法先验，不得写成人工标注 | `python selfcheck.py`（60 件仪器） | — |

## 3. 签字栏

| 角色 | 姓名 | 结论（同意 / 有条件同意：注明条件 / 弃权） | 日期 | 签字 |
|---|---|---|---|---|
| 数据侧 | 柯嘉豪组·数据侧（本人） | **同意**（自证：`selfcheck` 全 0、`gate --strict` 连续 5 次 exit=0） | 2026-12-10 | ☑ |
| A 训练/推理工程 |  |  |  |  |
| C 评测/分析/写作 |  |  |  |  |
| D 系统/交付 |  |  |  |  |

> 收齐 4/4 之前 G2 不算关：本表任一列空着，`PROGRESS.md` 的 G2 状态就保持 1/4，训练侧可以照本表先跑，但论文不得写「划分经全员确认」。


<!-- 本文件由 render_g2_signoff.py 生成；重冻结后请重跑本脚本，不要手改哈希。 -->
