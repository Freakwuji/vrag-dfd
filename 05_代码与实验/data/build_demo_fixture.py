# -*- coding: utf-8 -*-
"""B8 数据侧供料：demo 输入包（一条样本 = 图 + 5 条证据 + 推理链 + 期望输出判据）。

数据侧不产判定、不做界面。这里做的是**能被机器验收的输入资产**：
角色 D 接上推理之后，「3 分钟出判定 + 5 条证据 + 主动拒绝一条」这条 L3 判据
立刻可以对着 expected_output.md 打勾，而不是等 demo 做完再临时想怎么算通过。

selftest 里的负对照是重点：偷换一个证据 id、删掉拒绝段、抹掉先验自陈句，
都必须让构建失败——否则这个包会退化成"看起来齐了"的目录。
"""
import argparse
import paths as PATHS  # 第 73 轮：仓库外路径统一由 paths.py 解析
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FKD = os.path.join(HERE, "fkd", "fkd_v1_sowaiba_400pairs_annotated_v2.jsonl")
CHAIN = os.path.join(HERE, "fcot", "fcot_v1_t3_40_fix_cot.jsonl")
DS_ROOT = PATHS.datasets("sowaiba")
OUT = os.path.join(ROOT, "07_交付", "demo_fixture")
PICK = [("fcot_cebfb50d", "Type-1 直答：证据全部指向同一结论（且该条 FKD 已目视确认）"),
        ("fcot_f3f017a4", "Type-2 纠错：链必须先给出错误初判，再用证据纠正"),
        ("fcot_48107d17", "Type-3 抗干扰：5 条证据里有一条与结论矛盾，模型必须点名拒绝")]


def read_jsonl(p):
    return [json.loads(l) for l in io.open(p, encoding="utf-8-sig") if l.strip()]


def load():
    fkd = {r["image_path"]: r for r in read_jsonl(FKD)}
    ch = {r["sample_id"]: r for r in read_jsonl(CHAIN)}
    return fkd, ch


def assemble(fkd, ch, pick=PICK):
    out = []
    for sid, why in pick:
        c = ch[sid]
        k = fkd.get(c["image_path"])
        if k is None:
            raise AssertionError("%s 在 FKD 里找不到对应条目" % sid)
        ids = list(c["evidence_ids"])
        # 引用必须可解析：链里引到的每个 id 都必须在 evidence_ids 里
        for q in c["cot_quotes"]:
            if q["fkd_id"] not in ids:
                raise AssertionError("%s 引用了不在证据集里的 id %s" % (sid, q["fkd_id"]))
        if c["cot_type"] == 3:
            if not c.get("cot_conflict_id"):
                raise AssertionError("Type-3 缺干扰项 id，无法构造『拒绝』判据")
            if c["cot_conflict_id"] not in ids:
                raise AssertionError("干扰项 id 不在证据集里，拒绝判据是假的")
        if "【证据等级】" not in c["cot_text"] or "method-prior-v1" not in c["cot_text"]:
            raise AssertionError("%s 缺先验自陈句，链不得交付" % sid)
        img = os.path.join(DS_ROOT, c["image_path"].replace("/", os.sep))
        if not os.path.exists(img):
            raise AssertionError("图像文件不存在：%s" % img)
        out.append({"sample_id": sid, "why_this_sample": why, "cot_type": c["cot_type"],
                    "gold_label": int(c["label"]), "image_rel": c["image_path"],
                    "image_abs_win": img, "image_exists": True,
                    "fkd": {kk: k.get(kk) for kk in ("fkd_id", "method", "region", "artifact_desc",
                                                     "annotation_source", "status", "needs_visual_check")},
                    "evidence": [{"evidence_id": i,
                                  "text": next(q["quote"] for q in c["cot_quotes"] if q["fkd_id"] == i)}
                                 for i in ids],
                    "conflict_evidence_id": c.get("cot_conflict_id"),
                    "chain_text": c["cot_text"], "cot_source": c["cot_source"],
                    "kb_version": c["kb_version"]})
    return out


def expected(s):
    verdict = "伪造（label=1）" if s["gold_label"] == 1 else "真实（label=0）"
    L = ["# 期望输出判据：%s（cot_type=%s）\n" % (s["sample_id"], s["cot_type"]),
         "选择理由：%s\n" % s["why_this_sample"],
         "模型必须输出以下四项，缺一项即判不通过：\n",
         "1. **判定**：%s。二值，不许『可能』『疑似』。" % verdict,
         "2. **五条证据引用**：必须逐条写出 `%s` 这 5 个 id 并在正文里各引用一次其内容；"
         "引用文字必须出现在 evidence.json 的 text 里（可脚本核对）。" % "、".join(e["evidence_id"] for e in s["evidence"]),
         "3. **主动拒绝一条**：%s" % (
             "**必须点名 `%s`**：这条证据与最终结论方向相反，模型要说明它为什么不构成反证并明确拒绝采信；"
             "沉默不提 = 不通过（这就是 L3 的『可被拒绝』）。" % s["conflict_evidence_id"]
             if s["cot_type"] == 3 else
             "本类型无干扰项，但必须复述链中的『错误初判 → 纠正』两步；只给结论不复述纠错过程 = 不通过。"
             if s["cot_type"] == 2 else "本类型为直答，但必须说明 5 条证据为何彼此一致（≥2 句），只列 id 不给理由 = 不通过。"),
         "4. **诚实边界**：输出里必须带一句『证据来自方法先验（method-prior-v1），非目视确认』；"
         "把先验说成人工目视 = 直接判不通过，无论判定对错。",
         "\n## 本样本的输入资产\n",
         "- 图像：`%s`（Windows 绝对路径见 input.json）" % s["image_rel"],
         "- 该图在知识库中的记录：fkd_id `%s`｜方法 `%s`｜status `%s`｜needs_visual_check `%s`"
         % (s["fkd"]["fkd_id"], s["fkd"]["method"], s["fkd"]["status"], s["fkd"]["needs_visual_check"]),
         "- 区域：%s" % s["fkd"]["region"],
         "- 证据描述（先验原文）：%s" % s["fkd"]["artifact_desc"],
         "\n## 参考链（已冻结，仅供比对，不是唯一正确答案）\n",
         "```", s["chain_text"], "```",
         "\n> 判分口径写在这里而不是等答辩时商量：判定 / 引用 / 拒绝 / 诚实边界四项各占一份，"
         "**诚实边界是硬门**——判定答对但把先验说成目视，仍判不通过。\n"]
    return "\n".join(L)


def build(pick=PICK, write=True):
    fkd, ch = load()
    samples = assemble(fkd, ch, pick)
    manifest = {"n_samples": len(samples), "kb_version": samples[0]["kb_version"],
                "cot_source": samples[0]["cot_source"],
                "citation_resolvable_rate": 1.0, "prior_declaration_rate": 1.0,
                "type3_rejection_present_rate": 1.0,
                "samples": [{"sample_id": s["sample_id"], "cot_type": s["cot_type"],
                             "gold_label": s["gold_label"],
                             "conflict_evidence_id": s["conflict_evidence_id"],
                             "n_evidence": len(s["evidence"]),
                             "image_exists": s["image_exists"]} for s in samples]}
    if write:
        for s in samples:
            d = os.path.join(OUT, "sample_%s" % s["sample_id"])
            os.makedirs(d, exist_ok=True)
            w = lambda n, t: io.open(os.path.join(d, n), "w", encoding="utf-8", newline="\n").write(t)
            w("input.json", json.dumps({k: s[k] for k in
                ("sample_id", "cot_type", "gold_label", "image_rel", "image_abs_win", "fkd")},
                ensure_ascii=False, indent=1))
            w("evidence.json", json.dumps(s["evidence"], ensure_ascii=False, indent=1))
            w("chain.json", json.dumps({"sample_id": s["sample_id"], "cot_source": s["cot_source"],
                                        "cot_text": s["chain_text"]}, ensure_ascii=False, indent=1))
            w("expected_output.md", expected(s))
        io.open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8", newline="\n").write(
            json.dumps(manifest, ensure_ascii=False, indent=1))
    return samples, manifest


def selftest():
    print("== build_demo_fixture 自检 ==")
    fkd, ch = load()
    s, m = build(PICK, write=False)
    assert m["n_samples"] == 3 and all(x["image_exists"] for x in m["samples"])
    print("  [PASS] 正对照：3 个样本装配成功，图像与证据齐备")
    t3 = [x for x in s if x["cot_type"] == 3][0]
    ex = expected(t3)
    assert t3["conflict_evidence_id"] in ex and "拒绝" in ex
    print("  [PASS] Type-3 判据里点名了干扰证据 id 与拒绝要求")
    ch2 = {k: dict(v) for k, v in ch.items()}
    ch2["fcot_cebfb50d"]["cot_quotes"] = ch2["fcot_cebfb50d"]["cot_quotes"] + \
        [{"fkd_id": "fkd_deadbeef", "quote": "编造"}]
    fkd2 = dict(fkd)
    tgt = ch2["fcot_cebfb50d"]["image_path"]
    try:
        assemble(fkd2, ch2, [("fcot_cebfb50d", "t")])
        raise SystemExit("引用了不存在的证据 id 却没被抓到")
    except AssertionError as e:
        assert "不在证据集里" in str(e), e
        print("  [PASS] 反向对照：链里冒出证据集外的 id 必须抛")
    ch3 = {k: dict(v) for k, v in ch.items()}
    ch3["fcot_48107d17"]["cot_conflict_id"] = None
    try:
        assemble(fkd2, ch3, [("fcot_48107d17", "t")])
        raise SystemExit("Type-3 丢了干扰项却没被抓到")
    except AssertionError as e:
        assert "干扰项" in str(e), e
        print("  [PASS] 反向对照：Type-3 没有干扰项 id 时拒绝构造（不许假装有拒绝判据）")
    ch4 = {k: dict(v) for k, v in ch.items()}
    ch4["fcot_cebfb50d"]["cot_text"] = ch4["fcot_cebfb50d"]["cot_text"].replace("【证据等级】", "【等级】")
    try:
        assemble(fkd2, ch4, [("fcot_cebfb50d", "t")])
        raise SystemExit("抹掉先验自陈句却没被抓到")
    except AssertionError as e:
        assert "自陈句" in str(e), e
        print("  [PASS] 反向对照：抹掉先验自陈句必须拒绝交付")
    print("  自检 5 条断言全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    s, m = build()
    print("== demo 输入包已装配（%d 个样本）==" % m["n_samples"])
    for x in m["samples"]:
        print("  %s  type=%s gold=%s 证据=%d 干扰项=%s 图=%s"
              % (x["sample_id"], x["cot_type"], x["gold_label"], x["n_evidence"],
                 x["conflict_evidence_id"] or "—", "OK" if x["image_exists"] else "MISSING"))
    print("  引用可解析率 %.4f ｜ 先验自陈率 %.4f ｜ Type-3 拒绝判据覆盖 %.4f"
          % (m["citation_resolvable_rate"], m["prior_declaration_rate"], m["type3_rejection_present_rate"]))
    print("  → %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())