// 目标轮 3：盲判页 restore() 的可执行验证（Node 最小 DOM 桩）。
// 目的：持久化若写错，比没有更糟——判到 40 张刷新后恢复出一堆错的勾选，人不会发现。
const fs = require('fs');
const path = require('path');

const HTML = 'D:/My World/Study/项目/内容安全实验/课题/07_交付/B13复核/b13_review_60.html';
const html = fs.readFileSync(HTML, 'utf8');
const js = html.slice(html.indexOf('<script>') + 8, html.lastIndexOf('</script>'));

// ---- 最小 DOM 桩 ----
const N = 60;
const cards = {};
function mkBtn(i, v) {
  return {
    _on: false,
    classList: { _s: new Set(), add(c) { this._s.add(c); }, remove(c) { this._s.delete(c); }, contains(c) { return this._s.has(c); } },
    getAttribute(k) { return k === 'onclick' ? `pick(${i},${v},this)` : null; },
    get on() { return this.classList.contains('on'); }
  };
}
for (let i = 1; i <= N; i++) {
  const btns = [mkBtn(i, 1), mkBtn(i, 0), mkBtn(i, -1)];
  cards[i] = {
    className: 'c',
    querySelectorAll(sel) { return sel === 'button' ? btns : []; },
    _btns: btns
  };
}
const els = { n: { textContent: '0' }, p: { value: 0 }, save: { textContent: '' } };
const store = { b13_judgments_v1: JSON.stringify({ 3: 1, 5: 0, 60: -1 }) };
global.localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); }
};
global.document = {
  getElementById: id => (id[0] === 'c' ? cards[+id.slice(1)] || null : els[id] || null),
  querySelectorAll: sel => (sel === '.c' ? Object.values(cards) : []),
  createElement: () => ({ click() { } }),
  querySelector: () => null
};
global.confirm = () => true;
global.Blob = class { constructor() { } };
global.URL = { createObjectURL: () => 'blob:x' };
global.setTimeout = (f) => 0;

// ---- 执行页面脚本 ----
eval(js);

// ---- 断言 ----
let bad = [];
if (String(els.n.textContent) !== '3') bad.push(`计数器应为 3，实际 ${els.n.textContent}`);
if (els.p.value !== 3) bad.push(`进度条应为 3，实际 ${els.p.value}`);
const want = { 3: 'done1', 5: 'done0', 60: 'doneu' };
for (const k in want) {
  if (!cards[+k].className.includes(want[k])) bad.push(`#${k} 未恢复成 ${want[k]}（实际 ${cards[+k].className}）`);
  const idx = { 1: 0, 0: 1, '-1': 2 }[String({ 3: 1, 5: 0, 60: -1 }[k])];
  if (!cards[+k]._btns[idx].classList.contains('on')) bad.push(`#${k} 对应按钮没被点亮`);
}
// 未判的卡必须保持素净
if (cards[1].className !== 'c') bad.push(`未判的 #1 被污染成 ${cards[1].className}`);
// 新判一张要写回存储
pick(7, 1, cards[7]._btns[0]);
const saved = JSON.parse(store.b13_judgments_v1);
if (saved[7] !== 1) bad.push('pick 之后没有写回 localStorage');
if (String(els.n.textContent) !== '4') bad.push(`新判后计数应为 4，实际 ${els.n.textContent}`);
// 清空要真清
resetAll();
if (Object.keys(JSON.parse(store.b13_judgments_v1)).length !== 0) bad.push('resetAll 没清空存储');
if (cards[3].className !== 'c') bad.push('resetAll 没把卡片样式复位');

if (bad.length) {
  console.log('FAIL');
  bad.forEach(x => console.log('  - ' + x));
  process.exit(1);
}
console.log('PASS  恢复 3 条（假/真/看不出各一）、未判卡未被污染、新判写回、清空生效');
