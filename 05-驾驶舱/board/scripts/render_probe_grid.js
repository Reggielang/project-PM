/* 底单详情页探针：整页装配（真 board.html + 全部 bridge 文件），打开一张底单的网格，
 * 看它真的渲染成什么、改一格真的往服务端发什么。
 *
 * 和 tests/bridge.test.js 的区别：那边的 IMPMAP / tbl / pgData 是桩，这里是看板自己的。
 * 抓的就是桩抓不到的那类问题——列名对不上、数据中心的 HTML 结构变了导致接不进去。
 *
 * 运行：node scripts/render_probe_grid.js（在 board 目录下）
 */
process.env.TZ = 'Asia/Shanghai';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { execSync } = require('child_process');

/* 字段规则从服务端那份表里取，不在这儿抄一份——抄的那份不会跟着改，
   探针就会一直报「通过」。顺带也验了两边的字段名对得上。 */
const FIELD_RULES = JSON.parse(execSync(
  'python -c "import sys,json;sys.path.insert(0,\'.\');from data.datasets import FIELD_RULES;print(json.dumps(FIELD_RULES))"',
  { cwd: path.join(__dirname, '..'), encoding: 'utf8' }));

const DIR = path.join(__dirname, '..', 'static') + path.sep;
const HTML = fs.readFileSync(DIR + 'board.html', 'utf8');
const BRIDGE_FILES = ['bridge-core.js', 'bridge-ai.js', 'bridge-import.js',
                      'bridge-projects.js', 'bridge-ui.js', 'bridge-log.js', 'bridge-grid.js'];
const BRIDGE = BRIDGE_FILES.map((name) => fs.readFileSync(DIR + name, 'utf8')).join('\n');

function boardScript() {
  const first = HTML.indexOf('<script>');
  const firstEnd = HTML.indexOf('</script>', first);
  const second = HTML.indexOf('<script>', firstEnd);
  const secondEnd = HTML.indexOf('</script>', second);
  return HTML.slice(second + '<script>'.length, secondEnd).replace(/\nboot\(\);\s*$/, '\n');
}

function makeNode(tag, reg) {
  const node = {
    tagName: String(tag || 'div').toUpperCase(), style: { cssText: '' }, dataset: {},
    children: [], className: '', value: '', title: '', nodeType: 1, innerHTML: '',
    get childNodes() { return this.children; },
    get firstChild() { return this.children[0] || null; },
    get parentNode() { return this._parent || null; },
    set parentNode(p) { this._parent = p; },
    get textContent() { return this._text != null ? this._text : ''; },
    set textContent(v) { this._text = String(v); this.children = []; },
    get outerHTML() { return this.innerHTML || ''; },
    set outerHTML(html) { this.innerHTML = String(html); },
    closest() { return null; },
    appendChild(c) { c.parentNode = this; this.children.push(c); return c; },
    insertBefore(c) { c.parentNode = this; this.children.unshift(c); return c; },
    replaceChild(n, o) { n.parentNode = this; this.children = this.children.map((x) => (x === o ? n : x)); return o; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; },
    remove() {}, focus() {}, setSelectionRange() {}, setAttribute() {}, addEventListener() {},
    querySelector() { return null; }, querySelectorAll() { return []; },
    classList: { add() {}, remove() {}, contains() { return false; }, toggle() {} },
  };
  Object.defineProperty(node, 'id', {
    get() { return this._id || ''; },
    set(v) { this._id = v; if (reg) reg[v] = this; },
  });
  return node;
}

const posted = [];

function build(data, bridgeData) {
  const reg = {};
  const listeners = {};
  const mem = {};
  const head = makeNode('head', reg);
  const body = makeNode('body', reg);
  const auto = (id) => { const n = makeNode('div', reg); n.id = id; return body.appendChild(n); };
  const sandbox = {
    console, setTimeout, clearTimeout, Intl, Promise,
    fetch: (url, options) => {
      posted.push({ url, method: (options && options.method) || 'GET',
                    body: options && options.body ? JSON.parse(options.body) : null });
      return Promise.resolve({ ok: true, json: () => Promise.resolve({ fileId: 1, rowKey: 'new-x' }) });
    },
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
    addEventListener() {},
    scrollTo() {},
    location: { href: '' },
    __fire(e, ev) { (listeners[e] || []).forEach((fn) => fn(ev || {})); },
  };
  sandbox.window = sandbox;
  sandbox.window.__BRIDGE__ = bridgeData;
  vm.createContext(sandbox);
  vm.runInContext(BRIDGE, sandbox, { filename: 'bridge-*.js' });
  sandbox.window.__DATA__ = data;
  vm.runInContext(boardScript(), sandbox, { filename: 'board.html' });
  sandbox.modal = (title, html) => { sandbox.__lastModal = html; };
  sandbox.S.asOf = '2026-08';
  sandbox.S.role = '项目管理员(PMO)';
  sandbox.render = () => {};
  sandbox.__fire('DOMContentLoaded');
  return sandbox;
}

const META = { asOf: '2026-08', generated: '', issueCats: [], subtypes: { 制剂: [], 原料药: [] },
               directors: {}, yearBudget: 100, namedBudget: 60, otherBudget: 40,
               spendAll: 10, spendProj: 10, nonProj: 0 };

const data = {
  meta: META,
  projects: [
    { code: 'AA-1', name: '甲项目', dept: '化学研究一室', owner: '张', big: '原料药', team: ['张'], teamN: 1 },
    { code: 'BB-2', name: '乙项目', dept: '化学研究二室', owner: '李', big: '制剂', team: ['李'], teamN: 1 },
  ],
  goals: [], achieve: [], tasks: [], cost: [],
  depts: [
    { dept: '化学研究三室', director: '丙', n: 30, inEff: true },
    { dept: '化学研究一室', director: '甲', n: 10, inEff: true },
    { dept: '化学研究二室', director: '乙', n: 20, inEff: true },
  ],
  people: [{ no: '1', name: '张', dept: '化学研究一室', pos: '研究员' }],
  issues: [
    { cat: '项目相关', prio: '高', code: 'AA-1', desc: '甲问题', respDept: '化学研究一室',
      resp: '张', raiseYm: '2026-08', targetYm: '2026-09', prog: 30, status: '进行中', detail: '' },
  ],
  risks: [], nodes: [], directives: [],
  monthly: [{ code: 'AA-1', ym: '2026-08', amt: 3.5 }, { code: 'BB-2', ym: '2026-08', amt: 1.25 }],
};

const BRIDGE_DATA = {
  bootstrap: { role: '项目管理员(PMO)', displayName: '罗洪浪', scope: 'all', dept: '', person: '',
               flags: { viewAll: true, edit: true, direct: true, projectAdmin: true } },
  rowKeys: {
    projects: ['AA-1', 'BB-2'], goals: [], issues: ['#0'], risks: [], tasks: [],
    monthly: ['AA-1|2026-08', 'BB-2|2026-08'],
    people: ['#0'],
    depts: ['d-三室', 'd-一室', 'd-二室'],
  },
  rowVersions: {
    projects: [1, 1], goals: [], issues: [1], risks: [], tasks: [],
    monthly: [4, 5], people: [1], depts: [7, 8, 9],
  },
  createFields: { projects: ['code', 'name', 'big', 'dept', 'owner', 'stage'] },
  requiredFields: { projects: ['code', 'name', 'dept', 'owner'] },
  cascadeDeleteDatasets: ['projects'],
  editableFields: {
    depts: ['director', 'n'],
    monthly: ['amt'],
    people: ['dept', 'name', 'no', 'pos'],
    projects: ['name', 'dept', 'owner', 'totB', 'stage', 'big', 'src', 'mkt', 'tech'],
    issues: ['cat', 'prio', 'code', 'desc', 'respDept', 'resp', 'raiseYm', 'targetYm',
             'prog', 'status', 'detail'],
  },
  deletableDatasets: ['issues', 'risks'],
  fieldRules: FIELD_RULES,
  edits: {}, state: {}, log: [], directives: [], defaultMonth: '2026-08',
  datasetTokens: {},
};

const box = build(data, JSON.parse(JSON.stringify(BRIDGE_DATA)));

function line(label, value) { console.log(label.padEnd(30, ' ') + value); }

console.log('=== 1. 数据中心：底单名是不是可点 ===');
const center = box.pgData();
const links = (center.match(/class="glink"[^>]*>([^<]+)</g) || [])
  .map((s) => /">([^<]+)</.exec(s)[1]);
line('渲染成链接的底单', links.join('、') || '（一个都没有）');
line('标了「只读」的底单', (center.match(/([^>]+)<\/a> <span class="sm muted">（只读）/g) || []).length + ' 张');
line('还有「下载模板」列吗', center.indexOf('下载模板') >= 0 ? '有（不该）' : '没有 ✔');
line('还有「数据导入」区块吗', center.indexOf('数据导入') >= 0 ? '有（不该）' : '没有 ✔');
line('还有「数据导出」区块吗', center.indexOf('数据导出') >= 0 ? '有（不该）' : '没有 ✔');
line('空的两栏容器收掉了吗', center.indexOf('class="grid2"') >= 0 ? '没收（不该）' : '收了 ✔');
line('还有旧的「项目主数据管理」吗', center.indexOf('项目主数据管理') >= 0 ? '有（不该）' : '没有 ✔');
line('数据中心还剩什么', (center.match(/<h3>([^<]+)/g) || []).map((s) => s.slice(4)).join('、'));
const expBtn = box.document.getElementById('btnExp');
line('页头月报按钮', String(expBtn.textContent || '（没改）'));
line('悬停说明', String(expBtn.title || '（没挂上）').slice(0, 40) + '…');

console.log('\n=== 1b. 项目主数据网格：新增与删除的入口 ===');
box.fire(/fire\('(r\d+)'\)/.exec(
  box.tbl('ds', [{ k: 'n', t: '底单' }], [{ n: '项目主数据底单' }]))[1]);
const projGrid = box.pgData();
line('新增入口', projGrid.indexOf('+ 新增项目') >= 0 ? '+ 新增项目 ✔' : '（没有）');
line('删除按钮', (projGrid.match(/>删除<\/button>/g) || []).length + ' 个（每行一个）');
line('删除按钮是红底吗', /class="btn gdel"/.test(projGrid) ? '是 ✔' : '不是');
line('操作列表头', /<th class="gidx">操作<\/th>/.test(projGrid) ? '有 ✔' : '（空的）');
line('项目主数据有导入吗', projGrid.indexOf('⬆ 导入 CSV') >= 0 ? '有（不该）' : '没有 ✔');

console.log('\n=== 1c. 长值列与冻结列 ===');
const tag = (field) => (/<(input|select|textarea)[^>]*data-gk="([^"]+)"/g,
  (new RegExp('<(input|select|textarea)[^>]*data-gk="' + field + '"').exec(projGrid) || [])[1] || '（没有这一列）');
line('项目阶段（多选组合值）', tag('stage'));
line('工艺人员（顿号分隔名单）', tag('tech'));
line('项目名称（普通文本）', tag('name'));
line('牵头科室（下拉）', tag('dept'));
const css = box.document.head.children
  .filter((n) => n.tagName === 'STYLE').map((n) => String(n.textContent || '')).join('\n');
line('前两列冻结了吗', /th:nth-child\(1\)[^{]*\{position:sticky;left:0/.test(css)
  && /th:nth-child\(2\)[^{]*\{position:sticky;left:48px/.test(css) ? '冻了 ✔（行号 + 第一个数据列）' : '没冻');
line('冻结列有底色吗', /tbody td:nth-child\(1\)[^{]*\{background:#fff/.test(css)
  ? '有 ✔（否则别的列会从底下穿过去）' : '没有');
line('长值框聚焦会撑开吗', /textarea:focus\{height:76px/.test(css) ? '撑到三行 ✔' : '不撑开');
line('第一行第一个数据列是什么', (/<td class="gro"[^>]*>([^<]*)</.exec(projGrid) || [])[1] || '(空)');

console.log('\n=== 2. 排序之后行的身份 ===');
line('D.depts 的顺序', box.D.depts.map((r) => r.dept).join(' → '));
line('各行带着的 row_key', box.D.depts.map((r) => r.__rk).join(' → '));

console.log('\n=== 3. 打开「科室编制底单」网格 ===');
const hit = /fire\('(r\d+)'\)/.exec(
  box.tbl('ds', [{ k: 'n', t: '底单' }], [{ n: '科室编制底单' }]));
box.fire(hit[1]);
const grid = box.pgData();
line('表头列', (grid.match(/<th[^>]*>([^<]+)</g) || []).map((s) => /">?([^<>]+)</.exec(s)[1]).join(' | '));
line('可编辑的格子', (grid.match(/data-gk="(\w+)"/g) || [])
  .filter((v, i, a) => a.indexOf(v) === i).join(' '));
line('只读列（灰底）', (grid.match(/<td class="gro"[^>]*>([^<]*)</g) || []).length + ' 格');
line('行数', (grid.match(/data-grk="/g) || []).length / 2 + ' 行 × 2 个可改列');

console.log('\n=== 4. 改一格：先攒着，不写库 ===');
posted.length = 0;
const changeCell = (target, field, value) => box.__fire('change', { target: {
  dataset: { gd: 'depts', grk: target, gk: field }, value: value,
  classList: { add() {}, remove() {}, toggle() {} },
} });
changeCell('d-一室', 'n', '11');
line('改完立刻发请求了吗', posted.filter((c) => c.url === '/api/edits').length + ' 个（应为 0）');
line('内存里这一行动了吗', JSON.stringify(box.D.depts.filter((r) => r.__rk === 'd-一室')[0]));
const dirtyHtml = box.pgData();
line('状态条', (/<span class="gstat[^"]*">([^<]+)</.exec(dirtyHtml) || [])[1]);
line('保存按钮可点吗', /fire\('(r\d+)'\)">保存/.test(dirtyHtml) ? '可点 ✔' : '禁用');

console.log('\n=== 5. 填个非法值：当场标错、按不下保存 ===');
changeCell('d-二室', 'n', '一百个人');
const badHtml = box.pgData();
line('状态条', (/<span class="gstat[^"]*">([^<]+)</.exec(badHtml) || [])[1]);
line('格子上的提示', (/<span class="gwhy">([^<]+)</.exec(badHtml) || [])[1]);
line('保存按钮可点吗', /fire\('(r\d+)'\)">保存/.test(badHtml) ? '可点（不该）' : '禁用 ✔');
changeCell('d-二室', 'n', '20');          // 改回合法值

console.log('\n=== 6. 点保存，看真的发出去什么 ===');
posted.length = 0;
box.fire(/fire\('(r\d+)'\)">保存/.exec(box.pgData())[1]);
setTimeout(() => {
  const edits = posted.filter((c) => c.url === '/api/edits');
  line('请求数', edits.length);
  line('请求体', JSON.stringify(edits[0] && edits[0].body));

  console.log('\n=== 6b. 月度累计支出：导入搬进了它自己的详情页 ===');
  box.fire(/fire\('(r\d+)'\)/.exec(
    box.tbl('ds', [{ k: 'n', t: '底单' }], [{ n: '月度累计支出底单' }]))[1]);
  const monthly = box.pgData();
  line('表头列', (monthly.match(/<th[^>]*>([^<]+)</g) || []).map((s) => /">?([^<>]+)</.exec(s)[1]).join(' | '));
  line('可编辑的格子', (monthly.match(/data-gk="(\w+)"/g) || [])
    .filter((v, i, a) => a.indexOf(v) === i).join(' ') + '（code / ym 是主键，只读）');
  line('导入入口', monthly.indexOf('⬆ 导入 CSV') >= 0 ? '⬆ 导入 CSV ✔' : '（没有）');
  const impBtn = /fire\('(r\d+)'\)">⬆ 导入 CSV/.exec(monthly);
  if (impBtn) {
    box.fire(impBtn[1]);
    const dlg = box.__lastModal || '';
    line('说清要覆盖几行了吗', /替换掉现有的全部 \d+ 行/.test(dlg) ? '说了 ✔' : '没说');
    line('给了下载当前全量吗', dlg.indexOf('先下载当前全量 CSV') >= 0 ? '给了 ✔' : '没给');
    line('底单类型写死了吗', /id="impType" value="月度累计支出底单"/.test(dlg)
      ? '写死 ✔（选不错底单）' : '可选（有选错风险）');
    line('选文件与粘贴两条路', (dlg.indexOf('id="impFile"') >= 0 && dlg.indexOf('id="impText"') >= 0)
      ? '都有 ✔' : '缺一个');
  }

  console.log('\n=== 8. 导出走的是哪条路 ===');
  posted.length = 0;
  const exp = /fire\('(r\d+)'\)\">⬇ 导出 Excel/.exec(monthly);
  box.fire(exp[1]);
  setTimeout(() => {
    line('留档请求', JSON.stringify(posted.map((c) => ({ url: c.url, file: c.body && c.body.filename }))));
    line('随后跳转下载', box.location.href);

    console.log('\n=== 10. 枚举列在页面上长什么样 ===');
    box.fire(/fire\('(r\d+)'\)/.exec(
      box.tbl('ds', [{ k: 'n', t: '底单' }], [{ n: '问题闭环底单' }]))[1]);
    const issues = box.pgData();
    const catCell = /data-gk="cat"[\s\S]*?<\/select>/.exec(issues);
    line('问题类别渲染成', catCell ? '下拉' : '文本框（不该）');
    line('类别选项个数', catCell ? (catCell[0].match(/<option/g) || []).length + ' 个（含空）' : '-');
    line('含「批示事项」吗', catCell && catCell[0].indexOf('批示事项') >= 0 ? '含 ✔（批示转问题靠它）' : '不含');
    const stCell = /data-gk="status"[\s\S]*?<\/select>/.exec(issues);
    line('状态选项', stCell ? (stCell[0].match(/>([^<]+)<\/option>/g) || []).join(' ') : '-');

    box.fire(/fire\('(r\d+)'\)/.exec(
      box.tbl('ds', [{ k: 'n', t: '底单' }], [{ n: '项目主数据底单' }]))[1]);
    const projects = box.pgData();
    const bigCell = /data-gk="big"[\s\S]*?<\/select>/.exec(projects);
    line('项目大类（单选）', bigCell ? '下拉：' + (bigCell[0].match(/>([^<]+)<\/option>/g) || []).join(' ') : '文本框');
    /* 看标签名本身，别用 `data-gk="stage"[\s\S]*?</select>`——那个非贪婪会一路跨到
       后面某一列的 </select>，把文本框也判成下拉。 */
    const stageTag = (/<(input|select)[^>]*data-gk="stage"/.exec(projects) || [])[1];
    line('项目阶段（多选）', stageTag === 'select'
      ? '下拉（给不了任意组合，不该）' : '文本框 ✔（组合值靠校验拆开逐项挡）');
    const stageHint = /<th[^>]*title="([^"]*顿号[^"]*)"/.exec(projects);
    line('阶段列头提示', stageHint ? stageHint[1].slice(0, 60) + '…' : '（没有）');

    /* 藏导入入口是在 pgData() 吐出来的真 HTML 上做裁剪的，结构一变就会裁歪。
       单元测试喂的是手写的 HTML 片段，这一节必须用看板自己的输出验。 */
    console.log('\n=== 9. 没有「编辑/导出」权限时的数据中心 ===');
    const noImport = JSON.parse(JSON.stringify(BRIDGE_DATA));
    noImport.bootstrap.flags.edit = false;
    const box2 = build(JSON.parse(JSON.stringify(data)), noImport);
    box2.S.asOf = '2026-08';
    const page2 = box2.pgData();
    /* 「数据导入 / 数据导出」两节现在对谁都不出现（有没有权限都一样），
       所以这里验的是「没权限的人剩下什么」：能看、能点进底单，但网格里是只读的。 */
    line('底单载入情况还在吗', page2.indexOf('底单载入情况') >= 0 ? '在 ✔' : '被误伤了');
    line('底单名仍然可点吗', (page2.match(/class="glink"/g) || []).length + ' 个链接');
    box2.fire(/fire\('(r\d+)'\)/.exec(
      box2.tbl('ds', [{ k: 'n', t: '底单' }], [{ n: '科室编制底单' }]))[1]);
    const grid2 = box2.pgData();
    line('网格是只读的吗', grid2.indexOf('当前角色只读') >= 0 ? '只读 ✔' : '还能改（不该）');
    line('还有可编辑的格子吗', (grid2.match(/data-gk="/g) || []).length + ' 个（应为 0）');
    line('还有保存条吗', grid2.indexOf('id="gsave"') >= 0 ? '有（不该）' : '没有 ✔');
    line('还有导入/导出按钮吗', (grid2.indexOf('⬆ 导入 CSV') >= 0 || grid2.indexOf('⬇ 导出 Excel') >= 0)
      ? '有（导出按钮在，点了会提示没权限）' : '没有');
  }, 0);
}, 500);
