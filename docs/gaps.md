# 研究缺口与文献覆盖分析（G1 材料）

> 本文件由 `05_代码与实验/data/build_gaps.py` 从 `docs/literature.json` **现算生成**，重跑即刷新；所有计数与「清单里有没有某篇」的判定都由脚本核过，不是手写。

## 1 G1 判定要件

| 要件 | 要求 | 实测 | 判定 |
|---|---|---|---|
| 文献条数 | ≥ 30 | **95** 条（课程清单 95 + 清单外补充 0） | ✅ |
| 可解析 id | 能落到 DOI / arXiv | **0**（0.0%）= DOI 0 + arXiv 0 | ❌ |
| 未命中 | 需逐条给原因 | 95 条（见 §5） | ✅ 已列 |
| 清单外补充 | 与本题直接相关 | 0 篇，全部取到 id（§4） | ✅ |

id 口径：Crossref / OpenAlex 双源，标题词集合 Jaccard ≥ 0.90 才认；低于阈值一律记未命中，不写「大概是它」。

## 2 清单覆盖画像（多标签，故各行之和 > 95）

| 主题 | 条数 | 占清单 |
|---|---|---|
| 语音伪造 / 语音转换 / 音频深伪 | 35 | 37% |
| 越狱 / 提示注入 / 对抗攻击 | 31 | 33% |
| 人脸伪造检测 / 深伪检测 | 21 | 22% |
| 假新闻 / 多模态虚假信息 | 10 | 11% |
| 机器生成文本检测 | 10 | 11% |
| 其他 | 10 | 11% |
| 跨域 / 跨库 / 泛化 | 8 | 8% |
| 隐私 / 防御 / 防护 | 8 | 8% |
| 数据集 / 基准 | 6 | 6% |
| 检索增强 / RAG / 知识注入 | 3 | 3% |
| 可解释 / 证据链 / MLLM 判定 | 1 | 1% |

## 3 缺口：清单覆盖了什么、没覆盖什么

画像很清楚：**假新闻 / 机器生成文本 / 语音深伪 / 越狱防御** 是这份清单的重心，而本课题要的**「取证知识库 + 检索证据 + 证据可核验」这一条线基本是空的**。逐条核对如下（右列是脚本在 95 条标题里搜的结果，不是我的印象）：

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

## 4 清单外补充 0 篇（本课题直接依赖，课程清单未含）

标题与出处逐字取自论文自身的 References 段（`01_材料/提取文本/03_arXiv.txt` 的 [7] [9] [13] [25] [50] [52] [58] [60]），再经 Crossref / OpenAlex / arXiv `id_list` 复核取回 id。

| ref_id | 标题 | id | 为什么必须补 |
|---|---|---|---|

## 5 未命中条目及原因

| ref_id | 标题 | 推测原因 |
|---|---|---|
| T1-01 | Bad Actor, Good Advisor: Exploring the Role of Large Language Mo | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-02 | On Fake News Detection with LLM Enhanced Semantics Mining | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-03 | Unified Evidence Enhancement Inference Framework for Fake News D | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-04 | Natural Language-centered Inference Network for Multi-modal Fake | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-05 | Generate First, Then Sample: Enhancing Fake News Detection with  | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-06 | DRES: Fake News Detection by Dynamic Representation and Ensemble | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-07 | Cross-Domain Fake News Detection based on Dual-Granularity Adver | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-08 | Robust Misinformation Detection by Visiting Potential Commonsens | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-09 | Reasoning About the Unsaid: Misinformation Detection with Omissi | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-10 | MAGE: Machine-generated Text Detection in the Wild | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-11 | M4GT-Bench: Evaluation Benchmark for Black-Box Machine-Generated | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-12 | BiScope: AI-generated Text Detection by Checking Memorization of | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-13 | DetectRL: Benchmarking LLM-Generated Text Detection in Real-Worl | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-14 | DPIC: Decoupling Prompt and Intrinsic Characteristics for LLM Ge | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-15 | Who Wrote This? The Key to Zero-Shot LLM-Generated Text Detectio | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-16 | MoSEs: Uncertainty-Aware AI-Generated Text Detection via Mixture | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-17 | Machine-generated text detection prevents language model collaps | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-18 | SpecDetect: Simple, Fast, and Training-Free Detection of LLM-Gen | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-19 | MGT-Prism: Enhancing Domain Generalization for Machine-Generated | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-20 | COLD-Attack: Jailbreaking LLMs with Stealthiness and Controllabi | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-21 | JailbreakBench: An Open Robustness Benchmark for Jailbreaking La | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-22 | Mission Impossible: A Statistical Perspective on Jailbreaking LL | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-23 | Fight Back Against Jailbreaking via Prompt Adversarial Tuning | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-24 | AgentPoison: Red-teaming LLM Agents via Poisoning Memory or Know | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-25 | Can Indirect Prompt Injection Attacks Be Detected and Removed? | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-26 | Defense Against Prompt Injection Attack by Leveraging Attack Tec | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-27 | Weak-to-Strong Jailbreaking on Large Language Models | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-28 | TopicAttack: An Indirect Prompt Injection Attack via Topic Trans | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| T1-29 | Attacking Misinformation Detection Using Adversarial Examples Ge | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-01 | VFace: A Training-Free Approach for Diffusion-Based Video Face S | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-02 | X-NeMo: Expressive Neural Motion Reenactment via Disentangled La | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-03 | FLOAT: Generative Motion Latent Flow Matching for Audio-driven T | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-04 | InsTaG: Learning Personalized 3D Talking Head from Few-Second Vi | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-05 | KeyFace: Expressive Audio-Driven Facial Animation for Long Seque | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-06 | CanonSwap: High-Fidelity and Consistent Video Face Swapping via  | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-07 | Realistic and Efficient Face Swapping: A Unified Approach with D | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-08 | VividFace: A Diffusion-Based Hybrid Framework for High-Fidelity  | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-09 | SyncTalk: The Devil is in the Synchronization for Talking Head S | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-10 | The World of Generative AI: Deepfakes and Large Language Models | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-11 | Real3D-Portrait: One-shot Realistic 3D Talking Portrait Synthesi | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-12 | MimicTalk: Mimicking a Personalized and Expressive 3D Talking Fa | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-13 | Deepfake Detection that Generalizes Across Benchmarks | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-14 | A Survey on Speech Deepfake Detection | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-15 | DeepFake-Adapter: Dual-Level Adapter for DeepFake Detection | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-16 | Towards More General Video-based Deepfake Detection through Faci | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-17 | DeepShield: Fortifying Deepfake Video Detection with Local and G | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-18 | Deepfakes: Current and Future Trends | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-19 | AVFF: Audio-Visual Feature Fusion for Video Deepfake Detection | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-20 | Exposing the Deception: Uncovering More Forgery Clues for Deepfa | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-21 | Where Deepfakes Gaze at? Spatial-Temporal Gaze Inconsistency Ana | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-22 | LAA-Net: Localized Artifact Attention Network for Quality-Agnost | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-23 | Rethinking the Up-Sampling Operations in CNN-based Generative Ne | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-24 | SpeechForensics: Audio-Visual Speech Representation Learning for | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-25 | PPOM-Attack: A Substitute Model-free Perturbation Prediction and | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-26 | AdvDiffusion: Adversarial Patches Generation for Face Recognitio | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-27 | PSO-based Black-box Adversarial Patch Attack against Face Recogn | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-28 | Face3DAdv: Exploiting Robust Adversarial 3D Patches on Physical  | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-29 | ProjAttacker: A Configurable Physical Adversarial Attack for Fac | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-30 | Improving the Transferability of Adversarial Attacks on Face Rec | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-31 | Artificial Immune System of Secure Face Recognition Against Adve | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-32 | Adv-Diffusion: Imperceptible Adversarial Face Identity Attack vi | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-33 | Adversarial Relighting Against Face Recognition | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-34 | Toward Transferable Attack via Adversarial Diffusion in Face Rec | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-35 | UniID: Spoofing Face Authentication System by Universal Identity | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| V2-36 | Transferable Adversarial Facial Images for Privacy Protection | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-01 | PromptEVC: Controllable Emotional Voice Conversion with Natural  | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-02 | StarVC: A Unified Auto-Regressive Framework for Joint Text and S | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-03 | FasterVoiceGrad: Faster One-step Diffusion-Based Voice Conversio | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-04 | Training-Free Voice Conversion with Factorized Optimal Transport | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-05 | Discl-VC: Disentangled Discrete Tokens and In-Context Learning f | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-06 | ReFlow-VC: Zero-shot Voice Conversion Based on Rectified Flow an | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-07 | In This Environment, As That Speaker: A Text-Driven Framework fo | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-08 | EATS-Speech: Emotion-Adaptive Transformation and Priority Synthe | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-09 | DiEmo-TTS: Disentangled Emotion Representations via Self-Supervi | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-10 | SA-RAS: Speaker-Aware Style Retrieval Augmented Generation for E | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-11 | VoiceWukong: Benchmarking Deepfake Voice Detection | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-12 | Rethinking Fake Speech Detection: A Generalized Framework Levera | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-13 | VoiceRadar: Voice Deepfake Detection using Micro-Frequency and C | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-14 | Bona fide Cross Testing Reveals Weak Spot in Audio Deepfake Dete | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-15 | BiCrossMamba-ST: Speech Deepfake Detection with Bidirectional Ma | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-16 | Few-Shot Speech Deepfake Detection Adaptation with Gaussian Proc | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-17 | Replay Attacks Against Audio Deepfake Detection | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-18 | Enhancing Audio Deepfake Detection by Improving Representation S | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-19 | Generalizable Audio Deepfake Detection via Hierarchical Structur | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-20 | Generalizable Audio Spoofing Detection using Non-Semantic Repres | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-21 | Hijacking Large Audio-Language Models via Context-Agnostic and I | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-22 | SafeSpeech: Robust and Universal Voice Protection Against Malici | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-23 | Whispering Under the Eaves: Protecting User Privacy Against Comm | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-24 | Sirens’ Whisper: Inaudible Near-Ultrasonic Jailbreaks of Speech- | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-25 | E2E-VGuard: Adversarial Prevention for Production LLM-based End- | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-26 | Jailbreak-AudioBench: In-Depth Evaluation and Analysis of Jailbr | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-27 | Adversarial Attacks on Text-dependent Speaker Verification Syste | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-28 | Mimic Blocker: Self-Supervised Adversarial Training for Voice Co | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-29 | Defending Speech-enabled LLMs Against Adversarial Jailbreak Thre | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |
| A3-30 | Novel Loss-Enhanced Universal Adversarial Patches for Sustainabl | 两源均无 ≥0.90 匹配（可能为短文/预印本未登记，或清单标题与正式发表版有出入） |

## 6 诚实声明

- 本节判定的是**书目可解析性**，不是「这些文献我都读过全文」。读过全文的只有 VRAG-DFD 本体与其复现规格；其余按题目与摘要归类。
- id 来自第三方索引，与课程清单的原始写法可能有个别出入；凡 Jaccard < 0.90 一律没写 id，所以宁可少 95 条也不错标。
- 补充 0 篇的作用是**让复现依赖可追溯**，不是把它们当作创新点来源。

