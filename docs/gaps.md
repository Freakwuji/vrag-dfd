# 研究缺口与文献覆盖分析（G1 材料）

> 本文件由 `05_代码与实验/data/build_gaps.py` 从 `docs/literature.json` **现算生成**，重跑即刷新；所有计数与「清单里有没有某篇」的判定都由脚本核过，不是手写。

## 1 G1 判定要件

| 要件 | 要求 | 实测 | 判定 |
|---|---|---|---|
| 文献条数 | ≥ 30 | **103** 条（课程清单 95 + 清单外补充 8） | ✅ |
| 可解析 id | 能落到 DOI / arXiv | **99**（96.1%）= DOI 95 + arXiv 4 | ✅ |
| 未命中 | 需逐条给原因 | 4 条（见 §5） | ✅ 已列 |
| 清单外补充 | 与本题直接相关 | 8 篇，全部取到 id（§4） | ✅ |

id 口径：Crossref / OpenAlex 双源，标题词集合 Jaccard ≥ 0.90 才认；低于阈值一律记未命中，不写「大概是它」。

## 2 清单覆盖画像（多标签，故各行之和 > 103）

| 主题 | 条数 | 占清单 |
|---|---|---|
| 语音伪造 / 语音转换 / 音频深伪 | 35 | 34% |
| 越狱 / 提示注入 / 对抗攻击 | 31 | 30% |
| 人脸伪造检测 / 深伪检测 | 28 | 27% |
| 机器生成文本检测 | 11 | 11% |
| 假新闻 / 多模态虚假信息 | 10 | 10% |
| 跨域 / 跨库 / 泛化 | 10 | 10% |
| 其他 | 10 | 10% |
| 数据集 / 基准 | 9 | 9% |
| 隐私 / 防御 / 防护 | 8 | 8% |
| 可解释 / 证据链 / MLLM 判定 | 4 | 4% |
| 检索增强 / RAG / 知识注入 | 3 | 3% |

## 3 缺口：清单覆盖了什么、没覆盖什么

画像很清楚：**假新闻 / 机器生成文本 / 语音深伪 / 越狱防御** 是这份清单的重心，而本课题要的**「取证知识库 + 检索证据 + 证据可核验」这一条线基本是空的**。逐条核对如下（右列是脚本在 103 条标题里搜的结果，不是我的印象）：

| 本课题必需 | 课程清单里有没有（不含 §4 补充） | 命中条目 |
|---|---|---|
| Effort（SVD 检索骨干） | **无** | — |
| KFD | **无** | — |
| M2F2-Det | **无** | — |
| χ²-DFD / X2-DFD | **无** | — |
| Celeb-DF（CDF-v1/v2） | **无** | — |
| FFIW | **无** | — |
| WildDeepfake | **无** | — |
| DFDC | **无** | — |

由此得到数据侧的四个真空，每个都对应一条我要验的假设：

| # | 缺口 | 为什么是缺口 | 我用什么填 |
|---|---|---|---|
| G-1 | 检索**证据质量**几乎无人量化 | 清单里检索类条目谈的是「用检索提升效果」，很少单独报 top-1 相对随机基线的提升 | E1a/b/c 四臂 + 置换零假设上界（H-D3） |
| G-2 | 划分粒度造成的**泄漏量**极少被量化 | 跨库泛化被反复讨论，但「同一视频的不同帧分两侧」这件事很少给数字 | H-D2：帧级 vs 视频级泄漏率对照 |
| G-3 | 推理数据的**类型配比**效应基本没人报 | F-CoT 三类（共现/纠错/对抗）里对抗型占多少，论文只给一个数 | H-D4：Type-3 20% vs 40% 两臂 |
| G-4 | 跨库评测**样本量普遍偏小且不声明** | 清单里数据集条目报规模，但很少说明「每库取多少视频」这一层 | DA7：按实报 37 个视频，不冒充 200 |

## 4 清单外补充 8 篇（本课题直接依赖，课程清单未含）

标题与出处逐字取自论文自身的 References 段（`04_提取文本/03_arXiv.txt` 的 [7] [9] [13] [25] [50] [52] [58] [60]），再经 Crossref / OpenAlex / arXiv `id_list` 复核取回 id。

| ref_id | 标题 | id | 为什么必须补 |
|---|---|---|---|
| S4-01 | Orthogonal subspace decomposition for generalizable ai-generated image detecti | `2411.15633` | Effort：论文的默认检索骨干（SVD 正交子空间分解） |
| S4-02 | Unlocking the capabilities of large vision-language models for generalizable a | `2503.14853` | KFD：通用伪造知识注入 LVLM |
| S4-03 | Rethinking vision-language model in face forensics: Multi-modal interpretable  | `10.1109/cvpr52734.2025.00019` | M2F2-Det：多模态可解释伪造检测（CVPR 2025） |
| S4-04 | X2-DFD: A framework for explainable and extendable deepfake detection | `2410.06126` | χ²-DFD：MLLM + 外部检测器互补 |
| S4-05 | Celeb-df: A large-scale challenging dataset for deepfake forensics | `10.1109/cvpr42600.2020.00327` | CDF-v1/v2：论文的跨库评测主集 |
| S4-06 | Face forensics in the wild | `10.1109/cvpr46437.2021.00572` | FFIW：跨库兜底候选 |
| S4-07 | Wilddeepfake: A challenging real-world dataset for deepfake detection | `10.1145/3394171.3413769` | WDF：跨库兜底候选 |
| S4-08 | The deepfake detection challenge (dfdc) dataset | `2006.07397` | DFDC：论文跨库评测集之一 |

## 5 未命中条目及原因

| ref_id | 标题 | 推测原因 |
|---|---|---|
| T1-07 | Cross-Domain Fake News Detection based on Dual-Granularity Adver | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-27 | PSO-based Black-box Adversarial Patch Attack against Face Recogn | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-06 | ReFlow-VC: Zero-shot Voice Conversion Based on Rectified Flow an | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-29 | Defending Speech-enabled LLMs Against Adversarial Jailbreak Thre | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |

## 6 诚实声明

- 本节判定的是**书目可解析性**，不是「这些文献我都读过全文」。读过全文的只有 VRAG-DFD 本体与其复现规格；其余按题目与摘要归类。
- id 来自第三方索引，与课程清单的原始写法可能有个别出入；凡 Jaccard < 0.90 一律没写 id，所以宁可少 4 条也不错标。
- 补充 8 篇的作用是**让复现依赖可追溯**，不是把它们当作创新点来源。

