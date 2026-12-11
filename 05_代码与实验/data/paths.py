# -*- coding: utf-8 -*-
"""项目路径的唯一入口：谁都不许再写死 `D:\\My World\\...`。

为什么要有这个文件（第 73 轮实测）：
  13 个脚本把本机绝对路径写在源码里。GitHub 上别人 clone 下来一跑，
  要么静默读到**他自己机器上不存在的路径**，要么干脆报一个看不懂的错。
  「在我机器上能跑」是这类交付最典型的翻车方式。

规则：
  1. 仓库内的一切（代码、docs、paper、台账）→ 由 `__file__` 推 `ROOT`，永远能跑；
  2. 仓库外的大件（数据集、模型权重）→ **环境变量优先**，否则按约定相对位置找，
     找不到就抛一条**人能看懂**的错（写清缺什么、放哪、或者设哪个环境变量）；
  3. 绝不静默返回一个不存在的路径。

环境变量：
    VRAG_DATASETS  数据集根（默认 <课题>/../数据集）
    VRAG_MODELS    模型根（默认 <课题>/../模型）
    VRAG_PROJECT_MD 长期记忆文件（默认 <工作区>/_agent/PROJECT.md，找不到也不抛）
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))          # <课题>
STUDY = os.path.abspath(os.path.join(ROOT, "..", "..", ".."))     # <Study>


def _require(path, what, hint):
    if not os.path.exists(path):
        raise SystemExit(
            "[路径缺失] 需要%s，但找不到：%s\n"
            "  处置：① 放到上述位置；或 ② 设环境变量 %s 指向它。\n"
            "  （数据集与模型权重不进 Git，见仓库 README「数据与授权」）" % (what, path, hint))
    return path


def datasets(*parts):
    base = os.environ.get("VRAG_DATASETS") or os.path.abspath(os.path.join(ROOT, "..", "数据集"))
    p = os.path.join(base, *parts) if parts else base
    return _require(p, "数据集", "VRAG_DATASETS")


def models(*parts):
    base = os.environ.get("VRAG_MODELS") or os.path.abspath(os.path.join(ROOT, "..", "模型"))
    p = os.path.join(base, *parts) if parts else base
    return _require(p, "模型权重", "VRAG_MODELS")


def project_md():
    """长期记忆文件；找不到就返回空串（调用方自行跳过，不抛）。"""
    cand = [os.environ.get("VRAG_PROJECT_MD") or "",
            os.path.join(STUDY, "Program Practise", "_agent", "PROJECT.md"),
            os.path.join(ROOT, "_agent", "PROJECT.md")]
    for c in cand:
        if c and os.path.exists(c):
            return c
    return ""


if __name__ == "__main__":
    print("ROOT  =", ROOT)
    print("STUDY =", STUDY)
    for name, fn in (("datasets", datasets), ("models", models)):
        try:
            print("%-9s= %s" % (name, fn()))
        except SystemExit as e:
            print("%-9s→ %s" % (name, str(e).splitlines()[0]))
    print("PROJECT_MD =", project_md() or "（未找到）")
