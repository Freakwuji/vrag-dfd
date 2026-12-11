# -*- coding: utf-8 -*-
"""交付源码包清单：把 data/ 下每个脚本归类为「仪器」或「辅助件」，一个都不许是黑户。

为什么不做成"把脚本复制进 code/"：复制品会和原件漂移，答辩时演示的是副本、台账记的是原件，
这种包比没有包更危险。所以本包只交付**清单 + 复验入口**，脚本留在唯一真源 `05_代码与实验/data/`。

规则（写死在 build_manifest 里）：data/*.py 必须满足其一——
  ① 出现在 selfcheck.py 的 INSTRUMENTS 登记表里（= 有 selftest、能被打红）；
  ② 在 code_helpers.json 里有非空 purpose（= 明确承认它是辅助件并说明干什么）。
两者都不满足 → 抛。这条规则专治我自己的一个老毛病：写了个一次性脚本、用完忘了登记，
半年后没人知道它是干什么的、能不能删。
"""
import argparse
import ast
import hashlib
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SELFCHECK = os.path.join(HERE, "selfcheck.py")
HELPERS = os.path.join(HERE, "code_helpers.json")
OUT = os.path.join(ROOT, "07_交付", "code")


def sha16(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()[:16]


def registry():
    """从 selfcheck.py 里把 INSTRUMENTS 抠出来（括号配对 + literal_eval，不靠缩进/空格猜）。"""
    s = io.open(SELFCHECK, encoding="utf-8").read()
    i = s.index("INSTRUMENTS")
    j = s.index("[", i)
    depth = 0
    for k in range(j, len(s)):
        if s[k] == "[":
            depth += 1
        elif s[k] == "]":
            depth -= 1
            if depth == 0:
                break
    items = ast.literal_eval(s[j:k + 1])
    out = {}
    for name, argv, desc in items:
        out[argv[0]] = {"name": name, "cmd": " ".join(argv[1:]), "desc": desc}
    if len(out) != len(items):
        raise AssertionError("登记表里有脚本名重复，登记表本身坏了")
    return out


def check_syntax(fname, src):
    """内存里编译一遍，不落 .pyc。中文串里混进 ASCII 引号这类错误，靠 selftest 才发现太晚了——
    没有 selftest 的辅助件（run_gate、5 个入账批次…）写崩了，以前没人会立刻知道。"""
    try:
        compile(src, fname, "exec")
    except SyntaxError as e:
        raise AssertionError("脚本语法错误：%s 第 %s 行（%s）" % (fname, e.lineno, e.msg))


def build_manifest(base=HERE, helper_map=None):
    reg = registry()
    hm = helper_map if helper_map is not None else json.load(io.open(HELPERS, encoding="utf-8-sig"))
    disk = sorted(f for f in os.listdir(base) if f.endswith(".py"))
    files, orphan, bad_helper = [], [], []
    for f in disk:
        p = os.path.join(base, f)
        check_syntax(f, io.open(p, encoding="utf-8-sig").read())
        rec = {"file": f, "sha256_16": sha16(p), "bytes": os.path.getsize(p)}
        if f.startswith("_"):
            orphan.append(f + "（一次性脚本：用完必须归档，不许留在真源目录里）")
        elif f in reg:
            rec.update(kind="instrument", **reg[f])
        elif (f[:-3] in hm) and str(hm[f[:-3]]).strip():
            rec.update(kind="helper", desc=hm[f[:-3]], cmd="（辅助件，无 selftest）")
        elif f[:-3] in hm:
            bad_helper.append(f)
        else:
            orphan.append(f)
        files.append(rec)
    if bad_helper:
        raise AssertionError("这些辅助件登记了但 purpose 为空：%s——写一行它是干什么的，很难，但必须写" % bad_helper)
    if orphan:
        raise AssertionError("黑户脚本（既没进仪器登记表，也没写用途）：%s" % orphan)
    files = sorted(files, key=lambda r: (r["kind"] != "instrument", r["file"]))
    return {"n_py": len(files), "n_instruments": sum(1 for r in files if r["kind"] == "instrument"),
            "n_helpers": sum(1 for r in files if r["kind"] == "helper"), "files": files}


def render(m):
    L = ["# 源码交付包：清单与复验入口\n",
         "> 由 `python build_code_manifest.py` 生成。**本包不复制脚本**：复制品会和原件漂移，"
         "演示的是副本、台账记的是原件，比没有包更危险。脚本唯一真源在 `05_代码与实验/data/`。\n",
         "## 一键复验（任何人，三条命令）\n",
         "```powershell",
         "cd 05_代码与实验/data",
         "$env:PYTHONIOENCODING=\"utf-8\"",
         "python selfcheck.py                # 仪器自检（%d 件，退出码 = 失败仪器数）" % m["n_instruments"],
         "python run_gate.py --strict        # 机械门：FAIL=0 WARN=0 且失败步数 0",
         "python render_g2_signoff.py verify # 冻结产物哈希 vs 盘上\n```",
         "\n## 环境（本机实测，不保证别机）\n",
         "- Python 3.12.10｜torch 2.12.0+cpu（无 GPU 也能全量跑完数据侧，全部测量是 CPU 级）",
         "- transformers 5.27.0（CLIP 骨干用）；**不依赖** huggingface_hub / datasets / open_clip / timm",
         "- 官方源不可达时走 `hf_fetch.py`（hf-mirror 续传，幂等 skip）",
         "- 数据集不在包内：图像根目录见 `07_交付/demo_fixture/*/input.json` 的绝对路径字段\n",
         "## 清单：data/ 下 %d 个脚本，全部有身份\n" % m["n_py"],
         "规则：要么进仪器登记表（有 selftest、能被打红），要么在 `code_helpers.json` 写清用途。"
         "**黑户脚本会让构建直接失败**——这条规则专治『写了个脚本用完忘登记，半年后没人知道它是干什么的』。\n",
         "| 类别 | 脚本 | sha256_16 | 怎么跑 | 干什么 |",
         "|---|---|---|---|---|"]
    for r in m["files"]:
        L.append("| %s | `%s` | `%s` | `%s` | %s |"
                 % ("仪器" if r["kind"] == "instrument" else "辅助", r["file"], r["sha256_16"],
                    r.get("cmd", ""), r["desc"]))
    L.append("\n## 台账与追溯\n")
    L.append("- 台账：`05_代码与实验/data/results/results.json`（每行带 log 指针、code_sha、seeds、口径）")
    L.append("- 追溯表：`docs/trace.md`（全量文件 sha256_16，`python make_trace.py --verify` 可自证）")
    L.append("- 台账快照（供报告核对）：`07_交付/台账快照.md`\n")
    L.append("## 本包**不**包含的东西（避免误会）\n")
    L.append("- 训练与推理代码：角色 A；demo 界面与模型接线：角色 D（数据侧只交 `demo_fixture/` 输入资产与判据）")
    L.append("- Effort 骨干权重、CLIP-LoRA 权重：本机网络下不可得，相关结论已在论文局限写明")
    L.append("- 视觉复核通道：`visual_audit_fkd.py` 只裁决答案，不生成答案；重跑需要人工/模型重新回答\n")
    return "\n".join(L) + "\n"


def selftest():
    print("== build_code_manifest 自检 ==")
    m = build_manifest()
    assert m["n_instruments"] >= 28 and m["n_helpers"] >= 10
    assert all(r["sha256_16"] and len(r["sha256_16"]) == 16 for r in m["files"])
    print("  [PASS] 正对照：盘上 %d 个脚本全部有身份（仪器 %d / 辅助 %d），哈希齐"
          % (m["n_py"], m["n_instruments"], m["n_helpers"]))
    reg = registry()
    missing = [f for f in reg if not os.path.exists(os.path.join(HERE, f))]
    assert not missing, "登记表里的脚本不在盘上：%s" % missing
    print("  [PASS] 正对照：登记表 %d 件全部能在盘上找到实体文件" % len(reg))
    hm = json.load(io.open(HELPERS, encoding="utf-8-sig"))
    hm2 = dict(hm)
    hm2.pop("run_gate", None)
    try:
        build_manifest(helper_map=hm2)
        raise SystemExit("删掉一个辅助件的用途后没被抓到")
    except AssertionError as e:
        assert "黑户脚本" in str(e), e
        print("  [PASS] 反向对照：脚本失去身份登记 → 构建失败（不许有黑户）")
    hm3 = dict(hm)
    hm3["run_gate"] = "   "
    try:
        build_manifest(helper_map=hm3)
        raise SystemExit("辅助件用途为空却没被抓到")
    except AssertionError as e:
        assert "purpose 为空" in str(e), e
        print("  [PASS] 反向对照：辅助件登记了名字但用途为空 → 构建失败")
    tmpf = os.path.join(HERE, "_selftest_leftover.py")
    io.open(tmpf, "w", encoding="utf-8").write("# 一次性脚本占位\n")
    try:
        try:
            build_manifest()
            raise SystemExit("目录里残留一次性脚本却没被抓到")
        except AssertionError as e:
            assert "黑户脚本" in str(e) and "_selftest_leftover" in str(e), e
        print("  [PASS] 反向对照：真源目录里残留 `_*.py` 一次性脚本 → 构建失败（归档不是可选项）")
    finally:
        os.remove(tmpf)
    doc = render(m)
    assert "一键复验" in doc and "不**包含" in doc
    print("  [PASS] 渲染：复验入口 + 清单 + 『不包含什么』齐备")
    try:
        check_syntax("t.py", 'L.append("覆盖率小于"全部文档"，这是取舍")')
        raise SystemExit("明显语法错没被抓到")
    except AssertionError as e:
        assert "t.py" in str(e) and "语法错" in str(e), e
        print("  [PASS] 反向对照：中文串里混进 ASCII 引号 → 清单构建直接失败（含行号）")
    print("  自检全部通过（上面每条 [PASS] 对应一条断言）")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    a = ap.parse_args()
    if a.cmd == "selftest":
        return selftest()
    m = build_manifest()
    os.makedirs(OUT, exist_ok=True)
    io.open(os.path.join(OUT, "MANIFEST.json"), "w", encoding="utf-8", newline="\n").write(
        json.dumps(m, ensure_ascii=False, indent=1))
    io.open(os.path.join(OUT, "README.md"), "w", encoding="utf-8", newline="\n").write(render(m))
    print("== 源码包清单已生成 ==")
    print("  盘上脚本 %d：仪器 %d ｜ 辅助件 %d（黑户 0）" % (m["n_py"], m["n_instruments"], m["n_helpers"]))
    print("  → %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
