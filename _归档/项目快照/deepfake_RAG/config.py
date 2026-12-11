"""VRAG&LLM-DFD 全局配置。

集中管理三类配置：路径、检索（RAG）、LLM API。
所有路径均基于项目根目录（Path.cwd 无关，用 __file__ 定位），
避免原项目里 `/deepfake_RAG/...` 这类 Linux 绝对路径在 Windows 上出错的问题。
"""
import os
from dataclasses import dataclass
from pathlib import Path

# 项目根目录（本文件所在目录）
BASE_DIR = Path(__file__).resolve().parent.parent

# HuggingFace 缓存重定向到项目内（D 盘），避免占用 C 盘；须在导入 transformers 前设置。
os.environ.setdefault("HF_HOME", str(BASE_DIR / ".hf_cache"))


@dataclass
class PathsConfig:
    # 图像根目录：标注/检索 JSON 里的图像路径会相对此目录解析。
    # 原标注 JSON 使用形如 "deepfakes_detection_datasets/FaceForensics++/..." 的前缀，
    # resolve_image_path() 会自动尝试剥离已知前缀后拼接。
    image_root: str = str(BASE_DIR / "data" / "images")

    # 用于建库的标注 JSON（每条含 image_path / label / annotation / video_id）。
    # 由 _split_test.py 从 annotations_all.json 按源视频切分，排除测试源后的建库集。
    annotation_json: str = str(BASE_DIR / "annotations" / "annotations_build.json")

    # 测试集检索输入 JSON：
    #   - 若为 FF++ 结构（{"<dataset>": {category: {test: {video_id: {frames:[...], label:...}}}}}），
    #     用 retrieve 子命令 + test_on_ff_test_set 解析；
    #   - 若为逐行 JSONL（每行含 "images": [path, ...]），用 test_on_ff_auto_set 解析。
    retrieval_json: str = str(BASE_DIR / "data" / "test.json")

    # 输出文件
    retrieval_output: str = str(BASE_DIR / "deepfake_RAG" / "results" / "effort_k5.json")
    # 检索检测器输出（与 llm_output.jsonl 同构，可直接 evaluate）
    detector_output: str = str(BASE_DIR / "deepfake_RAG" / "results" / "detector_output.jsonl")
    llm_input: str = str(BASE_DIR / "deepfake_RAG" / "llm_api" / "llm_input.jsonl")
    llm_output: str = str(BASE_DIR / "deepfake_RAG" / "llm_api" / "llm_output.jsonl")

    # FAISS 数据库保存目录
    db_dir: str = str(BASE_DIR / "knowledge_base" / "ffpp_effort")


@dataclass
class RetrievalConfig:
    # 检索骨干：
    #   "clip"   —— 直接用 openai/clip-vit-large-patch14 的视觉塔（无需训练权重，开箱即用）
    #   "effort" —— 用 SVD 微调的 EffortDetector，需提供 model_path 指向 ckpt_best.pth
    backbone: str = "effort"
    model_path: str = str(BASE_DIR / "models" / "clip" / "ckpt_best.pth")
    clip_model: str = str(BASE_DIR / "models" / "clip" / "clip-vit-large-patch14")

    feature_dim: int = 1024
    k: int = 5                 # 检索 top-k 数量
    max_images_per_video: int = 32   # 每个视频均匀采样帧数
    batch_size: int = 32       # 特征提取批大小
    device: str = "auto"       # "auto" | "cuda" | "cpu"


@dataclass
class DetectorConfig:
    # 检索检测器：top-k 近邻里伪造样本越多，fake_prob 越高。
    threshold: float = 0.5       # fake_prob >= threshold 判为 Fake
    weighting: str = "count"     # "count"（伪造邻居占比）| "similarity"（按相似度加权）


@dataclass
class LLMConfig:
    # OpenAI 兼容接口。base_url 留空 = 用 OpenAI 官方默认。
    # 例（DashScope/Qwen）：base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    base_url: str = os.environ.get("OPENAI_BASE_URL", "")
    api_key_env: str = "OPENAI_API_KEY"
    model: str = os.environ.get("OPENAI_MODEL", "")

    temperature: float = 0.0
    max_tokens: int = 8192
    concurrency: int = 8       # 并发请求数
    timeout: int = 120         # 单请求超时（秒）


paths = PathsConfig()
retrieval = RetrievalConfig()
detector = DetectorConfig()
llm = LLMConfig()
