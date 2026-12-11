# -*- coding: utf-8 -*-
"""DA4：给 FKD 800 条填 region / artifact_desc。

诚实边界（这条比填充本身重要）：
  本轮填的是**方法先验**（inswapper_128 全脸替换的已知伪影类型），
  不是逐条目视、更不是人工复核。所以每一条都必须自带 provenance 字段，
  且 `status` 只能写 `annotated-prior`；谁想改成 `human-verified`，
  自检里的反向对照会当场报错——KB 是检索证据的来源，
  把先验伪装成目视结论，等于让模型拿幻觉当证据。

用法：python annotate_fkd.py selftest | run [--out fkd/..._annotated.jsonl]
"""
import argparse
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import collections
import io
import json
import os
import sys

SRC = "fkd/fkd_v1_sowaiba_400pairs.jsonl"
OUT = "fkd/fkd_v1_sowaiba_400pairs_annotated.jsonl"
DS_ROOT = PATHS.datasets("sowaiba")
PRIOR_VERSION = "method-prior-v1"

# 先验表：只写「这个方法在文献与实现上会产生什么」，不写「这张图里看到了什么」
PRIOR = {
    "inswapper_128": {
        "region": "面部区域（含发际/下颌/颈部的贴回边界）",
        "artifact_desc": ("方法先验（非目视）：inswapper_128 为全脸替换，生成分辨率 128×128 后贴回原帧，"
                          "预期伪影为面部高频细节丢失、贴回边界羽化与几何错位、与原始头部的色温/光照衔接不一致；"
                          "时序闪烁类伪影在单帧输入下按规程标为不可判"),
    },
    "original": {
        "region": "整帧（原始素材，无伪造操作区域）",
        "artifact_desc": ("方法先验（非目视）：该条目为原始素材，不存在本方法引入的伪造痕迹；"
                          "但源素材本身是否含其他类型伪造未经核查，不能当作「已验证为真」"),
    },
}
IMMUTABLE = ("fkd_id", "source_video", "label", "image_path", "method", "source_dataset")


def read_jsonl(p):
    return [json.loads(l) for l in io.open(p, encoding="utf-8-sig") if l.strip()]


def annotate(rows, prior=PRIOR, prior_version=PRIOR_VERSION):
    out = []
    for r in rows:
        m = r.get("method")
        if m not in prior:
            raise SystemExit("method %r 没有先验条目，拒绝凭想象填 region/artifact_desc" % m)
        r2 = dict(r)
        r2["region"] = prior[m]["region"]
        r2["artifact_desc"] = prior[m]["artifact_desc"]
        r2["annotation_source"] = prior_version
        r2["needs_visual_check"] = True
        r2["status"] = "annotated-prior"
        out.append(r2)
    return out


def validate(before, after, prior_version=PRIOR_VERSION):
    """产物体检：不变量 + 覆盖率 + 诚实性。任何一条不过直接抛，不返回"警告"。"""
    if len(before) != len(after):
        raise AssertionError("条数变了：%d → %d" % (len(before), len(after)))
    for a, b in zip(before, after):
        for k in IMMUTABLE:
            if a.get(k) != b.get(k):
                raise AssertionError("%s 的字段 %s 被顺手动了：%r → %r" % (a.get("fkd_id"), k, a.get(k), b.get(k)))
    lab_a = collections.Counter(int(r["label"]) for r in before)
    lab_b = collections.Counter(int(r["label"]) for r in after)
    if lab_a != lab_b:
        raise AssertionError("标签分布变了：%s → %s（KB 的 1:1 平衡不能动）" % (dict(lab_a), dict(lab_b)))
    n = len(after)
    cov = sum(1 for r in after if r.get("region") and r.get("artifact_desc")) / float(n)
    declared = sum(1 for r in after if str(r.get("annotation_source")) == prior_version) / float(n)
    honest = sum(1 for r in after if "先验" in str(r.get("artifact_desc"))) / float(n)
    verified = sum(1 for r in after if str(r.get("status")) == "human-verified")
    # 诚实性反向断言：声称人工复核过，来源却还是先验 ⇒ 冒充
    fake = [r["fkd_id"] for r in after
            if str(r.get("status")) == "human-verified"
            and str(r.get("annotation_source", "")).startswith("method-prior")]
    if fake:
        raise AssertionError("%d 条声称 human-verified 但 annotation_source 仍是先验：%s" % (len(fake), fake[:3]))
    return {"n": n, "region_artifact_coverage": cov, "prior_declared_rate": declared,
            "desc_says_prior": honest, "n_human_verified": verified,
            "n_needs_visual_check": sum(1 for r in after if r.get("needs_visual_check"))}


def selftest():
    print("== annotate_fkd 自检 ==")
    base = [{"fkd_id": "a", "source_video": "v0", "label": 1, "region": "", "artifact_desc": "",
             "image_path": "fake/fake_00000.jpg", "method": "inswapper_128",
             "source_dataset": "sowaiba", "status": "pending-annotation"},
            {"fkd_id": "b", "source_video": "v0", "label": 0, "region": "", "artifact_desc": "",
             "image_path": "real/real_00000.jpg", "method": "original",
             "source_dataset": "sowaiba", "status": "pending-annotation"}]
    ann = annotate(base)
    v = validate(base, ann)
    assert v["region_artifact_coverage"] == 1.0 and v["desc_says_prior"] == 1.0, v
    print("  [PASS] 正对照：2/2 条填上 region+artifact_desc，且描述自己写明是「先验」")
    assert v["n_human_verified"] == 0
    print("  [PASS] 先验标注不会自称人工复核（human-verified = 0）")
    # 不变量：把 label 偷偷改了必须被抓
    bad = [dict(x) for x in ann]
    bad[0]["label"] = 0
    try:
        validate(base, bad)
        raise SystemExit("改了 label 没被抓到")
    except AssertionError as e:
        assert "label" in str(e), e
        print("  [PASS] 反向对照：偷改 label 会被不变量断言拦下")
    # 诚实性：先验来源却声称 human-verified ⇒ 冒充，必须抛
    bad2 = [dict(x) for x in ann]
    bad2[0]["status"] = "human-verified"
    try:
        validate(base, bad2)
        raise SystemExit("冒充人工复核没被抓到")
    except AssertionError as e:
        assert "human-verified" in str(e), e
        print("  [PASS] 反向对照：先验来源冒充 human-verified 会抛异常")
    # 未知 method 不许凭想象填
    try:
        annotate([{"fkd_id": "c", "label": 1, "method": "某某新模型", "image_path": "x.jpg"}])
        raise AssertionError("未知 method 没被拒绝")
    except SystemExit as e:
        assert "先验" in str(e), e
        print("  [PASS] 未知 method 直接拒绝填充（不现编伪影描述）")
    print("  自检 5 条断言全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    rows = read_jsonl(SRC)
    ann = annotate(rows)
    v = validate(rows, ann)
    missing = sum(1 for r in ann if not os.path.exists(os.path.join(DS_ROOT, r["image_path"].replace("/", os.sep))))
    with io.open(a.out, "w", encoding="utf-8", newline="\n") as f:
        for r in ann:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("== DA4 FKD 先验标注 ==")
    print("  输入 %s（%d 条）→ %s" % (SRC, v["n"], a.out))
    print("  region/artifact_desc 覆盖率 %s ｜ 声明先验来源 %s ｜ 描述自带「先验」字样 %s"
          % (v["region_artifact_coverage"], v["prior_declared_rate"], v["desc_says_prior"]))
    print("  自认 human-verified %d 条 ｜ 仍需视觉/人工复核 %d 条 ｜ 磁盘上找不到图 %d 条"
          % (v["n_human_verified"], v["n_needs_visual_check"], missing))
    assert missing == 0, "有 %d 条 FKD 条目指向的图不在盘上，KB 不能这样交" % missing
    return 0


if __name__ == "__main__":
    sys.exit(main())