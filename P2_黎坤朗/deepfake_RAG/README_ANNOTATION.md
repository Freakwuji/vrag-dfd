# 标注生成

> `prompts.py` 已从原仓库 `utils/prompt.py` 复制，包含四类伪造指南（DF/FS/F2F/NT）和真实图指南（REAL）。

P2 在这里实现外部数据集的取证 annotation 生成：

- 输入：`data/external/frames/<dataset>/` + label manifest；
- 输出：`data/annotations/annotations_<dataset>.json`，字段见 `interfaces/schemas/annotation.schema.json`；
- 可选：用 VLM/LLM 按论文 prompt 生成 F-CoT/取证描述；成本高时先做 label-only。
