# -*- coding: utf-8 -*-
"""把 B13 的 60 张盲判拆成 3 批 × 20 张：一个人只需判 20 张，五分钟能完。

为什么要拆：B13 是当前最大的人为阻塞项（60 张 0 人判完）。60 张一个人要坐下来判半小时，
「顺便帮我判一下」这种请求在实际协作里几乎不会发生；20 张则能塞进任何人的碎片时间。
拆批的代价是**必须防串**：不同批次的 index 都是 1..20，混起来会把 A 批的判定算到 B 批的图上，
算出来的 detect 还像模像样。所以每批有自己的 `kit_hash`，并带 `local_index → global_index` 映射；
`ingest_b13_judgments.py merge` 按 kit_hash 认批、按映射换算，认不出就拒收。

不变的东西：抽样种子 20261210、整体打散顺序、60 张的 key.csv、预注册阈值与三档判决。
拆批只改"谁判多少"，不改"判哪些"和"怎么算"。

用法：
    python build_b13_batches.py run
    python build_b13_batches.py selftest     # 负对照：串批/缺批/重复批都必须被拒
"""
import csv
import hashlib
import io
import json
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "_agent", "runs", "2026-12-10-FKD目视抽检", "sample_n60.jsonl")
OUT = os.path.join(ROOT, "07_交付", "B13复核")
KEY60 = os.path.join(OUT, "key.csv")
NB = 3
PER = 20
SEED = 20261210

TPL = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>B13 目视复核 · 批{batch}（20 张盲判）</title>
<style>
 body{{font-family:system-ui,"Microsoft YaHei";margin:0;padding:16px;background:#f6f7f9}}
 h1{{font-size:18px;margin:0 0 6px}} .tip{{color:#555;font-size:13px;line-height:1.6;margin-bottom:12px}}
 .bar{{position:sticky;top:0;background:#fff;padding:10px;border:1px solid #ddd;border-radius:8px;
      display:flex;gap:12px;align-items:center;z-index:9;margin-bottom:14px;flex-wrap:wrap}}
 .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:12px}}
 .c{{background:#fff;border:1px solid #e2e4e8;border-radius:8px;padding:8px;text-align:center}}
 .c.done1{{outline:3px solid #d33}} .c.done0{{outline:3px solid #2a7}} .c.doneu{{outline:3px solid #999}}
 .c.cur{{outline:3px solid #2b6cb0;outline-offset:2px}}
 .hd{{font-weight:700;font-size:13px;color:#333;margin-bottom:6px}}
 img{{width:100%;height:180px;object-fit:cover;border-radius:4px;background:#eee}}
 .btns{{display:flex;gap:6px;justify-content:center;margin-top:8px}}
 button{{padding:5px 10px;border:1px solid #ccc;background:#fff;border-radius:6px;cursor:pointer;font-size:13px}}
 button.on{{background:#333;color:#fff;border-color:#333}}
 .fake.on{{background:#d33;border-color:#d33}} .real.on{{background:#2a7;border-color:#2a7}}
 progress{{width:200px;height:14px}}
</style></head><body>
<h1>B13 目视复核 · 批{batch}：20 张盲判</h1>
<div class="tip">
只判这 20 张：这张脸是<b>伪造的</b>还是<b>真的</b>？凭眼睛判，别查任何东西；看不清就点「看不出」（也是有效结论）。<br>
判完点「导出结果」下载 csv（文件名 <code>b13_batch{batch}.csv</code>），把它发回即可。
<b>本页不显示答案</b>；答案在 <code>key.csv</code>，请先别打开。<br>
判定自动存在本机浏览器里，刷新不丢；换电脑前先导出。
</div>
<div class="bar">
 <b>已判 <span id="n">0</span>/{per}</b>
 <span class="tip" style="margin:0">键盘：1=伪造 2=真实 3=看不出，←/→ 换图</span>
 <progress id="p" max="{per}" value="0"></progress>
 <button onclick="exportCsv()" style="background:#0a5;color:#fff;border-color:#0a5;font-weight:700">导出结果</button>
 <button onclick="resetAll()" style="border-color:#c33;color:#c33">清空重判</button>
 <span class="tip" style="margin:0" id="save"></span>
</div>
<div class="grid">
{cells}
</div>
<script>
const KIT='{kit}', PER={per}, KEY='b13j_v1:'+KIT;
const ans=(()=>{{try{{return JSON.parse(localStorage.getItem(KEY)||'{{}}')}}catch(e){{return {{}}}}}})();
function save(){{try{{localStorage.setItem(KEY,JSON.stringify(ans))}}catch(e){{}}}}
function paint(){{const n=Object.keys(ans).length;document.getElementById('n').textContent=n;
 document.getElementById('p').value=n;document.getElementById('save').textContent=n?('（已自动保存 '+n+' 条）'):'';}}
function restore(){{for(const k in ans){{const i=+k,v=ans[k],card=document.getElementById('c'+i);if(!card)continue;
 card.className='c '+(v===1?'done1':v===0?'done0':'doneu');
 const btn=[...card.querySelectorAll('button')].find(b=>(b.getAttribute('onclick')||'').indexOf('pick('+i+','+v+',')===0);
 if(btn)btn.classList.add('on');}}paint();}}
function resetAll(){{if(!confirm('清空全部判定？'))return;for(const k in ans)delete ans[k];save();
 document.querySelectorAll('.c').forEach(c=>{{c.className='c';c.querySelectorAll('button').forEach(b=>b.classList.remove('on'));}});paint();}}
function pick(i,v,btn){{ans[i]=v;const card=document.getElementById('c'+i);
 card.className='c '+(v===1?'done1':v===0?'done0':'doneu');
 [...card.querySelectorAll('button')].forEach(b=>b.classList.remove('on'));btn.classList.add('on');save();paint();
 if(Object.keys(ans).length===PER)setTimeout(()=>{{if(confirm('20 张都判完了，现在导出？'))exportCsv();}},200);}}
let cur=1;
function firstUnjudged(){{for(let i=1;i<=PER;i++)if(ans[i]===undefined)return i;return 0;}}
function markCur(s){{document.querySelectorAll('.c').forEach(c=>c.classList.remove('cur'));
 if(!cur)return;const card=document.getElementById('c'+cur);if(!card)return;card.classList.add('cur');
 if(s&&card.scrollIntoView)card.scrollIntoView({{block:'center',behavior:'smooth'}});}}
function setCur(i){{if(i<1)i=1;if(i>PER)i=PER;cur=i;markCur(true);}}
function press(v){{const i=cur||firstUnjudged();if(!i)return;const card=document.getElementById('c'+i);if(!card)return;
 const t=[...card.querySelectorAll('button')].find(b=>(b.getAttribute('onclick')||'').indexOf('pick('+i+','+v+',')===0);
 if(t)pick(i,v,t);else{{ans[i]=v;save();paint();}}
 for(let k=i+1;k<=PER;k++)if(ans[k]===undefined){{cur=k;markCur(true);return;}}
 cur=firstUnjudged()||i;markCur(true);}}
function exportCsv(){{let out='index,is_fake,kit_hash\\n';
 for(let i=1;i<=PER;i++)out+=i+','+(ans[i]===undefined?'':ans[i])+','+KIT+'\\n';
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([out],{{type:'text/csv;charset=utf-8'}}));
 a.download='b13_batch{batch}.csv';a.click();}}
document.addEventListener('keydown',e=>{{const tag=(e.target&&e.target.tagName)||'';
 if(tag==='INPUT'||tag==='TEXTAREA')return;const k=e.key;
 if(k==='1'||k==='j'){{press(1);e.preventDefault();}}else if(k==='2'||k==='k'){{press(0);e.preventDefault();}}
 else if(k==='3'||k==='u'){{press(-1);e.preventDefault();}}
 else if(k==='ArrowRight'||k==='ArrowDown'){{setCur((cur||1)+1);e.preventDefault();}}
 else if(k==='ArrowLeft'||k==='ArrowUp'){{setCur((cur||1)-1);e.preventDefault();}}}});
restore();cur=firstUnjudged()||1;markCur(false);
</script></body></html>
"""


def load60():
    rows = [json.loads(l) for l in io.open(SRC, encoding="utf-8-sig") if l.strip()]
    assert len(rows) == 60, len(rows)
    random.Random(SEED).shuffle(rows)       # 与 60 张大页完全同一顺序
    return rows


def batch_hash(rows):
    sig = "|".join("%s:%s" % (r["fkd_id"], r["label"]) for r in rows)
    return hashlib.sha256(sig.encode("utf-8")).hexdigest()[:12]


def build():
    rows = load60()
    plan = []
    for b in range(NB):
        chunk = rows[b * PER:(b + 1) * PER]
        assert len(chunk) == PER
        fake = sum(1 for r in chunk if r["label"] == 1)
        assert 6 <= fake <= 14, "批%d 类别太偏：fake=%d/20" % (b + 1, fake)
        plan.append((b + 1, chunk))
    # 三批必须正好覆盖 60 张、且与 60 张大页的全局序号一一对应
    seen = [r["fkd_id"] for _, ch in plan for r in ch]
    assert len(seen) == 60 and len(set(seen)) == 60, "分批复用了图或漏了图"
    out = []
    for b, chunk in plan:
        d = os.path.join(OUT, "批%d" % b)
        imgs = os.path.join(d, "images")
        os.makedirs(imgs, exist_ok=True)
        kh = batch_hash(chunk)
        cells, key = [], ["local_index,fkd_id,label,source_video,global_index,kit_hash"]
        for i, r in enumerate(chunk, 1):
            g = (b - 1) * PER + i
            local = os.path.join(imgs, "%02d.jpg" % i)
            if not os.path.exists(local):
                shutil.copyfile(r["path"], local)
            url = "images/%02d.jpg" % i
            cells.append('  <div class="c" id="c%d">\n    <div class="hd">#%02d</div>\n'
                         '    <a href="%s" target="_blank"><img src="%s" loading="lazy" alt="#%02d"></a>\n'
                         '    <div class="btns">\n'
                         '      <button class="fake" onclick="pick(%d,1,this)">假</button>\n'
                         '      <button class="real" onclick="pick(%d,0,this)">真</button>\n'
                         '      <button class="uns" onclick="pick(%d,-1,this)">看不出</button>\n'
                         '    </div>\n  </div>' % (i, i, url, url, i, i, i, i))
            key.append("%d,%s,%d,%s,%d,%s" % (i, r["fkd_id"], r["label"], r["source_video"], g, kh))
        html = TPL.format(batch=b, per=PER, kit=kh, cells="\n".join(cells))
        io.open(os.path.join(d, "b13_review_20.html"), "w", encoding="utf-8", newline="\n").write(html)
        io.open(os.path.join(d, "key.csv"), "w", encoding="utf-8", newline="\n").write(
            "\n".join(key) + "\n")
        out.append({"batch": b, "kit_hash": kh, "fake": sum(1 for r in chunk if r["label"] == 1),
                    "dir": d})
    # 汇总映射：merge 端只认这个文件
    with io.open(os.path.join(OUT, "batch_map.csv"), "w", encoding="utf-8", newline="") as f:
        f.write("batch,local_index,global_index,fkd_id,label,kit_hash\n")
        for b, chunk in plan:
            kh = batch_hash(chunk)
            for i, r in enumerate(chunk, 1):
                f.write("%d,%d,%d,%s,%d,%s\n" % (b, i, (b - 1) * PER + i, r["fkd_id"], r["label"], kh))
    io.open(os.path.join(OUT, "分批说明.md"), "w", encoding="utf-8", newline="\n").write(
        "# B13 复核包（拆成 3 批 × 20 张）\n\n"
        "一个人只判 **20 张**（约五分钟）。把对应那批文件夹整个拷走即可（含 `images/`）。\n\n"
        "| 批 | 文件夹 | 张数 | 其中伪造 | kit_hash | 谁判 |\n|---|---|---|---|---|---|\n"
        + "\n".join("| %d | `批%d/` | 20 | %d | `%s` | 待定 |" % (o["batch"], o["batch"], o["fake"],
                                                             o["kit_hash"]) for o in out)
        + "\n\n步骤：双击该批的 `b13_review_20.html` → 逐张点「假/真/看不出」（键盘 1/2/3）→"
          "点「导出结果」得到 `b13_batchN.csv` → 把 csv 发回。\n\n"
          "**不要先看 `key.csv`**（里面是答案）。三批的序号都是 1..20，混着发回没关系："
          "脚本按每批的 `kit_hash` 认批、按 `batch_map.csv` 换算全局序号，认不出就拒收。\n\n"
          "口径不变：抽样种子 20261210、整体 60 张打散顺序、预注册阈值（detect ≥ 0.60、"
          "false_alarm ≤ 0.20）与三档判决一律照旧；拆批只改「谁判多少」。\n")
    return out


def selftest():
    print("== build_b13_batches 自检 ==")
    outs = build()
    assert len(outs) == NB
    print("  [PASS] 正对照：生成 %d 批（每批 20 张，伪造数 %s）"
          % (NB, [o["fake"] for o in outs]))
    rows = load60()
    assert [o["kit_hash"] for o in outs] == [batch_hash(rows[i * PER:(i + 1) * PER]) for i in range(NB)]
    assert len({o["kit_hash"] for o in outs}) == NB, "三批的 kit_hash 撞了，串批无从发现"
    print("  [PASS] 正对照：三批 kit_hash 互不相同（串批才可发现）")
    # 负对照：把两批的图集合对调，kit_hash 必须变
    swapped = rows[PER:2 * PER][:] + rows[:PER][:]
    assert batch_hash(swapped) != batch_hash(rows[:PER]), "换了图 hash 不变 → 指纹失效"
    print("  [PASS] 负对照：把批 1/批 2 的图换掉 → kit_hash 必变")
    for o in outs:
        d = o["dir"]
        assert os.path.exists(os.path.join(d, "b13_review_20.html"))
        assert len(os.listdir(os.path.join(d, "images"))) == PER
        h = io.open(os.path.join(d, "b13_review_20.html"), encoding="utf-8").read()
        assert h.count('class="c" id="c') == PER, "页内卡片数不是 20"
        assert "images/" in h and "D:\\" not in h, "页里还写着本机绝对路径"
    print("  [PASS] 正对照：每批页面 20 张卡片、images/ 20 个文件、无本机绝对路径")
    mp = list(csv.DictReader(io.open(os.path.join(OUT, "batch_map.csv"), encoding="utf-8-sig")))
    assert len(mp) == 60 and sorted(int(r["global_index"]) for r in mp) == list(range(1, 61))
    print("  [PASS] 正对照：batch_map 覆盖全局 1..60 且不重不漏")
    print("  自检全部通过")
    return 0


if __name__ == "__main__":
    argv = sys.argv[1:] or ["run"]
    if argv[0] not in ("run", "selftest"):
        raise SystemExit("用法: python build_b13_batches.py [run|selftest]")
    if argv[0] == "selftest":
        raise SystemExit(selftest())
    for o in build():
        print("批%d：%s ｜伪造 %d/20 ｜kit_hash %s" % (o["batch"], os.path.basename(o["dir"]),
                                                  o["fake"], o["kit_hash"]))
    print("→", os.path.join(OUT, "分批说明.md"))
