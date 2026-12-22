# DA4 交接单：FKD 先验标注已落盘（800/800），目视复核 60 张已做（2026-12-22）

> 状态：**方法先验标注已完成**（`fkd_v1_sowaiba_400pairs_annotated.jsonl`，`region`/`artifact_desc` 覆盖 800/800，
> `annotation_source: method-prior-v1`、`needs_visual_check: true`）；**目视复核 60/60 已做**（2026-12-22，三批盲判并账；detect 0.5667 / false_alarm 0.3667 / 看不出 5，按预注册判「该样本量下目视证据不足」）。
> 这一步是 `02` 角色的活，我只负责「让标注可执行、可核对、可判分」。
> 生成：2026-12-09 21:15。冻版哈希见 `docs/trace-data-fkd.md`。

---

## 1 现在盘上有什么

| 文件 | 条数 | 说明 | `sha256_16` |
|---|---|---|---|
| `05_代码与实验/data/fkd/fkd_v1_sowaiba_400pairs.jsonl` | **800**（400 真 / 400 假） | **主用**：同一个人换脸前后的成对图，真伪比 **1.00** | `61f04ccc9f6c7f7a` |
| `05_代码与实验/data/fkd/fkd_v1_fake_half.jsonl` | 1,000（全假） | 备用：FF++ DeepFakeDetection 帧，**无真图配对** | `76c7de7771bee5a3` |

两条都是 **`status: pending-annotation`**——`region` 与 `artifact_desc` 为空。
`contract_lint fkd` 对它们判 **FAIL=0**，并聚合报一条「待人工标注」。

**为什么留空**：这两列是**证据内容**，必须人看图写。脚本代填等于伪造证据，
直接违反硬约束 #2（每个数字回到日志与代码）。所以工具只填能机械确定的字段：

| 字段 | 谁填 | 内容 |
|---|---|---|
| `fkd_id` | 脚本 | `fkd_` + `image_path` 的 sha256 前 8 位（可复算） |
| `source_video` | 脚本 | 索引里的真实 video_id / 配对 id |
| `label` | 脚本 | 索引里的真实标签 |
| `image_path` | 脚本 | 相对路径，像素已验证存在且可解码 |
| `method` | 脚本 | `inswapper_128` / `DeepFakeDetection` |
| **`region`** | **人** | 伪影在哪个部位（写法见 `docs/annotation-guide.md` §3） |
| **`artifact_desc`** | **人** | 什么伪影（写法见 §4，必须含位置词 + 现象词） |

---

## 2 标注怎么跑（四步）

```powershell
cd 课题\05_代码与实验\data

# 1) 出双盲抽检表（A/B 两份，行序不同）
python data_tools.py fkd-audit fkd\fkd_v1_sowaiba_400pairs.jsonl -n 100 --outdir ..\..\docs\audit

# 2) 两人各自看 docs\annotation-guide.md，各自独立填
#    fkd-audit_A.csv  → 标注人 1
#    fkd-audit_B.csv  → 标注人 2
#    只填 region_ok / desc_specific / artifact_exists / note 四列

# 3) 合并（按 item_id 对齐，不依赖行序）
python data_tools.py fkd-merge --a ..\..\docs\audit\fkd-audit_A.csv --b ..\..\docs\audit\fkd-audit_B.csv --out ..\..\docs\audit\merged.csv

# 4) 算分（每维度 raw + κ + bootstrap 95% CI）
python label_audit.py --csv ..\..\docs\audit\merged.csv --json-out ..\..\docs\fkd-audit.json
```

**判据（P1）**：每个维度 **raw ≥85% 且 Cohen's κ ≥0.60**，三维度**分别报**，不合并。

---

## 3 我这边能提前说的四个风险（别到判分时才发现）

### 3.1 `inswapper_128` 的 region 会很粗

这套数据是**整张脸替换**（inswapper_128 把目标脸整块换成源脸），不像 FF++ 的分方法伪影
（FaceSwap 主要在下颌边界、NeuralTextures 主要在眼周与嘴）。后果：

> **`region` 维度上两人可能都写「整脸/脸颊」，κ 会虚高** —— 那不是"标注一致"，是"没什么可分歧的"。

所以 H-D1（区域 κ 显著低于伪影存在 κ）**在这个数据上倾向于不成立**。
若要在 H-D1 上得到有意义的结果，需要**分方法局部伪影**的数据（FF++ 的 FaceSwap / NeuralTextures 帧），
而这批帧的完整包 17.9 GB 在实测 0.08 MB/s 下拿不到。

**这不是推迟，这是一个已经可以写进报告的结论**：数据粒度决定了假设可否被检验。

### 3.2 备用那 1,000 条是单类

`fkd_v1_fake_half.jsonl` 全是 FAKE，`real=0`。`contract_lint` 会警告「1:1 配对未完成」。
**不要**拿它单独进 Stage-2——没有真图，检索库会退化成"所有证据都说假"。

### 3.3 尺度问题

Sowaiba 图是原尺寸人脸（约 200–500 px），对比 `docs/annotation-guide.md` 里按 FF++ 224×224 写的
「个位数像素级伪影」判据——**这条判据在这批数据上要放宽**。已在指南 §7 列为第 1 个会拉低 κ 的因素。

### 3.4 规模远低于论文

论文 FKD ≈18,000 条。现在 800 条 = **4.4%**。
`contract_lint` 会一直警告「< 17,000」。这是**已知且已声明的差距**，
报告里必须写成"按课程规模缩减"，不能写成"复现了 FKD"。

---

## 4 标注完成后我会做什么

1. 把 `region` / `artifact_desc` 填进 jsonl，`status` 改 `annotated`
2. 重跑 `contract_lint fkd` → 期望 WARN 只剩「条数 < 17,000」
3. 用 `fcot_stats.py` 建 F-CoT 三类（Type-3 ≥20%，走 `boost` 的 wrong_class 弱标签）
4. 冻版 + 哈希进 `docs/trace-data.md`，并按 P7 通知 A 与 C

**在 §1 的判据全绿之前，任何一个 FKD 数字都不进 `results/results.json`**（I7 会拒写）。
