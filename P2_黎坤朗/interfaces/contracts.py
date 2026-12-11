"""P2/P3/P4 共享接口契约（只定义字段，不含实现）。

约定：
- 所有 JSONL 每行一个对象；JSON 文件为对象或数组由各 schema 指定。
- 字段名、类型以本文件和 `schemas/*.json` 为准；新增字段必须向后兼容。
- 版本化命名见 `README.md`；禁止覆盖已有 run。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Optional, Sequence

RealFake = Literal["Real", "Fake"]
Split = Literal["train", "val", "test"]
ScoreType = Literal["continuous", "hard"]


@dataclass
class AnnotationRecord:
    """P2 -> P3/P4/P1：一条 FKD 图像标注。"""

    image_path: str
    label: str
    video_id: str
    source_dataset: str
    manipulation_type: str = ""
    annotation: str = ""
    annotation_source: str = ""   # gemini | qwen | human | none
    guideline: str = ""           # DF | FS | F2F | NT
    split: Split = "train"
    source_id: str = ""          # 为空时由 video_id 推导；跨数据集必须唯一
    is_real: Optional[bool] = None


@dataclass
class KBManifest:
    """P2 -> P3：一个 FKD 版本的清单。"""

    version: str                 # 如 kb-ffpp-df40-v1
    backbone: str                # clip | effort | clipsvd-cross-v1
    checkpoint: str              # 权重路径/版本
    feature_dim: int = 1024
    num_vectors: int = 0
    label_stats: dict[str, int] = field(default_factory=dict)
    source_stats: dict[str, int] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)   # faiss_index / metadata / stats
    checksum: dict[str, str] = field(default_factory=dict)
    created_at: str = ""
    notes: str = ""


@dataclass
class TopKItem:
    """P3 检索结果中的一个邻居。"""

    similarity: float            # 原始余弦相似度（L2 normalized 内积）
    image_path: str
    label: str
    video_id: str = ""
    annotation: str = ""
    source_dataset: str = ""
    rerank_score: Optional[float] = None
    rank_before: Optional[int] = None
    rank_after: Optional[int] = None


@dataclass
class RetrievalResult:
    """P3 -> P1/P4：一条 query 的检索结果。"""

    query_image: str
    predicted_label: str = ""
    confidence: float = 0.0
    label_distribution: dict[str, int] = field(default_factory=dict)
    k_used: int = 0
    top_k_results: list[TopKItem] = field(default_factory=list)


@dataclass
class EvalRecord:
    """P1/P3 -> P4：一条模型/检索评估输出。"""

    id: str | int
    query_image: str | list[str]
    label: str                   # FAKE | REAL
    verdict: str                 # FAKE | REAL | PARSE_ERROR | LOOP | ERROR
    y_label: int                 # 1=Fake, 0=Real, -1=unknown
    y_pred: float
    model_output: str = ""
    reference: list[dict[str, Any]] = field(default_factory=list)
    rag_correct: Optional[bool | str] = None
    score_type: ScoreType = "continuous"


@dataclass
class MetricsResult:
    """P4：统一指标 JSON。"""

    run: str
    n: int
    frame_auc: float
    video_auc: float
    acc: float
    fake_recall: float
    real_recall: float
    eer: float
    ap: float
    ci: dict[str, list[float]] = field(default_factory=dict)
    score_type: ScoreType = "continuous"
    group_by: str = ""
    notes: str = ""


@dataclass
class PoisonConfig:
    """P3/P4：一次投毒实验配置。"""

    attack: Literal["corpus_label_flip", "query_perturb", "evidence_flip"]
    rate: float
    direction: Literal["real_to_fake", "fake_to_real"] = "real_to_fake"
    seed: int = 42
    defense: str = "none"
    kb_version: str = ""
    query_set: str = ""
    notes: str = ""


@dataclass
class PoisonResult:
    """P4：一次投毒实验结果。"""

    attack: str
    rate: float
    seed: int
    clean_acc: float
    attacked_acc: float
    delta_acc: float
    asr: float
    topk_poison_hit_rate: float
    defense: str = "none"
    defended_acc: Optional[float] = None
    defended_asr: Optional[float] = None


@dataclass
class FaithfulnessRating:
    """P4：一条解释忠实度人工评分（1-5）。"""

    id: str | int
    annotator: str
    visual_grounding: int
    rag_citation: int
    conflict_handling: int
    verdict_consistency: int
    hallucination: int
    notes: str = ""


@dataclass
class RunManifest:
    """所有 run 的元数据；放在输出目录的 manifest.json。"""

    run_id: str
    owner: Literal["P1", "P2", "P3", "P4"]
    created_at: str
    code_version: str = ""
    dataset: str = ""
    kb_version: str = ""
    model: str = ""
    config: dict[str, Any] = field(default_factory=dict)
    notes: str = ""
