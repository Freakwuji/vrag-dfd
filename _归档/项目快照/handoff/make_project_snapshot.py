"""打包「项目结构快照」：只含代码/文档/配置/小结果，不含大模型、图片、FKD、大标注。

默认输出：E:/VRAG-LLM-DFD-handoff-assets/project_snapshot.zip
用法：
  python handoff/make_project_snapshot.py
  python handoff/make_project_snapshot.py --out E:/VRAG-LLM-DFD-handoff-assets/project_snapshot.zip
"""
import argparse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 整个目录不进入快照（内容太大，已在资产包里单独分发）
EXCLUDE_DIRS = {
    "models",
    "data/images",
    "data/test_frames",
    "knowledge_base",
    ".hf_cache",
    ".claude",
    "__pycache__",
    ".git",
    "handoff",
}
# 这些文件仍然放进快照，用来展示目录结构
EXTRA_FILES = [
    "models/README.md",
    "knowledge_base/README.md",
    "data/test_frames/README.md",
    "handoff/README.md",
    "handoff/make_assets.py",
    "handoff/make_project_snapshot.py",
]
# 跳过的大文件/敏感文件
EXCLUDE_SUFFIX = {
    ".pth", ".pt", ".bin", ".safetensors", ".pkl", ".onnx",
    ".mp4", ".avi", ".mov", ".mkv", ".zip",
}
EXCLUDE_NAMES = {".env"}
MAX_FILE_MB = 10  # 超过 10MB 的单个文件不进快照（如大标注/大结果）

SNAPSHOT_README = """# 项目结构快照

这是 VRAG-LLM-DFD 的代码/文档/配置快照，用于理解项目结构。

## 未包含（已在资产包单独分发）

| 内容 | 原因 | 对应资产包 |
|---|---|---|
| `models/` | 模型权重太大（约 8.7GB） | `models_clip.zip`、`models_qwen.zip` |
| `data/images/` | FF++ 图片约 9.4GB | `data_images.zip` |
| `data/test_frames/` | 480 帧测试集约 326MB | `data_test_frames.zip` |
| `knowledge_base/` | FKD 约 208MB | `knowledge_base.zip` |
| `annotations/*.json` | 标注约 42MB | `annotations.zip` |
| `.env` / `.hf_cache/` | 密钥/缓存 | 不发送 |

## 目录速览

- `deepfake_RAG/`：检索、建库、训练、reranker、demo
- `scripts_run/`：三段训练脚本、评估脚本、`retrieval_eval.py`、`metrics_ext.py`
- `utils/`：prompt、数据准备、指标、process
- `docs/`：分工二/三/四、复现方案、rubric
- `interfaces/`：契约与 JSON Schema
- `configs/`：reranker/adaptive/poison 模板
- `poisoning/`：投毒 harness
- `evaluation/`：评估脚本与已有结果
- `annotations/`、`data/`、`models/`、`knowledge_base/`：仅保留 README/占位，数据见资产包
- `ms-swift/`：训练数据 JSON 与脚本说明

## 怎么用

1. 先读自己分工文档开头的「0. 负责人与交接」。
2. 需要跑实验时，把对应资产包解压到项目根目录（保持 `models/`、`data/`、`knowledge_base/` 结构）。
3. 大文件不要放进 git；用共享盘/网盘分发。
"""


def is_excluded_dir(p: Path) -> bool:
    rel = p.relative_to(ROOT).as_posix()
    return any(rel == d or rel.startswith(d + "/") for d in EXCLUDE_DIRS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="E:/VRAG-LLM-DFD-handoff-assets/project_snapshot.zip")
    args = ap.parse_args()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    n = 0
    skipped_big = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        z.writestr("PROJECT_SNAPSHOT_README.md", SNAPSHOT_README)

        for p in ROOT.rglob("*"):
            if p.is_dir() or p.is_symlink():
                if is_excluded_dir(p):
                    continue
                continue
            rel = p.relative_to(ROOT).as_posix()
            if is_excluded_dir(p):
                continue
            name = p.name
            if name in EXCLUDE_NAMES or (name.startswith(".env") and name != ".env.example"):
                continue
            if p.suffix.lower() in EXCLUDE_SUFFIX:
                continue
            try:
                size_mb = p.stat().st_size / (1024 * 1024)
            except OSError:
                continue
            if size_mb > MAX_FILE_MB:
                skipped_big += 1
                continue
            z.write(p, rel)
            n += 1

        for rel in EXTRA_FILES:
            p = ROOT / rel
            if p.is_file() and rel not in z.namelist():
                z.write(p, rel)
                n += 1

    print(f"snapshot: {n} files, {out.stat().st_size / 1e6:.2f} MB -> {out}")
    if skipped_big:
        print(f"skipped {skipped_big} files > {MAX_FILE_MB} MB")


if __name__ == "__main__":
    main()
