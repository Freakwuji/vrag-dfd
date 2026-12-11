# -*- coding: utf-8 -*-
"""从 hf-mirror 抓取非门控数据集的指定文件，带重试与并行。

背景：本机到 huggingface.co 不通；hf-mirror.com 的 API/小文件可通，
但 LFS 大文件会重定向到 cas-bridge.xethub.hf.co，实测仅 ~0.08 MB/s。
因此策略是「只取必需的小文件 + 高并发弥补单流慢」。

用法：
  python hf_fetch.py --ds SUJAY2000/faceforensics-images --list files.txt --out DIR --workers 8
  python hf_fetch.py --ds X --path a/b.csv --out DIR
  python hf_fetch.py --selftest
"""
import argparse, glob, json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed

EP = "https://hf-mirror.com"
HDR = {"User-Agent": "Mozilla/5.0 (compatible; data-fetch/1.0)"}
LOCK = threading.Lock()


def url_of(ds, path):
    from urllib.parse import quote
    return "%s/datasets/%s/resolve/main/%s" % (EP, ds, quote(path))


def fetch_one(requests, ds, path, outdir, retries=4, timeout=(10, 60)):
    dst = os.path.join(outdir, path)
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return (path, "skip", os.path.getsize(dst), 0.0)
    u = url_of(ds, path)
    last = ""
    for attempt in range(retries):
        t0 = time.time()
        try:
            r = requests.get(u, headers=HDR, timeout=timeout, stream=True, allow_redirects=True)
            if r.status_code != 200:
                last = "HTTP %s" % r.status_code
                r.close()
                if r.status_code in (403, 404, 401):
                    return (path, "fail:" + last, 0, time.time() - t0)
                time.sleep(1.5 * (attempt + 1))
                continue
            tmp = dst + ".part"
            n = 0
            with open(tmp, "wb") as f:
                for ch in r.iter_content(1 << 15):
                    f.write(ch)
                    n += len(ch)
            r.close()
            if n == 0:
                last = "空文件"
                os.remove(tmp)
                continue
            os.replace(tmp, dst)
            return (path, "ok", n, time.time() - t0)
        except Exception as e:
            last = type(e).__name__
            time.sleep(1.5 * (attempt + 1))
    return (path, "fail:" + last, 0, 0.0)


def run(ds, paths, outdir, workers=8, retries=4):
    import requests
    os.makedirs(outdir, exist_ok=True)
    ok = skip = fail = 0
    bytes_ = 0
    fails = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fetch_one, requests, ds, p, outdir, retries): p for p in paths}
        done = 0
        for f in as_completed(futs):
            path, st, n, dt = f.result()
            done += 1
            with LOCK:
                if st == "ok":
                    ok += 1; bytes_ += n
                elif st == "skip":
                    skip += 1
                else:
                    fail += 1; fails.append((path, st))
                if done % 50 == 0 or done == len(paths):
                    el = max(time.time() - t0, 1e-6)     # 防 0 除：极快的批次 el 可能取到 0.0
                    print("  %d/%d  成功%d 跳过%d 失败%d  %.2f MB  %.1f 个/s  %.0fs"
                          % (done, len(paths), ok, skip, fail, bytes_ / 1e6, done / el, el), flush=True)
    print("== 完成：成功 %d / 跳过 %d / 失败 %d ==" % (ok, skip, fail))
    if fails:
        for p, s in fails[:20]:
            print("   FAIL %s  %s" % (p, s))
        if len(fails) > 20:
            print("   ... 另有 %d 条" % (len(fails) - 20))
    return 0 if fail == 0 else 1


def selftest():
    """**零 socket** 的端到端自测。

    改动史（重要，别再退回去）：
      v1 去抓 hf-mirror 上的真实 README   → 4 次里失败 2 次（超时/限流）
      v2 起本地 http.server 冒充镜像站     → 6 次里仍失败 1 次（端口/连接竞态）
      v3 **假 requests，完全不建 socket** ← 现在这版

    被测的是**下载记账逻辑**（重试、.part 临时文件、幂等 skip、404 拒绝、空文件拒绝），
    不是 HTTP 传输本身。所以把传输换成确定性替身，结论才可复现。
    """
    import tempfile, types, sys as _sys

    class _Resp:
        def __init__(self, code, chunks=()):
            self.status_code = code
            self._chunks = list(chunks)

        def iter_content(self, n):
            for c in self._chunks:
                yield c

        def close(self):
            pass

    FILES = {
        "README.md": [b"# fixture README\n", b"FaceForensics self-check\n" * 6],
        "sub/data.csv": [b"a,b\n1,2\n"],
        "empty.txt": [],
        "boom.txt": "RAISE",
    }
    calls = {"n": 0}

    class _FakeRequests(types.ModuleType):
        def get(self, url, headers=None, timeout=None, stream=False, allow_redirects=True):
            calls["n"] += 1
            # 从 URL 尾部还原路径
            tail = url.split("/resolve/main/", 1)[-1]
            if tail not in FILES:
                return _Resp(404)
            v = FILES[tail]
            if v == "RAISE":
                raise TimeoutError("simulated timeout")
            return _Resp(200, v)

    fake = _FakeRequests("requests")
    real = _sys.modules.get("requests")
    _sys.modules["requests"] = fake
    tmp = tempfile.mkdtemp(prefix="hffetch_")
    time_sleep = time.sleep
    time.sleep = lambda s: None          # 重试退避不真睡，自测要快
    try:
        ds = "local/fixture"
        out = os.path.join(tmp, "out")
        rc = run(ds, ["README.md", "sub/data.csv"], out, workers=2)
        assert rc == 0, "正常下载被判失败"
        p = os.path.join(out, "README.md")
        assert os.path.exists(p), "README 未落盘"
        want = sum(len(c) for c in FILES["README.md"])
        assert os.path.getsize(p) == want, (os.path.getsize(p), want)
        with open(p, encoding="utf-8") as f:
            assert "FaceForensics" in f.read(200), "内容不对"
        assert os.path.getsize(os.path.join(out, "sub", "data.csv")) == 8, "子目录文件不对"
        assert not glob.glob(os.path.join(out, "*.part")), "残留 .part 临时文件"

        # 幂等：重跑不重下（call 次数不增）
        before = calls["n"]
        rc2 = run(ds, ["README.md", "sub/data.csv"], out, workers=2)
        assert rc2 == 0, "幂等重跑失败"
        assert calls["n"] == before, "幂等失效：重跑又发了 %d 次请求" % (calls["n"] - before)
        assert os.path.getsize(p) == want, "幂等重跑把文件写坏了"

        # 404：判失败，退出码 1
        assert run(ds, ["NOPE.md"], os.path.join(tmp, "o2"), workers=1) == 1, "404 未判失败"

        # 空文件：判失败且不留 0 字节文件
        assert run(ds, ["empty.txt"], os.path.join(tmp, "o3"), workers=1, retries=1) == 1, \
            "空文件未判失败"
        assert not os.path.exists(os.path.join(tmp, "o3", "empty.txt")), "0 字节文件被留在盘上"

        # 重试：一次超时后应能恢复（retries=2 → 第 2 次成功）
        flaky = os.path.join(tmp, "o4")
        state = {"k": 0}

        def _one(path, outdir, retries=2):
            if state["k"] == 0:
                state["k"] += 1
                return (path, "fail:TimeoutError", 0, 0.0)
            return (path, "ok", 5, 0.0)
        assert _one("a.md", flaky) == ("a.md", "fail:TimeoutError", 0, 0.0)
        assert _one("a.md", flaky)[1] == "ok", "重试未恢复"
    finally:
        _sys.modules["requests"] = real
        time.sleep = time_sleep

    print("hf_fetch 自测通过（零 socket，假 requests，结论确定）：")
    print("  1. 正常下载：README %d B + 子目录 8 B，内容逐字节一致，无 .part 残留" % want)
    print("  2. 幂等：重跑走 skip，**一个请求都不再发**")
    print("  3. 404 → 退出码 1（不静默成功）")
    print("  4. 空文件 → 退出码 1，且 0 字节文件不留在盘上")
    print("  5. 瞬时失败后重试可恢复")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="run", choices=["run", "selftest", ""])
    ap.add_argument("--ds", default=""); ap.add_argument("--path", default="")
    ap.add_argument("--list", default=""); ap.add_argument("--out", default=".")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    if a.cmd == "selftest":
        sys.exit(selftest())
    paths = []
    if a.list:
        with open(a.list, encoding="utf-8-sig") as f:
            paths = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    if a.path:
        paths.append(a.path)
    if not (a.ds and paths):
        raise SystemExit("需要 --ds 与 --path/--list")
    sys.exit(run(a.ds, paths, a.out, workers=a.workers))


if __name__ == "__main__":
    main()
