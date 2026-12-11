// 目标轮 13 的验证：用最小 DOM 桩跑一遍键盘路径（真浏览器的 textContent 会转字符串，桩里要自己按字符串比对）
const fs = require('fs');
const P = 'D:\\My World\\Study\\项目\\内容安全实验\\课题\\07_交付\\B13复核\\b13_review_60.html';
const html = fs.readFileSync(P, 'utf8');
const script = html.slice(html.indexOf('<script>') + 8, html.lastIndexOf('</script>'));

// ---- 最小 DOM 桩 ----
const store = {};
const localStorage = {
  getItem: k => (k in store ? store[k] : null),
  setItem: (k, v) => { store[k] = String(v); },
};
const confirms = [];
const confirm = msg => { confirms.push(msg); return false; };   // 一律取消，避免导出路径跑起来
const alerts = [];
let downloads = 0;
const URL = { createObjectURL: () => 'blob:x' };
class Blob { constructor(p) { this.parts = p; } }

// 60 张卡，每张三个按钮，onclick 形如 pick(3,1,this)
const cards = {};
for (let i = 1; i <= 60; i++) {
  const btns = [];
  for (const v of [1, 0, -1]) {
    btns.push({
      _onclick: `pick(${i},${v},this)`,
      _cls: new Set(),
      getAttribute() { return this._onclick; },
      classList: { add(c) { this._s = (this._s || new Set()); this._s.add(c); }, remove(c) { if (this._s) this._s.delete(c); } },
    });
  }
  Object.defineProperty(btns, null, {});
  cards[i] = {
    className: 'c',
    _scrolled: 0,
    scrollIntoView() { this._scrolled++; },
    classList: { add() {}, remove() {}, contains() { return false; } },
    querySelectorAll(sel) { return sel === 'button' ? btns : []; },
    _btns: btns,
  };
}
const els = { n: { textContent: 0 }, p: { value: 0 }, save: { textContent: '' } };
const document = {
  _handlers: {},
  getElementById: id => (id[0] === 'c' ? cards[+id.slice(1)] : els[id] || null),
  querySelectorAll: sel => (sel === '.c' ? Object.values(cards) : []),
  addEventListener: (ev, fn) => { document._handlers[ev] = fn; },
  createElement: () => ({ set href(v) {}, set download(v) {}, click() { downloads++; } }),
};

// ---- 执行脚本 ----
const fn = new Function('document', 'localStorage', 'confirm', 'Blob', 'URL', 'alert', script);
fn(document, localStorage, confirm, Blob, URL, m => alerts.push(m));

const key = k => document._handlers.keydown({ key: k, target: { tagName: 'BODY' }, preventDefault() {} });
const fails = [];
const ck = (cond, msg) => { if (!cond) fails.push(msg); };

key('1');                                   // 第 1 张 → 伪造
ck(cards[1].className === 'c done1', '第 1 张应标记为伪造，实际 ' + cards[1].className);
ck(String(els.n.textContent) === '1', '计数应为 1，实际 ' + els.n.textContent);
key('2');                                   // 自动到第 2 张 → 真实
ck(cards[2].className === 'c done0', '第 2 张应标记为真实，实际 ' + cards[2].className);
key('3');                                   // 第 3 张 → 看不出
ck(cards[3].className === 'c doneu', '第 3 张应标记为看不出，实际 ' + cards[3].className);
ck(String(els.n.textContent) === '3', '计数应为 3，实际 ' + els.n.textContent);

key('ArrowRight');                          // 跳到第 5 张（第 4 张仍未判）
key('1');                                   // 判第 5 张
ck(cards[5].className === 'c done1', '第 5 张应标记为伪造，实际 ' + cards[5].className);
ck(cards[4].className === 'c' || cards[4].className.indexOf('done') < 0, '第 4 张不该被键盘动到');

const saved = JSON.parse(store['b13_judgments_v1'] || '{}');
ck(Object.keys(saved).length === 4, '应存 4 条判定，实际 ' + Object.keys(saved).length);
ck(saved[1] === 1 && saved[2] === 0 && saved[3] === -1 && saved[5] === 1, '判定值不对：' + JSON.stringify(saved));

ck(cards[5]._scrolled > 0, '当前卡片应被滚动到视野');

console.log(fails.length ? 'FAIL: ' + fails.join(' ｜ ') : 'PASS：键盘三键 + 换图 + 自动跳下一张 + 落盘 4 条，全部符合预期');
console.log('  已判/60 =', String(els.n.textContent), '｜存档键', Object.keys(saved).sort().join(','));
console.log('  confirm 调用次数', confirms.length, '｜下载次数', downloads);
process.exit(fails.length ? 1 : 0);
