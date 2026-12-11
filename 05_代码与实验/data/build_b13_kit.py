# -*- coding: utf-8 -*-
"""第 40 轮：把 60 张待审图做成「一个人十分钟能判完」的复核包。
关键决定：HTML **不显示 label**（显示就等于给人答案），只给盲编号；映射另存 key.csv。
"""
import hashlib
import io
import json
import os
import shutil
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
assert os.path.exists(os.path.join(ROOT, "paper", "main.md")), "找不到课题根：%s" % ROOT
SRC = os.path.join(ROOT, "_agent", "runs", "2026-12-10-FKD目视抽检", "sample_n60.jsonl")
OUT = os.path.join(ROOT, "07_交付", "B13复核")
os.makedirs(OUT, exist_ok=True)

rows = [json.loads(l) for l in io.open(SRC, encoding="utf-8-sig") if l.strip()]
# 第 39 轮：源 jsonl 是「前 30 张全 fake、后 30 张全 real」，按原序出页等于把答案按块摆在人眼前。
# 判到第 30 张就会发现规律，后 30 张带着先验判 → detect 与 false_alarm 都被扭曲。固定种子打散。
import random as _rnd
_rnd.Random(20261210).shuffle(rows)
assert len(rows) == 60, len(rows)
missing = [r["fkd_id"] for r in rows if not os.path.exists(r["path"])]
assert not missing, missing

cells, key = [], ["盲编号,fkd_id,label,source_video,path"]
# 第 41 轮：页面原来把每张图的**源数据集绝对路径**写进 file:///（实测 120 处）。
# 判图的人用的必然是**他自己那台电脑**，D:\ 上根本没有这些文件 → 打开就是 60 个裂图。
# 改成把图以中性名复制进包内 images/，页面只引相对路径 → 整个文件夹拷走就能判。
IMG_DIR = os.path.join(OUT, "images")
os.makedirs(IMG_DIR, exist_ok=True)
for i, r in enumerate(rows, 1):
    tag = f"{i:02d}"
    local = os.path.join(IMG_DIR, tag + ".jpg")
    shutil.copyfile(r["path"], local)
    url = "images/%s.jpg" % tag
    cells.append(f'''  <div class="c" id="c{i}">
    <div class="hd">#{tag}</div>
    <a href="{url}" target="_blank"><img src="{url}" loading="lazy" alt="#{tag}"></a>
    <div class="btns">
      <button class="fake" onclick="pick({i},1,this)">假</button>
      <button class="real" onclick="pick({i},0,this)">真</button>
      <button class="uns" onclick="pick({i},-1,this)">看不出</button>
    </div>
  </div>''')
    key.append(f'{tag},{r["fkd_id"]},{r["label"]},{r["source_video"]},{r["path"]}')

# 第 40 轮：这一版页面的「摆法指纹」。页面把 KIT 写进 localStorage 键与导出 csv；
# 换过顺序以后，旧页面导出的 csv 会带着旧指纹 —— 那 60 个 index 对应的是**别的图**，
# 若被当成有效判定并进台账，detect 会算在错的图上，而且看不出来。所以指纹必须能对不上。
import hashlib as _hl
_kit_sig = "|".join("%s:%s" % (r["fkd_id"], r["label"]) for r in rows)
kit_hash = _hl.sha256(_kit_sig.encode("utf-8")).hexdigest()[:12]
key[0] = key[0] + ",kit_hash"
key = [key[0]] + [k + "," + kit_hash for k in key[1:]]

html = f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>B13 目视复核 · 60 张（盲判）</title>
<style>
 body{{font-family:system-ui,"Microsoft YaHei";margin:0;padding:16px;background:#f6f7f9}}
 h1{{font-size:18px;margin:0 0 6px}} .tip{{color:#555;font-size:13px;line-height:1.6;margin-bottom:12px}}
 .bar{{position:sticky;top:0;background:#fff;padding:10px;border:1px solid #ddd;border-radius:8px;
      display:flex;gap:12px;align-items:center;z-index:9;margin-bottom:14px}}
 .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:12px}}
 .c{{background:#fff;border:1px solid #e2e4e8;border-radius:8px;padding:8px;text-align:center}}
 .c.done1{{outline:3px solid #d33}} .c.done0{{outline:3px solid #2a7}} .c.doneu{{outline:3px solid #999}}
 .hd{{font-weight:700;font-size:13px;color:#333;margin-bottom:6px}}
 img{{width:100%;height:190px;object-fit:cover;border-radius:4px;background:#eee}}
 .btns{{display:flex;gap:6px;justify-content:center;margin-top:8px}}
 button{{padding:5px 10px;border:1px solid #ccc;background:#fff;border-radius:6px;cursor:pointer;font-size:13px}}
 button.on{{background:#333;color:#fff;border-color:#333}}
 .fake.on{{background:#d33;border-color:#d33}} .real.on{{background:#2a7;border-color:#2a7}}
 progress{{width:220px;height:14px}}
 .c.cur{{outline:3px solid #2b6cb0;outline-offset:2px;border-radius:6px}}
</style></head><body>
<h1>B13 目视复核 · 60 张（盲判）</h1>
<div class="tip">
逐张看：这张脸是<b>伪造的</b>还是<b>真的</b>？凭眼睛判，不用查任何东西。图看不清就点「看不出」（也是有效结论）。<br>
判完点右上「导出结果」会下载一个 csv，把它发回即可。<b>本页不显示答案</b>——答案在 key.csv 里，请先别打开。<br>
<b>判定会自动存在本机浏览器里</b>：刷新、关掉重开都不会丢；只有换浏览器/清缓存/换电脑才会丢——判到一半想换环境，先点「导出结果」存一份。
</div>
<div class="bar">
 <b>已判 <span id="n">0</span>/60</b><span style="margin-left:12px;color:#555">键盘：1=伪造 2=真实 3=看不出，←/→ 换图（判完自动跳下一张）</span>
 <progress id="p" max="60" value="0"></progress>
 <button onclick="exportCsv()" style="background:#0a5;color:#fff;border-color:#0a5;font-weight:700">导出结果</button>
 <span class="tip" style="margin:0">（下载后把 csv 发回；文件名 b13_judgments.csv）</span>
 <button onclick="resetAll()" style="border-color:#c33;color:#c33">清空重判</button>
 <span class="tip" style="margin:0" id="save"></span>
</div>
<div class="grid">
{chr(10).join(cells)}
</div>
<script>
const KIT='{kit_hash}';
const KEY='b13_judgments_v1:'+KIT;
const ans = (()=>{{ try{{ return JSON.parse(localStorage.getItem(KEY)||'{{}}'); }}catch(e){{ return {{}}; }} }})();
function save(){{ try{{ localStorage.setItem(KEY, JSON.stringify(ans)); }}catch(e){{}} }}
function paint(){{ const n=Object.keys(ans).length;
  document.getElementById('n').textContent=n; document.getElementById('p').value=n;
  const el=document.getElementById('save');
  if(el) el.textContent = n? '（已自动保存 '+n+' 条）' : '';
}}
function restore(){{
  for(const k in ans){{
    const i=+k, v=ans[k];
    const card=document.getElementById('c'+i); if(!card) continue;
    card.className='c '+(v===1?'done1':v===0?'done0':'doneu');
    const btn=[...card.querySelectorAll('button')].find(b=>(b.getAttribute('onclick')||'').indexOf('pick('+i+','+v+',')===0);
    if(btn) btn.classList.add('on');
  }}
  paint();
}}
function resetAll(){{
  if(!confirm('确定清空全部判定？清空后不可恢复（已导出的 csv 不受影响）。')) return;
  for(const k in ans) delete ans[k];
  save();
  document.querySelectorAll('.c').forEach(c=>{{ c.className='c'; c.querySelectorAll('button').forEach(b=>b.classList.remove('on')); }});
  paint();
}}
function pick(i,v,btn){{
  ans[i]=v;
  const card=document.getElementById('c'+i);
  card.className='c '+(v===1?'done1':v===0?'done0':'doneu');
  [...card.querySelectorAll('button')].forEach(b=>b.classList.remove('on'));
  btn.classList.add('on');
  save();
  paint();
  if(Object.keys(ans).length===60){{
    setTimeout(()=>{{ if(confirm('60 张都判完了，现在导出结果？')) exportCsv(); }},200);
  }}
}}
let cur=1;
function firstUnjudged(){{ for(let i=1;i<=60;i++){{ if(ans[i]===undefined) return i; }} return 0; }}
function markCur(scroll){{
  document.querySelectorAll('.c').forEach(c=>c.classList.remove('cur'));
  if(!cur) return;
  const card=document.getElementById('c'+cur); if(!card) return;
  card.classList.add('cur');
  if(scroll && card.scrollIntoView) card.scrollIntoView({{block:'center',behavior:'smooth'}});
}}
function setCur(i){{ if(i<1)i=1; if(i>60)i=60; cur=i; markCur(true); }}
function press(v){{
  const i=cur||firstUnjudged(); if(!i) return;
  const card=document.getElementById('c'+i); if(!card) return;
  const target=[...card.querySelectorAll('button')].find(b=>(b.getAttribute('onclick')||'').indexOf('pick('+i+','+v+',')===0);
  if(target) pick(i,v,target); else {{ ans[i]=v; save(); paint(); }}
  for(let k=i+1;k<=60;k++){{ if(ans[k]===undefined){{ cur=k; markCur(true); return; }} }}
  const f=firstUnjudged(); cur=f||i; markCur(true);
}}
function exportCsv(){{
  let out='index,is_fake,kit_hash\n';
  for(let i=1;i<=60;i++) out+=i+','+(ans[i]===undefined?'':ans[i])+','+KIT+'\n';
  const blob=new Blob([out],{{type:'text/csv;charset=utf-8'}});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob); a.download='b13_judgments.csv'; a.click();
}}
document.addEventListener('keydown',e=>{{
  const tag=(e.target&&e.target.tagName)||'';
  if(tag==='INPUT'||tag==='TEXTAREA') return;
  const k=e.key;
  if(k==='1'||k==='j'){{ press(1); e.preventDefault(); }}
  else if(k==='2'||k==='k'){{ press(0); e.preventDefault(); }}
  else if(k==='3'||k==='u'){{ press(-1); e.preventDefault(); }}
  else if(k==='ArrowRight'||k==='ArrowDown'){{ setCur((cur||1)+1); e.preventDefault(); }}
  else if(k==='ArrowLeft'||k==='ArrowUp'){{ setCur((cur||1)-1); e.preventDefault(); }}
}});
restore();
cur=firstUnjudged()||1; markCur(false);
</script></body></html>
'''
io.open(os.path.join(OUT, "b13_review_60.html"), "w", encoding="utf-8", newline="\n").write(html)
io.open(os.path.join(OUT, "key.csv"), "w", encoding="utf-8", newline="\n").write("\n".join(key) + "\n")
io.open(os.path.join(OUT, "复核指南.md"), "w", encoding="utf-8", newline="\n").write(
    "# B13 目视复核包（60 张）\n\n"
    "0. **整个 `B13复核` 文件夹一起拷过去**（页面里的图是 `images/` 下的相对路径；只拷 html 会是 60 个裂图）。\n"
    "1. 双击 `b13_review_60.html`（浏览器打开），逐张点「假 / 真 / 看不出」；键盘 `1/2/3`、`←/→` 也能判，判完自动跳下一张。\n"
    "2. 判完点「导出结果」，浏览器会下载 `b13_judgments.csv`。\n"
    "3. 把 csv 发回，我用脚本并进台账（并给出 detect 率、假警报率、与人工结论的一致性）。\n\n"
    "**不要先看 `key.csv`**：里面是每张图的答案与来源视频，看了就判不准了。\n\n"
    "抽样口径：`sample_visual_audit.py 30`，固定种子 20261210，fake/real 各 30，跨 54 支源视频，缺图 0。\n\n"
    "页内顺序：出页时用固定种子 20261210 打散（`order_stats.txt` 记 runs / 最长同标签段 / 相邻同源视频），\n"
    "**顺序与标签无关**——原来源数据是「前 30 假后 30 真」，按原序摆会让人判到一半就看出来。\n")

# 自检（带正负对照，按 instrument-log (bb)）
h = io.open(os.path.join(OUT, "b13_review_60.html"), encoding="utf-8").read()
n_cards = h.count('<div class="c" id="c')
n_imgs = h.count("<img src=")          # 每张卡片一张缩略图
has_export = "function exportCsv" in h
# 真·泄漏检查：HTML 里不许出现 fkd_id 或 源视频名（这俩任一出现＝把答案递给人了）
leaked_ids = [r["fkd_id"] for r in rows if r["fkd_id"] in h]
leaked_vids = [r["source_video"] for r in rows if r["source_video"] in h]
leak = bool(leaked_ids or leaked_vids)
# 第 41 轮：图改成包内相对路径后，正对照要换成「包里这张图就是那一张」——比字符串更硬
def _h16(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
img_match = sum(1 for i, r in enumerate(rows, 1)
                if _h16(os.path.join(IMG_DIR, "%02d.jpg" % i)) == _h16(r["path"]))
pos = img_match == 60 and "images/01.jpg" in h
neg = "key.csv" not in h.split("<script>")[0].lower().replace("key.csv 里", "")  # 负对照：正文不引用答案文件

# 第 39 轮新增：**顺序本身不能泄漏答案**。原来源 jsonl 是「前 30 fake、后 30 real」，
# 页里按原序摆 → runs=2、最长同标签段 30，判到一半就看出规律，后面 30 张都带先验。
lab = [r["label"] for r in rows]
runs = 1 + sum(1 for i in range(1, len(lab)) if lab[i] != lab[i - 1])
best = cur = 1
for i in range(1, len(lab)):
    cur = cur + 1 if lab[i] == lab[i - 1] else 1
    best = max(best, cur)
vids = [r["source_video"] for r in rows]
adj_vid = sum(1 for i in range(1, len(rows)) if vids[i] == vids[i - 1])
print(f"顺序：runs={runs}（30/30 随机的期望约 31）｜最长同标签段={best}｜相邻同源视频={adj_vid}｜"
      f"fake/real={sum(lab)}/{len(lab) - sum(lab)}｜源视频 {len(set(vids))} 支")
assert sum(lab) == 30 and len(lab) - sum(lab) == 30, "标签失衡：不许出页"
assert runs >= 20, f"runs={runs} 太小：标签按块排，人眼看得出规律"
assert best <= 8, f"最长同标签段={best}：太长了，等于把答案分段写出来"
assert adj_vid <= 8, f"相邻同源视频={adj_vid}：同支视频相邻会让人顺着推"

io.open(os.path.join(OUT, "order_stats.txt"), "w", encoding="utf-8", newline="\n").write(
    f"runs {runs}\nmax_run {best}\nadjacent_same_video {adj_vid}\nn 60\nfake {sum(lab)}\nreal {len(lab) - sum(lab)}\n"
    f"kit_hash {kit_hash}\n")

# 第 40 轮：第 39 轮我把页面从基础出页器重建了一次，事后发现**把前两轮的加固丢了**
# （localStorage 断点续判 / 键盘 1-2-3 与 ←→ / 清空重判）——加固是补丁打在 HTML 上，
# 重建一次就全没。这轮把加固直接写进出页器，并加三条断言，重建再也丢不了。
has_persist = "localStorage.getItem(KEY)" in h and "function save()" in h and "function restore()" in h
has_reset = "function resetAll()" in h
has_keys = "keydown" in h and "function press(" in h and "ArrowLeft" in h
has_kit = ("const KIT='%s'" % kit_hash) in h and (",kit_hash" in key[0]) and (kit_hash in key[1])
print(f"加固：断点续判 {has_persist}｜清空重判 {has_reset}｜键盘 {has_keys}｜摆法指纹 {kit_hash} {has_kit}")
assert has_persist, "断点续判丢了：判到一半刷新就全丢（第 3 轮踩过）"
assert has_reset, "清空重判丢了"
assert has_keys, "键盘操作丢了"
assert has_kit, "摆法指纹没进页面或 key.csv：旧页面导出的 csv 会算在错的图上"
neg_kit = ("const KIT='000000000000'" in h)      # 负对照：指纹不是写死的占位
assert not neg_kit
# 第 41 轮：可移植性——包里不许残留任何绝对路径（判图的人在他自己电脑上打开）
abs_refs = h.count("file:///") + h.count("D:\\") + h.count("数据集")
print(f"图：包内 images/ 与源图逐张同哈希 {img_match}/60｜页面绝对路径引用 {abs_refs} 处（必须 0）")
assert abs_refs == 0, "页面里还有绝对路径：换个机器打开就是裂图"
assert img_match == 60, "包内 images/NN.jpg 与 key.csv 第 NN 行不是同一张图"
assert n_cards == 60 and n_imgs == 60 and has_export and not leak and pos
print("复核包已写入", OUT)
