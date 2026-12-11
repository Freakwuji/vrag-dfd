"""打包上传用的小文件（datasets + paper_repro），不含图片与模型。

FF++ 视频 zip 单独上传（约 17.8GB）。
用法：
  python tools/upload/make_upload_package.py
  TRAIN_ROOT=F:/VRAG-DFD-train python tools/upload/make_upload_package.py
"""
import os
import zipfile
from pathlib import Path

ROOT = Path(os.environ.get("TRAIN_ROOT", r"F:/VRAG-DFD-train"))
OUT = ROOT / "upload_small.zip"


def add_dir(zf, src: Path, arc_root: str):
    for p in src.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
            zf.write(p, arc_root / p.relative_to(src))


def main():
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in ["datasets", "paper_repro"]:
            add_dir(zf, ROOT / name, name)
    size = OUT.stat().st_size / 1024**2
    print(f"已生成 {OUT}（{size:.1f} MB）")
    print("还需单独上传：D:/VRAG-LLM-DFD/data/raw/FaceForensics++_C23.zip（约 17.8GB）")


if __name__ == "__main__":
    main()
