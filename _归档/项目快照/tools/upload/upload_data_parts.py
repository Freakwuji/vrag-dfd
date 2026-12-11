"""把 cap8 图片按 4000 张打成多个 tar，逐个上传到 HF 数据集仓库。

避免 upload_large_folder 对 3 万+ 小文件逐个调 API 导致的连接重置。

用法（云端）：
  HF_TOKEN=... python tools/upload/upload_data_parts.py
输出仓库结构：
  images_parts/part_00.tar ...      # 每个 tar 内含 images/... 相对路径
  datasets_and_scripts.tar          # datasets/ + paper_repro/ + README
  README.md
"""
import os
import subprocess
import time
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path("/root/autodl-tmp/VRAG-DFD-train")
REPO = "Surko2609/VRAG-DFD-FFpp-cap8-20261209"
TOKEN = os.environ["HF_TOKEN"]
CHUNK = 4000

api = HfApi(token=TOKEN)


def upload_with_retry(path, repo_path, retries=6):
    for attempt in range(1, retries + 1):
        try:
            api.upload_file(
                path_or_fileobj=str(path),
                path_in_repo=repo_path,
                repo_id=REPO,
                repo_type="dataset",
                token=TOKEN,
            )
            return
        except Exception as e:  # noqa: BLE001
            print(f"upload retry {attempt}/{retries} {repo_path}: {type(e).__name__}", flush=True)
            time.sleep(10 * attempt)
    raise RuntimeError(f"upload failed after {retries} tries: {repo_path}")


api.create_repo(repo_id=REPO, repo_type="dataset", private=True, exist_ok=True)
print("repo ok", flush=True)

files = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "images").rglob("*") if p.is_file())
print(f"images: {len(files)}", flush=True)

n_parts = (len(files) + CHUNK - 1) // CHUNK
for idx in range(n_parts):
    part = files[idx * CHUNK:(idx + 1) * CHUNK]
    list_path = ROOT / f".part_list_{idx:02d}.txt"
    tar_path = ROOT / f".part_{idx:02d}.tar"
    list_path.write_text("\n".join(part) + "\n", encoding="utf-8")
    subprocess.run(["tar", "-cf", str(tar_path), "-C", str(ROOT), "-T", str(list_path)], check=True)
    size = tar_path.stat().st_size / 2 ** 30
    print(f"part {idx:02d}: {len(part)} files, {size:.2f}GB", flush=True)
    upload_with_retry(tar_path, f"images_parts/part_{idx:02d}.tar")
    tar_path.unlink()
    list_path.unlink()
    print(f"part {idx:02d} uploaded", flush=True)

ds_tar = ROOT / ".datasets_scripts.tar"
subprocess.run(
    ["tar", "-cf", str(ds_tar), "-C", str(ROOT), "datasets", "paper_repro", "README_DATASET.md"],
    check=True,
)
upload_with_retry(ds_tar, "datasets_and_scripts.tar")
ds_tar.unlink()
upload_with_retry(ROOT / "README_DATASET.md", "README.md")
print("ALL_DATA_DONE", flush=True)
