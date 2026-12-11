"""Stage2 v2 HF 上传续跑：补齐 adapter README/结果，再传 merged 和 checkpoint。

前置：adapter_model / adapter_config 等已由 upload_stage2v2.py 上传。
用法：HF_TOKEN=... HF_HUB_ENABLE_HF_TRANSFER=1 python tools/upload/upload_stage2v2_part2.py
"""
import os
import time
from pathlib import Path

from huggingface_hub import HfApi

TOKEN = os.environ["HF_TOKEN"]
api = HfApi(token=TOKEN)

CKPT = Path("/root/autodl-tmp/output/stage_2_output/v2-20261209-174600/checkpoint-2558")
MERGED = Path("/root/autodl-tmp/merged_stage2_v2")
ROOT = Path("/root/autodl-tmp/VRAG-DFD-train")
README = Path("/root/autodl-tmp/README_STAGE2V2_MODEL.md")

ADAPTER_REPO = "Surko2609/VRAG-DFD-Stage2v2-3B-lora-20261209"
MERGED_REPO = "Surko2609/VRAG-DFD-Stage2v2-3B-merged-20261209"
CKPT_REPO = "Surko2609/VRAG-DFD-Stage2v2-3B-checkpoint-2558-20261209"


def upload(local: Path, repo: str, remote: str, retries: int = 8) -> None:
    if not local.is_file():
        print(f"[skip missing] {local}", flush=True)
        return
    size = local.stat().st_size / 2**20
    for attempt in range(1, retries + 1):
        t0 = time.time()
        try:
            api.upload_file(
                path_or_fileobj=str(local),
                path_in_repo=remote,
                repo_id=repo,
                repo_type="model",
                token=TOKEN,
            )
            print(f"[ok] {repo}/{remote} {size:.1f}MB {time.time()-t0:.1f}s", flush=True)
            return
        except Exception as e:  # noqa: BLE001
            print(
                f"[retry {attempt}/{retries}] {repo}/{remote}: "
                f"{type(e).__name__}: {e}",
                flush=True,
            )
            time.sleep(min(60, 5 * attempt))
    raise RuntimeError(f"upload failed: {repo}/{remote}")


# 补齐 adapter 仓库
for src, dst in [
    (ROOT / "evaluation/results/reports/STAGE2_V2_RESULTS.md", "results/STAGE2_V2_RESULTS.md"),
]:
    upload(src, ADAPTER_REPO, dst)
upload(README, ADAPTER_REPO, "README.md")

# 合并模型
for p in sorted(MERGED.iterdir()):
    if p.is_file() and p.name != "README.md":
        upload(p, MERGED_REPO, p.name)
upload(README, MERGED_REPO, "README.md")

# 完整 checkpoint
for p in sorted(CKPT.iterdir()):
    if p.is_file() and p.name != "README.md":
        upload(p, CKPT_REPO, p.name)
upload(README, CKPT_REPO, "README.md")

print("ALL_DONE", flush=True)
