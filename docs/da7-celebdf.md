# DA7 跨库子集：拿到了，但不是 CDF-v2

> 一句话：**跨库数据这一项做完了，但目标里写的"CDF-v2 200 视频"没做到，也不该装作做到。**
> 拿到的是一个**来源未确认的第三方 celeb-df 镜像**，37 个视频、10,135 帧、真/假双标签。

## 1 下载与可达性（实测，不是估计）

| 目标 | 结果 |
|---|---|
| `download.pytorch.org`（ResNet/CLIP 权重） | **超时**，拿不到 |
| `files.pythonhosted.org`（pip 默认源） | **超时** |
| `pypi.tuna.tsinghua.edu.cn` | **12.1 MB/s** ✅（pyarrow 29.1 MB 秒装） |
| `hf-mirror.com` 小文件 | ✅ 可用 |
| `hf-mirror.com` LFS 大文件 | 0.023 → **0.303 MB/s**（连接预热后升速，127 MB 实耗 ~9 min） |

结论：**镜像选对就能下载。** 之前判断"127 MB 要 85 分钟"是按瞬时首块速率外推的，
实际预热后快 12 倍——这条也说明"用第一块测带宽"会系统性低估。

工具：`fetch_resume.py`（Range 分块 4 MB + checkpoint + 退避重试）。本机无 curl/wget/aria2c。

## 2 这个 parquet 到底是什么

```
行数 10,165 ｜ 行组 102 ｜ 列 2
schema: image: struct<bytes: binary, path: string>, label: int64
```

**数据集卡原文**（`README.md` dataset_info）：

```yaml
features:
  - name: label
    dtype:
      class_label:
        names:
          '0': Fake
          '1': Real
```

**这是本轮最危险的一处**：`0 = Fake`、`1 = Real`，而本仓库统一约定 `1 = fake / 0 = real`。
按直觉假设 0=real 会把 9,985/180 读成"真多假少"，本文档、`h-d3-verdict.md`、
台账里所有相关结论会**整体翻转**。所以映射写死在 `LABEL_MAP = {"0": 1, "1": 0}`，
并在 selftest 里加了**反向对照**（若映射被写成恒等，断言必炸）。

## 3 清洗（三种脏数据，各按一种规则）

| 问题 | 数量 | 处理 |
|---|---|---|
| 同一 `path` 被标了两个互斥标签（如 `00010_1.jpg` 既是 0 又是 1） | **15 条路径 / 30 行** | **整组剔除**，不猜哪边对 |
| 同标签的完全重复行 | 0 | 去重 |
| 缺字节或空 path | 0 | 剔除 |

清洗后 **10,135 条 / 37 个 video_id**。

## 4 产物

| 项 | 值 |
|---|---|
| 索引 | `05_代码与实验/data/splits/celebdf_subset_v1.csv`（行级 `bytes_sha16` 逐条自证） |
| 像素 | `数据集/celebdf/frames/**`（10,135 张 224×224 JPEG） |
| 划分 | `splits/split_v1_celebdf.json`，`sha256_16 = a28ccb5008903469`，**video 级不重叠** |
| 划分规模 | train 26 视频 / 7,595 帧（real 110, fake 7,485）；val 4 / 810（20/790）；test 7 / 1,730（35/1,695） |
| 方法分布 | `wavtolip` 6,625 ｜ `unknown` 2,350 ｜ `faceswap` 1,160 |
| 标签分布 | **fake 9,970 / real 165（fake 占 98.4%）** |
| 校验 | `build_celebdf_subset.py verify` → **10,135 条，问题 0** |

## 5 必须写进报告的三条限制

### 5.1 不是 CDF-v2，别写成 CDF-v2

仓库名自称 `celeb-df-image-dataset`，但文件名是 `00001_id00220_wavtolip_1.jpg` 这种
**DFDC 风格**（`id` + 生成方法），另有 `CMxIX3absYM` 这类 YouTube ID。
两种命名体系混在一起，真实血缘无法确认。文档里一律称
**"来源未确认的第三方 celeb-df 镜像"**，不与论文的跨库数字并列比较。

### 5.2 规模只有 37 个视频，不是 200

目标里写的"CDF-v2 200 视频"在本数据上**不可能满足**。按实报 37，不凑数、
也不把同一视频的多帧当成多个视频充数。

### 5.3 极端不平衡（real 仅 165）

`real 165 / fake 9,970`。任何在这上面算的总体准确率都毫无意义（全猜 fake 得 98.4%）。
所以 H-D3 的测量里 real 臂单独成臂（n=35 in test），并且**只报分臂命中率、不报总体准确率**。

## 6 顺手得到的一条方法学发现：224×224 单帧，人手也判不出来

抽了 3 张做人工目视核查（`_agent/runs/2026-12-09-数据侧测量/check_*.png`）：

| 文件 | 标签 | 目视结论 |
|---|---|---|
| `00001_1.jpg` | real（raw 1） | 真实拍摄的采访截帧，未见合成痕迹 |
| `00001_id00220_wavtolip_1.jpg` | fake（raw 0） | **"更倾向真实拍摄"**——嘴部偏软、牙齿细节缺失，但都可归因于低分辨率与压缩 |
| `00001_id05252_CMxIX3absYM_faceswap_1.jpg` | fake（raw 0） | 同上，单帧无可判定痕迹 |

也就是说：**Wav2Lip 类口型生成在 224×224 单帧上，人眼（含视觉模型）判不出真伪。**
这直接支撑 `annotation-guide.md` 里"时序闪烁 N/A、单帧不可判"的设定，
也再次说明 H-D1 的维度难度差异**必须靠高质量局部伪影数据**（FF++ 各方法局部伪影），
而不是这类低分辨率单帧。

## 7 复现

```bash
cd 05_代码与实验/data
python fetch_resume.py "<hf-mirror parquet URL>" "D:/.../数据集/celebdf/test-00000-of-00001.parquet"
python build_celebdf_subset.py selftest     # 8 条断言（含标签映射反向对照）
python build_celebdf_subset.py build
python build_celebdf_subset.py verify       # 10,135 条，问题 0
```

日志：`_agent/runs/2026-12-09-跨库与HD3/05~07_*.log`（均 `exit=0`）。
台账已入账 4 行（DA7）：保留行数 10,135 / 唯一视频 37 / fake 占比 0.9837 / 冲突路径 15。
