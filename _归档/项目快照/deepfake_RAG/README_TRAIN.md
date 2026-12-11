# VRAG&LLM-DFD · SVD 云端训练 + 建库一键包（AutoDL）

> 2026-12-09 迁移：本目录位于 `deepfake_RAG/`；建库脚本在 `deepfake_RAG/build_db.py`。`train_effort.py` 默认读 `data/`、写 `models/clip/ckpt_best.pth`；`build_db.py` 默认写 `knowledge_base/ffpp_effort/`。下文关于 zip 上传/旧路径的内容仅作历史参考。

在云端 GPU 上：① 训练 `EffortDetector`（CLIP ViT-L/14 的 SVD 残差微调）→ ② 直接用训练好的模型
对建库集提特征 + 建 FAISS 库。完成后下载 **权重** 和 **库** 回本机，即可切换检索骨干使用。

## 包内容

```
deepfake_RAG/
├── run.sh              # 一键入口（装依赖 + 训练 + 建库 + 提示下载）
├── setup.sh            # 环境准备（可单独跑）
├── train_effort.py     # 训练脚本（已修复真图 frames_all 路径 + 自包含）
├── build_db.py         # 云端建库（用 ckpt 提特征 + 建 FAISS，与本机兼容）
├── effort_detector.py  # SVD 残差模型定义
├── requirements.txt    # 云端依赖（含 faiss-cpu）
├── data/
│   ├── annotations_build.json   # 建库标注（8376 真 + 8375 假，已按源视频切分）
│   └── images/                   # 已抽好的帧（约 9.4GB）
├── ckpt_best.pth              # 训练后生成（要下载）
└── deepfake_rag_database/     # 建库后生成（要下载）
```

## 使用步骤

### 1. 租卡
AutoDL 租一张 **显存 ≥ 8GB** 的卡（3090 / 4090 / A100 均可），
镜像选任一 **PyTorch** 版本（如 `pytorch:2.1.0-py310-cuda12.1`）。

### 2. 上传并解压
把 `svd_train_autodl.zip` 上传到数据盘 `/root/autodl-tmp`（JupyterLab 拖拽 / scp 均可）：

```bash
cd /root/autodl-tmp
unzip svd_train_autodl.zip
cd svd_train_autodl
```

### 3. 一键训练 + 建库

```bash
bash run.sh
```

默认 `epochs=10`、`batch_size=32`。想改轮数或先冒烟：

```bash
EPOCHS=3 bash run.sh                          # 少跑几轮
python train_effort.py --max_images 200 --epochs 1   # 200 张图冒烟，验证跑得通
```

### 4. 下载权重和库

完成后把两个产物下回本机：

| 云端 | 本机 |
|---|---|
| `ckpt_best.pth` | `D:\VRAG&LLM-DFD\ckpt_best.pth` |
| `deepfake_rag_database/`（整个目录） | `D:\VRAG&LLM-DFD\output\deepfake_rag_database\` |

### 5. 删除云端 zip / 目录释放空间

```bash
rm -f /root/autodl-tmp/svd_train_autodl.zip
rm -rf /root/autodl-tmp/svd_train_autodl
```

### 6. 本机切换检索骨干

编辑 `config.py`：

```python
@dataclass
class RetrievalConfig:
    backbone: str = "effort"      # 原来是 "clip"
```

库已经下回本机了，直接跑检索（无需再 build-db）：

```bash
python run.py retrieve
```

## 说明 / 常见问题

- **真图路径**：真帧在磁盘上位于 `frames_all/`，标注 JSON 写的是 `frames/`。
  本包的 `train_effort.py` / `build_db.py` 都用 `resolve()` 兼容（`frames/` → `frames_all/`），
  因此训练与建库是真假平衡的 8376:8375。旧脚本会漏掉全部真图（单类别、学不动）。
- **库的兼容性**：`build_db.py` 产出的 `deepfake_rag_database/`（faiss_index.bin + metadata.pkl +
  stats.json + metadata_readable.json）与本机 `rag/rag.py` 的 `load_database` 完全对得上；
  metadata 里 `image_path` 存的是标注原始相对路径，本机检索/LLM 只消费 `label/annotation/similarity/video_id`，
  跨平台无缝。
- **CLIP 下载**：`setup.sh` 已设 `HF_ENDPOINT=https://hf-mirror.com` + `HF_HOME` 指向数据盘，
  首次会预下载 `openai/clip-vit-large-patch14`。
- **checkpoint 兼容性**：保存的是「可训练参数」子集（rank-1 残差 + 分类头）；`weight_main`（top-r
  主成分）由 CLIP 权重确定性 SVD 得到，无需保存，本机重建后 `load_state_dict(strict=False)` 加载即可。
- **zip 未压缩**：图片（PNG）已压缩，打包时用 STORED 免二次压缩，解压很快。
