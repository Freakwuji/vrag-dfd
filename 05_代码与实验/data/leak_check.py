# -*- coding: utf-8 -*-
r"""泄漏审计仪器（DA1.2 / H-D2）：量化「帧级划分」相对「视频级划分」的泄漏量。

不需要模型、不需要 GPU：只要两边的 id 清单，就能算出
  · 有多少测试帧的源视频出现在训练集里（泄漏帧率）
  · 有多少视频同时落在两侧（泄漏视频数）
这直接回应 S7 neg 评审的那句话：「0.980 可能是泄漏出来的」——把"担心"变成一个数。

AUC 被高估多少（H-D2 的后半句）需要模型，本工具只给泄漏量；两者分开报，不混写。

用法：
  python leak_check.py --train train_list.txt --test test_list.txt --regex "\d{3}_\d{3}"  python leak_check.py --selftest
  --json-out docs/leak-report.json
判据：leak_frame_rate == 0 且 leak_videos == 0 → PASS（退出码 0）。
"""
import argparse, json, os, re, sys
from collections import Counter, defaultdict

DEFAULT_REGEX = r"\d{3}_\d{3}"


def vid_of(path, pattern):
    """先试文件名，再试父目录名（FF++ 两种命名都有）。抽不到返回 None。"""
    p = path.strip().strip('"').replace("\\", "/")
    for cand in (os.path.basename(p), os.path.basename(os.path.dirname(p))):
        if not cand:
            continue
        m = re.search(pattern, cand)
        if m:
            return m.group(0)
    return None


def read_list(path):
    with open(path, encoding="utf-8-sig") as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]


def analyze(train_paths, test_paths, pattern=DEFAULT_REGEX):
    tr = [(p, vid_of(p, pattern)) for p in train_paths]
    te = [(p, vid_of(p, pattern)) for p in test_paths]
    train_unparsed = [p for p, v in tr if v is None]
    test_unparsed = [p for p, v in te if v is None]

    train_vids = {v for _, v in tr if v}
    test_vids = {v for _, v in te if v}
    shared = sorted(train_vids & test_vids)

    # 泄漏帧：测试帧里，源视频也出现在训练集的那些
    leak_frames = [(p, v) for p, v in te if v in train_vids and v]
    # 完全重复：同一路径出现在两侧
    tr_set = {p.strip().replace("\\", "/") for p in train_paths}
    dup_frames = [p for p in test_paths if p.strip().replace("\\", "/") in tr_set]

    n_test = len(te)
    rate = (len(leak_frames) / n_test) if n_test else 0.0
    return {
        "regex": pattern,
        "n_train_frames": len(train_paths),
        "n_test_frames": n_test,
        "n_train_videos": len(train_vids),
        "n_test_videos": len(test_vids),
        "leak_videos": len(shared),
        "shared_video_ids": shared[:50],
        "leak_frames": len(leak_frames),
        "leak_frame_rate": rate,
        "exact_duplicate_frames": len(dup_frames),
        "unparsed_train": len(train_unparsed),
        "unparsed_test": len(test_unparsed),
        "verdict": "PASS" if (len(shared) == 0 and len(dup_frames) == 0 and rate == 0.0)
                   else "FAIL（存在泄漏，按 P4 剔除重叠视频后重跑）",
    }


def report(r):
    print("== 泄漏审计（H-D2 / P4）==")
    print("  video_id 正则        : %s" % r["regex"])
    print("  训练帧 / 视频        : %d / %d" % (r["n_train_frames"], r["n_train_videos"]))
    print("  测试帧 / 视频        : %d / %d" % (r["n_test_frames"], r["n_test_videos"]))
    print("  ---- 泄漏 ----")
    print("  同时出现在两侧的视频 : %d" % r["leak_videos"])
    if r["shared_video_ids"]:
        print("    明细(前 50)        : %s" % ", ".join(r["shared_video_ids"]))
    print("  源视频进过训练集的测试帧 : %d  (%.1f%%)"
          % (r["leak_frames"], r["leak_frame_rate"] * 100))
    print("  路径完全重复的帧     : %d" % r["exact_duplicate_frames"])
    if r["unparsed_train"] or r["unparsed_test"]:
        print("  !! 抽不到 video_id   : train=%d test=%d（这些帧未纳入泄漏计算，需人工确认）"
              % (r["unparsed_train"], r["unparsed_test"]))
    print("  判定                 : %s" % r["verdict"])
    print("  提醒：本工具只报泄漏量；AUC 被高估多少（H-D2 后半句）需模型，另行报，不混写。")


def selftest():
    T = r"\d{3}_\d{3}"
    # 案例1：完全不重叠 → PASS
    tr = ["D:/ffpp/train/000_003/f1.png", "D:/ffpp/train/001_002/f1.png"]
    te = ["D:/ffpp/test/999_001/f1.png"]
    r = analyze(tr, te, T)
    assert r["leak_videos"] == 0 and r["leak_frames"] == 0, r
    assert r["verdict"].startswith("PASS"), r

    # 案例2：同一源视频两侧都有 → 泄漏 2 帧 / 1 视频
    tr = ["D:/ffpp/000_003/f1.png", "D:/ffpp/000_003/f2.png", "D:/ffpp/001_002/f1.png"]
    te = ["D:/ffpp/000_003/f1.png", "D:/ffpp/000_003/f9.png", "D:/ffpp/777_001/f1.png"]
    r = analyze(tr, te, T)
    assert r["leak_videos"] == 1, r
    assert r["shared_video_ids"] == ["000_003"], r
    assert r["leak_frames"] == 2, r
    assert abs(r["leak_frame_rate"] - 2 / 3) < 1e-9, r
    assert r["exact_duplicate_frames"] == 1, r
    assert r["verdict"].startswith("FAIL"), r

    # 案例3：文件名是通用名 frame001.png，只有父目录能抽到 → 必须靠父目录回退
    tr = ["D:/x/123_456/frame001.png"]
    te = ["D:/y/123_456/frame009.png"]
    r = analyze(tr, te, T)
    assert r["leak_videos"] == 1, r
    assert r["unparsed_train"] == 0 and r["unparsed_test"] == 0, r

    print("自测通过 3/3：")
    print("  ① 不重叠 → leak=0 PASS")
    print("  ② 同源两侧 → leak_videos=1, leak_frames=2, rate=66.7%, 重复帧=1 → FAIL")
    print("  ③ 通用文件名 + 父目录回退 → 正确抽出 video_id")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default="")
    ap.add_argument("--test", default="")
    ap.add_argument("--regex", default=DEFAULT_REGEX)
    ap.add_argument("--json-out", default="")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    if a.selftest:
        sys.exit(selftest())
    if not (a.train and a.test):
        raise SystemExit("需要 --train 与 --test 两个清单文件（或用 --selftest）")
    for p in (a.train, a.test):
        if not os.path.exists(p):
            raise SystemExit("找不到清单: %s" % p)

    r = analyze(read_list(a.train), read_list(a.test), a.regex)
    report(r)
    if a.json_out:
        os.makedirs(os.path.dirname(a.json_out) or ".", exist_ok=True)
        with open(a.json_out, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
        print("已写 %s" % a.json_out)
    sys.exit(0 if r["verdict"].startswith("PASS") else 1)


if __name__ == "__main__":
    main()
