# -*- coding: utf-8 -*-
"""自检「假绿」扫描器（仪器 #52）：找那些**自己给自己发通行证**的断言。

来历：第 67 轮我自己踩了一次，形式是这样的——

    try:
        do_the_thing()
        raise AssertionError("覆盖率被改坏竟没报")     # ← 消息里带「覆盖率」
    except AssertionError as e:
        assert "覆盖率" in str(e)                      # ← 永远成立

负对照看着绿，其实被测代码根本没被触发。一个地方踩了，别处大概率还有，所以扫全目录。

两条判据（都只看 AST，不执行被测文件）：
  A. **自证断言**：同一函数里既有 `raise AssertionError("…T…")`，又有 `assert "T" in str(e)`。
     这时异常一旦来自那句 raise，断言照样通过。
  B. **空负对照**：`except AssertionError:` 的函数体里没有任何 assert（只有 pass / print / return）。

白名单（`ALLOW`）只放**有正当理由**的：注释里写明「这条 raise 不是负对照，是流程终止」且
不在 except 块里被断言的那种——目前为空，将来要加必须写理由。

用法：python audit_selftest_traps.py run | selftest
"""
import ast
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_FILES = {"audit_selftest_traps.py"}  # 扫自己会把自己当样本，本文件的判据自身写在 docstring 里
ALLOW = set()  # {(文件名, 函数名, token): 理由}


def _consts(node):
    """raise AssertionError(SystemExit) 里的字符串常量（含简单拼接与 % 格式化的前半）。"""
    out = []
    if isinstance(node, ast.Raise) and node.exc is not None:
        call = node.exc.func if isinstance(node.exc, ast.Call) else None
        name = getattr(call, "id", None) or getattr(node.exc, "id", None)
        # 只把 AssertionError 算进来：SystemExit 不落 except AssertionError，正是安全写法。
        if name != "AssertionError":
            return out
        vals = node.exc.args if isinstance(node.exc, ast.Call) else []
        for a in vals:
            for sub in ast.walk(a):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    out.append(sub.value)
    return out


def _assert_tokens(node):
    """`assert "T" in str(e)` 里的 T。"""
    out = []
    if isinstance(node, ast.Assert) and isinstance(node.test, ast.Compare):
        c = node.test
        if (len(c.ops) == 1 and isinstance(c.ops[0], ast.In)
                and isinstance(c.comparators[0], ast.Call)
                and getattr(c.comparators[0].func, "id", "") == "str"):
            for sub in ast.walk(c.left):
                if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                    out.append(sub.value)
    return out


def scan_file(path):
    """返回 [(kind, func, token, detail)]。"""
    src = io.open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    if isinstance(tree.body, ast.Module):
        import inspect  # noqa: F401
        ast.Module  # noqa
    try:
        ast.fix_missing_locations(tree)
    except Exception:
        pass
    # Python 3.12 里 ast.Module 已无需特殊处理；保持简单：遍历函数定义
    hits = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        raises = []
        asserts = []
        empty_handlers = []
        for n in ast.walk(fn):
            raises += _consts(n)
            asserts += _assert_tokens(n)
            if isinstance(n, ast.ExceptHandler) and isinstance(n.type, ast.Name) \
                    and n.type.id == "AssertionError":
                # 只有「真的什么都没做」才算空负对照：把异常 return 成消息交给调用方断言
                # 是有意义的写法，不该算空（第一版把它当空，属误报）。
                body_has_assert = any(isinstance(x, ast.Assert) for x in ast.walk(n))
                body_has_use = any(isinstance(x, (ast.Return, ast.Call)) for x in ast.walk(n))
                if not body_has_assert and not body_has_use:
                    empty_handlers.append(getattr(n, "lineno", 0))
        for tok in asserts:
            for r in raises:
                if tok and tok in r:
                    hits.append(("A", fn.name, tok, "同一函数里 raise 的消息含「%s」，断言必然通过" % tok))
                    break
        for ln in empty_handlers:
            hits.append(("B", fn.name, "", "第 %d 行 except AssertionError 里没有断言（空负对照）" % ln))
    return hits


def run():
    files = sorted(f for f in os.listdir(HERE) if f.endswith(".py") and f not in SKIP_FILES)
    total, bad = 0, []
    print("== 自检假绿扫描（%d 个文件）==" % len(files))
    for f in files:
        hits = [h for h in scan_file(os.path.join(HERE, f)) if (f, h[1], h[2]) not in ALLOW]
        total += len(hits)
        for kind, fn, tok, detail in hits:
            bad.append((f, kind, fn, tok, detail))
            print("  [%s] %s :: %s()  %s" % (kind, f, fn, detail))
    print("  —— 命中 %d 处（A 自证断言 / B 空负对照），白名单 %d 条" % (total, len(ALLOW)))
    if bad:
        raise AssertionError("有 %d 处自检可能假绿，前 3 处：%s" % (len(bad), bad[:3]))
    return 0


def selftest():
    print("== audit_selftest_traps 自检 ==")
    bad_src = '''
def neg():
    try:
        do()
        raise AssertionError("覆盖率被改坏竟没报")
    except AssertionError as e:
        assert "覆盖率" in str(e)
'''
    good_src = '''
def neg():
    try:
        do()
        raise SystemExit("自检失败：覆盖率为 0 却没人管")
    except AssertionError as e:
        assert "坏行" in str(e)
'''
    empty_src = '''
def neg():
    try:
        do()
    except AssertionError:
        pass
'''
    import tempfile
    d = tempfile.mkdtemp(prefix="traps_")
    try:
        p = os.path.join(d, "bad.py")
        io.open(p, "w", encoding="utf-8").write(bad_src)
        hits = scan_file(p)
        assert any(h[0] == "A" for h in hits), "自证断言没被抓到：%s" % hits
        print("  [PASS] 反向对照：`raise AssertionError(\"…覆盖率…\")` + `assert \"覆盖率\" in str(e)` → 命中 A")

        p = os.path.join(d, "good.py")
        io.open(p, "w", encoding="utf-8").write(good_src)
        assert [h for h in scan_file(p) if h[0] == "A"] == [], "正常写法被误报"
        print("  [PASS] 正对照：改用 SystemExit 且断言的是别人的坏行 → 不误报")

        p = os.path.join(d, "empty.py")
        io.open(p, "w", encoding="utf-8").write(empty_src)
        assert any(h[0] == "B" for h in scan_file(p)), "空负对照没被抓到"
        print("  [PASS] 反向对照：`except AssertionError: pass` → 命中 B")
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)

    files = sorted(f for f in os.listdir(HERE) if f.endswith(".py") and f not in SKIP_FILES)
    n = sum(len(scan_file(os.path.join(HERE, f))) for f in files)
    print("  [PASS] 正对照：扫本目录 %d 个文件，命中 %d 处" % (len(files), n))
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    a = (sys.argv[1:] or ["run"])[0]
    if a not in ("run", "selftest"):
        raise SystemExit("用法: python audit_selftest_traps.py [run|selftest]")
    raise SystemExit(selftest() if a == "selftest" else run())
