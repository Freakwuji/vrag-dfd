# -*- coding: utf-8 -*-
"""DA5：用 FKD 证据文本生成 F-CoT 三类推理链（evidence-grounded template v2）。

为什么是模板而不是让模型自由写：这 800 条要进训练，链里每一句关于证据的陈述都必须能
逐字追回 FKD 条目。自由生成的链读起来更像人话，但没有任何机制保证它引用的证据存在——
那正是本项目要检测的失败模式，不该由数据自己制造。所以：

  · 证据陈述 = 从对应 fkd_id 的 artifact_desc 里**逐字切段**引用（可机械核对）
  · 推理骨架 = 三类固定模板（Type-1 交叉核对 / Type-2 错判纠正 / Type-3 干扰证据识别）
  · 诚实标注 = 每条链末尾固定一句「证据等级」，写明这些描述来自方法先验

`cot_source` 如实写 `evidence-grounded-template-v2`，不伪装人工、也不伪装大模型自由撰写。
用法：python build_cot_chains.py selftest | build [--out ...] | verify [--file ...]
"""
import argparse
import collections
import hashlib
import io
import json
import os
import sys

FCOT_IN = "fcot/fcot_v1_t3_40_fix.jsonl"
FKD_IN = "fkd/fkd_v1_sowaiba_400pairs_annotated.jsonl"
OUT = "fcot/fcot_v1_t3_40_fix_cot.jsonl"
COT_SOURCE = "evidence-grounded-template-v2"
LABEL_CN = {0: "真实（未经伪造）", 1: "伪造"}
CAVEAT = ("【证据等级】以上证据描述来自方法先验（annotation_source=method-prior-v1），"
          "未经逐条目视确认；区域级断言以抽检结果为准。")


def read_jsonl(p):
    return [json.loads(l) for l in io.open(p, encoding="utf-8-sig") if l.strip()]


def segments(desc):
    """把 artifact_desc 按「；」逐字切段。切段不改字，所以引用仍是原文子串。"""
    segs = [s.strip() for s in str(desc).split("；") if s.strip()]
    return segs or [str(desc).strip()]


def build_chains(fcot, fkd):
    kb = {r["fkd_id"]: r for r in fkd}
    out = []
    for r in fcot:
        ids = list(r.get("evidence_ids") or [])
        if not ids:
            raise SystemExit("%s 没有 evidence_ids，无法生成接地链" % r.get("sample_id"))
        for i in ids:
            if i not in kb:
                raise SystemExit("%s 引用了 KB 里不存在的证据 %s" % (r.get("sample_id"), i))
        gold = int(r["label"])
        t = str(r.get("cot_type"))

        quotes = []
        for k, i in enumerate(ids):
            segs = segments(kb[i]["artifact_desc"])
            quotes.append(segs[k % len(segs)])
        head = ["【证据核对】本图共取 %d 条取证知识库证据。" % len(ids)]
        for i, q in zip(ids, quotes):
            head.append("- [%s] 方法=%s｜区域=%s｜证据描述：%s" % (i, kb[i]["method"], kb[i]["region"], q))

        conflict = [i for i in ids if int(kb[i]["label"]) != gold]
        body = []
        if t == "1":
            if conflict:
                raise SystemExit("Type-1 出现反标签证据 %s，与模板语义冲突（应归 Type-3）" % conflict)
            body.append("【交叉核对】%s 条证据的方法与区域描述全部落在「%s」一侧，没有一条来自相反侧。"
                        % (len(ids), LABEL_CN[gold]))
            body.append("【结论】%s。依据：%s 共 %d 条同侧证据一致。" % (LABEL_CN[gold], "、".join(ids), len(ids)))
        elif t == "2":
            if conflict:
                raise SystemExit("Type-2 出现反标签证据 %s，与「初始错判后由同侧证据纠正」的语义冲突" % conflict)
            wrong = 1 - gold
            body.append("【初始判断（错误）】%s。" % LABEL_CN[wrong])
            body.append("【纠正】逐条比对上述 %d 条证据后，初始判断不成立：它们全部属于「%s」一侧的描述（%s）。"
                        % (len(ids), LABEL_CN[gold], "、".join(ids)))
            body.append("【修正结论】%s。" % LABEL_CN[gold])
        elif t == "3":
            if len(conflict) != 1:
                raise SystemExit("Type-3 期望恰好 1 条干扰证据，实际 %d 条（%s）" % (len(conflict), ids))
            c = conflict[0]
            cq = segments(kb[c]["artifact_desc"])[0]
            body.append("【干扰识别】[%s] 与其余 %d 条不一致：它的描述属于「%s」一侧（“%s”），"
                        "与本图判定方向相反，应予降权。" % (c, len(ids) - 1, LABEL_CN[1 - gold], cq))
            same = [i for i in ids if i != c]
            body.append("【结论】以其余 %d 条同侧证据为准：%s。干扰证据 id：%s。"
                        % (len(same), LABEL_CN[gold], c))
        else:
            raise SystemExit("未知 cot_type：%r" % t)

        r2 = dict(r)
        r2["cot_text"] = "\n".join(head + body + [CAVEAT])
        r2["cot_quotes"] = [{"fkd_id": i, "quote": q} for i, q in zip(ids, quotes)]
        r2["cot_conflict_id"] = conflict[0] if (t == "3" and conflict) else None
        r2["cot_source"] = COT_SOURCE
        r2["status"] = "generated-grounded"
        out.append(r2)
    return out


def verify_rows(rows, fkd):
    """全量校验。任何一条不过直接抛——这是数据交付的底线，不是警告。"""
    kb = {r["fkd_id"]: r for r in fkd}
    n_id = n_quote = n_conf = 0
    for r in rows:
        t = str(r.get("cot_type"))
        ids = list(r.get("evidence_ids") or [])
        txt = str(r.get("cot_text") or "")
        if not txt.strip():
            raise AssertionError("%s 的 cot_text 为空" % r.get("sample_id"))
        for i in ids:                                    # 断言 1：全部证据被引用
            if ("[%s]" % i) not in txt and i not in txt:
                raise AssertionError("%s 的链里没引用证据 %s" % (r.get("sample_id"), i))
            n_id += 1
        for q in r.get("cot_quotes") or []:              # 断言 2：引用逐字接地
            src = str(kb[q["fkd_id"]]["artifact_desc"])
            if q["quote"] not in src:
                raise AssertionError("%s 引用了 KB 里不存在的话：%s → %r" % (r.get("sample_id"), q["fkd_id"], q["quote"][:40]))
            n_quote += 1
        # 断言 5：证据是先验时链必须有**独立的自陈句**。
        # 只查「先验」二字不够：证据原文本来就有「方法先验（非目视）」，
        # 引用证据就把这个词带进链里，自陈句被删掉也照样过关（本条曾被自家负对照抓出来）。
        if any(str(kb[i].get("annotation_source", "")).startswith("method-prior") for i in ids):
            if "【证据等级】" not in txt or "method-prior-v1" not in txt:
                raise AssertionError("%s 引用了先验证据，却缺独立的「【证据等级】…method-prior-v1」自陈句"
                                     % r.get("sample_id"))
        if t == "3":                                     # 断言 3：干扰证据判定正确
            c = r.get("cot_conflict_id")
            if not c or int(kb[c]["label"]) == int(r["label"]):
                raise AssertionError("%s 的干扰证据 id 不成立（它其实与标签同侧）" % r.get("sample_id"))
            if c not in txt:
                raise AssertionError("%s 的链里没写出干扰证据 id" % r.get("sample_id"))
            n_conf += 1
        if t == "2":                                     # 断言 4：错判标签必须 ≠ gold
            wrong = LABEL_CN[1 - int(r["label"])]
            if ("【初始判断（错误）】%s。" % wrong) not in txt:
                raise AssertionError("%s 的 Type-2 链把正确答案写成了初始错判" % r.get("sample_id"))
    return {"n_rows": len(rows), "n_evidence_cited": n_id, "n_quotes_checked": n_quote,
            "n_type3_conflict": n_conf,
            "type_mix": dict(collections.Counter(str(r.get("cot_type")) for r in rows)),
            "chars_mean": sum(len(str(r["cot_text"])) for r in rows) / float(len(rows))}


def selftest():
    print("== build_cot_chains 自检 ==")
    fkd = [{"fkd_id": "k_r", "label": 0, "method": "original", "region": "整帧",
            "artifact_desc": "方法先验（非目视）：原始素材无本方法引入的伪造痕迹；源素材本身是否含其他伪造未核查",
            "annotation_source": "method-prior-v1"},
           {"fkd_id": "k_f", "label": 1, "method": "inswapper_128", "region": "面部区域",
            "artifact_desc": "方法先验（非目视）：全脸替换 128×128 贴回；贴回边界羽化与色温不一致；时序闪烁单帧不可判",
            "annotation_source": "method-prior-v1"}]
    fcot = [{"sample_id": "s1", "label": 0, "cot_type": "1", "evidence_ids": ["k_r", "k_r"]},
            {"sample_id": "s2", "label": 0, "cot_type": "2", "evidence_ids": ["k_r", "k_r"]},
            {"sample_id": "s3", "label": 0, "cot_type": "3", "evidence_ids": ["k_r", "k_f"]}]
    rows = build_chains(fcot, fkd)
    v = verify_rows(rows, fkd)
    assert v["n_type3_conflict"] == 1 and v["n_quotes_checked"] == 6, v
    print("  [PASS] 正对照：三类链生成并通过全量校验（引用 6 处、干扰证据 1 处）")
    assert "【初始判断（错误）】伪造。" in rows[1]["cot_text"]
    assert "【初始判断（错误）】真实（未经伪造）。" not in rows[1]["cot_text"]
    print("  [PASS] Type-2 的初始错判写的是**相反**标签（不会把正确答案当错判）")
    assert "先验" in rows[0]["cot_text"]
    print("  [PASS] 引用先验证据的链自陈「先验」（不伪装成目视）")

    def mut(fn):
        bad = [dict(x) for x in rows]
        fn(bad)
        try:
            verify_rows(bad, fkd)
            return None
        except AssertionError as e:
            return str(e)
    msg = mut(lambda b: b[0].__setitem__("cot_quotes", [{"fkd_id": "k_r", "quote": "贴回边界羽化与色温不一致"}]))
    assert msg and "不存在的话" in msg, "伪造引用没被抓到"
    print("  [PASS] 反向对照：把引用换成别的证据的原话 → 接地断言抛异常")
    msg = mut(lambda b: b[2].__setitem__("cot_conflict_id", "k_r"))
    assert msg and "不成立" in msg, "干扰证据写错没被抓到"
    print("  [PASS] 反向对照：Type-3 干扰 id 写成同侧证据 → 抛异常")
    msg = mut(lambda b: b[0].__setitem__("cot_text", b[0]["cot_text"].split("【证据等级】")[0]))
    assert msg and "自陈句" in msg, "删掉诚实标注没被抓到"
    print("  [PASS] 反向对照：删掉「【证据等级】」自陈句 → 抛异常（只查「先验」二字会被证据原文糊过去）")
    # 反向对照：verify 复核的必须是「你给的那份」。这里直接测分支取路径的规则。
    def _target(cmd_fcot, cmd_out):
        return cmd_fcot if cmd_fcot != FCOT_IN else cmd_out

    assert _target("fcot/other.jsonl", OUT) == "fcot/other.jsonl", "verify 仍会去验默认文件"
    assert _target(FCOT_IN, OUT) == OUT, "没给 --fcot 时应验 OUT"
    print("  [PASS] 反向对照：verify 认 --fcot 指向的文件（不再静默验默认 OUT）")

    a = build_chains(fcot, fkd)
    b = build_chains(fcot, fkd)
    assert [x["cot_text"] for x in a] == [x["cot_text"] for x in b], "两次生成不一致"
    print("  [PASS] 确定性：同输入两次生成的链逐字节相同")
    print("  自检 7 条断言全部通过")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="build", choices=["build", "selftest", "verify", ""])
    ap.add_argument("--fcot", default=FCOT_IN)
    ap.add_argument("--fkd", default=FKD_IN)
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    fkd = read_jsonl(a.fkd)
    if a.cmd == "verify":
        # 之前这里只读 a.out：于是 `verify --fcot 另一个文件` 会**静默去验默认 OUT**，
        # 打印的统计看起来完全正常（实测就踩过：验主臂，输出的是修复臂的数字）。
        # 改法：verify 认 --fcot 指向的文件，并**把复核的路径打出来**，让人一眼看出验的是谁。
        target = a.fcot if a.fcot != FCOT_IN else a.out
        v = verify_rows(read_jsonl(target), fkd)
        print("== 复核 %s ==" % target)
        for k in ("n_rows", "n_evidence_cited", "n_quotes_checked", "n_type3_conflict", "type_mix", "chars_mean"):
            print("  %s = %s" % (k, v[k]))
        return 0
    rows = build_chains(read_jsonl(a.fcot), fkd)
    v = verify_rows(rows, fkd)
    buf = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    with io.open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(buf)
    print("== DA5 推理链生成 ==")
    print("  输入 %s（%d 条）+ %s（%d 条）→ %s" % (a.fcot, len(rows), a.fkd, len(fkd), a.out))
    print("  类型分布 %s" % v["type_mix"])
    print("  证据引用 %d 处、逐字接地校验通过 %d 处、Type-3 干扰标注 %d 处"
          % (v["n_evidence_cited"], v["n_quotes_checked"], v["n_type3_conflict"]))
    print("  链平均长度 %.1f 字符 ｜ cot_source=%s" % (v["chars_mean"], COT_SOURCE))
    print("  sha256_16 = %s" % hashlib.sha256(buf.encode("utf-8")).hexdigest()[:16])
    return 0


if __name__ == "__main__":
    sys.exit(main())
