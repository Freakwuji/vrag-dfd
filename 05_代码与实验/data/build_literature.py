# -*- coding: utf-8 -*-
"""G1 材料：95 条参考文献 → 带**可解析 id** 的 `docs/literature.json`。

id 策略（两源，Crossref 为主）：
  · Crossref（`api.crossref.org`）：返回 DOI，会议/期刊全覆盖，实测本清单首条即 Jaccard 1.000；
  · arXiv（`export.arxiv.org`）：中文期刊与部分会议无 DOI 时补，取 arXiv id。
  · 两源都只认 **normalize 后标题词集合 Jaccard ≥ 0.90** 的匹配。低于阈值一律记未命中，
    绝不"大概是它"——签字页上的 id 错一个，整份文献就不可信。
  · 结果有磁盘缓存，重跑零成本。

用法：
  python build_literature.py parse       # 只解析，不联网
  python build_literature.py resolve     # 解析 + 两源查询（带缓存）
  python build_literature.py selftest
"""
import io, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(PROJ, "01_材料", "提取文本", "05_参考文献清单.txt")
RUN = os.path.join(PROJ, "_agent", "runs", "2026-12-09-G1")
C_CR = os.path.join(RUN, "crossref_cache.json")
C_AR = os.path.join(RUN, "arxiv_cache.json")
C_OA = os.path.join(RUN, "openalex_cache.json")
OUT = os.path.join(PROJ, "docs", "literature.json")
THRESH = 0.90

# 清单外补充 8 篇。标题/arXiv id 逐字取自论文自身的 References 段
# （`01_材料/提取文本/03_arXiv.txt` 的 [7] [9] [13] [25] [50] [52] [58] [60]），
# 不查即用会在 G1 签字页上留下来源不明的 id，所以下面仍走 API 复核（id_list）。
SUPPLEMENT = [
    ("S4-01", "Orthogonal subspace decomposition for generalizable ai-generated image detection",
     "2411.15633", "Effort：论文的默认检索骨干（SVD 正交子空间分解）"),
    ("S4-02", "Unlocking the capabilities of large vision-language models for generalizable and explainable deepfake detection",
     "2503.14853", "KFD：通用伪造知识注入 LVLM"),
    ("S4-03", "Rethinking vision-language model in face forensics: Multi-modal interpretable forged face detector",
     None, "M2F2-Det：多模态可解释伪造检测（CVPR 2025）"),
    ("S4-04", "X2-DFD: A framework for explainable and extendable deepfake detection",
     "2410.06126", "χ²-DFD：MLLM + 外部检测器互补"),
    ("S4-05", "Celeb-df: A large-scale challenging dataset for deepfake forensics",
     None, "CDF-v1/v2：论文的跨库评测主集"),
    ("S4-06", "Face forensics in the wild", None, "FFIW：跨库兜底候选"),
    ("S4-07", "Wilddeepfake: A challenging real-world dataset for deepfake detection",
     None, "WDF：跨库兜底候选"),
    ("S4-08", "The deepfake detection challenge (dfdc) dataset",
     "2006.07397", "DFDC：论文跨库评测集之一"),
]

UA = "vrAG-dfd-literature/1.0 (mailto:course-project@example.edu)"
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
ARX_RE = re.compile(r"^\d{4}\.\d{4,5}$")


def norm(s):
    s = (s or "").lower()
    s = re.sub(r"[^0-9a-z\u4e00-\u9fff ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def toks(s):
    return set(w for w in norm(s).split() if len(w) > 1)


def jaccard(a, b):
    ta, tb = toks(a), toks(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(len(ta | tb))


def parse():
    s = io.open(SRC, encoding="utf-8", errors="replace").read().replace("\xa0", " ")
    ents = list(re.finditer(r"^([TVA]\d+-\d+)\.\s*(.+)$", s, re.M))
    out = []
    for k, m in enumerate(ents):
        rid, head = m.group(1), m.group(2).strip()
        end = ents[k + 1].start() if k + 1 < len(ents) else len(s)
        body = s[m.end():end]
        src = re.search(r"^来源/年份[:：]\s*(.+)$", body, re.M)
        dirn = re.search(r"^方向/备注[:：]\s*(.+)$", body, re.M)
        code = re.search(r"^代码[:：]\s*(.+)$", body, re.M)
        m2 = re.match(r"^(?P<auth>.+? et al\.)\s*(?P<title>.+)$", head)
        if m2:
            auth, title = m2.group("auth"), m2.group("title")
        elif ". " in head:
            # 无 "et al." 时作者与标题用 ". " 分隔（如 `Luo/相关作者团队. VividFace: ...`）
            # 取最后一段做标题；只有该段足够长（≥4 词）才认，避免把标题里的缩写切坏
            parts = head.split(". ")
            if len(parts[-1].split()) >= 4:
                auth, title = ". ".join(parts[:-1]), parts[-1]
            else:
                auth, title = "", head
        else:
            auth, title = "", head
        out.append({
            "ref_id": rid, "group": rid.split("-")[0],
            "authors": auth.strip(), "title": title.strip(),
            "venue_year": (src.group(1).strip() if src else ""),
            "direction": (dirn.group(1).strip() if dirn else ""),
            "code": (code.group(1).strip() if code else ""),
        })
    return out


def _get(url, timeout=30):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def crossref(title, cache):
    if title in cache:
        return cache[title]
    import urllib.parse
    rec = {"entries": [], "error": None}
    url = ("https://api.crossref.org/works?query.bibliographic="
           + urllib.parse.quote(title)
           + "&rows=3&select=DOI,title,issued,container-title,author")
    try:
        d = json.loads(_get(url).decode("utf-8", "replace"))
        for it in d["message"]["items"]:
            rec["entries"].append({
                "doi": it.get("DOI") or "",
                "title": (it.get("title") or [""])[0],
                "year": ((it.get("issued") or {}).get("date-parts") or [[None]])[0][0],
                "venue": (it.get("container-title") or [""])[0],
            })
    except Exception as e:
        rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:120])
    cache[title] = rec
    return rec


def arxiv(title, cache):
    if title in cache:
        return cache[title]
    import urllib.parse
    import xml.etree.ElementTree as ET
    rec = {"entries": [], "error": None}
    q = 'ti:"%s"' % title
    url = ("http://export.arxiv.org/api/query?search_query="
           + urllib.parse.quote(q) + "&start=0&max_results=3")
    try:
        raw = _get(url, timeout=40)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        if raw.count(b"<entry>") == 0:
            # 短语查不到：换「3 个最长实词 AND」，arXiv 的短语检索对标点极敏感
            words = sorted(toks(title), key=len, reverse=True)[:3]
            q2 = "+AND+".join("ti:" + w for w in words)
            url2 = ("http://export.arxiv.org/api/query?search_query="
                    + urllib.parse.quote(q2, safe="+:") + "&start=0&max_results=5")
            raw = _get(url2, timeout=40)
        root = ET.fromstring(raw)
        for e in root.findall("a:entry", ns):
            aid = (e.findtext("a:id", default="", namespaces=ns) or "").strip()
            rec["entries"].append({
                "id": re.sub(r"v\d+$", "", re.sub(r"^http://arxiv.org/abs/", "", aid)),
                "title": re.sub(r"\s+", " ",
                                (e.findtext("a:title", default="", namespaces=ns) or "")).strip(),
                "year": (e.findtext("a:published", default="", namespaces=ns) or "")[:4],
            })
    except Exception as e:
        rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:120])
    cache[title] = rec
    return rec


def load(p):
    return json.load(io.open(p, encoding="utf-8")) if os.path.exists(p) else {}


def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(d, io.open(p, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)




def openalex(title, cache):
    """OpenAlex：同时给 DOI 与 arXiv id，覆盖比 Crossref 宽（实测 5/5 命中，~1.7 s）。"""
    if title in cache:
        return cache[title]
    import urllib.parse
    rec = {"entries": [], "error": None}
    url = ("https://api.openalex.org/works?search=" + urllib.parse.quote(title)
           + "&per-page=3&select=id,doi,title,publication_year,primary_location,ids")
    try:
        d = json.loads(_get(url, timeout=25).decode("utf-8", "replace"))
        for it in d.get("results") or []:
            ids = it.get("ids") or {}
            arx = (ids.get("arxiv") or "")
            arx = re.sub(r"v\d+$", "", arx.split("/abs/")[-1]) if "/abs/" in arx else ""
            rec["entries"].append({
                "doi": (it.get("doi") or "").replace("https://doi.org/", ""),
                "arxiv": arx if ARX_RE.match(arx or "") else "",
                "title": it.get("title") or "",
                "year": it.get("publication_year"),
                "venue": ((it.get("primary_location") or {}).get("source") or {}).get("display_name") or "",
            })
    except Exception as e:
        rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:120])
    cache[title] = rec
    return rec


def _oa_pass(entries, co, jobs=6):
    """对仍未命中的条目走 OpenAlex（并发）。DOI 优先，其次 arXiv id。"""
    from concurrent.futures import ThreadPoolExecutor
    todo = [e["title"] for e in entries
            if e.get("id_kind") is None and e["title"] not in co]
    if not todo:
        return co
    print("    OpenAlex 补 %d 条（并发 %d）" % (len(todo), jobs))
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        for k, (t, rec) in enumerate(zip(todo, ex.map(lambda x: openalex(x, {}), todo)), 1):
            co[t] = rec
            if k % 20 == 0 or k == len(todo):
                save(C_OA, co)
                print("    openalex %d/%d" % (k, len(todo)))
    save(C_OA, co)
    for e in entries:
        if e.get("id_kind") is not None:
            continue
        t = e["title"]
        best, bs = None, 0.0
        for cand in co.get(t, {"entries": []})["entries"]:
            sc = jaccard(t, cand["title"])
            if sc > bs:
                best, bs = cand, sc
        e["openalex_score"] = round(bs, 3)
        if not best or bs < THRESH:
            continue
        if best["doi"] and DOI_RE.match(best["doi"]):
            e.update(id_kind="doi", resolvable_id=best["doi"], doi=best["doi"],
                     matched_title=best["title"], matched_year=best["year"],
                     matched_venue=best["venue"], id_source="openalex")
        elif best["arxiv"]:
            e.update(id_kind="arxiv", resolvable_id=best["arxiv"], arxiv_id=best["arxiv"],
                     matched_title=best["title"], matched_year=best["year"],
                     matched_venue="arXiv", id_source="openalex")
    return co


def resolve(entries, use_arxiv=True, jobs=6):
    """并发查 Crossref（延迟受限，单条 ~30 s；6 路并发后整体可接受）。
    缓存按标题为键，重跑只查新增，线程安全靠主线程回落。"""
    from concurrent.futures import ThreadPoolExecutor
    cc, ca = load(C_CR), load(C_AR)

    todo = [t for t in {e["title"] for e in entries} if t not in cc]
    if todo:
        print("    待查 %d 条（并发 %d）" % (len(todo), jobs))
        with ThreadPoolExecutor(max_workers=jobs) as ex:
            for k, (t, rec) in enumerate(zip(todo, ex.map(lambda x: crossref(x, {}), todo)), 1):
                cc[t] = rec
                if k % 20 == 0 or k == len(todo):
                    save(C_CR, cc)
                    print("    crossref %d/%d" % (k, len(todo)))
    save(C_CR, cc)

    co = load(C_OA)
    for e in entries:
        t = e["title"]
        best, bs = None, 0.0
        for cand in cc.get(t, {"entries": []})["entries"]:
            sc = jaccard(t, cand["title"])
            if sc > bs:
                best, bs = cand, sc
        e["id_kind"] = None
        e["resolvable_id"] = None
        e["match_score"] = round(bs, 3)
        if best and bs >= THRESH and DOI_RE.match(best["doi"] or ""):
            e.update(id_kind="doi", resolvable_id=best["doi"], doi=best["doi"],
                     matched_title=best["title"], matched_year=best["year"],
                     matched_venue=best["venue"])
    co = _oa_pass(entries, co)

    if use_arxiv:
        todo2 = [e["title"] for e in entries if e.get("id_kind") is None]
        if todo2:
            print("    arXiv 补查 %d 条（串行，arXiv 限速）" % len(todo2))
            for k, t in enumerate(todo2, 1):
                ca[t] = arxiv(t, ca)
                if k % 10 == 0 or k == len(todo2):
                    save(C_AR, ca)
                    print("    arxiv %d/%d" % (k, len(todo2)))
                time.sleep(1.0)
            save(C_AR, ca)
        for e in entries:
            if e.get("id_kind") is not None:
                continue
            t = e["title"]
            b2, s2 = None, 0.0
            for cand in ca.get(t, {"entries": []})["entries"]:
                sc = jaccard(t, cand["title"])
                if sc > s2:
                    b2, s2 = cand, sc
            e["arxiv_score"] = round(s2, 3)
            if b2 and s2 >= THRESH and ARX_RE.match(b2["id"]):
                e.update(id_kind="arxiv", resolvable_id=b2["id"], arxiv_id=b2["id"],
                         matched_title=b2["title"], matched_year=b2["year"],
                         matched_venue="arXiv")
    return entries



def arxiv_idlist(ids, cache):
    """一次请求复核多个 arXiv id（arXiv 支持 id_list 逗号分隔）。"""
    key = "IDLIST:" + ",".join(sorted(ids))
    if key in cache:
        return cache[key]
    import urllib.parse
    import xml.etree.ElementTree as ET
    rec = {"entries": [], "error": None}
    url = ("http://export.arxiv.org/api/query?id_list="
           + urllib.parse.quote(",".join(sorted(ids))) + "&max_results=%d" % len(ids))
    try:
        raw = _get(url, timeout=60)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(raw)
        for e in root.findall("a:entry", ns):
            aid = (e.findtext("a:id", default="", namespaces=ns) or "").strip()
            rec["entries"].append({
                "id": re.sub(r"v\d+$", "", re.sub(r"^http://arxiv.org/abs/", "", aid)),
                "title": re.sub(r"\s+", " ",
                                (e.findtext("a:title", default="", namespaces=ns) or "")).strip(),
                "year": (e.findtext("a:published", default="", namespaces=ns) or "")[:4],
            })
    except Exception as e:
        rec["error"] = "%s: %s" % (type(e).__name__, str(e)[:120])
    cache[key] = rec
    return rec


def resolve_supplement(cc, ca, co):
    """清单外 8 篇：给定 id 的用 id_list 复核（标题必须对得上才算数），
    无 id 的走 Crossref。返回补充条目列表。"""
    given = [x[2] for x in SUPPLEMENT if x[2]]
    verified = {}
    if given:
        rec = arxiv_idlist(given, ca)
        print("    id_list 复核 %d 个 arXiv id → 返回 %d 条%s"
              % (len(given), len(rec["entries"]),
                 ("（错：%s）" % rec["error"]) if rec["error"] else ""))
        for e in rec["entries"]:
            verified[e["id"]] = e
    out = []
    for rid, title, aid, why in SUPPLEMENT:
        rec = {"ref_id": rid, "group": "S4", "authors": "", "title": title,
               "venue_year": "", "direction": why, "code": "未标注",
               "id_kind": None, "resolvable_id": None, "supplement": True}
        if aid and aid in verified:
            v = verified[aid]
            sc = jaccard(title, v["title"])
            if sc >= THRESH:
                rec.update(id_kind="arxiv", resolvable_id=aid, arxiv_id=aid,
                           matched_title=v["title"], matched_year=v["year"],
                           matched_venue="arXiv", match_score=round(sc, 3),
                           venue_year="arXiv %s（%s）" % (aid, v["year"]))
        if rec["resolvable_id"] is None:
            b, bs = None, 0.0
            for cand in openalex(title, co)["entries"]:
                sc = jaccard(title, cand["title"])
                if sc > bs:
                    b, bs = cand, sc
            if b and bs >= THRESH:
                if b.get("doi") and DOI_RE.match(b["doi"]):
                    rec.update(id_kind="doi", resolvable_id=b["doi"], doi=b["doi"],
                               matched_title=b["title"], matched_year=b["year"],
                               matched_venue=b["venue"], id_source="openalex")
                elif b.get("arxiv"):
                    rec.update(id_kind="arxiv", resolvable_id=b["arxiv"],
                               arxiv_id=b["arxiv"], matched_title=b["title"],
                               matched_year=b["year"], matched_venue="arXiv",
                               id_source="openalex")
                rec["match_score"] = round(bs, 3)
        if rec["resolvable_id"] is None:
            b, bs = None, 0.0
            for cand in crossref(title, cc)["entries"]:
                sc = jaccard(title, cand["title"])
                if sc > bs:
                    b, bs = cand, sc
            rec["match_score"] = round(bs, 3)
            if b and bs >= THRESH and DOI_RE.match(b["doi"] or ""):
                rec.update(id_kind="doi", resolvable_id=b["doi"], doi=b["doi"],
                           matched_title=b["title"], matched_year=b["year"],
                           matched_venue=b["venue"],
                           venue_year="%s %s" % (b["venue"], b["year"]))
        out.append(rec)
    return out


def summarise(entries):
    n = len(entries)
    doi = [e for e in entries if e.get("id_kind") == "doi"]
    arx = [e for e in entries if e.get("id_kind") == "arxiv"]
    miss = [e for e in entries if not e.get("resolvable_id")]
    per = {}
    for e in entries:
        per.setdefault(e["group"], [0, 0])
        per[e["group"]][0] += 1
        if e.get("resolvable_id"):
            per[e["group"]][1] += 1
    print("== G1 文献解析 ==")
    print("  条目            %d" % n)
    print("  可解析 id       %d  (%.1f%%)   —— DOI %d ｜ arXiv %d"
          % (n - len(miss), 100.0 * (n - len(miss)) / n, len(doi), len(arx)))
    print("  未命中          %d" % len(miss))
    for g in sorted(per):
        t, k = per[g]
        print("    %-3s %d/%d 可解析" % (g, k, t))
    if miss:
        print()
        print("  未命中（多为中文期刊 / 无 DOI 的会议短文）：")
        for e in miss[:10]:
            print("    %-7s %s" % (e["ref_id"], e["title"][:72]))
    return {"n": n, "resolvable": n - len(miss), "doi": len(doi),
            "arxiv": len(arx), "unmatched": len(miss)}


def selftest():
    print("== build_literature 自检 ==")
    e = parse()
    assert len(e) == 95, "条目数不对：%d" % len(e)
    print("  [PASS] 解析出 95 条")
    assert len({x["ref_id"] for x in e}) == 95, "ref_id 重复"
    print("  [PASS] ref_id 唯一")
    for x in e:
        assert x["title"] and len(x["title"]) > 8, "标题过短：%s" % x["ref_id"]
        assert x["venue_year"], "缺来源/年份：%s" % x["ref_id"]
    print("  [PASS] 每条都有标题与来源/年份")
    assert jaccard("Attention Is All You Need", "Attention Is All You Need") == 1.0
    assert jaccard("Attention Is All You Need", "BERT Pre-training") < 0.2
    print("  [PASS] Jaccard 正负对照")
    assert DOI_RE.match("10.1609/aaai.v38i20.30214") and not DOI_RE.match("not-a-doi")
    assert ARX_RE.match("2407.09541") and not ARX_RE.match("2407")
    print("  [PASS] DOI / arXiv id 格式正则")
    if os.path.exists(OUT):
        d = json.load(io.open(OUT, encoding="utf-8-sig"))
        bad = []
        for x in d["entries"]:
            if not x.get("resolvable_id"):
                continue
            if x["id_kind"] == "doi" and not DOI_RE.match(x["resolvable_id"]):
                bad.append(x["ref_id"])
            if x["id_kind"] == "arxiv" and not ARX_RE.match(x["resolvable_id"]):
                bad.append(x["ref_id"])
        assert not bad, "id 格式不合法：%s" % bad[:5]
        k = d["stats"]["resolvable"]
        assert k == len([x for x in d["entries"] if x.get("resolvable_id")]), \
            "stats 与 entries 不一致"
        assert k >= 30, "可解析 id 少于 G1 要求的 30 条：%d" % k
        print("  [PASS] 落盘 id 格式合法、stats 自洽、可解析 %d 条 ≥ 30" % k)
        print("  自检 7 条断言全部通过")
    else:
        print("  [SKIP] 尚未生成 literature.json")
    return 0


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "parse"
    if cmd == "selftest":
        return selftest()
    entries = parse()
    if cmd == "resolve":
        print("== 两源查询（Crossref 为主，arXiv 补）==")
        entries = resolve(entries, use_arxiv="--with-arxiv" in sys.argv)
        cc, ca = load(C_CR), load(C_AR)
        supp = resolve_supplement(cc, ca, load(C_OA))
        save(C_CR, cc)
        save(C_AR, ca)
        save(C_OA, load(C_OA))
        ok = sum(1 for x in supp if x["resolvable_id"])
        print("    清单外补充 8 篇：%d 篇取到 id" % ok)
        entries = entries + supp
    stat = summarise(entries)
    doc = {
        "schema": "literature-v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source": "01_材料/提取文本/05_参考文献清单.txt",
        "id_policy": "Crossref DOI 优先，arXiv 补；标题词集合 Jaccard ≥ %.2f 才认" % THRESH,
        "stats": stat,
        "entries": entries,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(doc, io.open(OUT, "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False, indent=1)
    print()
    print("  已写 %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
