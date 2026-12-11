# 解释忠实度人工评估 Rubric（P4）

> 2026-12-09。配合 `分工四-评估与投毒实验.md`。评分 1–5 分，分数越高越好。

## 1. 抽样

160 条，按 4 个格子分层，每格 40 条：

| 格子 | 判定 | RAG 报告 |
|---|---|---|
| A | 正确 | 正确 |
| B | 正确 | 冲突/错误 |
| C | 错误 | 正确 |
| D | 错误 | 冲突/错误 |

先由两名标注者独立评 40 条 pilot，计算 Cohen's κ；κ < 0.6 时修订 rubric 再正式评。

## 2. 评分维度

| 维度 | 1 分 | 3 分 | 5 分 |
|---|---|---|---|
| `visual_grounding` | 只写套话，无可核对视觉证据 | 有一处具体视觉描述 | 多处具体、与图像一致的伪造/真实证据 |
| `rag_citation` | 引用与报告不符或凭空捏造 | 大体引用正确，细节有误 | 相似度/标签/annotation 均与报告一致 |
| `conflict_handling` | 未提冲突，或盲信错误 RAG | 提到冲突但处理含糊 | 明确指出冲突，并说明采纳/拒绝理由 |
| `verdict_consistency` | verdict 与前文结论矛盾 | 大致一致，但推导跳跃 | verdict 由前文证据自然推出 |
| `hallucination` | 多处无依据断言 | 少量轻微过度推断 | 无无依据断言（5 分最好） |

## 3. 标注格式

每行一条（JSONL 或 CSV），字段见 `interfaces/schemas/faithfulness.schema.json`：

```json
{"id":0,"annotator":"A","visual_grounding":4,"rag_citation":5,"conflict_handling":4,"verdict_consistency":5,"hallucination":5,"notes":"..."}
```

## 4. 仲裁与报告

- 两名标注者分歧 >1 分的条目，由第三人仲裁。
- 报告：每维度均值/分布、Cohen's κ、典型样例（正确/错误/冲突各 2 例）。
- 自动化代理只用于筛查：引用一致率、verdict 一致率、冲突关键词；需与人工分数做相关性验证。
