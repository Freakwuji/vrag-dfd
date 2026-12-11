"""EffortDetector —— 基于 CLIP ViT-L/14 的 SVD 残差微调检索模型。

从原项目 deepfake_RAG/effort_detector.py 迁移，仅裁剪了未使用的重依赖导入
（tensorboard / sklearn / optim / DataParallel / ViTModel 等），核心逻辑保持不变：
- 把 vision_model 的 self_attn 内 nn.Linear 替换为 SVDResidualLinear；
- 权重做 SVD，保留 top-r 主成分固定，残差部分可训练；
- features() 输出 1024 维 pooler_output 特征，用于 FAISS 检索。

注意：下载 CLIP 底座 openai/clip-vit-large-patch14 由 transformers 自动完成。
"""
import math
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import CLIPModel

_CLIP_LOCAL = Path(__file__).resolve().parent.parent / "models" / "clip" / "clip-vit-large-patch14"
_CLIP_MODEL = str(_CLIP_LOCAL) if _CLIP_LOCAL.is_dir() else "openai/clip-vit-large-patch14"


class EffortDetector(nn.Module):
    def __init__(self, config=None):
        super().__init__()
        self.config = config
        self.backbone = self.build_backbone(config)
        self.head = nn.Linear(1024, 2)
        self.loss_func = nn.CrossEntropyLoss()

    def build_backbone(self, config):
        # ViT-L/14, 224x224，mean/std 见 FeatureExtractor 的 transform。
        clip_model = CLIPModel.from_pretrained(_CLIP_MODEL)
        # 仅对 self_attn 层应用 SVD（ViT-L/14: 1024-1）
        clip_model.vision_model = apply_svd_residual_to_self_attn(
            clip_model.vision_model, r=1024 - 1
        )
        return clip_model.vision_model

    def features(self, data_dict: dict) -> torch.Tensor:
        return self.backbone(data_dict["image"])["pooler_output"]

    def classifier(self, features: torch.Tensor) -> torch.Tensor:
        return self.head(features)

    def forward(self, data_dict: dict, inference=False) -> dict:
        features = self.features(data_dict)
        pred = self.classifier(features)
        prob = torch.softmax(pred, dim=1)[:, 1]
        return {"cls": pred, "prob": prob, "feat": features}


class SVDResidualLinear(nn.Module):
    """用 SVD 分量表示残差的线性层。"""

    def __init__(self, in_features, out_features, r, bias=True, init_weight=None):
        super().__init__()
        self.in_features = in_features
        self.out_features = out_features
        self.r = r

        self.weight_main = nn.Parameter(
            torch.Tensor(out_features, in_features), requires_grad=False
        )
        if init_weight is not None:
            self.weight_main.data.copy_(init_weight)
        else:
            nn.init.kaiming_uniform_(self.weight_main, a=math.sqrt(5))

        if bias:
            self.bias = nn.Parameter(torch.Tensor(out_features))
            nn.init.zeros_(self.bias)
        else:
            self.register_parameter("bias", None)

        # 残差分量在 replace_with_svd_residual() 中统一赋值（Parameter 或 None）
        self.S_residual = None
        self.U_residual = None
        self.V_residual = None

    def forward(self, x):
        if self.S_residual is not None:
            residual_weight = self.U_residual @ torch.diag(self.S_residual) @ self.V_residual
            weight = self.weight_main + residual_weight
        else:
            weight = self.weight_main
        return F.linear(x, weight, self.bias)


def apply_svd_residual_to_self_attn(model, r):
    """递归把 self_attn 内的 nn.Linear 替换为 SVDResidualLinear，并冻结非残差参数。"""
    for name, module in model.named_children():
        if "self_attn" in name:
            for sub_name, sub_module in module.named_modules():
                if isinstance(sub_module, nn.Linear):
                    parent_module = module
                    sub_module_names = sub_name.split(".")
                    for module_name in sub_module_names[:-1]:
                        parent_module = getattr(parent_module, module_name)
                    setattr(
                        parent_module,
                        sub_module_names[-1],
                        replace_with_svd_residual(sub_module, r),
                    )
        else:
            apply_svd_residual_to_self_attn(module, r)

    for param_name, param in model.named_parameters():
        if any(x in param_name for x in ["S_residual", "U_residual", "V_residual"]):
            param.requires_grad = True
        else:
            param.requires_grad = False
    return model


def replace_with_svd_residual(module, r):
    if not isinstance(module, nn.Linear):
        return module

    in_features = module.in_features
    out_features = module.out_features
    bias = module.bias is not None

    new_module = SVDResidualLinear(
        in_features, out_features, r, bias=bias, init_weight=module.weight.data.clone()
    )
    if bias and module.bias is not None:
        new_module.bias.data.copy_(module.bias.data)

    new_module.weight_original_fnorm = torch.norm(module.weight.data, p="fro")

    U, S, Vh = torch.linalg.svd(module.weight.data, full_matrices=False)
    r = min(r, len(S))

    U_r = U[:, :r]
    S_r = S[:r]
    Vh_r = Vh[:r, :]
    weight_main = U_r @ torch.diag(S_r) @ Vh_r
    new_module.weight_main_fnorm = torch.norm(weight_main.data, p="fro")
    new_module.weight_main.data.copy_(weight_main)

    U_residual = U[:, r:]
    S_residual = S[r:]
    Vh_residual = Vh[r:, :]

    if len(S_residual) > 0:
        new_module.S_residual = nn.Parameter(S_residual.clone())
        new_module.U_residual = nn.Parameter(U_residual.clone())
        new_module.V_residual = nn.Parameter(Vh_residual.clone())
        new_module.S_r = nn.Parameter(S_r.clone(), requires_grad=False)
        new_module.U_r = nn.Parameter(U_r.clone(), requires_grad=False)
        new_module.V_r = nn.Parameter(Vh_r.clone(), requires_grad=False)
    # 若残差为空，保持 None（forward 中走 weight_main 分支）

    return new_module
