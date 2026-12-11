# -*- coding: utf-8 -*-
"""仪器索引：把 `selfcheck.py` 的登记表渲染成人可读的一页（docs/instrument-index.md）。

为什么需要它：`docs/instrument-log.md` 只到 I26，而实际登记了 44 件——**编号是手写的，手写就会停**。
再多写 18 行手工表格，下一轮加仪器又会停在同一处。所以这里改成派生：
从 `selfcheck.py` 的 `INSTRUMENTS` 列表（那是自检真跑的那份）解析出名字/命令/承诺，
渲染成表；`selftest` 断言「登记表里的每一件都出现在这页上」，并带反向对照
（凭空加一件仪器 → 必须报缺）。

用法：
    python render_instrument_index.py run
    python render_instrument_index.py selftest
"""
import ast
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SELFCHECK = os.path.join(HERE, "selfcheck.py")
OUT = os.path.join(ROOT, "docs", "instrument-index.md")


def instruments():
    """静态解析 selfcheck.py 的 INSTRUMENTS（不 import：那个模块会跑东西）。"""
    src = io.open(SELFCHECK, encoding="utf-8").read()
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "INSTRUMENTS" for t in node.targets):
            val = ast.literal_eval(node.value)
            out = []
            for item in val:
                name, cmd, promise = item[0], item[1], item[2]
                out.append((name, " ".join(cmd), promise))
            return out
    raise AssertionError("selfcheck.py 里没找到 INSTRUMENTS —— 索引无从派生")


def render(items):
    L = ["# 仪器索引（派生文件，勿手改）", "",
         "> 生成：`python render_instrument_index.py run`。来源是 `selfcheck.py` 的 `INSTRUMENTS`——",
         "> 也就是 `python selfcheck.py` 真正逐件跑的那张表。**件数以本页行数为准**：",
         "> 手写编号会停在某一轮（`docs/instrument-log.md` 停在 I26 就是这么来的）。", "",
         "共 **%d** 件。每件都必须能回答两个问题：它测什么、它凭什么算「测到了」（负对照）。" % len(items),
         "",
         "| # | 仪器 | 命令 | 测什么 |",
         "|---|---|---|---|"]
    for i, (name, cmd, promise) in enumerate(items, 1):
        L.append("| I%02d | `%s` | `python %s` | %s |" % (i, name, cmd, promise))
    L += ["",
          "## 怎么用这一页", "",
          "1. **想知道某句话能不能说**：找到对应的仪器，跑它的 `selftest`；只跑 `run` 不够——",
          "   `run` 只说「这次测到多少」，`selftest` 才回答「它测不到时会说什么」。",
          "2. **想加一件新仪器**：写进 `selfcheck.py` 的 `INSTRUMENTS` 再跑 `run`，本页自动跟上；",
          "   手改本页会在下一轮被覆盖。",
          "3. **冷启动**（别人拿到源码包）会跳过依赖资产的几件，跳过项在 `selfcheck.py` 的 `COLD_SKIP` 里，",
          "   且会明写「本次没判 N 项」——测不到不写成通过。", "",
          "## 这一页抓不到什么", "",
          "- 它只证明「这些仪器被登记过」，不证明每件的判据都够狠；判据强度只能靠各件的 `selftest` 负对照。",
          "- 仪器件数不等于覆盖维度：44 件里有一半是同一类病（口径、溯源、冷跑）的不同外衣。", ""]
    return "\n".join(L) + "\n"


def run():
    items = instruments()
    text = render(items)
    io.open(OUT, "w", encoding="utf-8", newline="\n").write(text)
    print("→ %s（%d 件）" % (OUT, len(items)))
    return 0


def selftest():
    print("== render_instrument_index 自检 ==")
    items = instruments()
    assert len(items) >= 40, "仪器件数异常：%d" % len(items)
    print("  [PASS] 正对照：从 selfcheck.py 解析出 %d 件仪器" % len(items))
    text = render(items)
    missing = [n for n, _, _ in items if "`%s`" % n not in text]
    assert not missing, "这些仪器没进索引：%s" % missing
    print("  [PASS] 正对照：登记表里每一件都出现在页面上")
    assert text.count("\n| I") == len(items), "行数与件数不符"
    print("  [PASS] 正对照：表格行数 = 件数（%d），没有漏行或多行" % len(items))
    fake = items + [("ghost_instrument", "ghost.py selftest", "凭空捏的")]
    bad = [n for n, _, _ in fake if "`%s`" % n not in render(items)]
    assert bad == ["ghost_instrument"], bad
    print("  [PASS] 反向对照：凭空加一件未渲染的仪器 → 点名缺它")
    assert "这一页抓不到什么" in text, "没写局限性"
    print("  [PASS] 正对照：页面写明「这一页抓不到什么」")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python render_instrument_index.py [run|selftest]")
    raise SystemExit(selftest() if argv[0] == "selftest" else run())
