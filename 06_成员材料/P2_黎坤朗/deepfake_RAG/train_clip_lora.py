"""CLIP-LoRA 检索器训练（P2 实现）。

用 PEFT LoRA 微调 CLIP 视觉塔（r=16, alpha=32, dropout=0.05，target q/k/v/out_proj），
加 2 分类头，按源切 train/val，val AUC 存最优。输出：
  <output>/           LoRA adapter（可续训）
  <output>_merged/    合并后的完整 CLIPModel（供 build_db --backbone clip_lora / 检索使用）

复用 train_effort.py 的 resolve / item_source_id / split_by_source / binary_auc /
FrameDataset / _TRANSFORM，保证 CLIP-LoRA 与 SVD-Effort 两个骨干同数据、同源划分。

用法：
  python deepfake_RAG/train_clip_lora.py \
    --annotation annotations/annotations_train_ffpp_df40.json \
    --image_root . --epochs 12 --batch_size 32 --num_workers 8 \
    --lora_r 16 --lora_alpha 32 \
    --output models/clip/clip_lora_ffpp_df40
"""
import argparse
import json
import os
import random
import time
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from transformers import CLIPModel

try:
    from peft import LoraConfig, PeftModel, TaskType, get_peft_model

    _HAS_PEFT = True
except ImportError:  # pragma: no cover - 云端训练环境需先 pip install peft
    LoraConfig = PeftModel = TaskType = get_peft_model = None
    _HAS_PEFT = False

from labels import label_to_real_fake  # noqa: F401  (与 train_effort 保持一致)
from train_effort import (
    _TRANSFORM,
    binary_auc,
    FrameDataset,
    item_source_id,  # noqa: F401  (供外部复用/说明)
    resolve,
    split_by_source,
)

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
_CLIP_LOCAL = _ROOT / "models" / "clip" / "clip-vit-large-patch14"
_CLIP_MODEL = str(_CLIP_LOCAL) if _CLIP_LOCAL.is_dir() else "openai/clip-vit-large-patch14"


class CLIPLoRAModel(nn.Module):
    """CLIP 视觉塔 + LoRA + 2 分类头。"""

    def __init__(self, clip_dir: str, lora_r: int, lora_alpha: int, lora_dropout: float):
        super().__init__()
        self.clip = CLIPModel.from_pretrained(clip_dir)
        self.vision = self.clip.vision_model
        if _HAS_PEFT:
            config = LoraConfig(
                r=lora_r,
                lora_alpha=lora_alpha,
                lora_dropout=lora_dropout,
                target_modules=["q_proj", "k_proj", "v_proj", "out_proj"],
                bias="none",
                task_type=TaskType.FEATURE_EXTRACTION,
            )
            self.vision = get_peft_model(self.vision, config)
        self.head = nn.Linear(1024, 2)

    def forward(self, pixel_values):
        feats = self.vision(pixel_values).pooler_output
        logits = self.head(feats)
        prob = torch.softmax(logits, dim=1)[:, 1]
        return {"cls": logits, "prob": prob, "feat": feats}

    def merge_and_save_clip(self, merged_dir: str):
        """把 LoRA 合并回视觉塔，放回完整 CLIPModel 并保存（供检索加载）。"""
        vision = self.vision
        if _HAS_PEFT and isinstance(vision, PeftModel):
            vision = vision.merge_and_unload()
        self.clip.vision_model = vision
        self.clip.save_pretrained(merged_dir)
        print(f"合并版 CLIP 已保存 -> {merged_dir}", flush=True)


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    accs, scores, labels = [], [], []
    for imgs, lbls in loader:
        imgs = imgs.to(device)
        out = model(imgs)
        prob = out["prob"]
        accs.append((prob > 0.5).float().eq(lbls.float()).float().mean().item())
        scores.extend(prob.cpu().tolist())
        labels.extend(lbls.tolist())
    model.train()
    return sum(accs) / len(accs) if accs else 0.0, binary_auc(scores, labels)


def main():
    ap = argparse.ArgumentParser(description="CLIP-LoRA 检索器训练")
    ap.add_argument("--annotation", default=str(_ROOT / "annotations" / "annotations_train_ffpp_df40.json"))
    ap.add_argument("--image_root", default=".")
    ap.add_argument("--clip_model", default=_CLIP_MODEL, help="CLIP 底座目录或 HF 名")
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--batch_size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--weight_decay", type=float, default=0.01)
    ap.add_argument("--warmup_ratio", type=float, default=0.05)
    ap.add_argument("--val_ratio", type=float, default=0.1)
    ap.add_argument("--lora_r", type=int, default=16)
    ap.add_argument("--lora_alpha", type=int, default=32)
    ap.add_argument("--lora_dropout", type=float, default=0.05)
    ap.add_argument("--num_workers", type=int, default=0)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--max_images", type=int, default=None, help="限制训练图片数（冒烟测试）")
    ap.add_argument("--log_steps", type=int, default=20)
    ap.add_argument("--output", default=str(_ROOT / "models" / "clip" / "clip_lora_ffpp_df40"))
    args = ap.parse_args()

    if not _HAS_PEFT:
        raise SystemExit(
            "缺少 peft 库：请先在训练环境执行 `pip install peft==0.17.1`（见 scripts_run/requirements-train.txt）。"
        )

    torch.manual_seed(42)
    random.seed(42)
    device = args.device if args.device != "auto" else ("cuda" if torch.cuda.is_available() else "cpu")
    print(f"设备: {device}", flush=True)

    with open(args.annotation, encoding="utf-8") as f:
        data = json.load(f)
    if args.max_images:
        data = data[: args.max_images]

    train_items, val_items = split_by_source(data, args.val_ratio)
    train_ds = FrameDataset(train_items, args.image_root)
    val_ds = FrameDataset(val_items, args.image_root)
    print(f"数据: train={len(train_ds)} val={len(val_ds)}（按源视频切分）", flush=True)
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=args.num_workers)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=args.num_workers)

    print(f"构建 CLIP-LoRA 模型（底座 {args.clip_model}）...", flush=True)
    t0 = time.time()
    model = CLIPLoRAModel(args.clip_model, args.lora_r, args.lora_alpha, args.lora_dropout).to(device)
    print(f"模型构建完成 {time.time() - t0:.1f}s", flush=True)

    n_total = sum(p.numel() for p in model.parameters())
    n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"参数: 总 {n_total:,} / 可训 {n_train:,}", flush=True)

    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=args.lr, weight_decay=args.weight_decay)
    total_steps = len(train_loader) * args.epochs
    warmup_steps = int(total_steps * args.warmup_ratio)

    def lr_at(step):
        if step < warmup_steps:
            return args.lr * (step + 1) / max(warmup_steps, 1)
        prog = (step - warmup_steps) / max(total_steps - warmup_steps, 1)
        return args.lr * 0.5 * (1 + torch.cos(torch.tensor(3.141592653589793 * prog)).item())

    loss_fn = nn.CrossEntropyLoss()
    best_auc = -1.0
    best_state = None
    global_step = 0
    for epoch in range(args.epochs):
        ep_t0 = time.time()
        for imgs, labels in train_loader:
            imgs = imgs.to(device)
            labels = labels.to(device)
            for g in optimizer.param_groups:
                g["lr"] = lr_at(global_step)
            out = model(imgs)
            loss = loss_fn(out["cls"], labels)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            global_step += 1
            if global_step % args.log_steps == 0:
                print(f"epoch {epoch + 1}/{args.epochs} step {global_step} loss={loss.item():.4f} "
                      f"lr={optimizer.param_groups[0]['lr']:.2e}", flush=True)

        val_acc, val_auc = evaluate(model, val_loader, device)
        print(f"epoch {epoch + 1} 完成 {time.time() - ep_t0:.1f}s | val_acc={val_acc:.4f} val_auc={val_auc:.4f}", flush=True)
        if val_auc > best_auc:
            best_auc = val_auc
            best_state = {k: v.detach().cpu() for k, v in model.state_dict().items()}

    if best_state is None:
        raise SystemExit("警告：没有可保存的 checkpoint（数据为空？）")

    # 恢复到 val AUC 最优，再导出 adapter 与合并版
    model.load_state_dict(best_state)
    os.makedirs(args.output, exist_ok=True)
    model.vision.save_pretrained(args.output)
    print(f"已保存 LoRA adapter（val_auc={best_auc:.4f}）-> {args.output}", flush=True)
    model.merge_and_save_clip(args.output + "_merged")


if __name__ == "__main__":
    main()
