"""把模型 / 数据 / 知识库分别打成 zip，供分发。

默认输出到 E:/VRAG-LLM-DFD-handoff-assets（D: 空间不足，不要放 D:）。
用法：
  python handoff/make_assets.py --out E:/VRAG-LLM-DFD-handoff-assets --only small
  python handoff/make_assets.py --out E:/VRAG-LLM-DFD-handoff-assets --only large
  python handoff/make_assets.py --out E:/VRAG-LLM-DFD-handoff-assets --only all
"""
import argparse
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 大文件用 STORED（快，PNG/safetensors 本来压缩率低）；文本/FAISS 用 DEFLATED
BUNDLES = {
    "models_clip.zip": {
        "dirs": ["models/clip"],
        "files": ["models/README.md"],
        "compression": zipfile.ZIP_STORED,
        "recipients": "P2 黎坤朗、P3 郭羿、P4 朱生远（P1 可选）",
        "desc": "CLIP 底座 + SVD-Effort 基线权重",
    },
    "models_qwen.zip": {
        "dirs": ["models/qwen"],
        "files": [],
        "compression": zipfile.ZIP_STORED,
        "recipients": "P1（训练/推理）、P4 朱生远（vLLM 评估）",
        "desc": "Qwen2.5-VL-3B-Instruct 基座",
    },
    "data_images.zip": {
        "dirs": ["data/images"],
        "files": ["data/README.md"],
        "compression": zipfile.ZIP_STORED,
        "recipients": "P2 黎坤朗、P1（训练）；P4 朱生远按需",
        "desc": "FF++ 17,231 张建库/训练帧",
    },
    "data_test_frames.zip": {
        "dirs": ["data/test_frames"],
        "files": ["data/test.json"],
        "compression": zipfile.ZIP_STORED,
        "recipients": "P3 郭羿、P4 朱生远",
        "desc": "FF++ 480 帧测试集 + test.json + manifest",
    },
    "annotations.zip": {
        "dirs": [],
        "files": [
            "annotations/annotations_build.json",
            "annotations/annotations_all.json",
            "annotations/README.md",
        ],
        "compression": zipfile.ZIP_DEFLATED,
        "recipients": "P2 黎坤朗、P1（训练）、P4 朱生远（抽样）",
        "desc": "FF++ 建库/全量标注 JSON",
    },
    "knowledge_base.zip": {
        "dirs": ["knowledge_base/ffpp_effort", "knowledge_base/ffpp_clip"],
        "files": ["knowledge_base/README.md"],
        "compression": zipfile.ZIP_DEFLATED,
        "recipients": "P3 郭羿、P4 朱生远；P2 黎坤朗（基线对照，可选）",
        "desc": "现有 FF++ Effort/CLIP FKD",
    },
}

SMALL = ["data_test_frames.zip", "annotations.zip", "knowledge_base.zip"]
LARGE = ["models_clip.zip", "models_qwen.zip", "data_images.zip"]


def iter_files(spec):
    for d in spec["dirs"]:
        base = ROOT / d
        if not base.is_dir():
            print(f"[skip dir] {base}")
            continue
        for p in base.rglob("*"):
            if p.is_file():
                yield p, p.relative_to(ROOT).as_posix()
    for f in spec["files"]:
        p = ROOT / f
        if p.is_file():
            yield p, p.relative_to(ROOT).as_posix()
        else:
            print(f"[skip file] {p}")


def make_zip(name, spec, out_dir):
    zpath = out_dir / name
    print(f"\n=== {name} -> {zpath} ===", flush=True)
    n = 0
    with zipfile.ZipFile(zpath, "w", spec["compression"], allowZip64=True) as z:
        for p, arc in iter_files(spec):
            z.write(p, arc)
            n += 1
            if n % 1000 == 0:
                print(f"  {n} files ...", flush=True)
    print(f"done: {n} files, {zpath.stat().st_size / 1e9:.2f} GB", flush=True)
    return zpath


def write_readme(out_dir):
    lines = [
        "# 资产分发包",
        "",
        "> 大文件单独打包，按角色分发。zip 内部保留 `models/`、`data/`、`knowledge_base/` 目录结构。",
        "",
        "| 包 | 内容 | 大小 | 发给谁 |",
        "|---|---|---|---|",
    ]
    for name, spec in BUNDLES.items():
        zpath = out_dir / name
        size = f"{zpath.stat().st_size / 1e9:.2f} GB" if zpath.is_file() else "未生成"
        lines.append(f"| `{name}` | {spec['desc']} | {size} | {spec['recipients']} |")
    lines += [
        "",
        "## 说明",
        "",
        "- `data/external/` 目前为空，DF40 视频/帧需 P2 黎坤朗按分工二自行获取。",
        "- `models_qwen.zip` 只发给 P1 和 P4；P2/P3 不需要 Qwen 基座。",
        "- `data_images.zip` 只发给 P2/P1；P3 只需要 `data_test_frames.zip`。",
        "- `knowledge_base.zip` 是现有 FF++ 基线库，P3/P4 用来做基线和投毒；最终 DF40 库由 P2 重建。",
        "- 单文件很大时用网盘/移动硬盘，不要用微信直接传。",
    ]
    (out_dir / "ASSETS_README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"README -> {out_dir / 'ASSETS_README.md'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="E:/VRAG-LLM-DFD-handoff-assets")
    ap.add_argument("--only", choices=["small", "large", "all"], default="all")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    names = SMALL if args.only == "small" else LARGE if args.only == "large" else list(BUNDLES)
    for name in names:
        make_zip(name, BUNDLES[name], out_dir)
    write_readme(out_dir)


if __name__ == "__main__":
    main()
