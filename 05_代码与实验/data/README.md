# 数据侧工具（`data_tools.py`）

对应决策：**P1**（抽检 ≥85%）、**P4**（按源留出 + 按视频划分 + 重叠剔除）、**P7**（冻版哈希）。
只用 Python 标准库，Windows 中文路径可用；冒烟测试已通过（见 §4）。

## 0 仪器清单（先看这个）

| 文件 | 测什么 | 自检 |
|---|---|---|
| `data_tools.py` | 清点 / 重叠 / 划分 / 抽检 / 冻版（6 子命令） | fixture 跑通 |
| `label_audit.py` | raw agreement + **Cohen's κ** + bootstrap 95% CI（P1 判据） | `--selftest` |
| `leak_check.py` | 帧级 vs 视频级**泄漏量**（H-D2 / P4） | `--selftest` |
| `contract_lint.py` | split/fkd/fcot/manifest/results 契约与外键（B9）；**待标注骨架聚合成 1 条 WARN** | `--selftest` |
| `fcot_stats.py` | F-CoT 三类占比 / 外键 / Type-3 提到 20% 的对照版（P2、H-D4） | `selftest` |
| `retrieval_eval.py` | top-1/top-5 命中率、帧级与视频级 AUC、域内 vs 跨域（DA6、H-D3） | `selftest` |
| `ledger_add.py` | **台账写入闸门**：无 log / sha / seeds / 口径 → 拒写（#2、#15） | `selftest` |
| `hf_fetch.py` | **数据抓取**：hf-mirror 指定文件，重试 + 幂等 skip | `selftest` |
| `build_split_ffpp.py` | FF++ 官方划分 → 契约 split；**视频级 + 源级双通道**泄漏 | `selftest` |
| `build_split_identity.py` | 配对真/假 + 身份字段 → identity 级 split；**source_identity 第二通道** | `selftest` |
| `frame_vs_video_split.py` | **H-D2 泄漏量差**：同一身份键只换划分方式 | `selftest` |
| `build_fkd.py` | 索引 + 本地像素 → **FKD 骨架**（像素真实存在 / 1:1 / id 唯一 / 契约兼容） | `selftest` |
| `build_fcot.py` | FKD → F-CoT 三类（k=5 / 外键 / 无同源泄漏 / T3≥20%） | `build_fcot.py selftest` | 11 |
| `make_trace.py` | `docs/trace.md` 生成与校验（47 文件全带 sha256_16；篡改即报错） | `make_trace.py --verify` | 4 |
| `selfcheck.py` | **一条命令跑完全部 14 件仪器自检**；退出码 = 失败仪器数 | — |

```powershell
python selfcheck.py        # 改完任何脚本后必跑，全绿才算数
```

登记表与已知盲区 → `课题\docs\instrument-log.md`
标注规程（两维度分开标、双盲怎么执行、三级处置）→ `课题\docs\annotation-guide.md`
数据获取实测（哪个端点通、哪个数据集能测什么）→ `课题\docs\data-acquisition.md`
## 1 准备

```powershell
cd 课题\05_代码与实验\data
copy config.example.json config.json      # 然后把里面的 D:/path/to/... 改成真实路径
```

`config.json` 关键字段：

| 字段 | 含义 |
|---|---|
| `video_id_regex` | 从文件名/父目录名抽 video_id，默认 `\d{3}_\d{3}`（FF++ 的 `000_003`） |
| `datasets.*.root / exts` | 清点用的目录与扩展名 |
| `jsonl.fkd / jsonl.fcot` | FKD / F-CoT 的 jsonl 路径 |
| `split.test_lists` | 测试帧清单（每行一个路径），**test_frames 必须 = 480** |
| `split.train_dirs / train_exts` | 训练帧目录（用于重叠核查与划分） |
| `split.val_ratio` | 验证集比例（默认 0.1） |

## 2 五个命令

| 命令 | 干什么 | 对应决策 | 产出 |
|---|---|---|---|
| `inventory` | 清点各数据集文件数/体积/jsonl 行数 | 准备 | 屏幕输出（抄进 `docs/data-inventory.md`） |
| `overlap` | **交集断言**：test 的 video_id ∩ train 的 video_id | **P4** | 退出码 1 = 有重叠，须剔除 |
| `split` | 按源留出 test，剩余按 video 划分 train/val | **P4** | `data/splits/split_v1.json`（含 asserts 字段） |
| `fkd-audit` | 随机抽 N 条 FKD 生成人工核表 | **P1** | `docs/fkd-audit.csv`（Excel 直接打开） |
| `fkd-score` | 读回填好的 CSV 算一致率，对照 85% 阈值 | **P1** | 屏幕输出 |
| `freeze` | 给文件算 `sha256_16 + mtime` | **P7** | `docs/trace-data.md` |

```powershell
python data_tools.py inventory  -c config.json
python data_tools.py overlap    -c config.json
python data_tools.py split      -c config.json --out data\splits\split_v1.json
python data_tools.py fkd-audit  -c config.json -n 100 --outdir docs\audit
python data_tools.py fkd-merge  --a docs\audit\fkd-audit_A.csv --b docs\audit\fkd-audit_B.csv --out docs\audit\merged.csv
python label_audit.py --csv docs\audit\merged.csv --json-out docs\fkd-audit.json
python data_tools.py freeze     -c config.json --files data\fkd\fkd_v1.jsonl data\splits\split_v1.json --out docs\trace-data.md
```

## 3 判据（什么时候算过）

- `overlap` **退出码 0** 且打印 `overlap=0` → P4 通过；否则按"剔除重叠视频"处置并写 `docs/data-overlap.md`。
- `split_v1.json` 里 `asserts.test_train_disjoint` 与 `asserts.train_val_disjoint` 均为 `true`。
- `fkd-score` 一致率 **≥85%** → P1 通过；否则按三级处置（改指南重标 / 局部重标 / 换标注器）。
- `trace-data.md` 里每个文件都有 16 位哈希与时间 → P7 冻版成立。

## 4 冒烟测试（已验证）

fixture：4 个训练视频目录 + 2 条 test 清单 + 2 条 FKD；结果：

```
inventory : ffpp_frames files=4 | fkd lines=2
overlap   : test_videos=2  train_videos=4  overlap=0      → 退出码 0
split     : train=3 val=1 test_reserved=2                 → asserts 全 true
fkd-audit : 总量=2 抽取=2                                  → CSV 表头正确（UTF-8-SIG，Excel 友好）
freeze    : fkd_v1.jsonl  f5feccf91e17f109  0.0 MB
```

复现：`python _agent\runs\2026-12-09-读VRAG材料\smoke_data_tools.py`

## 5 已知边界（别拿它当万能的）

- `overlap` 只比较 **video_id**，不比较同源不同裁剪的"准重叠"（例如同一视频的不同分辨率版本）——若数据源混用，需人工再核一次。
- `split` 不按类别分层；若某源正负样本极不平衡，需手工调整（或在 config 里加 `stratify` 字段后改代码）。
- `freeze` 只算哈希，不判断"该不该冻"；冻版时机按 P7（12/21 首冻）。
