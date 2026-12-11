"""RAG 核心：特征提取 + FAISS 数据库 + 检索系统。

从原项目 deepfake_RAG/multimodal_rag.py 迁移并修复：
- 移除崩溃 import `from registry import DETECTOR`；
- 修复 query_similar_images 访问不存在的 metadata 字段（original_path / category）导致的 KeyError；
- 统一用 pathlib 解析图像路径，兼容 Linux/Windows 分隔符与数据集路径前缀；
- 增加 backbone 开关：effort（SVD 微调模型，需 ckpt）或 clip（纯 CLIP，无需训练权重）。
"""
import json
import logging
import pickle
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import faiss
import numpy as np
import torch
from PIL import Image
from torchvision import transforms
from tqdm import tqdm

from effort_detector import EffortDetector

logger = logging.getLogger(__name__)

# 原标注 JSON 中常见的图像路径前导前缀；解析时按"最长前缀优先"逐一剥离后拼到 image_root。
# 真实标注形如 "deepfakes_detection_datasets/FaceForensics++/manipulated_sequences/..."。
_KNOWN_PATH_PREFIXES = [
    "deepfakes_detection_datasets/FaceForensics++",
    "deepfakes_detection_datasets",
    "FaceForensics++",
]

# CLIP 标准预处理（mean/std 与 effort_detector 注释一致）
_CLIP_MEAN = [0.48145466, 0.4578275, 0.40821073]
_CLIP_STD = [0.26862954, 0.26130258, 0.27577711]


def resolve_device(device: str) -> str:
    if device == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    return device


def resolve_image_path(image_root: str, frame_path: str) -> Path:
    """把标注/检索 JSON 里各种风格的图像路径解析成本机真实路径。

    依次尝试多个候选，返回第一个存在的；若都不存在，返回 image_root / frame_path
    （供上层用 .is_file() 判断并告警），避免路径分隔符/前缀/重复拼接问题。
    """
    root = Path(image_root)
    norm = frame_path.replace("\\", "/").lstrip("/")

    # 真图在镜像里实际放在 frames_all/ 目录，而标注 JSON 写的是 frames/，
    # 故额外尝试把路径里的 frames/ 换成 frames_all/。
    norm_variants = [norm, norm.replace("/frames/", "/frames_all/")]

    candidates: List[Path] = [Path(frame_path)]
    for v in norm_variants:
        candidates.append(root / v)

    # 剥离已知前导前缀后拼接（覆盖 image_root 指向 deepfakes_detection_datasets/
    # 或 FaceForensics++/ 目录等不同挂载点的情况）
    for prefix in _KNOWN_PATH_PREFIXES:
        for v in norm_variants:
            if v.startswith(prefix + "/"):
                candidates.append(root / v[len(prefix) + 1 :])

    # 仅用文件名兜底（image_root 即某视频帧目录时）
    candidates.append(root / Path(norm).name)

    for cand in candidates:
        if cand.is_file():
            return cand

    return root / norm


class FeatureExtractor:
    """从预训练模型提取 1024 维图像特征。"""

    def __init__(
        self,
        backbone: str = "clip",
        model_path: Optional[str] = None,
        clip_model: str = "openai/clip-vit-large-patch14",
        device: str = "auto",
    ):
        self.device = resolve_device(device)
        self.backbone_name = backbone

        if backbone == "effort":
            self.model = EffortDetector({})
            if model_path and Path(model_path).is_file():
                ckpt = torch.load(model_path, map_location=self.device)
                state = {k.replace("module.", ""): v for k, v in ckpt.items()}
                if not state:  # 兼容 ckpt 直接就是 state_dict（无 module. 前缀）
                    state = ckpt
                self.model.load_state_dict(state, strict=False)
                logger.info("EffortDetector 权重加载完成: %s", model_path)
            else:
                logger.warning(
                    "effort 骨干未提供有效 model_path，将使用随机初始化的 EffortDetector（特征无意义）。"
                )
        elif backbone == "clip":
            from transformers import CLIPModel

            clip = CLIPModel.from_pretrained(clip_model)
            self.model = clip.vision_model
            logger.info("使用纯 CLIP 视觉塔作为特征提取器: %s", clip_model)
        else:
            raise ValueError(f"未知 backbone: {backbone}（可选 effort / clip）")

        self.model.to(self.device)
        self.model.eval()
        self.transform = self._get_transform()

    def _get_transform(self):
        return transforms.Compose(
            [
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(mean=_CLIP_MEAN, std=_CLIP_STD),
            ]
        )

    def _extract(self, batch: torch.Tensor) -> torch.Tensor:
        with torch.no_grad():
            if self.backbone_name == "effort":
                return self.model.features({"image": batch})
            return self.model(batch)["pooler_output"]

    def extract_features(self, image_path: str) -> torch.Tensor:
        try:
            image = Image.open(image_path).convert("RGB")
            image_tensor = self.transform(image).unsqueeze(0).to(self.device)
            features = self._extract(image_tensor)
            return features.cpu().squeeze(0)
        except Exception as e:
            logger.error("提取特征失败 %s: %s", image_path, e)
            return torch.zeros(1024)

    def extract_batch_features(
        self, image_paths: List[str], batch_size: int = 32
    ) -> torch.Tensor:
        all_features = []
        for i in tqdm(range(0, len(image_paths), batch_size), desc="提取特征"):
            batch_paths = image_paths[i : i + batch_size]
            batch_images = []
            for path in batch_paths:
                try:
                    image = Image.open(path).convert("RGB")
                    batch_images.append(self.transform(image))
                except Exception as e:
                    logger.warning("加载失败 %s: %s", path, e)
                    batch_images.append(torch.zeros(3, 224, 224))
            if batch_images:
                batch_tensor = torch.stack(batch_images).to(self.device)
                all_features.append(self._extract(batch_tensor).cpu())
        if all_features:
            return torch.cat(all_features, dim=0)
        return torch.empty(0, 1024)


class DeepfakeRAGDatabase:
    """基于 FAISS 的取证知识库。"""

    def __init__(self, feature_dim: int = 1024):
        self.feature_dim = feature_dim
        # faiss 的 Index 类型 stub 不可靠，用 Any 标注避免 search/add 被误判为 None 属性
        self.index: Any = None
        self.metadata: List[Dict] = []
        self.label_stats = defaultdict(int)

    def build_database(self, features: torch.Tensor, metadata_list: List[Dict]):
        assert len(features) == len(metadata_list), "特征与元数据数量不一致"
        features_np = features.numpy().astype("float32")
        features_np = features_np / np.linalg.norm(features_np, axis=1, keepdims=True)

        self.index = faiss.IndexFlatIP(self.feature_dim)
        self.index.add(features_np)
        self.metadata = metadata_list

        self.label_stats = defaultdict(int)
        for meta in metadata_list:
            self.label_stats[meta["label"]] += 1

        logger.info("数据库已建：%d 条向量", len(features))
        logger.info("标签分布：%s", dict(self.label_stats))

    def search(
        self, query_features: torch.Tensor, k: int = 10
    ) -> Tuple[List[float], List[Dict]]:
        if self.index is None:
            raise ValueError("数据库尚未构建")
        query_np = query_features.numpy().astype("float32").reshape(1, -1)
        query_np = query_np / np.linalg.norm(query_np)
        similarities, indices = self.index.search(query_np, k)
        results_metadata = [self.metadata[idx] for idx in indices[0]]
        return similarities[0].tolist(), results_metadata

    def save_database(self, save_dir: str):
        save_path = Path(save_dir)
        save_path.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(save_path / "faiss_index.bin"))
        with open(save_path / "metadata.pkl", "wb") as f:
            pickle.dump(self.metadata, f)
        with open(save_path / "stats.json", "w", encoding="utf-8") as f:
            json.dump(
                {
                    "feature_dim": self.feature_dim,
                    "num_vectors": len(self.metadata),
                    "label_stats": dict(self.label_stats),
                },
                f,
                indent=2,
            )
        with open(save_path / "metadata_readable.json", "w", encoding="utf-8") as f:
            json.dump(self.metadata, f, indent=2, ensure_ascii=False)
        logger.info("数据库已保存到 %s", save_path)

    def load_database(self, save_dir: str):
        save_path = Path(save_dir)
        self.index = faiss.read_index(str(save_path / "faiss_index.bin"))
        with open(save_path / "metadata.pkl", "rb") as f:
            self.metadata = pickle.load(f)
        with open(save_path / "stats.json", "r", encoding="utf-8") as f:
            stats = json.load(f)
        self.feature_dim = stats["feature_dim"]
        self.label_stats = defaultdict(int, stats["label_stats"])
        logger.info("数据库已从 %s 加载", save_path)


class RAGSystem:
    """多模态 RAG 系统。"""

    def __init__(
        self,
        backbone: str = "clip",
        model_path: Optional[str] = None,
        clip_model: str = "openai/clip-vit-large-patch14",
        database_dir: Optional[str] = None,
        device: str = "auto",
    ):
        self.feature_extractor = FeatureExtractor(
            backbone=backbone,
            model_path=model_path,
            clip_model=clip_model,
            device=device,
        )
        self.database = DeepfakeRAGDatabase()

        if database_dir and Path(database_dir, "faiss_index.bin").exists():
            self.database.load_database(database_dir)
            logger.info("已加载现有数据库")
        else:
            logger.info("未找到现有数据库，需新建")

    # ---------------- 建库 ----------------
    def build_database_from_annojson(
        self, json_path: str, image_root: str, save_dir: str
    ):
        """从标注 JSON（list 结构，每条含 image_path/label/annotation）构建数据库。"""
        logger.info("加载标注 JSON...")
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        all_image_paths, all_metadata = [], []
        for item in data:
            raw = item.get("image_path", "")
            path = resolve_image_path(image_root, raw)
            if not path.is_file():
                continue
            all_image_paths.append(str(path))
            all_metadata.append(
                {
                    "image_path": str(path),
                    "label": item.get("label", ""),
                    "video_id": item.get("video_id", ""),
                    "annotation": item.get("annotation", ""),
                }
            )

        logger.info("找到 %d 张有效图像", len(all_image_paths))
        features = self.feature_extractor.extract_batch_features(all_image_paths)
        self.database.build_database(features, all_metadata)
        self.database.save_database(save_dir)
        return len(all_image_paths)

    def build_database_from_json(
        self,
        json_path: str,
        image_root: str,
        save_dir: str,
        max_images_per_video: int = 8,
    ):
        """从 FF++ 结构 JSON（{dataset: {category: {train: {c23: {video: ...}}}}}）建库。"""
        logger.info("加载 FaceForensics++ 元数据...")
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        all_image_paths, all_metadata = [], []
        ff_data = next(iter(data.values())) if data else {}
        for category_name, category_data in ff_data.items():
            train_data = category_data.get("train", {}).get("c23", {})
            for video_id, video_info in tqdm(
                train_data.items(), desc=f"处理 {category_name}"
            ):
                frames = video_info.get("frames", [])
                label = video_info.get("label", "")
                for frame_path in self._uniform_sample_frames(
                    frames, max_images_per_video
                ):
                    path = resolve_image_path(image_root, frame_path)
                    if path.is_file():
                        all_image_paths.append(str(path))
                        all_metadata.append(
                            {
                                "image_path": str(path),
                                "label": label,
                                "category": category_name,
                                "video_id": video_id,
                                "frame_path": frame_path,
                            }
                        )

        logger.info("找到 %d 张有效图像", len(all_image_paths))
        features = self.feature_extractor.extract_batch_features(all_image_paths)
        self.database.build_database(features, all_metadata)
        self.database.save_database(save_dir)
        return len(all_image_paths)

    @staticmethod
    def _uniform_sample_frames(frames: List[str], num_samples: int) -> List[str]:
        total = len(frames)
        if total <= num_samples:
            return frames
        return [frames[int(i * total / num_samples)] for i in range(num_samples)]

    # ---------------- 检索 ----------------
    def query_similar_images(self, query_image_path: str, k: int = 10) -> Dict:
        query_features = self.feature_extractor.extract_features(query_image_path)
        similarities, metadata_list = self.database.search(query_features, k)

        label_counts = defaultdict(int)
        for meta in metadata_list:
            label_counts[meta.get("label", "")] += 1

        predicted_label = (
            max(label_counts.items(), key=lambda x: x[1])[0] if label_counts else ""
        )
        confidence = label_counts[predicted_label] / k if k else 0.0

        return {
            "query_image": query_image_path,
            "predicted_label": predicted_label,
            "confidence": confidence,
            "label_distribution": dict(label_counts),
            "top_k_results": [
                {
                    "similarity": sim,
                    "image_path": meta.get("image_path", ""),
                    "original_path": meta.get("original_path", ""),
                    "label": meta.get("label", ""),
                    "category": meta.get("category", ""),
                    "video_id": meta.get("video_id", ""),
                    "annotation": meta.get("annotation", ""),
                }
                for sim, meta in zip(similarities, metadata_list)
            ],
        }

    # ---------------- 测试集检索 ----------------
    def test_on_ff_test_set(
        self,
        json_path: str,
        image_root: str,
        k: int = 10,
        output_file: Optional[str] = None,
        max_images_per_video: int = 32,
    ) -> Dict:
        """在 FF++ 结构的测试集上跑检索，输出 detailed_results JSON。"""
        logger.info("加载测试集: %s", json_path)
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        dataset_key = Path(json_path).stem
        ff_data = data.get(dataset_key)
        if ff_data is None and len(data) == 1:
            ff_data = next(iter(data.values()))
        if ff_data is None:
            raise ValueError(f"无法在 JSON 中找到 key: {dataset_key}")

        test_results = []
        for category_name, category_data in ff_data.items():
            test_data = category_data.get("test", {})
            for video_id, video_info in tqdm(
                test_data.items(), desc=f"检索 {category_name}"
            ):
                frames = video_info.get("frames", [])
                true_label = video_info.get("label", "")
                for frame_path in self._uniform_sample_frames(
                    frames, max_images_per_video
                ):
                    full_path = resolve_image_path(image_root, frame_path)
                    if not full_path.is_file():
                        continue
                    result = self.query_similar_images(str(full_path), k)
                    test_results.append(
                        {
                            "image_path": str(full_path),
                            "true_label": true_label,
                            "predicted_label": result["predicted_label"],
                            "confidence": result["confidence"],
                            "correct": result["predicted_label"] == true_label,
                            "category": category_name,
                            "video_id": video_id,
                            "frame_path": frame_path,
                            "top_k_results": result["top_k_results"],
                        }
                    )

        final_results = {
            "total_samples": len(test_results),
            "k_value": k,
            "detailed_results": test_results,
        }
        if output_file:
            out = Path(output_file)
            out.parent.mkdir(parents=True, exist_ok=True)
            with open(out, "w", encoding="utf-8") as f:
                json.dump(final_results, f, indent=2, ensure_ascii=False)
            logger.info("检索结果已保存到 %s", out)
        return final_results

    def test_on_ff_auto_set(
        self,
        json_path: str,
        image_root: str,
        k: int = 10,
        output_file: Optional[str] = None,
    ) -> Dict:
        """在 JSONL（每行含 images 列表）测试集上跑检索。"""
        logger.info("加载测试集（JSONL）: %s", json_path)
        test_results = []
        with open(json_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                item = json.loads(line)
                images = item.get("images", [])
                if not images:
                    continue
                image_path = images[0]
                parts = image_path.replace("\\", "/").split("/")
                category = parts[-5] if len(parts) >= 5 else ""
                video_id = parts[-2] if len(parts) >= 2 else ""
                true_label = _category_to_label(category)

                full_path = resolve_image_path(image_root, image_path)
                if not full_path.is_file():
                    continue
                result = self.query_similar_images(str(full_path), k)
                test_results.append(
                    {
                        "image_path": str(full_path),
                        "true_label": true_label,
                        "predicted_label": result["predicted_label"],
                        "confidence": result["confidence"],
                        "correct": result["predicted_label"] == true_label,
                        "category": category,
                        "video_id": video_id,
                        "top_k_results": result["top_k_results"],
                    }
                )

        final_results = {
            "total_samples": len(test_results),
            "k_value": k,
            "detailed_results": test_results,
        }
        if output_file:
            out = Path(output_file)
            out.parent.mkdir(parents=True, exist_ok=True)
            with open(out, "w", encoding="utf-8") as f:
                json.dump(final_results, f, indent=2, ensure_ascii=False)
            logger.info("检索结果已保存到 %s", out)
        return final_results


def _category_to_label(category: str) -> str:
    mapping = {
        "youtube": "FF-real",
        "Deepfakes": "FF-DF",
        "FaceSwap": "FF-FS",
        "Face2Face": "FF-F2F",
        "NeuralTextures": "FF-NT",
    }
    return mapping.get(category, category)
