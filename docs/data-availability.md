# 数据可用性核查（DA0 闸门）

> 执行时间：2026-12-09 20:05–20:10
> 方法：目录清点 + 全盘按扩展名/规模扫描（不是"看名字猜"，是数出来的）
> 结论：**6 个数据源全部缺失**；DA3–DA8 全部阻塞；DA1（仪器）、DA2（骨架）已完成

---

## 1 实测证据

| 检查项 | 命令/范围 | 结果 |
|---|---|---|
| 项目数据目录 | `D:\My World\Study\项目\内容安全实验\数据集\` | **空目录** |
| 名称匹配 | 递归搜 `FFPP / FaceForensic / FKD / FCOT / F-CoT / Celeb / DFDC / frames`（`Study` 下 depth 2） | **0 命中** |
| 图像规模扫描 | 在 `D:\My World`、`D:\software`、`Downloads`、`Desktop`、`Videos` 下找"单目录 ≥30 张 jpg/png"（depth 3） | 仅 1 个：`Program Practise\.tmp_xv6\t1doc`（38 张，与本课题无关） |
| 视频规模扫描 | 同上范围找 ≥20 MB 的 `*.mp4/avi`（depth 4） | 12 个，最大 325 MB，**全部与 FF++/CDF/DFDC 无关**（思政课、动画短片、硬件实验） |
| jsonl 扫描 | 同上范围找 `*.jsonl`（depth 4） | **0 命中** |

⇒ **没有任何 FF++ 抽帧、没有 FKD jsonl、没有 F-CoT jsonl、没有 CDF-v2 / DFDC 视频。**

---

## 2 六个数据源逐条状态

| # | 数据源 | 用途 | 当前 | 找谁 / 怎么拿 | 许可要点 |
|---|---|---|---|---|---|
| S1 | **FF++ 抽帧**（约 8 万张，配 480 帧测试清单） | Stage-1 训练；E1–E4 评估；DA3 泄漏审计；H-D2 | ❌ 缺失 | **A（柯嘉豪）** 那边的抽帧产物；若无，需从 FF++ 原始视频重新抽（1000 视频 × 32 帧） | FF++ 需签学术使用协议，**不可再分发**；交付只放清单+哈希 |
| S2 | **FKD 取证知识库**（≈1.8 万条 jsonl） | Stage-2 证据检索；B9 证据可定位 | ❌ 缺失 | 先确认：是**已构建**（某成员机器上）还是**待构建**。若是待构建，见 §4 的降级方案 | 由 FF++ 派生，**随 FF++ 协议**；描述文本可分发，帧不可 |
| S3 | **F-CoT 指令数据**（9,000 条，三类） | Stage-2 SFT；DA5 配比；H-D4 | ❌ 缺失 | 依赖 S2；S2 到位后由 FKD + 三类模板生成 | 同上 |
| S4 | **CDF-v2**（Celeb-DF v2，200 视频子集） | 跨库评估 E7；DA7；H-D3 | ❌ 缺失 | 官方申请（Google Form，通常数日审批）；**兜底：FFIW / WDF 子集** | 学术用途；**不可再分发**；子集需记录 version 与下载日期 |
| S5 | **DFDC**（可选） | 若 S4 受阻的备选 | ❌ 缺失 | Kaggle 需接受竞赛条款；体积大（>400 GB 全量），**不建议 30 天内做** | 竞赛条款限制更严 |
| S6 | **DF40** | **已决策不做**（P3） | — | — | 写进报告"未来工作" |

---

## 3 这阻塞了什么（精确到我的阶段）

| 阶段 | 依赖 | 阻塞后果 | 能否绕过 |
|---|---|---|---|
| DA3 重叠审计 | S1 | **B6 关不掉**（"0.980 是否泄漏"无法回答） | 不能。这是唯一必须真实 id 清单的实验 |
| DA4 FKD 审计 | S2 | B9 关不掉；H-D1 无法判决 | 不能 |
| DA5 F-CoT 配比 | S2+S3 | H-D4 无法判决 | 不能 |
| DA6 检索骨干 | S1 + GPU | 无"检索器对比表"，B 的 reranker 无基线 | 不能 |
| DA7 跨库 | S4 | **B4 关不掉**（口径不可比无法用数据回答） | 可降级：若 S4 全不可得，只能写"不可比"局限 |
| DA8 冻版交付 | DA3–DA7 | `trace.md` 只有骨架哈希 | 部分可做（机制已验证） |

---

## 4 如果 S2（FKD）其实还没构建：降级方案

我必须先问清楚一件事：**FKD 是"已经建好了在某台机器上"，还是"计划要建"。**
这两者的工时差 10 倍以上，直接决定 30 天能不能完成。

| 情形 | 工时估算 | 我的处置 |
|---|---|---|
| **A. 已构建，只是没拷过来** | 0.5 天（拷贝 + 校验） | 立刻跑 DA3/DA4，本周就能关 B6 |
| **B. 已构建但有质量问题** | 2–3 天 | 按 P1 三级处置 |
| **C. 完全没建** | **≥8 天**（1.8 万条 × 图文配对 + 质量抽检），且需要 Gemini/人工做 guide-driven 标注 | **必须缩规模**：先建 3,000 条可验收子集（覆盖 3 类伪影 × 1,000 条），报告写"全量 1.8 万为未来工作"。**同时通知全组：Stage-2 的样本量假设要改** |

> 情形 C 会连带改变 `03-experiments.md` 里 Stage-2 的 6,719 样本口径 → **必须升 `protocol-v2` 并重过 G2**。这是连带风险，不是我这一个角色能自己消化的。

---

## 5 我现在就能做的（不等数据）

| 动作 | 状态 |
|---|---|
| DA1 仪器校准（4 件，含双人双盲抽检流程） | ✅ 完成，4/4 PASS |
| DA2 划分骨架 + 冻版机制 | ✅ 完成（`split_v1.json` 骨架 + `trace-data.md`，FAIL=0 WARN=1） |
| 本文件（DA0 可用性核查） | ✅ 本文件 |
| 写好"数据一到就跑"的一键命令（§6） | ✅ 见下 |

## 6 数据到位后的执行顺序（一条命令一步）

```powershell
cd 课题\05_代码与实验\data
# 0) 把 config.json 里三个路径填成真实路径
python data_tools.py inventory -c config.json          # 清点，确认条数
python leak_check.py --train train_list.txt --test test_480.txt --json-out ..\..\docs\leak-report.json   # DA3 → 关 B6
python data_tools.py split -c config.json --out splits\split_v1.json                                     # DA2 正式版
python data_tools.py fkd-audit -c config.json -n 100 --outdir ..\..\docs\audit                            # DA4 出 A/B 双盲表
# 两人各自盲填 → 合并 → 算 κ
python data_tools.py fkd-merge --a ..\..\docs\audit\fkd-audit_A.csv --b ..\..\docs\audit\fkd-audit_B.csv --out ..\..\docs\audit\merged.csv
python label_audit.py --csv ..\..\docs\audit\merged.csv --json-out ..\..\docs\fkd-audit.json
python contract_lint.py split splits\split_v1.json      # 契约复核
python data_tools.py freeze --files splits\split_v1.json --out ..\..\docs\trace-data.md   # P7 正式冻版
```

每一步都有明确的 PASS/FAIL 判据，不需要人判断"够不够好"。

---

## 7 需要对外要的三样（按优先级）

1. **480 帧测试清单的路径**（哪 20 个源、帧怎么选的）→ 有了它 DA3 立刻能跑，**B6 今天就能关**
2. **FF++ 抽帧目录位置**（约 8 万张在哪块盘）→ DA6 的前提
3. **FKD 是"已有"还是"待建"**（§4 的三选一）→ 决定 30 天可行性

## H-D2 效应侧所需的池子：可得性核验（2026-12-09）

需求：**每个视频单标签 + 两类都覆盖 + 每视频多帧**。逐个核过，全部不合格。

| 候选 | 核验方式 | 结果 |
|---|---|---|
| `SUJAY2000/faceforensics-images` | `/api/datasets/.../tree/main` | 根目录仅 `DeepFakeDetection`（8,000 帧，全 fake）→ 已下 1,000 帧但只有一类 |
| `KoreaPeter/faceforensics-c23` | 对 `frames/train-00000-of-00040.parquet` 发 Range 请求 | HTTP 403；README 含 `extra_gated_fields`（需申请访问） |
| `maxin-cn/FaceForensics` | 树列表 | `FaceForensics.zip` 27,810,581,699 B |
| `yoctta/advanced_faceforensics` | 树列表 | `adv_ff.tar.gz` 22,775,805,788 B |
| `bitmind/FaceForensicsC23` | 之前实测 | 17.88 GB 单包，本机 LFS 吞吐 0.06 MB/s → 十余天 |
| 第三方 celeb-df 镜像（已有） | 按 video_id 统计标签 | 每视频 5 real + 其余 fake，组内混合 |
| Sowaiba（已有） | pair 结构 | 每 pair 1 real + 1 fake，组内相反 |

