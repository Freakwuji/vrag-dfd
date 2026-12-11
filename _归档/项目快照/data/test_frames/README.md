# FF++ 480 测试帧

- 来源：`data/test.json` 引用的 20 个测试源 / 480 帧。
- 目录结构镜像 `data/images/`，`image_path` 与 `data/test.json` 一致。
- `manifest.csv`：`image_path,label,video_id`。
- 仅用于评估；不要加进 FKD。

```bash
python deepfake_RAG/demo.py retrieve \
  --retrieval data/test.json --k 5
```
