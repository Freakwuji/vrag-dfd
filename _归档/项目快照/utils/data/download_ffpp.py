"""云端下载 FaceForensics++ C23 zip（hf-mirror 直连，无需代理）。

多线程 Range 分段 + 断点续传 + sha256 校验，逻辑与本机 scripts/_download_ffpp_parallel.py 一致。
AutoDL 云端直连 hf-mirror.com，速度通常远快于本机走代理。

用法：
  python utils/data/download_ffpp.py                # 下载到 $DATA/../FaceForensics++_C23.zip
  DEST=/root/autodl-tmp/FF.zip python utils/data/download_ffpp.py
  THREADS=32 python utils/data/download_ffpp.py
"""
import hashlib
import math
import os
import sys
import threading
import time
from pathlib import Path

import requests

URL = os.environ.get("FFPP_URL",
                     "https://hf-mirror.com/datasets/bitmind/FaceForensicsC23/resolve/main/"
                     "FaceForensics%2B%2B_C23.zip")
DEST = Path(os.environ.get("DEST", "/root/autodl-tmp/FaceForensics++_C23.zip"))
TOTAL = 17883848075
SHA256 = "914870ed8dbadec6f6c40d6113fd66956ebadbb3e5197165ee503bdf46d97835"
N_PARTS = int(os.environ.get("THREADS", "32"))
LOG = DEST.with_suffix(".log")


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for buf in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(buf)
    return h.hexdigest()


def part_path(i):
    return f"{DEST}.part{i:02d}"


def worker(i):
    start = i * math.ceil(TOTAL / N_PARTS)
    end = min((i + 1) * math.ceil(TOTAL / N_PARTS) - 1, TOTAL - 1)
    p = part_path(i)
    for _ in range(200):
        existing = os.path.getsize(p) if os.path.exists(p) else 0
        if existing >= (end - start + 1):
            return
        headers = {"Range": f"bytes={start + existing}-{end}"}
        try:
            with requests.get(URL, headers=headers, stream=True, timeout=(30, 60)) as r:
                if r.status_code == 416:
                    return
                r.raise_for_status()
                with open(p, "ab") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
        except Exception as e:  # noqa: BLE001
            log(f"part{i} retry: {type(e).__name__}: {e}")
            time.sleep(5)


def downloaded():
    return sum(os.path.getsize(part_path(i)) for i in range(N_PARTS)
               if os.path.exists(part_path(i)))


def main():
    # 已完整且校验通过则跳过
    if DEST.is_file() and DEST.stat().st_size == TOTAL and sha256_file(DEST) == SHA256:
        log(f"已完整且校验通过，跳过：{DEST}")
        return 0
    DEST.parent.mkdir(parents=True, exist_ok=True)
    log(f"START 目标={DEST} 线程={N_PARTS} 大小={TOTAL/2**30:.2f}GB")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(N_PARTS)]
    for t in threads:
        t.start()
    t0 = time.time()
    while any(t.is_alive() for t in threads):
        time.sleep(5)
        done = downloaded()
        speed = done / max(time.time() - t0, 1e-6) / 1e6
        eta = (TOTAL - done) / 1e6 / speed if speed > 0 else 0
        log(f"{done/TOTAL*100:.1f}%  {speed:.1f}MB/s  eta={eta/60:.0f}min")
    for t in threads:
        t.join()

    if downloaded() < TOTAL:
        log(f"INCOMPLETE missing={TOTAL - downloaded()}")
        return 2

    with open(DEST, "wb") as out:
        for i in range(N_PARTS):
            with open(part_path(i), "rb") as f:
                while True:
                    buf = f.read(1024 * 1024)
                    if not buf:
                        break
                    out.write(buf)

    ok = sha256_file(DEST) == SHA256
    log(f"合并完成 sha256={'OK' if ok else 'FAIL'}")
    if ok:
        for i in range(N_PARTS):
            p = part_path(i)
            if os.path.exists(p):
                os.remove(p)
        log(f"ALL_DONE {DEST}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
