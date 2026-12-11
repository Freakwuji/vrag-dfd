# -*- coding: utf-8 -*-
"""权重无关的检索特征提取（DA6 的**代理骨干**，不是论文的 CLIP-LoRA / Effort）。

为什么需要它：
  · 论文的检索骨干是 DFD detector embedding（L490–495），本机 `torch` 是 CPU-only，
    且 `download.pytorch.org` 实测超时、hf-mirror 的 LFS 实测 0.05 MB/s
    ⇒ CLIP/Effort 权重**一个都拿不到**
  · 但 H-D3 要问的是「跨域检索会不会退化」，这需要**一个真实可跑的检索器**，
    哪怕它不是论文那个。先把 harness 与噪声底跑通，权重到位后换骨干只换一个函数

**所以本文件产出的数字必须标 `backbone=classical-proxy`，不能写成 CLIP/Effort 的结果。**

描述子（全部确定性、无随机、无训练）：
  1. HSV 三维各 16 bin 直方图            → 48
  2. LBP(8,1) 256 bin 直方图（0/1 编码）  → 256
  3. FFT 径向功率谱 8 个对数带            → 8   （对换脸的频域残留敏感）
  4. 拉普拉斯方差 / 峰度 / 灰度熵          → 3   （边界锐度与纹理复杂度）
  5. 三通道均值 / 标准差                   → 6
  合计 321 维，最后整体 L2 归一化。

用法：
  python retrieval_features.py build --sources sowaiba,dfd --out feats/proxy_v1.json
  python retrieval_features.py selftest
"""
import argparse, csv, hashlib, json, os, sys
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import numpy as np

DIM = 321
HERE = os.path.dirname(os.path.abspath(__file__))
DS = PATHS.datasets()


# ---------------- 描述子 ----------------

def _hsv_hist(bgr, bins=16):
    import cv2
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    out = []
    for c in range(3):
        h = cv2.calcHist([hsv], [c], None, [bins], [0, 180 if c == 0 else 256])
        h = h.ravel().astype(np.float32)
        s = h.sum()
        out.append(h / s if s > 0 else h)
    return np.concatenate(out)


def _lbp_hist(gray):
    """8 邻域 LBP，返回 256 bin 归一化直方图。纯 numpy，无 skimage 依赖。"""
    g = gray.astype(np.int16)
    c = g[1:-1, 1:-1]
    code = np.zeros_like(c, dtype=np.uint16)
    offs = [(-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1)]
    for i, (dy, dx) in enumerate(offs):
        nb = g[1 + dy:g.shape[0] - 1 + dy, 1 + dx:g.shape[1] - 1 + dx]
        code |= ((nb >= c).astype(np.uint16) << i)
    h = np.bincount(code.ravel(), minlength=256).astype(np.float32)
    s = h.sum()
    return h / s if s > 0 else h


def _radial_power(gray, bands=8):
    f = np.fft.fftshift(np.fft.fft2(gray.astype(np.float32)))
    p = np.abs(f) ** 2
    h, w = p.shape
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((yy - h / 2) / (h / 2)) ** 2 + ((xx - w / 2) / (w / 2)) ** 2)
    edges = np.linspace(0, 1.42, bands + 1)
    out = np.zeros(bands, dtype=np.float32)
    tot = p.sum() + 1e-12
    for i in range(bands):
        m = (r >= edges[i]) & (r < edges[i + 1])
        out[i] = p[m].sum() / tot
    return np.log10(out + 1e-8)


def _sharp_stats(gray):
    import cv2
    lap = cv2.Laplacian(gray, cv2.CV_32F)
    v = float(lap.var())
    u = lap.ravel().astype(np.float64)
    sd = u.std() + 1e-12
    kurt = float((((u - u.mean()) / sd) ** 4).mean())
    hist = cv2.calcHist([gray], [0], None, [256], [0, 256]).ravel()
    pr = hist / (hist.sum() + 1e-12)
    ent = float(-(pr[pr > 0] * np.log2(pr[pr > 0])).sum())
    return np.array([np.log10(v + 1e-6), np.log10(kurt + 1e-6), ent], dtype=np.float32)


def describe(bgr):
    """BGR uint8 (H,W,3) → 321 维 L2 归一化描述子。"""
    import cv2
    if bgr.ndim == 2:
        bgr = cv2.cvtColor(bgr, cv2.COLOR_GRAY2BGR)
    g = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    ch = np.concatenate([[bgr[:, :, i].mean(), bgr[:, :, i].std()] for i in range(3)]).astype(np.float32)
    v = np.concatenate([_hsv_hist(bgr), _lbp_hist(g), _radial_power(g), _sharp_stats(g), ch])
    assert v.shape[0] == DIM, "描述子维度 %d != %d" % (v.shape[0], DIM)
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def imread_u(path):
    """中文路径安全读图（cv2.imread 在非 ASCII 路径上会失败）。

    缺失文件返回 None 而不是抛异常：调用方要的语义是"这张读不出来，计数跳过"，
    抛异常会让 1000 张里坏 1 张就整批中断（FKD 构建也踩过同一个坑）。
    """
    import cv2
    if not os.path.isfile(path):
        return None
    buf = np.fromfile(path, dtype=np.uint8)
    if buf.size == 0:
        return None
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)


# ---------------- 真骨干：CLIP（权重到位后启用） ----------------

CLIP_DIR = PATHS.models("clip-vit-base-patch32")
CLIP_DIM = 512


def clip_available(d=CLIP_DIR):
    """权重与 config 是否齐备。缺就明确说缺什么，不要静默退回代理骨干。"""
    need = ["config.json", "preprocessor_config.json", "pytorch_model.bin"]
    miss = [n for n in need
            if not (os.path.exists(os.path.join(d, n))
                    and os.path.getsize(os.path.join(d, n)) > 0)]
    return (not miss), miss


class ClipEncoder(object):
    """把一批 BGR 图编码成 512 维 CLIP 图像特征（L2 归一化）。

    为什么单独封一个类：`describe()` 是"逐张、无状态"的代理骨干接口，
    CLIP 需要模型常驻 + 批量前向，接口形状不同。这样子做，换骨干时
    build() 只多一个分支，代理骨干的代码一行不动。
    """

    def __init__(self, d=CLIP_DIR):
        ok, miss = clip_available(d)
        if not ok:
            raise SystemExit("CLIP 权重未就绪，缺：%s（目录 %s）" % (miss, d))
        import torch
        from transformers import CLIPModel, CLIPImageProcessor
        self.torch = torch
        self.model = CLIPModel.from_pretrained(d, local_files_only=True).eval()
        self.proc = CLIPImageProcessor.from_pretrained(d, local_files_only=True)

    def encode(self, bgr_list, bs=32):
        import cv2
        out = []
        for i in range(0, len(bgr_list), bs):
            chunk = bgr_list[i:i + bs]
            rgb = [cv2.cvtColor(b, cv2.COLOR_BGR2RGB) for b in chunk]
            inp = self.proc(images=rgb, return_tensors="pt")
            with self.torch.no_grad():
                f = self.model.get_image_features(**inp)
            out.append(f.detach().numpy().astype(np.float32))
        M = np.vstack(out) if out else np.zeros((0, CLIP_DIM), np.float32)
        n = np.linalg.norm(M, axis=1, keepdims=True)
        n[n == 0] = 1.0
        return M / n


# ---------------- 数据源 ----------------

def norm_label(v):
    """索引里的 label 可能是 1/0，也可能是 'REAL'/'FAKE'（本仓库两种都有）。
    统一在读取层收敛，避免每个数据源各写一遍而漏掉一种。"""
    s = str(v).strip().upper()
    if s in ("1", "FAKE", "TRUE", "FAKE_", "DEEPFAKE"):
        return 1
    if s in ("0", "REAL", "FALSE", "ORIGINAL", "GENUINE"):
        return 0
    raise ValueError("无法识别的 label：%r" % (v,))


def src_sowaiba():
    """800 张 Sowaiba 配对图：400 真 / 400 假，按 pair 分组。"""
    idx = os.path.join(DS, "sowaiba", "sowaiba_index_400.csv")
    out = []
    with open(idx, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            p = os.path.join(DS, "sowaiba", r["image_path"].replace("/", os.sep))
            out.append({"path": p, "label": norm_label(r["label"]),
                        "video_id": r["video_id"], "domain": "sowaiba_inswapper"})
    return out


def src_dfd():
    """已下载的 DeepFakeDetection 帧（全部 fake，另一种换脸方法）。"""
    idx = os.path.join(DS, "sujay_dfd", "image_dataset_metadata.csv")
    root = os.path.join(DS, "sujay_dfd")
    out = []
    with open(idx, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            p = os.path.join(root, r["image_path"].replace("/", os.sep))
            if not os.path.exists(p):
                continue
            out.append({"path": p, "label": 1,
                        "video_id": r.get("video_id"), "domain": "dfd_deepfakedetection"})
    return out


def _celebdf(only_test=False):
    """第三方 celeb-df 镜像（来源未确认，见 build_celebdf_subset.py 文件头）。

    only_test=True 只取 test 划分（检索/H-D3 用，避免与训练侧重叠）；
    only_test=False 取全部 37 个视频（H-D2 泄漏实验用，因为泄漏必须在同一池内人为切分）。
    """
    idx = os.path.join(HERE, "splits", "celebdf_subset_v1.csv")
    spl = os.path.join(HERE, "splits", "split_v1_celebdf.json")
    if not (os.path.exists(idx) and os.path.exists(spl)):
        return []
    test = set(json.load(open(spl, encoding="utf-8"))["splits"]["test"]["videos"])
    out = []
    with open(idx, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            if only_test and r["video_id"] not in test:
                continue
            p = os.path.join(DS, "celebdf", r["image_path"].replace("/", os.sep))
            out.append({"path": p, "label": int(r["label"]),
                        "video_id": r["video_id"],
                        "domain": "celebdf_mirror_test" if only_test else "celebdf_mirror_all"})
    return out


def src_celebdf():
    return _celebdf(only_test=True)


def src_celebdf_all():
    return _celebdf(only_test=False)


SOURCES = {"sowaiba": src_sowaiba, "dfd": src_dfd, "celebdf": src_celebdf,
           "celebdf_all": src_celebdf_all}


def build(names, out, limit=0, backbone="classical"):
    items = []
    for n in names:
        if n not in SOURCES:
            raise SystemExit("未知数据源 %r（可选 %s）" % (n, list(SOURCES)))
        items.extend(SOURCES[n]())
    if limit:
        items = items[:limit]
    samples, missing = [], 0
    if backbone == "clip":
        enc = ClipEncoder()
        imgs, ok_items = [], []
        for i, it in enumerate(items):
            img = imread_u(it["path"])
            if img is None:
                missing += 1
                continue
            imgs.append(img)
            ok_items.append(it)
            if (i + 1) % 400 == 0:
                print("  读入 %d/%d ..." % (i + 1, len(items)), flush=True)
        print("  编码 %d 张（CLIP, CPU）..." % len(imgs), flush=True)
        M = enc.encode(imgs)
        for it, v in zip(ok_items, M):
            samples.append({"sample_id": os.path.basename(it["path"]),
                            "image_path": it["path"], "label": it["label"],
                            "video_id": it["video_id"], "domain": it["domain"],
                            "vector": [round(float(x), 6) for x in v]})
        meta = {"backbone": "clip-vit-base-patch32", "descriptor": "CLIP ViT-B/32 image_features",
                "dim": CLIP_DIM, "n": len(samples), "missing": missing,
                "sources": names, "lora": False,
                "note": "真 CLIP 骨干（未微调，无 LoRA）；论文用 DFD detector embedding 且做 LoRA，"
                        "所以这版是「CLIP 零适配」口径，不是论文口径"}
    else:
        for i, it in enumerate(items):
            img = imread_u(it["path"])
            if img is None:
                missing += 1
                continue
            v = describe(img)
            samples.append({"sample_id": os.path.basename(it["path"]),
                            "image_path": it["path"], "label": it["label"],
                            "video_id": it["video_id"], "domain": it["domain"],
                            "vector": [round(float(x), 6) for x in v]})
            if (i + 1) % 200 == 0:
                print("  %d/%d ..." % (i + 1, len(items)), flush=True)
        meta = {"backbone": "classical-proxy", "descriptor": "HSV16+LBP256+RadialFFT8+Sharp3+Chan6",
                "dim": DIM, "n": len(samples), "missing": missing,
                "sources": names,
                "note": "**不是** CLIP-LoRA / Effort；权重不可得时的代理骨干，数字必须按代理口径引用"}
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "samples": samples}, f, ensure_ascii=False)
    by_dom = {}
    for s in samples:
        by_dom.setdefault(s["domain"], [0, 0])
        by_dom[s["domain"]][s["label"]] += 1
    print("== 特征提取完成 ==")
    print("  样本 %d 条（缺像素跳过 %d）→ %s" % (len(samples), missing, out))
    for d, (n0, n1) in sorted(by_dom.items()):
        print("  %-24s real %d / fake %d" % (d, n0, n1))
    return 0


def selftest():
    import cv2
    rng = np.random.default_rng(0)
    # 1) 维度与归一化
    img = (rng.random((64, 64, 3)) * 255).astype(np.uint8)
    v = describe(img)
    assert v.shape == (DIM,), v.shape
    assert abs(np.linalg.norm(v) - 1.0) < 1e-5, np.linalg.norm(v)
    # 2) 确定性
    assert np.allclose(v, describe(img.copy())), "同一张图两次描述子不一致"
    # 3) 灰度图也能吃
    g = (rng.random((64, 64)) * 255).astype(np.uint8)
    assert describe(g).shape == (DIM,)
    # 4) 不同图像 → 描述子不同
    img2 = (rng.random((64, 64, 3)) * 255).astype(np.uint8)
    assert not np.allclose(v, describe(img2)), "两张随机图描述子相同"
    # 5) 平移不变性检查（直方图类应几乎不变）：整体 +10 亮度
    import numpy as np2
    bright = np.clip(img.astype(np.int16) + 10, 0, 255).astype(np.uint8)
    cos = float(np.dot(describe(img), describe(bright)))
    assert cos > 0.9, "亮度扰动后相似度崩了：%.3f" % cos
    # 6) 常量图不炸（方差 0 / 熵 0 的退化情形）
    flat = np.full((32, 32, 3), 128, np.uint8)
    vf = describe(flat)
    assert vf.shape == (DIM,) and np.isfinite(vf).all(), "常量图产生 NaN/Inf"
    # 7) 中文路径读写
    import tempfile
    tmp = tempfile.mkdtemp(prefix="feat_")
    p = os.path.join(tmp, "测试 图.png")
    cv2.imencode(".png", img)[1].tofile(p)
    got = imread_u(p)
    assert got is not None and got.shape == img.shape, "中文路径读图失败"
    assert np.allclose(describe(got), v, atol=1e-6), "中文路径读回来的图描述子不同"
    # 8) 不存在的文件返回 None 而不是异常
    assert imread_u(os.path.join(tmp, "没有.png")) is None, "缺失文件应返回 None"

    print("retrieval_features 自测通过：")
    print("  1. 维度 = %d 且 L2 归一化" % DIM)
    print("  2. 同一张图两次描述子完全一致（确定性）")
    print("  3. 灰度图也能提取")
    print("  4. 不同图 → 描述子不同（不是常量输出）")
    print("  5. 亮度 +10 → 余弦 > 0.9（直方图类对光照稳健）")
    print("  6. 常量图无 NaN/Inf（方差 0、熵 0 的退化情形）")
    print("  7. 中文路径读图成功且描述子一致")
    print("  8. 缺失文件返回 None（不抛异常，交给调用方计数）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="build", choices=["build", "selftest", ""])
    ap.add_argument("--sources", default="sowaiba,dfd")
    ap.add_argument("--out", default="feats/proxy_v1.json")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--backbone", default="classical", choices=["classical", "clip"])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    return build([s.strip() for s in a.sources.split(",") if s.strip()],
                 a.out, a.limit, a.backbone)


if __name__ == "__main__":
    sys.exit(main())