/* 显示层探针 v2：按服务端 render_board() 的真实顺序装配整页
 *   __BRIDGE__ → bridge-*.js → __DATA__ + 看板脚本 → DOMContentLoaded
 * 然后调看板自己的列渲染函数，看「库里已确认写入的值」被渲染成什么。 */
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

/* 够用的假 DOM：桥接层 DOMContentLoaded 里那一串要能跑完，否则装不上覆盖。 */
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
  /* 未知 id 自动建并挂到 body 上——board.html 顶层就 $('#mask').addEventListener，
     返回 null 会炸；不挂 parentNode 的话 lockRoleSelector 的 replaceChild 会炸。 */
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
      /* board.html 的 $ = querySelector，顶层就是 $('#mask')——只支持 #id，其余返回 null。 */
      querySelector: (s) => (/^#[\w-]+$/.test(String(s)) ? (reg[s.slice(1)] || auto(s.slice(1))) : null),
      querySelectorAll: () => [],
      createElement: (t) => makeNode(t, reg),
      createTextNode: (t) => { const n = makeNode('#text', null); n.textContent = t; return n; },
      addEventListener(e, fn) { (listeners[e] = listeners[e] || []).push(fn); },
      head, body,
    },
    __fire(e) { (listeners[e] || []).forEach((fn) => fn()); },
  };
  sandbox.window = sandbox;
  sandbox.window.__BRIDGE__ = bridgeData;
  vm.createContext(sandbox);
  vm.runInContext(BRIDGE, sandbox, { filename: 'bridge-*.js' });   // 1. 桥接层先跑
  sandbox.window.__DATA__ = data;
  vm.runInContext(boardScript(), sandbox, { filename: 'board.html' });  // 2. 看板脚本
  sandbox.S.asOf = asOf;
  sandbox.S.role = '项目管理员(PMO)';
  sandbox.render = () => {};
  sandbox.__fire('DOMContentLoaded');                            // 3. 桥接层装覆盖
  return sandbox;
}

const text = (h) => String(h).replace(/<[^>]*>/g, '').trim();

const META = { asOf: '2026-08', generated: '', issueCats: [], subtypes: { 制剂: [], 原料药: [] }, directors: {} };
const BRIDGE_DATA = {
  bootstrap: { role: '项目管理员(PMO)', displayName: '罗洪浪', scope: 'all', dept: '', person: '',
    flags: { viewAll: true, edit: true, direct: true } },
  rowKeys: { projects: [], goals: [], issues: [], risks: [] },
  rowVersions: { projects: [], goals: [], issues: [], risks: [] },
  edits: { projects: {}, goals: {}, issues: {}, risks: {} },
  state: {}, log: [], directives: [], defaultMonth: '2026-08',
};

const BASE = { code: 'HY-2003-A', name: '去氧胆酸', dept: '化学研究四室', owner: '张峰', big: '原料药',
  srcGoal: '完成PV', goal: '完成工艺验证(原料药)', inKpi: '是',
  planFirst: '2026-06-30', planLast: '2026-06-30', group: '工艺验证' };

function cells(patch) {
  const goal = Object.assign({}, BASE, patch);
  const data = { meta: META, projects: [{ code: 'HY-2003-A', name: '去氧胆酸', dept: '化学研究四室', owner: '张峰', big: '原料药', team: [] }],
    goals: [goal], achieve: [], tasks: [], cost: [], depts: [], people: [], issues: [], risks: [], nodes: [], directives: [], monthly: [] };
  const box = build(data, JSON.parse(JSON.stringify(BRIDGE_DATA)), '2026-08');
  const cols = box.goalCols();
  const col = (k) => cols.filter((c) => c.k === k)[0];
  const g = box.D.goals[0];
  return { 实际完成: text(col('fin').r(g)), 达成情况: text(col('st').r(g)) };
}

console.log('整页装配（bridge.js + board.html），截止月 2026-08，今天 2026-09-18\n');
console.log('库里已确认写入的值'.padEnd(44) + '页面「实际完成」  页面「达成情况」');
console.log('-'.repeat(84));
[
  ['用户的操作：实际完成 2026-09-13 / 状态 滞后完成', { fin: '2026-09-13', ontime: '逾期', status: '滞后完成' }],
  ['MI283 同类：实际完成 2026-09-30',              { fin: '2026-09-30', ontime: '逾期', status: '滞后' }],
  ['FD242-A 同类：实际完成 2026-09-10',            { fin: '2026-09-10', ontime: '逾期', status: '已完成' }],
  ['8 月中完成 2026-08-20（原来就正常）',           { fin: '2026-08-20', ontime: '逾期', status: '滞后完成' }],
  ['完成日 = 截止月最后一天 2026-08-31',            { fin: '2026-08-31', ontime: '按期', status: '已完成' }],
  ['没填完成日',                                   { fin: '', ontime: '', status: '进行中' }],
].forEach(([label, patch]) => {
  const r = cells(patch);
  console.log(label.padEnd(42) + '  ' + String(r.实际完成).padEnd(16) + r.达成情况);
});

console.log('\n计划完成日落在截止月最后一天、未完成（AB300 / OZ278）：');
console.log('  planLast=2026-08-31 → 达成情况 =', cells({ planLast: '2026-08-31', planFirst: '2026-08-31', fin: '' }).达成情况);
console.log('  planLast=2026-09-30 → 达成情况 =', cells({ planLast: '2026-09-30', planFirst: '2026-09-30', fin: '' }).达成情况, '（下月计划，仍是进行中）');
