"""P2 实现：外部数据集下载/抽帧适配器。

各数据集（DF40 / CDF / FFIW / DFDC / WDF）没有统一公开直链，多数需要手动获取授权。
本脚本提供两条路：
  1. `--source-dir <本地原始视频目录>`：从已下载好的视频递归抽帧；
  2. `--url <http(s) 直链>` / `--urls-file <每行一个链接>`：先下载到 raw/ 再抽帧。

抽帧用 OpenCV（cv2），每视频均匀采样 `--frames-per-video` 帧；label 从路径中的
方法名映射（可 `--label-map` 覆盖），生成 manifest.csv。

输出目录结构：
  data/external/raw/<dataset>/          # 原始视频（下载或 --source-dir 拷贝）
  data/external/frames/<dataset>/       # 抽出的帧
  data/external/manifests/<dataset>_manifest.csv

用法：
  python deepfake_RAG/fkd/download_external.py \
    --dataset df40 --out data/external \
    --source-dir /path/to/DF40 --max-videos 500 --frames-per-video 8
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent.parent

VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".m4v", ".webm"}

# 方法名 -> guideline（DF/FS/F2F/NT），用于 label/guideline 推断
_METHOD_TO_GUIDELINE = {
    "face2face": "F2F", "face_2_face": "F2F",
    "faceswap": "FS", "face_swap": "FS",
    "deepfakes": "DF", "deepfake": "DF",
    "neuraltextures": "NT", "neural_textures": "NT",
    "real": "", "youtube": "", "original": "",
}

_DATASET_PREFIX = {"df40": "DF40", "cdf": "CDF", "cdf_v1": "CDFv1", "cdf_v2": "CDFv2",
                   "ffiw": "FFIW", "dfdc": "DFDC", "wdf": "WDF"}

# 方法名规范写法（label/manipulation_type 用）
_METHOD_DISPLAY = {
    "faceswap": "FaceSwap", "face_swap": "FaceSwap",
    "face2face": "Face2Face", "face_2_face": "Face2Face",
    "deepfakes": "DeepFakes", "deepfake": "DeepFakes",
    "neuraltextures": "NeuralTextures", "neural_textures": "NeuralTextures",
}


def _hash(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def infer_method(video_path: Path) -> str:
    """从路径中推断方法名（取倒数第 2~3 层目录里的已知方法词）。"""
    parts = [p.lower() for p in video_path.parts]
    for p in reversed(parts):
        if p in _METHOD_TO_GUIDELINE:
            return p
    # 目录名匹配（如 "FaceSwap" -> faceswap）
    for p in reversed(parts):
        key = p.replace("_", "").replace("-", "")
        for m in _METHOD_TO_GUIDELINE:
            if m.replace("_", "") == key:
                return m
    return ""


def infer_is_real(method: str) -> bool:
    return method in ("", "real", "youtube", "original")


def find_videos(source_dir: Path) -> list:
    return [p for p in sorted(source_dir.rglob("*")) if p.suffix.lower() in VIDEO_EXTS]


def extract_frames(video: Path, out_dir: Path, n_frames: int) -> list:
    """均匀采样 n_frames 帧，存为 PNG，返回帧路径列表（项目根相对）。"""
    if not _HAS_CV2:
        raise SystemExit("缺少 opencv-python：请 pip install opencv-python-headless")
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        print(f"[warn] 无法打开视频 {video}", flush=True)
        return []
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    indices = [int(i * total / n_frames) for i in range(n_frames)] if total > 0 else list(range(n_frames))
    saved = []
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        out_file = out_dir / f"{idx:05d}.png"
        out_file.parent.mkdir(parents=True, exist_ok=True)
        # OpenCV5 的 stub 把 imwrite 的 img 参数错标为 UMat，实际接受 ndarray
        cv2.imwrite(str(out_file), frame)  # type: ignore[arg-type]
        saved.append(out_file)
    cap.release()
    return saved


def rel_to_root(p: Path) -> str:
    p = Path(p)
    if not p.is_absolute():
        # --out 用相对路径时，帧路径本身就是项目根相对
        return str(p).replace("\\", "/").lstrip("./")
    try:
        return str(p.relative_to(_ROOT)).replace("\\", "/")
    except ValueError:
        return str(p).replace("\\", "/")


def main():
    ap = argparse.ArgumentParser(description="下载并抽帧外部数据集（P2）")
    ap.add_argument("--dataset", required=True, choices=["df40", "cdf", "cdf_v1", "cdf_v2", "ffiw", "dfdc", "wdf"])
    ap.add_argument("--out", default="data/external")
    ap.add_argument("--max-videos", type=int, default=300)
    ap.add_argument("--frames-per-video", type=int, default=8)
    ap.add_argument("--split", default="train", choices=["train", "test", "val"])
    ap.add_argument("--source-dir", default="", help="本地原始视频目录（跳过下载）")
    ap.add_argument("--url", default="", help="单个下载直链")
    ap.add_argument("--urls-file", default="", help="每行一个下载直链")
    ap.add_argument("--label-map", default="", help="JSON：方法名 -> label；缺省用 DF40-<Method> 等")
    args = ap.parse_args()

    out = Path(args.out)
    raw_dir = out / "raw" / args.dataset
    if args.split == "test":
        frames_dir = out / "test" / args.dataset
    else:
        frames_dir = out / "frames" / args.dataset
    man_dir = out / "manifests"
    raw_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)
    man_dir.mkdir(parents=True, exist_ok=True)

    label_map = json.load(open(args.label_map, encoding="utf-8")) if args.label_map else {}

    # 1) 获取视频到 raw_dir
    videos = []
    if args.source_dir:
        src = Path(args.source_dir)
        if not src.is_dir():
            raise SystemExit(f"--source-dir 不存在: {src}")
        videos = find_videos(src)
        print(f"从 {src} 找到 {len(videos)} 个视频", flush=True)
    else:
        urls = []
        if args.url:
            urls.append(args.url)
        if args.urls_file:
            urls += [l.strip() for l in open(args.urls_file, encoding="utf-8") if l.strip()]
        if not urls:
            raise SystemExit(
                "未提供 --source-dir / --url / --urls-file。"
                "请先手动下载数据集到 raw/ 后，用 --source-dir 指定目录。"
            )
        for u in urls:
            name = os.path.basename(urllib.parse.urlparse(u).path) or f"video_{len(videos)}.mp4"
            dst = raw_dir / name
            print(f"下载 {u} -> {dst}", flush=True)
            urllib.request.urlretrieve(u, str(dst))
            videos.append(dst)

    videos = videos[: args.max_videos]

    # 2) 抽帧 + 生成 manifest 行
    rows = []
    for v in videos:
        method = infer_method(v)
        method_disp = _METHOD_DISPLAY.get(method, method.title() if method else "")
        label = label_map.get(method) or (
            _DATASET_PREFIX.get(args.dataset, args.dataset) + "-" + method_disp
            if method and not infer_is_real(method)
            else _DATASET_PREFIX.get(args.dataset, args.dataset) + "-real"
        )
        video_id = f"{args.dataset}:{method_disp}:{v.stem}" if method_disp else f"{args.dataset}:{v.stem}"
        out_sub = frames_dir / (method or "unknown") / v.stem
        frame_paths = extract_frames(v, out_sub, args.frames_per_video)
        for fp in frame_paths:
            rows.append({
                "image_path": rel_to_root(fp),
                "label": label,
                "video_id": video_id,
                "source_dataset": args.dataset,
                "manipulation_type": method_disp,
                "source_id": video_id,
                "split": args.split,
                "is_real": infer_is_real(method),
            })
        print(f"抽帧 {v.name} -> {len(frame_paths)} 帧", flush=True)

    man_file = man_dir / f"{args.dataset}{'_test' if args.split == 'test' else ''}_manifest.csv"
    with open(man_file, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[
            "image_path", "label", "video_id", "source_dataset",
            "manipulation_type", "source_id", "split", "is_real"])
        w.writeheader()
        w.writerows(rows)

    print(f"完成：{len(videos)} 视频 / {len(rows)} 帧 -> manifest {man_file}", flush=True)
    print("注意：manifest 只记录派生帧与标签；license/来源需人工补充到 data/external/manifests/ 下。", flush=True)


if __name__ == "__main__":
    main()
