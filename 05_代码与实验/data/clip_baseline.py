# -*- coding: utf-8 -*-
"""DA6 真实检索骨干：CLIP ViT-B/32 图像嵌入（替换 classical-proxy）。

为什么要有这个文件：代理骨干（321 维手工描述子）已经证明能读出纹理/压缩捷径，
但"跨库 real 臂塌到 0.0571"到底是代理骨干的伪影，还是检索这件事本身的性质，
只有换成真正的视觉语义骨干才谈得上回答。本脚本把**同一批样本**重新嵌一遍，
其它一切不变（同一 KB、同一协议、同一置换零假设），于是两次结果的差只可能来自骨干。

两种模式，绝不混淆：
  --mode clip   用本地权重目录里的 openai/clip-vit-base-patch32（缺失就报错，不退回 dry）
  --mode dry    确定性伪嵌入（sha256(path) → 高斯向量）。**只用于跑通管线**，
                产物 meta 带「禁止引用」，不许进台账、不许进正文。

用法：
  python clip_baseline.py selftest
  python clip_baseline.py build --mode dry --out feats/_dry_plumbing.json
  python clip_baseline.py build --mode clip --out feats/clip_v1.json
"""
import argparse
import hashlib
import io
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "feats", "proxy_v2.json")          # 样本清单与标签的**唯一来源**
WEIGHTS = os.path.join(os.path.dirname(os.path.dirname(HERE)),
                       "..", "..", "模型", "clip-vit-base-patch32")
WEIGHTS = os.path.abspath(os.path.join(HERE, "..", "..", "..", "模型", "clip-vit-base-patch32"))
DIM_DRY = 64
DIM_CLIP = 512


# ── 样本清单 ────────────────────────────────────────────────────────────────
def load_samples(src=SRC):
    d = json.load(io.open(src, encoding="utf-8-sig"))
    out = []
    for s in d["samples"]:
        out.append({"sample_id": s["sample_id"], "image_path": s["image_path"],
                    "label": int(s["label"]), "video_id": s["video_id"],
                    "domain": s["domain"]})
    return out


def dry_vector(path, dim=DIM_DRY):
    """确定性伪嵌入：只由路径决定，与标签、图像内容都无关。

    负对照就靠这条性质：若伪嵌入也能把标签读出来，说明管线里漏了标签，
    那所有"骨干能力"的说法都不可信。
    """
    h = hashlib.sha256(path.encode("utf-8")).digest()
    rng = np.random.default_rng(int.from_bytes(h[:8], "big"))
    v = rng.normal(size=dim).astype(np.float32)
    return v / (np.linalg.norm(v) + 1e-12)


# ── CLIP 路径 ──────────────────────────────────────────────────────────────
def _load_clip(weights=WEIGHTS):
    if not os.path.isdir(weights):
        raise SystemExit("权重目录不存在：%s" % weights)
    bin_path = os.path.join(weights, "pytorch_model.bin")
    # 正在下载的权重**必须**当"没就绪"处理：断点续传脚本会留一个 .checkpoint.json，
    # 而半截 .bin 常常已经超过 100 MB，光看体积会把半成品当成品去 load，
    # 报出来的却是 torch 的 miniz 错误（看起来像权重坏了，其实是没下完）。
    ck = bin_path + ".checkpoint.json"
    if os.path.isfile(ck):
        # 判定依据是 done/total，不是标记「存在」。下完后标记不会被删掉，
        # 拿「存在」当未就绪会让成品永远跑不起来；拿「体积大」当就绪又会放过半截文件。
        try:
            c = json.load(io.open(ck, encoding="utf-8"))
            done, total = int(c.get("done", -1)), int(c.get("total", -1))
        except Exception as e:
            raise SystemExit("断点续传标记无法解析（%s）：%s" % (e, ck))
        if done != total or done <= 0:
            raise SystemExit("权重仍在下载（%d / %d 字节），拒绝加载半成品：%s"
                             % (done, total, bin_path))
    if not (os.path.isfile(bin_path) and os.path.getsize(bin_path) > 100_000_000):
        raise SystemExit("权重未就绪（pytorch_model.bin 缺失或体积异常，当前 %d 字节）：%s"
                         % (os.path.getsize(bin_path) if os.path.isfile(bin_path) else -1,
                            bin_path))
    import torch
    from transformers import CLIPModel, CLIPProcessor
    print("  权重：%s（%d 字节，checkpoint 标记已核对为 done==total）"
          % (bin_path, os.path.getsize(bin_path)))
    try:
        model = CLIPModel.from_pretrained(weights, local_files_only=True).eval()
        proc = CLIPProcessor.from_pretrained(weights, local_files_only=True)
    except Exception as e:
        raise SystemExit("权重加载失败（%s: %s）——先确认文件完整再重试：%s"
                         % (type(e).__name__, str(e)[:160], bin_path))
    return model, proc, torch


def clip_vectors(samples, weights=WEIGHTS, batch=32):
    model, proc, torch = _load_clip(weights)
    from PIL import Image
    out, missing = [], 0
    with torch.no_grad():
        for i in range(0, len(samples), batch):
            chunk = samples[i:i + batch]
            imgs = []
            for s in chunk:
                try:
                    imgs.append(Image.open(s["image_path"]).convert("RGB"))
                except Exception:
                    imgs.append(Image.new("RGB", (224, 224)))   # 缺图位：全黑占位并计数
                    missing += 1
            x = proc(images=imgs, return_tensors="pt")
            with torch.no_grad():
                o = model.get_image_features(**x)
            # transformers 5.x 返回 BaseModelOutputWithPooling，图像塔输出在 pooler_output
            # （等价于 visual_projection(post_layernorm(cls))，已现场核对 maxdiff=0）；
            # 旧版直接返回张量。两种都接住，接不住就炸，不许静默拿错字段。
            if hasattr(o, "pooler_output"):
                f = o.pooler_output
            elif hasattr(o, "image_embeds") and o.image_embeds is not None:
                f = o.image_embeds
            elif torch.is_tensor(o):
                f = o
            else:
                raise SystemExit("get_image_features 返回了无法识别的类型：%s" % type(o))
            f = f.cpu().numpy().astype(np.float32)
            if f.ndim != 2 or f.shape[1] != 512:
                raise SystemExit("CLIP 图像嵌入维度异常：%s（应为 N×512）" % (f.shape,))
            f /= (np.linalg.norm(f, axis=1, keepdims=True) + 1e-12)
            out.append(f)
            if (i // batch) % 10 == 0:
                print("    %d / %d" % (min(i + batch, len(samples)), len(samples)))
    return np.concatenate(out, axis=0), missing


def build(mode, out, src=SRC):
    assert mode in ("clip", "dry"), "mode 只能是 clip 或 dry"
    samples = load_samples(src)
    print("样本 %d 条（来源清单 %s）" % (len(samples), src))
    if mode == "dry":
        vecs = np.stack([dry_vector(s["image_path"]) for s in samples])
        missing = 0
        backbone, note = "dry-synthetic", ("确定性伪嵌入，**禁止引用**：只用来跑通管线与自检，"
                                           "不得写入台账、不得进正文")
    else:
        vecs, missing = clip_vectors(samples)
        backbone = "openai/clip-vit-base-patch32"
        note = ("CLIP 图像塔零样本嵌入（512 维，逐条 L2）；**不含 LoRA 微调**，"
                "与论文的 DFD 检测器 embedding 仍是两回事")
    for s, v in zip(samples, vecs):
        s["vector"] = [round(float(x), 6) for x in v]
    doc = {"meta": {"backbone": backbone, "descriptor": "CLIP ViT-B/32 image tower"
                    if mode == "clip" else "sha256(path)→gaussian(%d)" % DIM_DRY,
                    "dim": int(vecs.shape[1]), "n": len(samples), "missing": int(missing),
                    "sources": sorted({s["domain"] for s in samples}), "note": note},
           "samples": samples}
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(doc, io.open(out, "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False)
    print("  已写 %s（%d × %d，缺图 %d）" % (out, len(samples), vecs.shape[1], missing))
    return doc


# ── 自检 ───────────────────────────────────────────────────────────────────
def selftest():
    print("== clip_baseline 自检 ==")
    ok = 0
    p1, p2 = "a/real_1.jpg", "a/real_2.jpg"
    v1a, v1b, v2 = dry_vector(p1), dry_vector(p1), dry_vector(p2)
    assert np.allclose(v1a, v1b, atol=0), "dry 嵌入不确定：同一路径两次不同"
    assert not np.allclose(v1a, v2), "dry 嵌入对路径不敏感：不同路径给出同一向量"
    print("  [PASS] dry 嵌入确定且随路径变化")
    ok += 1

    assert abs(float(np.linalg.norm(v1a)) - 1.0) < 1e-6, "dry 向量不是单位长"
    print("  [PASS] dry 向量单位长（L2=1）")
    ok += 1

    # 负对照：伪嵌入必须与标签完全无关（改标签不改向量）
    s = load_samples()
    v_before = dry_vector(s[0]["image_path"])
    s[0]["label"] = 1 - s[0]["label"]
    v_after = dry_vector(s[0]["image_path"])
    assert np.allclose(v_before, v_after, atol=0), "标签影响了伪嵌入——管线里漏了标签，负对照失效"
    print("  [PASS] 负对照：伪嵌入与标签无关（改标签不改向量）")
    ok += 1

    # 权重未就绪时 clip 模式必须显式失败，不许静默退回 dry（否则会把伪嵌入当 CLIP 结果）。
    # 这一条**不能依赖本机是否已下完所有权重**——否则权重一到齐它就变成 SKIP，
    # 而「跳过一条负对照」等于这条负对照不存在。所以现场造两个坏目录：
    #   (a) 空目录：没有 .bin
    #   (b) 半成品：.bin 够大（>100 MB 的稀疏文件）+ checkpoint 里 done < total
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        try:
            _load_clip(td)
            raise SystemExit("空目录没报错——半成品会被当成品加载")
        except SystemExit as e:
            assert "权重" in str(e), "报错信息没说清是权重问题：%s" % e
        half = os.path.join(td, "pytorch_model.bin")
        with open(half, "wb") as fh:
            fh.truncate(120_000_000)          # 体积看着像成品
        with io.open(half + ".checkpoint.json", "w", encoding="utf-8") as fh:
            fh.write('{"done": 120000000, "total": 605247071}')
        try:
            _load_clip(td)
            raise SystemExit("done<total 的半成品没报错")
        except SystemExit as e:
            assert "仍在下载" in str(e), "半成品报错信息不对：%s" % e
    print("  [PASS] 权重缺失/半成品时 clip 模式显式报错（空目录 + done<total 两个负对照）")
    ok += 1

    # meta 必须如实标注骨干，且 dry 必须带「禁止引用」
    tmp = os.path.join(HERE, "feats", "_selftest_dry.json")
    doc = build("dry", tmp, src=None) if False else None
    try:
        doc = build("dry", tmp)
        assert doc["meta"]["backbone"] == "dry-synthetic", "dry 模式的 backbone 标注不对"
        assert "禁止引用" in doc["meta"]["note"], "dry 产物没带「禁止引用」标记"
        assert doc["meta"]["dim"] == DIM_DRY, "dry 维度不对"
        print("  [PASS] dry 产物如实标注 backbone 并带「禁止引用」")
        ok += 1
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)

    print("  自检 %d 条断言全部通过" % ok)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["selftest", "build"])
    ap.add_argument("--mode", default="dry", choices=["clip", "dry"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--src", default=SRC)
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    out = a.out or os.path.join(HERE, "feats",
                                "clip_v1.json" if a.mode == "clip" else "_dry_plumbing.json")
    build(a.mode, out, a.src)
    return 0


if __name__ == "__main__":
    sys.exit(main())
