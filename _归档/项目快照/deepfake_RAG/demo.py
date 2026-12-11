"""VRAG&LLM-DFD 统一入口。

主流程（检索检测器，无需 LLM）：
  build-db       从标注 JSON 构建 FAISS 取证知识库
  retrieve       对测试集跑检索，输出带 top_k_results 的 JSON
  detect         基于检索近邻标签投票的简单检测器，输出结果 JSONL
  evaluate       计算帧级/视频级 AUC 与 Acc

可选（LLM 对比路径）：
  build-llm-data 检索结果 -> LLM 推理输入 JSONL
  infer          并发调用 LLM API 推理

示例：
  python deepfake_RAG/demo.py build-db
  python deepfake_RAG/demo.py retrieve --retrieval data/test.json
  python deepfake_RAG/demo.py detect
  python deepfake_RAG/demo.py evaluate --input deepfake_RAG/results/detector_output.jsonl
"""
import argparse
import logging
import os
import sys
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

import config
from retrieval_detector import detect_from_retrieval

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)


def _make_rag_system(with_database: bool = True, backbone=None, model_path=None,
                     clip_model=None, db_dir=None):
    from multimodal_rag import RAGSystem

    backbone = backbone or config.retrieval.backbone
    model_path = model_path or config.retrieval.model_path
    clip_model = clip_model or config.retrieval.clip_model
    db_dir = db_dir or config.paths.db_dir

    # clip_lora 是「合并版 CLIP 目录」的别名：检索时走 clip 骨干，模型路径指向合并目录
    if backbone == "clip_lora":
        fe_backbone, fe_model, fe_clip = "clip", None, model_path or clip_model
    else:
        fe_backbone, fe_model, fe_clip = backbone, model_path, clip_model

    return RAGSystem(
        backbone=fe_backbone,
        model_path=fe_model,
        clip_model=fe_clip,
        database_dir=db_dir if with_database else None,
        device=config.retrieval.device,
    )


def cmd_build_db(args):
    rag = _make_rag_system(with_database=False)
    annotation = args.annotation or config.paths.annotation_json
    image_root = args.image_root or config.paths.image_root
    db_dir = args.db_dir or config.paths.db_dir
    if not annotation:
        raise SystemExit("缺少标注 JSON：请用 --annotation 指定，或在 config.py 配置 annotation_json")
    n = rag.build_database_from_annojson(annotation, image_root, db_dir)
    print(f"数据库已构建：{n} 张图像 -> {db_dir}")


def cmd_retrieve(args):
    rag = _make_rag_system(
        with_database=True,
        backbone=args.backbone,
        model_path=args.model_path,
        clip_model=args.clip_model,
        db_dir=args.db_dir,
    )
    retrieval = args.retrieval or config.paths.retrieval_json
    image_root = args.image_root or config.paths.image_root
    output = args.output or config.paths.retrieval_output
    k = args.k or config.retrieval.k
    if not retrieval:
        raise SystemExit("缺少检索输入：请用 --retrieval 指定，或在 config.py 配置 retrieval_json")

    if retrieval.endswith(".jsonl"):
        rag.test_on_ff_auto_set(retrieval, image_root, k=k, output_file=output)
    else:
        rag.test_on_ff_test_set(
            retrieval, image_root, k=k, output_file=output,
            max_images_per_video=config.retrieval.max_images_per_video,
        )
    print(f"检索完成 -> {output}")


def cmd_detect(args):
    src = args.input or config.paths.retrieval_output
    dst = args.output or config.paths.detector_output
    threshold = args.threshold if args.threshold is not None else config.detector.threshold
    weighting = args.weighting or config.detector.weighting
    n = detect_from_retrieval(src, dst, threshold=threshold, weighting=weighting)
    print(f"检索检测完成：{n} 条 -> {dst}")
    print(f"评估: python deepfake_RAG/demo.py evaluate --input {dst}")


def cmd_build_llm_data(args):
    from llm.build_data import build_llm_data

    src = args.input or config.paths.retrieval_output
    dst = args.output or config.paths.llm_input
    build_llm_data(src, dst)


def cmd_infer(args):
    from llm.infer import infer

    api_key = os.environ.get(config.llm.api_key_env, "")
    infer(
        config.paths.llm_input,
        config.paths.llm_output,
        config.llm.base_url,
        api_key,
        config.llm.model,
        concurrency=config.llm.concurrency,
        temperature=config.llm.temperature,
        max_tokens=config.llm.max_tokens,
        timeout=config.llm.timeout,
    )


def _fmt(v):
    return "   -   " if v != v else f"{v:.4f}"


def cmd_evaluate(args):
    import metrics

    src = args.input or config.paths.llm_output
    res = metrics.compute_metrics(src)
    print(f"Frame-level AUC : {res['frame_auc']}")
    print(f"Video-level AUC : {res['video_auc']}")
    print(f"Accuracy        : {res['accuracy']}")
    print(f"Valid samples   : {res['valid_samples']}")
    for lbl, p in res["per_class"].items():
        print(f"  {lbl}: acc={p['accuracy']} ({p['correct']}/{p['total']})")

    if getattr(args, "by_category", False):
        groups = metrics.compute_metrics_by_group(src, "category")
        print("\n按类别（数据集）分组：")
        print(f"{'group':<12}{'N':>6}{'ACC':>10}{'mean_fake':>12}{'frame_auc':>12}{'video_auc':>12}")
        for g, r in sorted(groups.items()):
            print(
                f"{g:<12}{r['total_records']:>6}{_fmt(r['accuracy']):>10}"
                f"{_fmt(r['mean_fake_prob']):>12}{_fmt(r['frame_auc']):>12}"
                f"{_fmt(r['video_auc']):>12}"
            )


def main():
    parser = argparse.ArgumentParser(description="VRAG&LLM-DFD 简化流程")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("build-db", help="构建 FAISS 取证知识库")
    p.add_argument("--annotation")
    p.add_argument("--image_root")
    p.add_argument("--db_dir")
    p.set_defaults(func=cmd_build_db)

    p = sub.add_parser("retrieve", help="测试集检索")
    p.add_argument("--retrieval")
    p.add_argument("--image_root")
    p.add_argument("--output")
    p.add_argument("--k", type=int)
    p.add_argument("--db_dir", help="FAISS 库目录")
    p.add_argument("--model_path", help="effort 权重或 clip_lora 合并目录")
    p.add_argument("--clip_model", help="clip 骨干模型目录")
    p.add_argument("--backbone", choices=["effort", "clip", "clip_lora"],
                   help="检索骨干（clip_lora 用合并版 CLIP 目录）")
    p.set_defaults(func=cmd_retrieve)

    p = sub.add_parser("detect", help="基于检索结果的简单检测器（无需 LLM）")
    p.add_argument("--input", help="检索结果 JSON（含 detailed_results）")
    p.add_argument("--output", help="检测结果 JSONL")
    p.add_argument("--threshold", type=float, help="fake_prob 达到该阈值判为 Fake")
    p.add_argument("--weighting", choices=["count", "similarity"], help="伪造邻居的加权方式")
    p.set_defaults(func=cmd_detect)

    p = sub.add_parser("build-llm-data", help="检索结果 -> LLM 输入（可选对比路径）")
    p.add_argument("--input")
    p.add_argument("--output")
    p.set_defaults(func=cmd_build_llm_data)

    p = sub.add_parser("infer", help="调用 LLM API 推理（可选对比路径）")
    p.set_defaults(func=cmd_infer)

    p = sub.add_parser("evaluate", help="计算指标")
    p.add_argument("--input")
    p.add_argument("--by-category", action="store_true", help="额外按 category 字段分组统计")
    p.set_defaults(func=cmd_evaluate)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
