/* 弹窗排序探针：整页装配后打开钻取弹窗，模拟点击弹窗内表头，
 * 验证「弹窗里的表格」现在能就地重排（以前点表头只重渲主页面，弹窗纹丝不动）。 */
process.env.TZ = 'Asia/Shanghai';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const DIR = path.join(__dirname, '..', 'static') + path.sep;
const HTML = fs.readFileSync(DIR + 'board.html', 'utf8');
const BRIDGE = ['bridge-core.js', 'bridge-ai.js', 'bridge-import.js',
                'bridge-projects.js', 'bridge-ui.js']
  .map((name) => fs.readFileSync(DIR + name, 'utf8')).join('\n');

function boardScript() {
  const first = HTML.indexOf('<script>');
  const firstEnd = HTML.indexOf('</script>', first);
  const second = HTML.indexOf('<script>', firstEnd);
  const secondEnd = HTML.indexOf('</script>', second);
  return HTML.slice(second + '<script>'.length, secondEnd).replace(/\nboot\(\);\s*$/, '\n');
}

/* 简易选择器匹配，够 closest 用 */
function matches(node, sel) {
  if (sel[0] === '#') return node.id === sel.slice(1);
  if (sel[0] === '.') return String(node.className || '').split(/\s+/).includes(sel.slice(1));
  const m = /^(\w+)\[([\w-]+)\]$/.exec(sel);                 // th[data-k]（dataset 键不带 data- 前缀）
  const attr = m && m[2].replace(/^data-/, '');
  return !!m && node.tagName === m[1].toUpperCase() && !!(node.dataset && attr in node.dataset);
}

function makeNode(tag, reg) {
  const node = {
    tagName: String(tag || 'div').toUpperCase(), style: { cssText: '' }, dataset: {},
    children: [], className: '', value: '', readOnly: false, title: '', nodeType: 1,
    get childNodes() { return this.children; },
    get firstChild() { return this.children[0] || null; },
    get parentNode() { return this._parent || null; },
    set parentNode(p) { this._parent = p; },
    get textContent() { return this._text != null ? this._text : this.children.map((c) => c.textContent).join(''); },
    set textContent(v) { this._text = String(v); this.children = []; },
    get outerHTML() { return this.innerHTML || ''; },
    set outerHTML(html) {                                    /* 监听器用它替换整张表 */
      const p = this.parentNode;
      if (!p) return;
      const stub = makeNode('div', null);
      stub.innerHTML = String(html);
      p.children = p.children.map((x) => (x === this ? stub : x));
    },
    closest(sel) {
      for (let n = this; n; n = n.parentNode) if (n.nodeType === 1 && matches(n, sel)) return n;
      return null;
    },
    innerHTML: '',
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    insertBefore(c) { c.parentNode = this; this.children.unshift(c); return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; },
    replaceChild(n, o) { n.parentNode = this; this.children = this.children.map((x) => (x === o ? n : x)); return o; },
    remove() {}, focus() {}, setAttribute() {}, addEventListener() {},
    querySelector() { return null; }, querySelectorAll() { return []; },
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
  };
  Object.defineProperty(node, 'id', {
    get() { return this._id || ''; },
    set(v) { this._id = v; if (reg) reg[v] = this; },
  });
  return node;
}

function build(data, bridgeData, asOf) {
  const reg = {};
  const listeners = {};
  const mem = {};
  const head = makeNode('head', reg);
  const body = makeNode('body', reg);
  const auto = (id) => { const n = makeNode('div', reg); n.id = id; return body.appendChild(n); };
  const sandbox = {
    console, setTimeout, clearTimeout, Intl, Promise,
    fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve({}) }),
    localStorage: {
      getItem: (k) => (k in mem ? mem[k] : null),
      setItem: (k, v) => { mem[k] = String(v); },
      removeItem: (k) => { delete mem[k]; },
      get length() { return Object.keys(mem).length; },
      key: (i) => Object.keys(mem)[i] ?? null,
    },
    document: {
      getElementById: (id) => reg[id] || auto(id),
      querySelector: (s) => (/^#[\w-]+$/.test(String(s)) ? (reg[s.slice(1)] || auto(s.slice(1))) : null),
      querySelectorAll: () => [],
      createElement: (t) => makeNode(t, reg),
      createTextNode: (t) => { const n = makeNode('#text', null); n.textContent = t; return n; },
      addEventListener(e, fn) { (listeners[e] = listeners[e] || []).push(fn); },
      head, body,
    },
    __fire(e, ev) { (listeners[e] || []).forEach((fn) => fn(ev || {})); },
  };
  sandbox.window = sandbox;
  sandbox.window.__BRIDGE__ = bridgeData;
  vm.createContext(sandbox);
  vm.runInContext(BRIDGE, sandbox, { filename: 'bridge-*.js' });
  sandbox.window.__DATA__ = data;
  vm.runInContext(boardScript(), sandbox, { filename: 'board.html' });
  sandbox.S.asOf = asOf;
  sandbox.S.role = '项目管理员(PMO)';
  sandbox.render = () => {};
  sandbox.__fire('DOMContentLoaded');
  return sandbox;
}

const META = { asOf: '2026-08', generated: '', issueCats: [], subtypes: { 制剂: [], 原料药: [] }, directors: {} };
const BRIDGE_DATA = {
  bootstrap: { role: '项目管理员(PMO)', displayName: '罗洪浪', scope: 'all', dept: '', person: '',
    flags: { viewAll: true, edit: true, direct: true } },
  rowKeys: { projects: [], goals: [], issues: [], risks: [] },
  rowVersions: { projects: [], goals: [], issues: [], risks: [] },
  edits: { projects: {}, goals: {}, issues: {}, risks: {} },
  state: {}, log: [], directives: [], defaultMonth: '2026-08',
};

const G = [
  { code: 'AA-1', name: '甲项目', dept: '一室', owner: '张', goal: '目标甲', planLast: '2026-05-01', planFirst: '2026-05-01', fin: '2026-05-10', ontime: '逾期', inKpi: '是' },
  { code: 'BB-2', name: '乙项目', dept: '二室', owner: '李', goal: '目标乙', planLast: '2026-06-30', planFirst: '2026-06-30', fin: '2026-09-13', ontime: '逾期', inKpi: '是' },
  { code: 'CC-3', name: '丙项目', dept: '三室', owner: '王', goal: '目标丙', planLast: '2026-06-30', planFirst: '2026-06-30', fin: '', ontime: '', inKpi: '是' },
];

const data = {
  meta: META, projects: [{ code: 'AA-1', name: '甲项目', dept: '一室', owner: '张', big: '原料药', team: [] }],
  goals: G, achieve: [], tasks: [], cost: [], depts: [], people: [], issues: [], risks: [],
  nodes: [], directives: [], monthly: [],
};

const box = build(data, JSON.parse(JSON.stringify(BRIDGE_DATA)), '2026-08');
box.drillGoals('测试钻取', G.map((g) => ({ ...g })));

/* 弹窗刚打开时的表格（真实 DOM 里在 #modal 内；这里自造同样的树来喂给点击监听器） */
const key = Object.keys(box.TBLREG).filter((k) => /^drill_/.test(k)).pop();
const codesOf = (html) => (html.match(/AA-1|BB-2|CC-3/g) || []).filter((c, i, a) => a.indexOf(c) === i).join(' ');
const order = () => codesOf(((modalBox.children[modalBox.children.length - 1] || {}).innerHTML) || '');

const modalBox = makeNode('div', null); modalBox.id = 'modal';
const clickTh = (k) => {
  const tw = makeNode('div', null); tw.className = 'tw';
  const th = makeNode('th', null); th.tagName = 'TH'; th.dataset.t = key; th.dataset.k = k;
  tw.appendChild(th); modalBox.appendChild(tw);
  box.__fire('click', { target: th });                      /* outerHTML 替换会把新表格写进 modalBox.children */
};

console.log('弹窗表格 key =', key, '| 表内行数 =', box.TBLREG[key].rows.length);
console.log('打开时的初始顺序（按达成情况升序） →', codesOf(box.document.getElementById('modal').innerHTML));
clickTh('fin');
console.log('点「实际完成」(降序)   →', order());
clickTh('fin');
console.log('再点一次 (升序)        →', order());
clickTh('st');
console.log('点「达成情况」(按期>滞后完成>滞后) →', order());
