# -*- coding: utf-8 -*-
"""可续传的分块下载器（本机没有 curl/wget/aria2c，只有 python）。

为什么要自己写：
  · 目标文件 127 MB，实测 ~0.05 MB/s ⇒ 约 40+ 分钟，必须能断点续传
  · 网络会抖（前几轮已实测 ReadTimeout），单次长连接必然失败
  · 需要"下了多少"的进度记录，否则长跑等于黑箱

做法：Range 分块 + 每块落盘后记 checkpoint + 失败退避重试 + 最终校验长度。
"""
import json, os, sys, time, urllib.request, urllib.error

CHUNK = 4 * 1024 * 1024          # 4 MB 一块
TIMEOUT = 60


def fetch_range(url, start, end, retries=5):
    """取 [start, end] 闭区间；失败退避重试。返回 bytes 或 None。"""
    for k in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"Range": "bytes=%d-%d" % (start, end),
                              "User-Agent": "dsh-data/1.0"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                if r.status not in (200, 206):
                    raise IOError("HTTP %s" % r.status)
                return r.read()
        except Exception as e:
            wait = min(2 ** k, 20)
            print("    retry %d/%d after %s: %s (sleep %ds)"
                  % (k + 1, retries, type(e).__name__, str(e)[:80], wait), flush=True)
            time.sleep(wait)
    return None


def download(url, out, total_hint=0, chunk=CHUNK):
    ck = out + ".checkpoint.json"
    st = {"url": url, "out": out, "done": 0, "total": total_hint, "chunks": 0}
    if os.path.exists(ck):
        st.update(json.load(open(ck, encoding="utf-8")))
        print("  续传：已有 %d B" % st["done"], flush=True)
    mode = "ab" if st["done"] else "wb"
    t0 = time.time()
    with open(out, mode) as f:
        while True:
            if st["total"] and st["done"] >= st["total"]:
                break
            start = st["done"]
            end = start + chunk - 1
            if st["total"]:
                end = min(end, st["total"] - 1)
            buf = fetch_range(url, start, end)
            if buf is None:
                print("  分块 %d 失败 5 次，停止（已落 %d B，checkpoint 保留）"
                      % (st["chunks"], st["done"]), flush=True)
                break
            if not buf:
                break
            f.write(buf)
            f.flush()
            st["done"] += len(buf)
            st["chunks"] += 1
            # 从 Content-Range 反推总长
            if not st["total"]:
                pass
            json.dump(st, open(ck, "w", encoding="utf-8"), ensure_ascii=False)
            el = max(time.time() - t0, 1e-6)
            rate = st["done"] / 1e6 / el
            eta = ((st["total"] - st["done"]) / 1e6 / rate / 60) if (st["total"] and rate > 0) else -1
            print("  %7.1f / %7.1f MB  %.3f MB/s  ETA %.1f min"
                  % (st["done"] / 1e6, st["total"] / 1e6, rate, eta), flush=True)
            if len(buf) < chunk and st["total"] and st["done"] >= st["total"]:
                break
            if len(buf) < chunk and not st["total"]:
                break                      # 服务端没给总长，靠短块判结束
    ok = (st["total"] and st["done"] == st["total"]) or (not st["total"] and st["done"] > 0)
    print("== %s：%d B（期望 %s）" % ("完成" if ok else "未完成", st["done"], st["total"] or "未知"),
          flush=True)
    return 0 if ok else 1


def main():
    url = sys.argv[1]
    out = sys.argv[2]
    total = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    # 先探总长
    if not total:
        try:
            req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                cr = r.headers.get("Content-Range", "")
                if "/" in cr:
                    total = int(cr.split("/")[-1])
                    print("  探测总长 = %d B (%.1f MB)" % (total, total / 1e6), flush=True)
        except Exception as e:
            print("  探测总长失败（继续，按短块判结束）：%s" % str(e)[:100], flush=True)
    return download(url, out, total)


if __name__ == "__main__":
    sys.exit(main())
