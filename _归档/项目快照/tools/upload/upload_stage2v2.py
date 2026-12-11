"""上传 Stage2 v2 权重到 HF（adapter / merged / checkpoint 三个私有仓库）。

用法（云端，需先 `source /etc/network_turbo`）：
  HF_TOKEN=... HF_HUB_ENABLE_HF_TRANSFER=1 python tools/upload/upload_stage2v2.py

只读取环境变量中的 token，不把 token 写入任何文件。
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

for repo in (ADAPTER_REPO, MERGED_REPO, CKPT_REPO):
    api.create_repo(repo_id=repo, repo_type="model", private=True, exist_ok=True)
    print(f"[repo] {repo}", flush=True)


def upload(local: Path, repo: str, remote: str, retries: int = 8) -> None:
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


# 1) LoRA adapter + 训练元数据
adapter_files = [
    "adapter_config.json",
    "adapter_model.safetensors",
    "additional_config.json",
    "args.json",
    "trainer_state.json",
    "training_args.bin",
]
for name in adapter_files:
    upload(CKPT / name, ADAPTER_REPO, name)
for src, dst in [
    (ROOT / "evaluation/results/eval/stage2_v2_pilot/effort.jsonl", "results/stage2_v2_effort.jsonl"),
    (ROOT / "evaluation/results/eval/stage2_v2_pilot/shortqa.jsonl", "results/stage2_v2_shortqa.jsonl"),
    (ROOT / "evaluation/results/eval/stage2_v2_pilot/metrics.txt", "results/stage2_v2_metrics.txt"),
    (ROOT / "evaluation/results/eval/stage2_v2_pilot/shortqa_metrics.txt", "results/stage2_v2_shortqa_metrics.txt"),
    (ROOT / "evaluation/results/reports/STAGE2_V2_RESULTS.md", "results/STAGE2_V2_RESULTS.md"),
]:
    if src.is_file():
        upload(src, ADAPTER_REPO, dst)
    else:
        print(f"[skip missing] {src}", flush=True)
upload(README, ADAPTER_REPO, "README.md")

# 2) 合并模型（vLLM / transformers 可直接加载）
for p in sorted(MERGED.iterdir()):
    if p.is_file() and p.name != "README.md":
        upload(p, MERGED_REPO, p.name)
upload(README, MERGED_REPO, "README.md")

# 3) 完整 checkpoint（含 optimizer，可续训）
for p in sorted(CKPT.iterdir()):
    if p.is_file() and p.name != "README.md":
        upload(p, CKPT_REPO, p.name)
upload(README, CKPT_REPO, "README.md")

print("ALL_DONE", flush=True)
