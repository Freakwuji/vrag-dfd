"""Build per-role code packages (P1-P4) without data/images or full models/FKD."""
from pathlib import Path
import shutil
import textwrap
import zipfile

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "packages"
if PKG.exists():
    shutil.rmtree(PKG)
STAGE = PKG / "_staging"
STAGE.mkdir(parents=True)

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".git", ".hf_cache", "*.log")


def copy_dir(src: str, dst: Path) -> None:
    s = ROOT / src
    if not s.exists():
        print("skip dir", src)
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(s, dst, ignore=IGNORE)


def copy_file(src: str, dst: Path) -> None:
    s = ROOT / src
    if not s.exists():
        print("skip file", src)
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(s, dst)


def readme(pkg_dir: Path, title: str, body: str) -> None:
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "README_PACKAGE.md").write_text(f"# {title}\n\n{body}\n", encoding="utf-8")


def zip_pkg(src_dir: Path, zip_path: Path) -> None:
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(src_dir.parent))


# P1
p1 = STAGE / "P1_training_inference"
copy_dir("training", p1 / "training")
copy_dir("evaluation/scripts", p1 / "evaluation" / "scripts")
copy_dir("interfaces", p1 / "interfaces")
copy_dir("configs", p1 / "configs")
for f in ["REPRO_PLAN.md", "HANDOFF.md", "TEAM_PLAN.md", "STAGE3_RFT_DPO_PLAN.md", "CURRENT_ASSETS.md"]:
    copy_file(f"docs/{f}", p1 / "docs" / f)
for f in ["requirements.txt"]:
    copy_file(f, p1 / f)
for f in ["config.py", "labels.py", "metrics.py"]:
    copy_file(f"pipeline/{f}", p1 / "pipeline" / f)
readme(p1, "P1 代码包 · 三段式训练与推理", textwrap.dedent("""
## 包含
- `training/`：stage1/2/3、run_all、merge、prompts、setup、plugin
- `scripts_run/`：eval.py、eval_stage1.py、best_of_n_eval.py、reparse、get_metric
- `pipeline/`：config/labels/metrics（供评估脚本导入）
- `docs/`：复现方案、交接、Stage3 RFT/DPO 方案
- `interfaces/`、`configs/`

## 不包含（需外部准备）
- `models/qwen/Qwen2.5-VL-3B-Instruct/`（本地基座）
- 云端 `datasets/`、Stage1/2 checkpoint
- GPU：单卡 4090 24GB

## 入口
```bash
bash scripts_run/stage_1.sh
ADAPTER=/path/to/stage1/checkpoint bash scripts_run/stage_2.sh
# Stage3 用 docs/STAGE3_RFT_DPO_PLAN.md
```
"""))

# P2
p2 = STAGE / "P2_knowledge_base_data"
copy_dir("knowledge_build", p2 / "knowledge_build")
copy_dir("data/scripts", p2 / "data" / "scripts")
copy_file("annotations/annotations_build.json", p2 / "data" / "annotations_build.json")
copy_file("data/test.json", p2 / "data" / "test.json")
copy_file("data/README.md", p2 / "data" / "README.md")
copy_file("deepfake_RAG/labels.py", p2 / "pipeline" / "labels.py")
copy_file("knowledge_base/README.md", p2 / "knowledge_base" / "README.md")
copy_file("models/clip/ckpt_best.pth", p2 / "models" / "clip" / "ckpt_best.pth")
copy_dir("interfaces", p2 / "interfaces")
copy_dir("configs", p2 / "configs")
copy_file("docs/分工二-知识库与数据.md", p2 / "docs" / "P2_PLAN.md")
for f in ["CURRENT_ASSETS.md", "PROJECT_STRUCTURE.md"]:
    copy_file(f"docs/{f}", p2 / "docs" / f)
readme(p2, "P2 代码包 · 知识库与数据", textwrap.dedent("""
## 包含
- `knowledge_build/`：CLIP-LoRA/Effort 训练、建库、FKD、标注指南
- `utils/data/`：抽帧、子集、平衡、验证、数据转换
- `annotations/annotations_build.json`、`data/test.json`
- `models/clip/ckpt_best.pth`（SVD-Effort 基线，0.85MB）
- `deepfake_RAG/labels.py`、`knowledge_base/README.md`
- `docs/P2_PLAN.md`（当前有效方案）
- `interfaces/`、`configs/`

## 不包含（需外部准备）
- `data/images/`（FF++ 帧）
- `data/external/`（DF40/外部测试集，需下载）
- 完整 FKD（`knowledge_base/ffpp_effort` 约 100MB）
- 纯 CLIP 底座（`openai/clip-vit-large-patch14`，需 HF 缓存/下载）

## 入口
```bash
# 先读 docs/分工二-知识库与数据.md
python deepfake_RAG/fkd/download_external.py --dataset df40 --out data/external ...
python deepfake_RAG/train_clip_lora.py ...
python deepfake_RAG/build_db.py ...
```
"""))

# P3
p3 = STAGE / "P3_retrieval_reranking"
copy_dir("knowledge_retrieval", p3 / "knowledge_retrieval")
copy_dir("evaluation/scripts", p3 / "evaluation" / "scripts")
for f in ["config.py", "labels.py", "metrics.py"]:
    copy_file(f"pipeline/{f}", p3 / "pipeline" / f)
copy_file("data/test.json", p3 / "data" / "test.json")
copy_file("models/clip/ckpt_best.pth", p3 / "models" / "clip" / "ckpt_best.pth")
copy_dir("interfaces", p3 / "interfaces")
copy_dir("configs", p3 / "configs")
copy_file("docs/分工三-检索与重排序.md", p3 / "docs" / "P3_PLAN.md")
copy_file("docs/CURRENT_ASSETS.md", p3 / "docs" / "CURRENT_ASSETS.md")
copy_file("evaluation/results/reports/EXPERIMENT_SUMMARY.md", p3 / "evaluation" / "results" / "reports" / "EXPERIMENT_SUMMARY.md")
readme(p3, "P3 代码包 · 检索与重排序", textwrap.dedent("""
## 包含
- `knowledge_retrieval/`：rag、EffortDetector、retrieval_detector、retrieval_only、reranker、示例检索结果
- `scripts_run/`：retrieval_eval、get_metric、reparse_rag_text、best_of_n
- `pipeline/`：config/labels/metrics
- `models/clip/ckpt_best.pth`（SVD-Effort 基线）
- `docs/P3_PLAN.md`
- `interfaces/`、`configs/`

## 不包含（需外部准备）
- 最终 FKD：`knowledge_base/ffpp_df40_effort` 或 `ffpp_df40_clip_lora`（P2 交付）
- 若 winner 是 CLIP-LoRA：`models/clip/clip_lora_ffpp_df40_merged/`（P2 交付）
- 纯 CLIP 底座（Effort 加载需要）
- FF++ 测试图片（`data/images`）

## 入口
```bash
python scripts_run/retrieval_eval.py --kb ... --queries data/test.json --k 3,5,10 --backbone effort --out ...
python deepfake_RAG/reranker.py train/score ...
```
"""))

# P4
p4 = STAGE / "P4_evaluation_poisoning"
copy_dir("evaluation/scripts", p4 / "evaluation" / "scripts")
copy_dir("evaluation/results/reports", p4 / "evaluation" / "results" / "reports")
copy_dir("evaluation/results/eval/stage2_v2_pilot", p4 / "evaluation" / "results" / "eval" / "stage2_v2_pilot")
copy_file("evaluation/results/README.md", p4 / "evaluation" / "results" / "README.md")
copy_dir("poisoning", p4 / "poisoning")
copy_file("deepfake_RAG/metrics.py", p4 / "pipeline" / "metrics.py")
copy_file("data/test.json", p4 / "data" / "test.json")
copy_dir("interfaces", p4 / "interfaces")
copy_dir("configs", p4 / "configs")
copy_file("docs/分工四-评估与投毒实验.md", p4 / "docs" / "P4_PLAN.md")
for f in ["faithfulness_rubric.md", "CURRENT_ASSETS.md"]:
    copy_file(f"docs/{f}", p4 / "docs" / f)
readme(p4, "P4 代码包 · 评估与投毒", textwrap.dedent("""
## 包含
- `scripts_run/`：eval、eval_stage1、best_of_n、reparse、get_metric、metrics_ext、retrieval_eval
- `evaluation/results/reports/`：主结果表、Stage2 pilot 结果、模型卡
- `evaluation/results/eval/stage2_v2_pilot/`：示例评估输出（用于 metrics_ext 冒烟）
- `poisoning/`：投毒 harness 占位
- `deepfake_RAG/metrics.py`、`interfaces/`、`configs/`
- `docs/P4_PLAN.md`、`faithfulness_rubric.md`
- `data/test.json`

## 不包含（需外部准备）
- 模型评估 JSONL（P1/P3 产出）
- FKD（P2 产出，投毒实验用）
- 完整 `evaluation/results/eval/`（只带 pilot 示例）
- GPU：vLLM 评估需要

## 入口
```bash
python scripts_run/metrics_ext.py --input ... --out ...
python poisoning/poison.py --config ... --kb ... --queries ... --out ...
```
"""))

for name in ["P1_training_inference", "P2_knowledge_base_data", "P3_retrieval_reranking", "P4_evaluation_poisoning"]:
    src = STAGE / name
    out = PKG / f"{name}.zip"
    zip_pkg(src, out)
    print(f"{out.name}: {out.stat().st_size / 2**20:.2f} MB")

(PKG / "README.md").write_text(textwrap.dedent("""\
# 分工代码包

| 包 | 角色 | 入口 |
|---|---|---|
| `P1_training_inference.zip` | 三段式训练/推理 | `training/scripts/` + `scripts_run/` |
| `P2_knowledge_base_data.zip` | 知识库与数据 | `knowledge_build/` + `docs/分工二-知识库与数据.md` |
| `P3_retrieval_reranking.zip` | 检索与重排序 | `knowledge_retrieval/` + `scripts_run/retrieval_eval.py` |
| `P4_evaluation_poisoning.zip` | 评估与投毒 | `scripts_run/` + `poisoning/` |

每个包内的 `README_PACKAGE.md` 写明「包含/不包含/需要外部准备/入口」。
大文件不打包：`data/images`、`models/qwen`、完整 FKD、纯 CLIP 底座。
"""), encoding="utf-8")

shutil.rmtree(STAGE)
print("done")
