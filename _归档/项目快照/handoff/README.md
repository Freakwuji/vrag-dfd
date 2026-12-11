# 分工分发包

> 2026-12-10。三份方案已按当前 `deepfake_RAG/` 目录重写，交接统一放在每份文档开头。

| 包 | 收件人 | 内容 |
|---|---|---|
| `P2_黎坤朗.zip` | P2 黎坤朗 | `docs/分工二-知识库与数据.md`、`deepfake_RAG/` 建库/训练/标注脚本、`interfaces/`、`configs/`、`utils/prompt.py` |
| `P3_郭羿.zip` | P3 郭羿 | `docs/分工三-检索与重排序.md`、`scripts_run/retrieval_eval.py`、`deepfake_RAG/reranker.py` 等、基线检索结果、`data/test.json` |
| `P4_朱生远.zip` | P4 朱生远 | `docs/分工四-评估与投毒实验.md`、`scripts_run/` 评估脚本、`poisoning/poison.py`、`metrics_ext.py`、Stage2 pilot 结果 |

## 怎么发

- **微信/QQ/邮件**：直接发对应 zip，几 MB，适合单次分发。
- **共享盘/网盘**：把 `handoff/` 整个目录放共享盘，三人各取自己的 zip；需要跑完整代码时再给 `D:/VRAG-LLM-DFD` 的共享路径。
- **Git 私有仓库**（长期协作推荐）：只提交 `docs/`、`interfaces/`、`configs/`、`deepfake_RAG/`（代码）、`scripts_run/`（脚本）；**不要提交** `data/images/`、`models/`、`knowledge_base/`、`data/external/`、`*.pth`、`*.bin`。数据用共享盘/网盘单独给。

## 注意

- zip 是**阅读/对照包**，不是可直接运行的完整仓库（缺 `data/images`、`models/`、`knowledge_base/` 等大文件）。
- 真要跑实验，用共享的 `D:/VRAG-LLM-DFD` 目录；每人按自己文档开头「负责人与交接」一节启动。
- 方案文档有更新时，重新生成 zip 即可；不要各自改一份造成分叉。

## 本机实际体积（2026-12-10）

| 目录 | 大小 | 是否进 zip |
|---|---|---|
| `data/images/` | 9.4 GB | 否 |
| `models/` | 8.7 GB | 否 |
| `knowledge_base/` | 208 MB | 否 |
| `annotations/` | 42 MB | P2 包只放 `annotations_build.json`（压缩后约 1.9 MB） |
| `deepfake_RAG/` | 14 MB | 只放对应角色的脚本 |
| `scripts_run/` | 264 KB | 只放对应角色的脚本 |
| `docs/` | 157 KB | 只放对应分工方案 |
