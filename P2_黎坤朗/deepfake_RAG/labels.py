"""真/伪造标签归一化。

各数据集的原始 label 写法不同（FF-real / CelebDFv2_real / DFDCP_Real ...），
统一映射成 Real / Fake。检索检测器（retrieval_detector.py）与 LLM 数据构建
（llm/build_data.py）共用同一套判定，避免两边口径不一致。
"""

# 各数据集里的"真图"标签；不在集合中的一律视为伪造。
REAL_LABELS = {
    "FF-real",
    "CelebDFv2_real",
    "CelebDFv1_real",
    "DFDCP_Real",
    "DFD_real",
    "DF_real",
    "FFIW_Real",
    "WDF_Real",
    # DF40 的真实图标签（DF40 前 4 种方法即 FF++，真实图沿用 youtube/real 源）。
    "DF40-real",
    "DF40_real",
    "DF40-Real",
    "Real",
    "real",
}


def label_to_real_fake(label: str) -> str:
    """原始标签 -> "Real" / "Fake"。"""
    return "Real" if label in REAL_LABELS else "Fake"


def is_fake_label(label: str) -> bool:
    return label_to_real_fake(label) == "Fake"
