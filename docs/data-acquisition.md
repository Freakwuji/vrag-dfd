# 数据获取记录（自主获取，2026-12-09）

> 目的：把 `docs/data-availability.md` 里「`数据集/` 为空」变成「已获取哪些、各自能测什么、不能测什么」。
> **每个数字都是本机实测**，不是估计。获取脚本 `05_代码与实验/data/hf_fetch.py`（自测 2 条）。

---

## 0 网络实测结论（决定了策略）

| 端点 | 结果 | 吞吐 |
|---|---|---|
| `huggingface.co` | 连接超时 | — |
| `hf-mirror.com` 小文件 / API | 可用 | 正常 |
| `hf-mirror.com` LFS 大文件 | 重定向到 `cas-bridge.xethub.hf.co` | **0.08 MB/s** |
| `raw.githubusercontent.com` | 可用 | 正常 |
| `pypi.org` | 连接失败（需换国内镜像） | — |

**推论**：17.9 GB 的 FF++ 完整 zip 在 0.08 MB/s 下需 **62 小时**，不可行。
策略改成：**只要小文件 + 高并发凑单流慢**，并优先拿「清单类」数据（元数据比像素便宜得多）。

---

## 1 已获取清单

| # | 资源 | 来源 | 门控 | 许可 | 体积 | 状态 |
|---|---|---|---|---|---|---|
| S1 | **FF++ 官方划分清单** train/val/test | GitHub `ondyari/FaceForensics` `dataset/splits/` | 无 | 随仓库 | 15 KB | ✅ 已落盘 |
| S2 | **Sowaiba01/Deepfake** metadata（5352 对） | hf-mirror | 无 | MIT | 0.45 MB | ✅ 已落盘 |
| S3 | Sowaiba01/Deepfake 图像（fake/ + real/） | hf-mirror | 无 | MIT | ~52 MB 起（每侧 ≥1000 张，README 称 5426/侧） | ⏳ 后台下载 |
| S4 | SUJAY2000/faceforensics-images（DeepFakeDetection 1000 帧） | hf-mirror | 无 | 未标 | 13.95 MB | ⏳ 后台下载（254/1000） |
| S5 | SUJAY image_dataset_metadata.csv | hf-mirror | 无 | 未标 | 24.4 MB | ⏳ 后台下载 |
| R1 | KoreaPeter/faceforensics-c23（**真 FF++ C23**，含 frames parquet + 元数据 CSV） | hf-mirror | **auto（需登录接受 FF++ ToS）** | other | 9.7 GB frames | ⛔ 403 |
| R2 | bitmind/FaceForensicsC23（FF++ C23 完整 zip） | hf-mirror | 无 | 未标 | **17.9 GB** | ⛔ 0.08 MB/s 不可行 |
| R3 | Ella4839/DeepfakeBench（Celeb-DF-v2 / DFDC / DFDCP 三个 zip） | hf-mirror | 无 | 未标 | **53 GB** | ⛔ 同上 |

`R*` = 想要但拿不到；`S*` = 实际到手。

---

## 2 每个数据集能测什么、不能测什么（关键）

### S1 FF++ 官方划分 — **能测 DA3 与「源级 vs 视频级」两通道**

实测（`build_split_ffpp.py` 输出）：

| 集合 | 对数 | 视频 | 源 |
|---|---|---|---|
| train | 360 | 360 | 360 |
| val | 70 | 70 | 70 |
| test | 70 | 70 | 70 |

- 视频级重叠 `train∩val / train∩test / val∩test` = **0 / 0 / 0**
- 源级重叠 = **0 / 0 / 0**
- 判决 **PASS**（`splits/split_v1_ffpp.json`，`sha256_16 = 4363b49e0a6d5ad4`）

> **口径提醒（重要，别用错）**：清单每元素是 `[source, target]` 对，FF++ 实际有 5 种篡改方法作用于同一对，
> 所以每对在磁盘上对应 5 个文件。划分按**对**管理 → 5 个文件必在同一集合，不跨集合。
> 因此 `source_multiple.max_files_per_source = 1` **只描述清单本身**，不代表磁盘上每源只有 1 个文件。

**它不能测什么**：没有像素，测不了任何需要图像的东西（FKD、检索、AUC）。

### S2 Sowaiba01 metadata（5352 对真/假） — **能测：配对结构；不能测：身份泄漏**

实测列：`id, fake_file, real_file, method, source_identity, target_face, label_fake, label_real`
method 全为 `inswapper_128`（InsightFace 人脸替换，2024–2026 主流 deepfake App 同款）。

**发现一个必须记录的数据属性**：

| 列 | 唯一值 / 5352 行 | 重复率 | 每身份最多图数 |
|---|---|---|---|
| `target_face` | 5299 | 1.0% | **2** |
| `source_identity` | 5294 | 1.1% | **2** |

→ **这个数据集里几乎每个人只出现一次**。后果：

- identity 级划分做出来后，可用身份只剩 **53 / 5299**（要求每身份 ≥2 图），丢弃 5246 个；
  实际 split = train 37 身份 / 148 图、val 5 / 20、test 11 / 44（`splits/split_v1_identity.json`）
- **H-D2「帧级划分高估」在这个数据集上无法测**——因为身份不重复，「帧级 vs 身份级」的区别本身就消失了
- 但它给出一个**反向可报告的结论**：当每个身份只出现一次时，帧级划分**天然无身份泄漏**，
  这解释了为什么很多小数据集上「帧级 vs 视频级」差异为 0，而不是方法没差别

通道 2（`source_identity` 泄漏）实测 **0.0%**（22 张 test 假图的原料脸均未在 train/val 出现），判决 PASS。

### S4 SUJAY DeepFakeDetection 帧 — **能测 H-D2 的泄漏量**

文件名形如 `01_02__meeting_serious__YVGY8LOK_frame0000.jpg` → **同一视频有 10 帧连续编号**。
这是「同一视频的帧被分到两侧」这一泄漏的天然载体，也是 `leak_check.py` 的直接输入。
**泄漏量**可测；**AUC 抬升**需要模型（A 的活），跳过。

---

## 3 由此产生的协议修订

**P4 修订（→ `data-protocol-v1.2`）**

| 项 | v1.1 | v1.2 | 理由 |
|---|---|---|---|
| 划分来源 | 自己 hold out 20 个 FF++ 源 | **官方 train/val/test 清单为准**；20 源 holdout 仅作对照臂 | 官方可引可审计，且与文献可比；自己 holdout 无法与任何已发表数字对齐 |
| 泄漏检查 | 只查视频级 | **视频级 + 源级双通道**，两通道分别报 | 自测证明：源级泄漏时视频级仍为 0，两级不可互替 |
| 身份级数据 | 默认假设身份会重复 | **先统计重复率再决定能否做身份级划分**，重复率≈0 则声明「该数据不支持身份级划分」 | S2 实测重复率 1%，原假设被数据推翻 |

**P5 修订（跨库子集）**：Celeb-DF-v2 完整包 53 GB / 0.08 MB/s 不可行 →
改用 `thenewsupercell/celeb-df-image-dataset` 的 test parquet（127 MB）作为跨域来源，
若仍不可行则按 P5 原约定**声明「口径不可比」**。

---

## 4 复现命令

```powershell
# 1) FF++ 官方划分清单（15 KB，秒级）
Invoke-WebRequest "https://raw.githubusercontent.com/ondyari/FaceForensics/master/dataset/splits/train.json" -OutFile train.json
# val.json / test.json 同理

# 2) 落成契约 split + 双通道泄漏实测
python 05_代码与实验/data/build_split_ffpp.py --splits <dir> --out splits/split_v1_ffpp.json

# 3) 配对集 metadata → identity 级划分
python 05_代码与实验/data/hf_fetch.py run --ds Sowaiba01/Deepfake --path metadata.csv --out <dir>
python 05_代码与实验/data/build_split_identity.py --meta <dir>/metadata.csv --out splits/split_v1_identity.json --manifest splits/manifest_v1.jsonl

# 4) 冻版（写 sha256_16 进 docs/trace-data.md）
python 05_代码与实验/data/data_tools.py freeze --files splits/split_v1_ffpp.json splits/split_v1_identity.json splits/manifest_v1.jsonl --out docs/trace-data.md
```

---

## 5 诚实边界

1. **Sowaiba01 与 SUJAY 都不是 FF++**。Sowaiba 是 inswapper_128 人脸替换产物；SUJAY 是 FF++ 的 DeepFakeDetection 子集帧。
   任何用它们跑出的数字，**不能**与论文的 FF++ 5 个跨库 AUC 直接比较。
2. **FF++ 官方划分清单只给身份，不给像素**。要跑 Stage-1 训练必须有 R1 的 9.7 GB frames（需登录接受 ToS）
   或 R2 的 17.9 GB zip（0.08 MB/s 不可行）。**这一步仍需外部协助**：一个有 HF 账号的人接受 ToS 后
   用高速网络下 R1 的 `frames/*.parquet`（40 个文件，可分批）。
3. **本文所有「实测」都是本机当次运行结果**，日志与命令在本文 §4，可复跑核对。
4. 未验证 SUJAY 的许可（HF 卡片未标）。**只作课程内研究用，不对外分发**。
