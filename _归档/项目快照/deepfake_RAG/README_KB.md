# 知识库构建

| 子目录 | 内容 |
|---|---|
| `clip_finetune/` | SVD-CLIP 微调（train_effort.py、run.sh、setup.sh） |
| `build_db/` | 用训练好的权重提特征、建 FAISS 库（build_db.py） |
| `fkd/` | FKD 合并/标签审计/外部数据 adapter（build_fkd.py、audit_labels.py、download_external.py） |
| `annotation/` | 标注生成（预留） |

输出 KB 放 `knowledge_base/`；权重放 `models/clip/`。
