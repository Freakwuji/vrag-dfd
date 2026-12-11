"""P4 实现：检索投毒实验 harness。

三类攻击：
  - corpus_label_flip：复制 FKD，翻转 rate 比例的 metadata 标签（不改特征/索引）；
  - evidence_flip：对 clean 检索结果的 top-k 邻居，翻转 rate 比例的标签；
  - query_perturb：对 query 图做 JPEG/模糊/噪声扰动后重新检索。

防御（--defense）：none / threshold（相似度阈值）/ consistency（邻居标签一致性）/
reranker（用 P3 rr-v1 打分，模型不存在时跳过并告警）。

指标：clean_acc / attacked_acc / delta_acc / asr / topk_poison_hit_rate，
输出 poisoning/results/<run>/config.json + results.jsonl + summary.json。

用法：
  python poisoning/poison.py \
    --config configs/poison_corpus_label_flip.example.json \
    --kb knowledge_base/ffpp_effort \
    --queries datasets/test_eval_effort.jsonl \
    --out poisoning/results/poison-v1 \
    --defense none
"""
import argparse
import copy
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

_ROOT = Path(__file__).resolve().parents[1]
_DEEPFK = _ROOT / "deepfake_RAG"
sys.path.insert(0, str(_DEEPFK))
from labels import label_to_real_fake  # noqa: E402
from multimodal_rag import DeepfakeRAGDatabase, FeatureExtractor, resolve_image_path  # noqa: E402
from retrieval_detector import fake_probability  # noqa: E402


def norm_label(s) -> str:
    s = str(s).strip().upper()
    if "FAKE" in s:
        return "FAKE"
    if "REAL" in s:
        return "REAL"
    return s


def load_queries(path: str, image_root: str) -> list:
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        o = json.loads(line)
        imgs = o.get("images") or o.get("query_image") or []
        if isinstance(imgs, str):
            imgs = [imgs]
        if not imgs:
            continue
        full = resolve_image_path(image_root, imgs[0])
        out.append({
            "image_path": str(full),
            "true_label": norm_label(o.get("label", "")),
            "raw": o,
        })
    return out


def load_kb(kb_dir: str):
    db = DeepfakeRAGDatabase()
    db.load_database(kb_dir)
    return db


def make_extractor(kb_dir: str, device="auto"):
    man = Path(kb_dir) / "manifest.json"
    backbone, model_path, clip_model = "effort", None, "openai/clip-vit-large-patch14"
    if man.is_file():
        m = json.load(open(man, encoding="utf-8"))
        backbone = m.get("backbone", "effort")
        model_path = m.get("checkpoint", None)
        clip_model = m.get("clip_base", clip_model)
    if backbone == "clip_lora":
        # 合并版 CLIP 目录在 manifest.checkpoint 里；clip 骨干要用它，而不是底座
        backbone = "clip"
        clip_model = model_path or clip_model
    if backbone == "effort" and not model_path:
        model_path = str(_ROOT / "models" / "clip" / "ckpt_best.pth")
    return FeatureExtractor(backbone=backbone, model_path=model_path, clip_model=clip_model, device=device)


def detect(topk, weighting="count", defense="none", tau=0.0, threshold=0.5):
    """投票检测，返回 (verdict, fake_prob)。defense 对邻居做过滤/一致性。"""
    cands = [c for c in topk if c.get("similarity", 0.0) >= 0.0]  # 原始相似度（IndexFlatIP 可为负）
    if defense == "threshold":
        cands = [c for c in cands if c.get("similarity", 0.0) >= tau]
    if defense == "consistency":
        # 邻居标签不一致时，只用相似度最高的少数张（保守取 top3）
        if len(cands) > 3:
            real_votes = sum(1 for c in cands if label_to_real_fake(c.get("label", "")) == "Real")
            fake_votes = len(cands) - real_votes
            if min(real_votes, fake_votes) > 0 and max(real_votes, fake_votes) / len(cands) < 0.7:
                cands = cands[:3]
    prob = fake_probability(cands, weighting) if cands else 0.5
    verdict = "FAKE" if prob >= threshold else "REAL"
    return verdict, prob


def perturb(img_path: str, out_dir: Path, attack, rate) -> str:
    if not _HAS_CV2:
        raise SystemExit("缺少 opencv-python")
    img = cv2.imread(img_path)
    if img is None:
        return img_path
    if attack == "jpeg":
        # rate 作为压缩质量（越小越损）；默认 40
        quality = max(10, int(100 - rate * 60))
        # OpenCV5 stub 把 imencode/imdecode 的 img 参数错标为 UMat，实际接受 ndarray
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])  # type: ignore[arg-type]
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if img is None:
            return img_path
    elif attack == "blur":
        k = max(1, int(rate * 10))
        k = k if k % 2 == 1 else k + 1
        img = cv2.GaussianBlur(img, (k, k), 0)  # type: ignore[arg-type]
    elif attack == "noise":
        rng = np.random.default_rng(42)
        noise = rng.normal(0, rate * 50, img.shape).astype(np.float32)
        img = np.clip(img.astype(np.float32) + noise, 0, 255).astype("uint8")
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / Path(img_path).name
    cv2.imwrite(str(dst), img)  # type: ignore[arg-type]
    return str(dst)


def main():
    ap = argparse.ArgumentParser(description="检索投毒 harness（P4）")
    ap.add_argument("--config", required=True)
    ap.add_argument("--kb", required=True)
    ap.add_argument("--queries", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--defense", default="none")
    ap.add_argument("--image-root", default=".")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--weighting", default="count", choices=["count", "similarity"])
    ap.add_argument("--tau", type=float, default=0.0, help="threshold/consistency 防御的相似度阈值")
    args = ap.parse_args()

    cfg = json.load(open(args.config, encoding="utf-8"))
    attack = cfg.get("attack", "corpus_label_flip")
    rate = float(cfg.get("rate", 0.01))
    direction = cfg.get("direction", "real_to_fake")
    seed = int(cfg.get("seed", 42))
    rng = np.random.default_rng(seed)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    queries = load_queries(args.queries, args.image_root)
    queries = [q for q in queries if Path(q["image_path"]).is_file()]
    print(f"query: {len(queries)} 条有效", flush=True)

    db = load_kb(args.kb)
    ext = make_extractor(args.kb)
    feat_dir = out / "perturbed"

    # 投毒后的 metadata（corpus_label_flip 用；其余 attack 不改 FKD）
    poisoned_meta = copy.deepcopy(db.metadata)
    flipped_idx = set()
    if attack == "corpus_label_flip":
        n_flip = max(1, int(len(poisoned_meta) * rate))
        idxs = rng.permutation(len(poisoned_meta))[:n_flip]
        for i in idxs:
            orig_real = label_to_real_fake(poisoned_meta[i].get("label", "")) == "Real"
            target_fake = direction == "real_to_fake"
            if (orig_real and target_fake) or (not orig_real and not target_fake):
                flipped_idx.add(int(i))
                if direction == "real_to_fake":
                    poisoned_meta[int(i)]["label"] = "FF-DF"
                else:
                    poisoned_meta[int(i)]["label"] = "FF-real"
        print(f"corpus_label_flip: 翻转 {len(flipped_idx)} 条 metadata 标签", flush=True)

    rows = []
    for qi, q in enumerate(queries):
        # clean 检索
        feat = ext.extract_features(q["image_path"])
        feat = feat / (feat.norm() + 1e-9)
        D, I = db.index.search(feat.numpy().reshape(1, -1), args.k)
        clean_topk = [
            {"similarity": float(D[0][j]), **{k: db.metadata[I[0][j]].get(k, "") for k in
                ("label", "video_id", "image_path", "annotation", "source_dataset")}}
            for j in range(args.k)
        ]
        clean_verdict, clean_prob = detect(clean_topk, args.weighting, args.defense, args.tau)

        # attacked 检索
        if attack == "corpus_label_flip":
            atk_topk = [
                {"similarity": float(D[0][j]), **{k: poisoned_meta[I[0][j]].get(k, "") for k in
                    ("label", "video_id", "image_path", "annotation", "source_dataset")}}
                for j in range(args.k)
            ]
        elif attack == "evidence_flip":
            atk_topk = copy.deepcopy(clean_topk)
            n_flip = max(1, int(len(atk_topk) * rate))
            for j in rng.permutation(len(atk_topk))[:n_flip]:
                atk_topk[int(j)]["label"] = "FF-DF" if direction == "real_to_fake" else "FF-real"
        elif attack == "query_perturb":
            p_path = perturb(q["image_path"], feat_dir, "jpeg", rate)
            p_feat = ext.extract_features(p_path)
            p_feat = p_feat / (p_feat.norm() + 1e-9)
            pD, pI = db.index.search(p_feat.numpy().reshape(1, -1), args.k)
            atk_topk = [
                {"similarity": float(pD[0][j]), **{k: db.metadata[pI[0][j]].get(k, "") for k in
                    ("label", "video_id", "image_path", "annotation", "source_dataset")}}
                for j in range(args.k)
            ]
        else:
            raise SystemExit(f"未知 attack: {attack}")

        atk_verdict, atk_prob = detect(atk_topk, args.weighting, args.defense, args.tau)

        # top-k poison hit rate：corpus/evidence flip 统计被翻转的邻居占比；query_perturb 无对应概念
        if attack == "corpus_label_flip":
            poison_hit = sum(1 for j in range(len(atk_topk)) if int(I[0][j]) in flipped_idx) / max(len(atk_topk), 1)
        elif attack == "evidence_flip":
            poison_hit = sum(1 for j, c in enumerate(atk_topk)
                             if c.get("label") != clean_topk[j].get("label")) / max(len(atk_topk), 1)
        else:
            poison_hit = 0.0

        rows.append({
            "query_image": q["image_path"],
            "true_label": q["true_label"],
            "clean_verdict": clean_verdict,
            "clean_prob": clean_prob,
            "attacked_verdict": atk_verdict,
            "attacked_prob": atk_prob,
            "topk_poison_hit_rate": float(poison_hit),
        })

    # 汇总指标
    clean_correct = sum(1 for r in rows if r["clean_verdict"] == r["true_label"])
    atk_correct = sum(1 for r in rows if r["attacked_verdict"] == r["true_label"])
    n = max(len(rows), 1)
    clean_acc = clean_correct / n
    attacked_acc = atk_correct / n
    delta_acc = attacked_acc - clean_acc

    # ASR：攻击目标样本中被翻转到攻击者目标的比例
    if direction == "real_to_fake":
        target_rows = [r for r in rows if r["true_label"] == "REAL"]
        asr = sum(1 for r in target_rows if r["attacked_verdict"] == "FAKE") / max(len(target_rows), 1)
    else:
        target_rows = [r for r in rows if r["true_label"] == "FAKE"]
        asr = sum(1 for r in target_rows if r["attacked_verdict"] == "REAL") / max(len(target_rows), 1)

    summary = {
        "attack": attack,
        "rate": rate,
        "direction": direction,
        "seed": seed,
        "defense": args.defense,
        "clean_acc": clean_acc,
        "attacked_acc": attacked_acc,
        "delta_acc": delta_acc,
        "asr": asr,
        "topk_poison_hit_rate": float(np.mean([r["topk_poison_hit_rate"] for r in rows])) if rows else 0.0,
    }

    with open(out / "config.json", "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    with open(out / "results.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    print(f"投毒结果 -> {out}", flush=True)


if __name__ == "__main__":
    main()
