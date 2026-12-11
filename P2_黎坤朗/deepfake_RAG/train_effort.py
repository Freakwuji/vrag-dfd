"""SVD-CLIP EffortDetector 训练脚本（云端一键包版，自包含）。

只依赖同目录的 effort_detector.py + data/（annotations_build.json + images）。
加载 openai/clip-vit-large-patch14，对 self_attn 层做 SVD，冻结 top-1023 主成分、
只训练 rank-1 残差 + 2 分类头。按源视频切 train/val，每 epoch 算 Acc + AUC 存最优。

用法（在解压后的 deepfake_RAG/ 目录内）：
  python train_effort.py                                   # 用包内默认路径
  python train_effort.py --device cuda --epochs 10         # 云端全量
  python train_effort.py --max_images 200 --epochs 1       # 冒烟测试
"""
import argparse
import bisect
import json
import os
import random
import time
from collections import defaultdict
from pathlib import Path

import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms

from effort_detector import EffortDetector
from labels import label_to_real_fake

_MEAN = [0.48145466, 0.4578275, 0.40821073]
_STD = [0.26862954, 0.26130258, 0.27577711]
_TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(mean=_MEAN, std=_STD),
])

_HERE = Path(__file__).resolve().parent
_ROOT = Path(__file__).resolve().parents[1]

# 标注 JSON 里常见的路径前导前缀；解析时逐前缀剥离后拼到 image_root。
_KNOWN_PATH_PREFIXES = [
    "deepfakes_detection_datasets/FaceForensics++",
    "deepfakes_detection_datasets",
    "FaceForensics++",
]


def resolve(image_root: str, frame_path: str) -> Path:
    """把标注里的图像路径解析成本机真实存在的文件路径。

    真图在磁盘上落在 frames_all/（标注写的是 frames/），故额外尝试 frames/ -> frames_all/；
    并剥离已知前缀，覆盖 image_root 指向不同挂载点的情况。返回第一个存在的文件。
    """
    root = Path(image_root)
    norm = frame_path.replace("\\", "/").lstrip("/")
    variants = [norm, norm.replace("/frames/", "/frames_all/")]
    candidates = []
    for v in variants:
        candidates.append(root / v)
    for prefix in _KNOWN_PATH_PREFIXES:
        for v in variants:
            if v.startswith(prefix + "/"):
                candidates.append(root / v[len(prefix) + 1:])
    candidates.append(root / Path(norm).name)
    for c in candidates:
        if c.is_file():
            return c
    return root / norm


def item_source_id(e: dict) -> str:
    """跨数据集唯一的源 ID。

    优先读标注里显式写好的 `source_id`（合并脚本负责生成）；
    没有时按 FF++ 的 video_id 约定 `X_Y` 取源编号 `X`。
    DF40 等跨数据集标注必须带 `source_id`，否则不同数据集的同源视频
    会被当成不同源，导致源级泄漏。
    """
    sid = (e.get("source_id") or "").strip()
    if sid:
        return sid
    vid = (e.get("video_id") or "").strip()
    return vid.split("_")[0] if vid else ""


def split_by_source(items, val_ratio, seed=42):
    """按源视频切分，整源进同一侧（real + 4 伪造一起），避免源级泄漏。"""
    rng = random.Random(seed)
    by_src = defaultdict(list)
    for e in items:
        by_src[item_source_id(e)].append(e)
    srcs = list(by_src)
    rng.shuffle(srcs)
    n_val = max(1, int(len(srcs) * val_ratio))
    val_srcs = set(srcs[:n_val])
    train, val = [], []
    for s, es in by_src.items():
        (val if s in val_srcs else train).extend(es)
    return train, val


def binary_auc(scores, labels):
    """rank-based AUC，避免依赖 sklearn。scores 越大越倾向 label=1。"""
    pos = [s for s, l in zip(scores, labels) if l == 1]
    neg = [s for s, l in zip(scores, labels) if l == 0]
    if not pos or not neg:
        return 0.5
    neg.sort()
    total = 0.0
    for p in pos:
        lo = bisect.bisect_left(neg, p)          # neg < p
        hi = bisect.bisect_right(neg, p)          # neg <= p
        total += lo + 0.5 * (hi - lo)             # 小于 + 0.5*等于
    return total / (len(pos) * len(neg))


class FrameDataset(Dataset):
    """真/假二分类：label_to_real_fake()==Real -> 0，Fake -> 1。"""

    def __init__(self, items, image_root):
        self.samples = []
        for e in items:
            full = resolve(image_root, e.get("image_path", ""))
            if full.is_file():
                self.samples.append(
                    (str(full), 0 if label_to_real_fake(e.get("label", "")) == "Real" else 1)
                )

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, i):
        path, label = self.samples[i]
        img = Image.open(path).convert("RGB")
        return _TRANSFORM(img), label


@torch.no_grad()
def evaluate(model, loader, device):
    model.eval()
    accs, scores, labels = [], [], []
    for imgs, lbls in loader:
        imgs = imgs.to(device)
        pred = model({"image": imgs})
        prob = pred["prob"]                       # 形状 [B]
        accs.append((prob.cpu() > 0.5).float().eq(lbls.float()).float().mean().item())
        scores.extend(prob.cpu().tolist())
        labels.extend(lbls.tolist())
    model.train()
    return sum(accs) / len(accs) if accs else 0.0, binary_auc(scores, labels)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--annotation", default=str(_ROOT / "annotations" / "annotations_build.json"))
    ap.add_argument("--image_root", default=str(_ROOT / "data" / "images"))
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--batch_size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--weight_decay", type=float, default=0.01)
    ap.add_argument("--warmup_ratio", type=float, default=0.05)
    ap.add_argument("--val_ratio", type=float, default=0.1)
    ap.add_argument("--max_images", type=int, default=None, help="限制训练图片数（冒烟测试）")
    ap.add_argument("--output", default=str(_ROOT / "models" / "clip" / "ckpt_best.pth"))
    ap.add_argument("--log_steps", type=int, default=20)
    ap.add_argument("--num_workers", type=int, default=0, help="DataLoader 进程数（云端可给 8）")
    ap.add_argument("--device", default="auto", help="auto/cuda/cpu")
    args = ap.parse_args()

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
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True,
                              num_workers=args.num_workers)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False,
                            num_workers=args.num_workers)

    print("构建 EffortDetector（加载 CLIP + SVD）...", flush=True)
    t0 = time.time()
    model = EffortDetector({})
    model.to(device)
    print(f"模型构建完成 {time.time()-t0:.1f}s", flush=True)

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
    model.train()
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
            pred = model({"image": imgs})
            loss = loss_fn(pred["cls"], labels)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            global_step += 1
            if global_step % args.log_steps == 0:
                print(f"epoch {epoch+1}/{args.epochs} step {global_step} loss={loss.item():.4f} "
                      f"lr={optimizer.param_groups[0]['lr']:.2e}", flush=True)

        val_acc, val_auc = evaluate(model, val_loader, device)
        print(f"epoch {epoch+1} 完成 {time.time()-ep_t0:.1f}s | val_acc={val_acc:.4f} val_auc={val_auc:.4f}", flush=True)
        if val_auc > best_auc:
            best_auc = val_auc
            trainable_names = {n for n, p in model.named_parameters() if p.requires_grad}
            best_state = {k: v.detach().cpu() for k, v in model.state_dict().items() if k in trainable_names}

    # 存最优（按 val AUC）
    if best_state is not None:
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        torch.save(best_state, args.output)
        print(f"已保存最优 checkpoint（val_auc={best_auc:.4f}，{len(best_state)} 张量）-> {args.output}", flush=True)
    else:
        print("警告：没有可保存的 checkpoint（数据为空？）", flush=True)


if __name__ == "__main__":
    main()
