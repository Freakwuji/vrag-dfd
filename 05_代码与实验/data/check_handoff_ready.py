# -*- coding: utf-8 -*-
"""交接就绪检查：P3 拿到库能不能直接用、A 拿到供料单能不能直接跑。

为什么要有这个：交接物「齐了」和「能用」是两件事。库齐了但 manifest 与索引条目数不一致、
提取器目录少一个权重文件、供料单里点到的参数名在脚本里其实叫别的——这些都不会报错，
只会在对面那边跑到一半才炸，然后通过微信回来问我要路径。

本脚本只做**静态可执行性**检查，不训练、不改任何东西：
  P3 侧：manifest 与盘上现算一致 → 两库索引按 manifest 的 dim/entries 能解析 → 抽 3 条是单位向量
         → 提取器两件（backbone 目录 + 残差 ckpt）字节数与 manifest 一致
  A  侧：供料单里点到的冻结件在盘上且 sha256_16 与台账 frozen 一致；供料单里写到的
         `ledger_add.py add` 参数名在源码里真的存在（写错一个字，A 会在入账那一步卡住）

用法：
    python check_handoff_ready.py run
    python check_handoff_ready.py selftest     # 负对照：篡改 manifest 条目数/参数名，必须报出来
"""
import hashlib
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = HERE
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
KB = os.path.join(ROOT, "knowledge_base")
MANIFEST = os.path.join(KB, "manifest.json")
SHEET = os.path.join(ROOT, "07_交付", "H-D4供料单-A.md")
LEDGER = os.path.join(HERE, "results", "results.json")
HEAD = 45


def sha16(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]


def p3_checks(manifest=None):
    """返回 [(项目, ok, 说明)]。manifest 可注入（自检时用改坏的副本）。"""
    out = []
    if not os.path.exists(MANIFEST):
        cold = os.environ.get("DSH_COLD") == "1"
        return [("manifest 存在", None if cold else False,
                 ("资产（模型/库）不进源码包，冷跑测不到 —— 这不是通过" if cold
                  else "缺 knowledge_base/manifest.json（先跑 build_fkd_manifest.py run）"))]
    man = manifest or json.load(io.open(MANIFEST, encoding="utf-8"))
    out.append(("manifest 存在", True, "%d B" % os.path.getsize(MANIFEST)))
    dim = man["index_layout"]["dim"]
    for lib, L in man["libs"].items():
        # 只读 manifest 的字段：检查器自己另写一份路径，就等于没核 manifest
        idx = os.path.join(ROOT, L["index_file"])
        meta = os.path.join(ROOT, L["metadata_file"])
        ok_files = os.path.exists(idx) and os.path.exists(meta)
        out.append(("%s 文件齐" % lib, ok_files, "索引 %s ｜ 元数据 %s"
                    % (os.path.exists(idx), os.path.exists(meta))))
        if not ok_files:
            continue
        n = (os.path.getsize(idx) - HEAD) // (dim * 4)
        ok_n = n == L["entries"]
        out.append(("%s 条目对得上" % lib, ok_n, "按 manifest dim=%d 解析出 %d，清单写 %d"
                    % (dim, n, L["entries"])))
        m = json.load(io.open(meta, encoding="utf-8-sig"))
        out.append(("%s 元数据条数" % lib, len(m) == L["entries"],
                    "元数据 %d ｜ 清单 %d" % (len(m), L["entries"])))
        # 抽 3 条看是不是单位向量（manifest 说 L2 归一化，就要真能验）
        import struct
        raw = open(idx, "rb").read()
        rows = []
        for i in (0, n // 2, n - 1):
            v = struct.unpack("<%df" % dim, raw[HEAD + i * dim * 4: HEAD + (i + 1) * dim * 4])
            rows.append(sum(x * x for x in v) ** 0.5)
        ok_unit = all(abs(r - 1.0) < 1e-3 for r in rows)
        out.append(("%s 单位向量" % lib, ok_unit, "抽 3 条模长 %s" % ["%.4f" % r for r in rows]))
    ex = man["extractor"]
    bb = os.path.join(ROOT, ex["backbone_dir"], ex["backbone_file"])
    ck = os.path.join(ROOT, ex["finetune_ckpt"])
    out.append(("提取器 backbone", os.path.exists(bb) and os.path.getsize(bb) == ex["backbone_bytes"],
                "%d B（清单 %d）" % (os.path.getsize(bb) if os.path.exists(bb) else -1,
                                    ex["backbone_bytes"])))
    out.append(("提取器 残差 ckpt",
                os.path.exists(ck) and sha16(ck) == ex["finetune_ckpt_sha256"][:16],
                "sha16 %s（清单 %s）" % (sha16(ck) if os.path.exists(ck) else "缺",
                                        ex["finetune_ckpt_sha256"][:16])))
    return out


def a_checks(manifest=None, sheet_text=None):
    """A 侧：冻结件对得上台账 + 供料单点到的 ledger_add 参数名真的存在。"""
    out = []
    text = sheet_text if sheet_text is not None else (
        io.open(SHEET, encoding="utf-8").read() if os.path.exists(SHEET) else "")
    out.append(("供料单在盘", bool(text), SHEET if text else "缺 H-D4供料单-A.md"))
    if not text:
        return out
    d = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    frozen = {os.path.basename(str(f["path"]).replace(chr(92), "/")): f
              for f in (d.get("frozen") or [])}
    qf = os.path.join(HERE, "fcot")
    # 不再写死文件名：供料单点到哪些，就核哪些（写死会导致新文件永远不被检查）
    named = sorted(set(re.findall(r"`(fcot_[A-Za-z0-9_]+\.jsonl)`", text)))
    if not named:
        out.append(("供料单点到 fcot 文件", False, "一 bis 表里没抽出任何 fcot 文件名"))
    for name in named:
        p = os.path.join(qf, name)
        if name not in frozen:
            out.append(("冻结件登记 %s" % name, False, "台账 frozen 里没有这一条"))
            continue
        want = str(frozen[name].get("sha256_16", ""))[:16]
        got = sha16(p) if os.path.exists(p) else "缺"
        out.append(("冻结件 %s" % name, got == want, "盘上 %s ｜ 台账 %s" % (got, want)))
    # 主判据行点到的文件必须**整臂带链**：cot_text 空的臂 = 训练侧没有 RAG 输入，
    # 跑出来的效应会被抹平，而账面上一切正常。这是供料单最容易犯的错。
    main_files = []
    for line in text.splitlines():
        if "主判据" in line and "留档" not in line:
            main_files += re.findall(r"`(fcot_[A-Za-z0-9_]+\.jsonl)`", line)
    for name in sorted(set(main_files)):
        fp = os.path.join(qf, name)
        if not os.path.exists(fp):
            out.append(("主判据文件在盘 %s" % name, False, "盘上没有这个文件"))
            continue
        rows = [json.loads(l) for l in io.open(fp, encoding="utf-8-sig") if l.strip()]
        chained = sum(1 for r in rows if str(r.get("cot_text", "")).strip())
        out.append(("主判据文件整臂带链 %s" % name, chained == len(rows),
                    "带链 %d / 行数 %d（0 条带链 = 该臂在训练侧没有 RAG 输入）" % (chained, len(rows))))

    # 供料单里出现的 ledger_add 参数名必须在源码里存在
    src = io.open(os.path.join(HERE, "ledger_add.py"), encoding="utf-8").read()
    # 只看 `ledger_add.py add …` 那几行：供料单里还有 `run_gate.py --strict`，那不是入账参数
    ledger_lines = [l for l in text.splitlines() if "ledger_add.py" in l]
    args = sorted(set(re.findall(r"--[a-z][a-z0-9\-]{2,}", "\n".join(ledger_lines))))
    miss = [a for a in args if a not in src]
    out.append(("供料单参数名可解析", not miss,
                "点到的参数 %d 个，源码里找不到：%s" % (len(args), miss or "无")))
    # 供料单点到的 --arm 不能是台账里不存在的自创名（必须落在已登记的臂里）
    arms = sorted({r["arm"] for r in d["rows"] if str(r.get("exp", "")).startswith("F-CoT")
                   or "fcot" in str(r.get("arm", ""))})
    sheet_arms = sorted(set(re.findall(r"--arm\s+(fcot_[A-Za-z0-9_]+)", text)))
    unknown = [x for x in sheet_arms if arms and x not in arms]
    out.append(("--arm 名字已登记", not unknown,
                "供料单用 %s ｜ 台账已有 %d 个 fcot 臂%s"
                % (sheet_arms, len(arms), ("" if not unknown else "，未登记：%s" % unknown))))
    return out


README = os.path.join(KB, "README.md")


def _readme_numbers(text):
    """README 里的数字 token：小数逐位核台账，大整数核 manifest 文本。"""
    import re as _re
    decs = sorted(set(_re.findall(r"(?<![\d.])\d\.\d{3,4}(?![\d])", text)))
    ints = sorted({x for x in _re.findall(r"(?<![\d.])\d{3,}(?![\d.])", text)})
    return decs, ints


def readme_checks(text=None):
    """README 的三类可核性：路径存在 / 命令入口接受子命令 / 数字有出处。"""
    import re as _re
    out = []
    if text is None:
        if not os.path.exists(README):
            cold = os.environ.get("DSH_COLD") == "1"
            return [("README 在盘", None if cold else False,
                     ("README 随资产同发，不进源码包：冷跑测不到 —— 这不是通过" if cold
                      else "缺 knowledge_base/README.md（该文件与资产同发）"))]
        text = io.open(README, encoding="utf-8").read()
    out.append(("README 在盘", True, "%d B" % len(text.encode("utf-8"))))

    # ① 路径：只认带目录分隔符且带已知后缀的 token（避免把 `k=1` 之类当路径）
    paths = sorted({t for t in _re.findall(r"[\w./\-]+\.(?:py|json|bin|pth|md|safetensors)", text)
                    if "/" in t})
    ASSET = ("knowledge_base/knowledge_base/", "models_clip/", "data/images/", "data_test_frames/")
    miss = [p for p in paths
            if not (os.path.exists(os.path.join(ROOT, p)) or os.path.exists(os.path.join(DATA, p)))]
    miss_code = [p for p in miss if not p.startswith(ASSET)]
    miss_asset = [p for p in miss if p.startswith(ASSET)]
    cold = os.environ.get("DSH_COLD") == "1"
    if miss_code or (miss_asset and not cold):
        out.append(("README 里的路径都在", False,
                    "%d 个路径令牌，问题：%s" % (len(paths), miss_code or miss_asset)))
    elif miss_asset:
        out.append(("README 里的路径都在", None,
                    "代码/文档路径全在；%d 个资产路径冷跑测不到（%s…）"
                    % (len(miss_asset), miss_asset[0])))
    else:
        out.append(("README 里的路径都在", True, "%d 个路径令牌全在" % len(paths)))

    # ② 命令：`python X.py sub` 的 X 必须存在，sub 必须是该脚本接受的入口
    cmds = sorted(set(_re.findall(r"python ([a-z0-9_]+\.py) ([a-z]+)", text)))
    bad = []
    for script, sub in cmds:
        p = os.path.join(DATA, script)
        if not os.path.exists(p):
            bad.append("%s 不存在" % script)
            continue
        src = io.open(p, encoding="utf-8").read()
        if ('"%s"' % sub) not in src and ("'%s'" % sub) not in src:
            bad.append("%s 不接受子命令 %s" % (script, sub))
    out.append(("README 里的命令能跑", not bad, "%d 条命令，问题：%s" % (len(cmds), bad or "无")))

    # ③ 数字：小数核台账（%.4f/%.3f 写法），大整数核 manifest 文本
    decs, ints = _readme_numbers(text)
    led = json.load(io.open(LEDGER, encoding="utf-8-sig"))
    valset = set()
    for r in led["rows"]:
        v = r.get("value")
        if isinstance(v, (int, float)):
            valset.add("%.4f" % v)
            valset.add("%.3f" % v)
    man_text = io.open(MANIFEST, encoding="utf-8").read() if os.path.exists(MANIFEST) else ""
    bad_d = [d for d in decs if d not in valset]
    n_set = {str(r.get("n")) for r in led["rows"] if isinstance(r.get("n"), int)}
    bad_i = [i for i in ints if i not in man_text and i not in n_set and i not in ("20261210",)]
    out.append(("README 里的小数有出处", not bad_d, "%d 个小数，台账里没有：%s" % (len(decs), bad_d or "无")))
    out.append(("README 里的大整数有出处", not bad_i,
                "%d 个整数，manifest 里没有：%s" % (len(ints), bad_i or "无")))
    return out



def summary(rows, tag):
    bad = [r for r in rows if r[1] is False]
    un = [r for r in rows if r[1] is None]
    print("== %s：%d/%d 通过%s ==" % (tag, len(rows) - len(bad) - len(un),
                                    len(rows) - len(un),
                                    ("（另 %d 项测不到）" % len(un)) if un else ""))
    for name, ok, msg in rows:
        mark = "OK  " if ok is True else ("FAIL" if ok is False else "测不到")
        print("   %s %-24s %s" % (mark, name, msg))
    return len(bad), len(un)


def main():
    b1, u1 = summary(p3_checks(), "P3 交接：拿到库能不能直接用")
    b2, u2 = summary(a_checks(), "A 交接：拿到供料单能不能直接跑")
    b3, u3 = summary(readme_checks(), "交接说明：README 里的话机器可核吗")
    bad, un = b1 + b2 + b3, u1 + u2 + u3
    if bad:
        print("   -> 有 %d 项没就绪（上面 FAIL 行）%s"
              % (bad, ("；另有 %d 项测不到" % un) if un else ""))
        return 1
    print("   -> %s" % (("两侧都就绪" if not un else
                        "能判的都就绪；本次没判 %d 项（输入不在盘上，不是通过）" % un)))
    return 0


def selftest_cold():
    """冷跑（资产不在包内）的自检：只验能判的，并把测不到的明写出来。"""
    print("== check_handoff_ready 自检（冷跑档）==")
    has_readme = os.path.exists(README)
    keep = MANIFEST
    probe = os.path.join(ROOT, "knowledge_base", "__cold_probe__.json")
    try:
        globals()["MANIFEST"] = probe          # 装成资产不在盘：冷包的实况
        os.environ["DSH_COLD"] = "1"
        cold = p3_checks()
        assert cold and all(r[1] is None for r in cold), \
            "冷跑且资产不在 → P3 侧应当全是「测不到」：%s" % cold
        print("  [PASS] 正对照：冷跑 + 资产不在 → P3 侧记「测不到」（不是通过，也不是失败）")
        os.environ.pop("DSH_COLD", None)
        warm = p3_checks()
        assert warm and all(r[1] is False for r in warm), \
            "非冷跑 + 资产不在 → 必须判 FAIL：%s" % warm
        print("  [PASS] 负对照：摘掉 DSH_COLD 再看 → 判 FAIL（不许拿冷跑当挡箭牌）")
    finally:
        globals()["MANIFEST"] = keep
        os.environ["DSH_COLD"] = "1"
    abad = [r for r in a_checks() if r[1] is False]
    assert not abad, "冷跑里 A 侧（冻结件/台账/供料单在包里）就该全过：%s" % abad
    print("  [PASS] 正对照：冷跑里 A 侧照常严格检查并通过（冻结件 sha16 + 参数名）")
    txt = io.open(SHEET, encoding="utf-8").read() + (
        "\npython ledger_add.py add --exp X --arm fcot_t3_02 --nonsense-flag 1\n")
    hits = [r for r in a_checks(sheet_text=txt) if r[1] is False]
    assert any("参数名可解析" in r[0] for r in hits), "冷跑里假参数没被抓到"
    print("  [PASS] 负对照：冷跑里塞一个源码里没有的参数 → 照样 FAIL 并点名")
    # 负对照：把 0.2 臂改指到 cot_text 全空的 fcot_v1.jsonl → 必须红
    bad_map = io.open(SHEET, encoding="utf-8").read().replace(
        "`fcot_t3_02` | `fcot_v1_cot.jsonl`", "`fcot_t3_02` | `fcot_v1.jsonl`")
    hits = [r for r in a_checks(sheet_text=bad_map) if r[1] is False]
    assert any("整臂带链" in r[0] for r in hits), \
        "把 0.2 臂指向 cot_text 全空的文件竟没被抓到：%s" % hits
    print("  [PASS] 负对照：0.2 臂改指全空链文件 → FAIL 并点名「整臂带链」")
    if has_readme:
        assert not [r for r in readme_checks() if r[1] is False], \
            "盘上有 README 却不可核：%s" % readme_checks()
        print("  [PASS] 正对照：README 路径/命令/数字三组全可核")
    else:
        un = readme_checks()
        assert un and all(r[1] is None for r in un), \
            "冷包里没有 README 又不记「测不到」：%s" % un
        print("  [SKIP] README 组：README 随资产同发，冷包里没有它 → 记「测不到」，这不是通过")
    print("  自检（冷跑档）全部通过")
    return 0


def selftest():
    if os.environ.get("DSH_COLD") == "1":
        return selftest_cold()
    print("== check_handoff_ready 自检 ==")
    man = json.load(io.open(MANIFEST, encoding="utf-8"))
    assert not [r for r in p3_checks() if r[1] is False], "真盘上 P3 侧就不就绪，先修好再谈检查器"
    print("  [PASS] 正对照：真盘上 P3 侧全通过")
    # 负对照 ①：把条目数改坏 → 必须报不一致
    bad = json.loads(json.dumps(man))
    bad["libs"]["ffpp_effort"]["entries"] += 1
    hits = [r for r in p3_checks(bad) if not r[1]]
    assert any("条目对得上" in r[0] for r in hits), "条目数改坏没被抓到"
    print("  [PASS] 负对照：manifest 条目数改坏 → 报「条目对得上」FAIL")
    # 负对照 ②：把 dim 改坏 → 解析出的条目数必错
    bad2 = json.loads(json.dumps(man))
    bad2["index_layout"]["dim"] = 512
    hits2 = [r for r in p3_checks(bad2) if not r[1]]
    assert any("条目对得上" in r[0] for r in hits2) or any("单位向量" in r[0] for r in hits2), \
        "dim 改坏没被抓到"
    print("  [PASS] 负对照：manifest dim 改坏 → 解析/单位向量检查必红")
    # 负对照 ③：供料单里塞一个不存在的参数名 → 必须报出来
    txt = io.open(SHEET, encoding="utf-8").read() + (
        "\npython ledger_add.py add --exp X --arm fcot_t3_02 --nonsense-flag 1\n")
    hits3 = [r for r in a_checks(sheet_text=txt) if not r[1]]
    assert any("参数名可解析" in r[0] for r in hits3), "缺参数名没被抓到"
    print("  [PASS] 负对照：供料单点一个源码里没有的参数 → 报 FAIL 并点名")
    assert not [r for r in a_checks() if not r[1]], "真盘上 A 侧就不就绪"
    print("  [PASS] 正对照：真盘上 A 侧全通过（冻结件 sha16 与台账一致、参数名可解析）")
    # 冷跑模拟：把 MANIFEST 指到一个空路径 + DSH_COLD=1 → P3 侧必须是「测不到」，不是失败
    keep = MANIFEST
    globals()["MANIFEST"] = os.path.join(ROOT, "knowledge_base", "__cold_probe__.json")
    os.environ["DSH_COLD"] = "1"
    cold = p3_checks()
    os.environ.pop("DSH_COLD", None)
    warm = p3_checks()
    globals()["MANIFEST"] = keep
    assert all(r[1] is None for r in cold), "冷跑时 P3 侧应当全是「测不到」：%s" % cold
    assert all(r[1] is False for r in warm), "资产不在盘但非冷跑时应当判 FAIL：%s" % warm
    print("  [PASS] 正对照：冷跑 → P3 侧记「测不到」（不是通过）")
    print("  [PASS] 负对照：非冷跑 + 资产不在盘 → 照样判 FAIL（不许拿冷跑当挡箭牌）")
    assert not [r for r in readme_checks() if r[1] is False], "真盘上 README 就不可核：%s" % readme_checks()
    print("  [PASS] 正对照：README 路径/命令/数字三组全可核")
    if not os.path.exists(README):
        print("  自检（冷跑档）通过：README 组记「测不到」")
        return 0
    txt0 = io.open(README, encoding="utf-8").read()
    for label, junk, key in (("假路径", "\\n见 knowledge_base/__nope__/x.json", "路径都在"),
                             ("假子命令", "\\npython ledger_add.py nosuchsub", "命令能跑"),
                             ("查无出处的小数", "\\ntop-1 0.9876", "小数有出处")):
        hits = [r for r in readme_checks(txt0 + junk) if r[1] is False]
        assert any(key in r[0] for r in hits), "README 里塞%s没被抓到" % label
    print("  [PASS] 负对照三连：假路径 / 假子命令 / 查无出处的小数 → 全部报 FAIL")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python check_handoff_ready.py [run|selftest]")
    sys.exit(selftest() if argv[0] == "selftest" else main())
