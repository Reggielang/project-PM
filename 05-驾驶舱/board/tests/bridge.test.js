/* bridge.js 的行为测试：用 vm 模拟浏览器环境，不依赖真实浏览器。
 * 运行：node tests/bridge.test.js（在 board 目录下）
 *
 * 重点是增量 diff —— 算错会让并发编辑互相覆盖，或让编辑静默丢失。
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

/* 桥接层拆成了 5 个文件。core 必须排第一（它建 window.__PMB__），顺序与
   data/board_html.py 的 BRIDGE_SCRIPTS 一致——有用例盯着这两处别漂。 */
const BRIDGE_FILES = ['bridge-core.js', 'bridge-ai.js', 'bridge-import.js',
                      'bridge-projects.js', 'bridge-ui.js',
                      'bridge-log.js', 'bridge-grid.js', 'bridge-it-overview.js', 'bridge-it.js', 'bridge-engineering.js', 'bridge-staff-efficiency.js'];
const BRIDGE = BRIDGE_FILES
  .map((name) => fs.readFileSync(path.join(__dirname, '..', 'static', name), 'utf8'))
  .join(String.fromCharCode(10));
const BOARD_HTML = fs.readFileSync(path.join(__dirname, '..', 'static', 'board.html'), 'utf8');

/* 从 board.html 里原样抠出一个顶层函数的源码，好让测试跑真货而不是手写桩。
   桥接层是拿包装 window.* 的方式改看板行为的，两边对不上不会报错——只会静默失效。

   什么时候用它：桩是在**冒充看板的实现**（手抄一份 parseCSV / esc / num）。这种桩会
   跟着看板改动腐烂，而测试永远绿。2026-09-18 踩过两次：tbl() 加了 data-tbl 属性，桥接层
   的字符串替换失效两天没人知道；手抄的 parseCSV 不认引号，带逗号的问题描述在测试里
   一直是「拆得好好的」。
   什么时候不用：桩是**夹具或间谍**（visProjects 返回指定可见集、toast 收集消息、
   render 什么都不做）。那是测试替身，本来就不该等于真货，换了只会把用例写死。 */
function boardFn(name) {
  const at = BOARD_HTML.indexOf('\nfunction ' + name + '(');
  if (at < 0) throw new Error('board.html 里没有顶层函数 ' + name + '()，接口已经变了');
  const open = BOARD_HTML.indexOf('{', at);
  let depth = 0;
  let end = -1;
  for (let i = open; i < BOARD_HTML.length; i++) {
    if (BOARD_HTML[i] === '{') depth += 1;
    else if (BOARD_HTML[i] === '}' && (depth -= 1) === 0) { end = i + 1; break; }
  }
  if (end < 0) throw new Error('找不到 ' + name + '() 的结尾');
  const src = BOARD_HTML.slice(at + 1, end);
  /* 数花括号不认字符串和正则里的括号，抠多抠少都可能。所以抠完先自检：
     编译一次，且里面不能混进第二个顶层函数。宁可在这儿炸，也别把截了一半的
     源码塞进沙箱——那会变成又一个「测试绿着、真货早就不是这样」的洞。 */
  new vm.Script(src, { filename: 'board.html:' + name });
  if (src.indexOf('\nfunction ') >= 0) throw new Error(name + '() 抠过头了，带出了后面的函数');
  return src;
}

/* 把 board.html 的某个纯函数取成可直接调用的值，给不需要整个沙箱的地方用。 */
function evalBoardFn(name) {
  const box = vm.createContext({});
  vm.runInContext(boardFn(name) + '\n' + name + ';', box);
  return vm.runInContext(name, box);
}

/* 桥接层用 createElement('style') + head.appendChild 注入样式，取回它注入了什么。 */
function issueStyle(env) {
  return env.sandbox.document.head.children
    .filter((n) => n.tagName === 'STYLE')
    .map((n) => String(n.textContent || ''))
    .join('\n');
}

let passed = 0;
let failed = 0;

/* 先收集再串行跑，好让 AI 那几条 await 异步返回。 */
const TESTS = [];
function test(name, fn) { TESTS.push({ name, fn }); }

const tick = () => new Promise((resolve) => setImmediate(resolve));

/* 够用的假 DOM 节点：桥接层的对话抽屉是自己 createElement 拼出来的，
   要测它就得让这些节点能挂 id、能加 class、能读回文字。不追求完整实现。 */
function makeNode(tag, registry) {
  const node = {
    tagName: String(tag || 'div').toUpperCase(),
    style: {},
    dataset: {},
    children: [],
    className: '',
    scrollTop: 0,
    scrollHeight: 0,
    get firstChild() { return this.children[0] || null; },
    get textContent() {
      return this._text != null ? this._text : this.children.map((c) => c.textContent).join('');
    },
    set textContent(value) { this._text = String(value); this.children = []; },
    appendChild(child) { this.children.push(child); return child; },
    removeChild(child) { this.children = this.children.filter((c) => c !== child); return child; },
    setAttribute() {},
    focus() {},
    classList: {
      add(name) { if (!node.className.split(' ').includes(name)) node.className = (node.className + ' ' + name).trim(); },
      remove(name) { node.className = node.className.split(' ').filter((c) => c && c !== name).join(' '); },
      contains(name) { return node.className.split(' ').includes(name); },
      toggle(name, on) { if (on) this.add(name); else this.remove(name); },
    },
  };
  Object.defineProperty(node, 'id', {
    get() { return this._id || ''; },
    set(value) { this._id = value; if (registry) registry[value] = this; },
  });
  return node;
}

/* 把节点树里所有文字拼起来，用来断言抽屉里显示了什么。 */
function nodeText(node) {
  return node ? String(node.textContent || '') : '';
}

function makeEnv(bridgeData, presetStorage, ai) {
  const calls = [];
  const made = {};
  const storage = (() => {
    const data = Object.assign({}, presetStorage || {});
    return {
      get length() { return Object.keys(data).length; },
      key(i) { return Object.keys(data)[i] ?? null; },
      getItem(k) { return Object.prototype.hasOwnProperty.call(data, k) ? data[k] : null; },
      setItem(k, v) { data[k] = String(v); },
      removeItem(k) { delete data[k]; },
      _data: data,
    };
  })();
  const listeners = {};
  const elements = {};
  /* 假定时器：记下来但不自己跑，用例调 __runTimers() 才推进。
     用真 setTimeout 的话，防抖窗口里的提交要靠 sleep 去等，用例会变得又慢又飘。 */
  const timers = new Map();
  let timerSeq = 0;
  const sandbox = {
    console,
    JSON,
    Number,
    Object,
    localStorage: storage,
    __calls: calls,
    __elements: elements,
    __fire(event) { (listeners[event] || []).forEach((fn) => fn()); },
    /* 带事件对象的派发：委托监听器要从 e.target 上取 dataset 才知道改的是哪一格。 */
    __fireWith(event, payload) { (listeners[event] || []).forEach((fn) => fn(payload)); },
    /* window 级监听（beforeunload）。document 的那份在下面，共用 listeners，
       靠事件名区分，__fire 两边都能触发。 */
    addEventListener(event, fn) { (listeners[event] = listeners[event] || []).push(fn); },
    setTimeout(fn) { timers.set((timerSeq += 1), fn); return timerSeq; },
    clearTimeout(id) { timers.delete(id); },
    __runTimers() {
      const pending = Array.from(timers.values());
      timers.clear();
      pending.forEach((fn) => fn());
    },
    fetch(url, options) {
      const body = options && options.body ? JSON.parse(options.body) : null;
      /* credentials 也记下来：写接口不带 cookie，服务端认不出是谁，退登录尤其明显。 */
      calls.push({ url, method: (options && options.method) || 'GET', body,
                   credentials: options && options.credentials });
      if (String(url).indexOf('/api/ai/analysis') === 0) {
        /* 只读缓存的接口：默认「这一页还没人分析过」，用例要测命中就给 ai.stored。 */
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve(
            ai && ai.stored ? { content: ai.stored, at: ai.storedAt || null } : { content: null, at: null }),
        });
      }
      if (url === '/api/ai/analyze') {
        if (ai && ai.fail) {
          return Promise.resolve({
            ok: false,
            status: 502,
            json: () => Promise.resolve({ detail: ai.fail }),
          });
        }
        return Promise.resolve({
          ok: true,
          status: 200,
          json: () => Promise.resolve({ content: (ai && ai.content) || 'AI 结论', at: ai && ai.at }),
        });
      }
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve({ rowKey: 'new-generated', rows: (body && body.rows && body.rows.length) || 0 }),
      });
    },
    document: {
      documentElement: { style: {} },
      addEventListener(event, fn) { (listeners[event] = listeners[event] || []).push(fn); },
      /* 桥接层自己建的节点（对话抽屉）挂 id 后也要能查到，否则测不到抽屉的行为。 */
      getElementById(id) { return elements[id] || made[id] || null; },
      createElement(tag) { return makeNode(tag, made); },
      createTextNode(text) { const n = makeNode('#text', null); n.textContent = text; return n; },
      head: makeNode('head', made),
      body: makeNode('body', made),
      /* 真浏览器上有；桥接层按 '#nav .nv' 批量切页签激活态要用它。
         这个假 DOM 不建索引，给空列表就够——用例断的是 NAV 数组，不是 class。 */
      querySelectorAll() { return []; },
      querySelector() { return null; },
    },
  };
  sandbox.window = sandbox;
  sandbox.window.__BRIDGE__ = bridgeData;
  const context = vm.createContext(sandbox);
  vm.runInContext(BRIDGE, context);
  return { context, storage, calls, sandbox, made };
}

const BASE = {
  bootstrap: {
    role: '科室主任',
    displayName: '管静',
    scope: 'dept',
    dept: '化学研究一室',
    person: null,
    flags: { viewAll: false, edit: true, direct: false },
  },
  rowKeys: {
    projects: ['P1', 'P2'],
    goals: ['P1|获得批件'],
    issues: ['#0', '#7', 'new-abc'],
    risks: [],
  },
  /* 与 rowKeys 同序的行版本号，提交编辑时要原样带回服务端。 */
  rowVersions: {
    projects: [3, 1],
    goals: [1],
    issues: [1, 5, 1],
    risks: [],
  },
  edits: {
    projects: { P1: { name: '改过的名字' } },
    goals: {},
    issues: { '#7': { prog: 60 } },
    risks: {},
  },
  state: { page: 'cost', asOf: '2026-05', f: { x: 1 } },
  log: [{ act: '登录' }],
  directives: [{ txt: '批示一' }],
  ai: { url: 'http://ai' },
};

function clone(value) { return JSON.parse(JSON.stringify(value)); }

test('IT工程：次月按记录月份推算，跨年不依赖当前日期', () => {
  const env = makeEnv(clone(BASE));
  const next = env.sandbox.__PMB__.itNextMonth;
  assert.strictEqual(next('2026-09'), '2026-10');
  assert.strictEqual(next('2026-12'), '2027-01');
  assert.strictEqual(next(''), '');
});

for (const role of ['IT部', 'Admin']) test('IT工程：给' + role + '注册入口和完整底单映射', () => {
  const data = clone(BASE);
  data.bootstrap.configuredRole = role;
  data.bootstrap.allowedPages = ['it', 'data'];
  data.allowedDatasets = ['it_projects'];
  const env = makeEnv(data), s = env.sandbox;
  assert.strictEqual(JSON.parse(env.storage.getItem('pmc_state_v4')).page, 'overview');
  assert.strictEqual(s.__PMB__.targetPage, 'it');
  s.NAV = [{k: 'data', t: '数据中心'}];
  s.IMPMAP = {};
  s.pgData = () => '';
  s.render = () => '';
  s.__PMB__.init.initIT();
  assert.strictEqual(s.NAV[0].k, 'it');
  const mapping = s.IMPMAP['IT工程底单'].m;
  assert.strictEqual(Object.keys(mapping).length, 17);
  assert.strictEqual(mapping['序号'], 'sourceNo');
  assert.strictEqual(mapping['项目状态'], 'projectStatus');
  assert.strictEqual(mapping['整体进度(%)'], 'progressPct');
  assert.strictEqual(mapping['汇报月份'], 'reportYm');
  assert.strictEqual(mapping['记录标识'], 'id');
  assert.strictEqual(typeof s.csvTemplate, 'function', '标准模板下载应在进入页面时注册');
});

test('IT工程：非IT配置含it也不能注册入口', () => {
  const data = clone(BASE);
  data.bootstrap.configuredRole = 'PMO';
  data.bootstrap.allowedPages = ['it', 'data'];
  const env = makeEnv(data), s = env.sandbox;
  s.NAV = [{k: 'data'}]; s.IMPMAP = {};
  s.__PMB__.init.initIT();
  assert.strictEqual(s.NAV.length, 1);
  assert.strictEqual(s.IMPMAP['IT工程底单'], undefined);
});

for (const role of ['IT部', 'Admin']) for (const pg of ['it', 'IT工程', 'data']) {
  test('IT工程：' + role + '从' + pg + '保存日志明细，历史和问题日志保持原样', () => {
    const data = clone(BASE);
    data.bootstrap.configuredRole = role;
    const existing = {pg: 'it', who: '其他操作人', act: '业务操作', det: 'IT工程维护'};
    data.log = [existing];
    const env = makeEnv(data);
    const rows = JSON.parse(env.storage.getItem('pmc_log'));
    const editing = {pg, act: '底单网格编辑',
      det: 'IT工程底单 · IT1：整体进度(%) 80 → 90；备注 空 → 新内容'};
    const issue = {pg: 'issues', act: '编辑问题', det: '原有问题日志'};
    const operations = [editing,
      {pg, act: '底单新增行', det: 'IT工程底单 · IT2'},
      {pg, act: '底单删除行', det: 'IT工程底单 · IT3'},
      {pg, act: '导入底单(合并)', det: 'IT工程底单：更新 1，新增 0'},
      {pg, act: '导出底单', det: 'IT工程底单（2 行）'}, issue];
    rows.push(...operations);
    env.storage.setItem('pmc_log', JSON.stringify(rows));
    const expected = operations.map(entry => ({...entry, who: data.bootstrap.displayName}));
    assert.deepStrictEqual(JSON.parse(env.storage.getItem('pmc_log')), [existing, ...expected]);
    const uploads = env.calls.filter(c => c.url === '/api/log');
    assert.strictEqual(uploads.length, 1);
    assert.deepStrictEqual(uploads[0].body.entries, expected);
  });
}

console.log('bridge.js');

test('预载把服务端角色写进 state，且不接受本地残留角色', () => {
  const { storage } = makeEnv(clone(BASE));
  const state = JSON.parse(storage.getItem('pmc_state_v4'));
  assert.strictEqual(state.role, '科室主任');
  assert.strictEqual(state.dept, '化学研究一室');
  assert.strictEqual(state.page, 'cost', '个人页签应来自服务端状态');
  assert.strictEqual(state.asOf, '2026-05');
});

test('预载把 row_key 索引的编辑换算成看板用的数组下标', () => {
  const { storage } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  assert.deepStrictEqual(edits.projects, { P1: { name: '改过的名字' } }, 'projects 用 code，不换算');
  assert.deepStrictEqual(edits.issues, { 1: { prog: 60 } }, '#7 在 rowKeys.issues 的下标是 1');
});

test('预载清除本地导入覆盖层，避免旧数据盖住服务端底单', () => {
  const env = makeEnv(clone(BASE), {
    pmc_ov_projects: JSON.stringify([{ code: '本地旧数据' }]),
    pmc_ov_issues: JSON.stringify([]),
    unrelated_key: 'keep-me',
  });
  assert.strictEqual(env.storage.getItem('pmc_ov_projects'), null, '旧的导入覆盖层必须清掉');
  assert.strictEqual(env.storage.getItem('pmc_ov_issues'), null);
  assert.strictEqual(env.storage.getItem('unrelated_key'), 'keep-me', '不相关的键不应被清');
});

test('修改一行只提交这一行，不整表覆盖', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  edits.projects.P2 = { name: '新增的编辑' };
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const editCalls = calls.filter((c) => c.url === '/api/edits');
  assert.strictEqual(editCalls.length, 1);
  assert.deepStrictEqual(editCalls[0].body.changes, [
    { dataset: 'projects', rowKey: 'P2', patch: { name: '新增的编辑' }, version: 1 },
  ], '只提交变化的那一行，P1 不应出现');
});

test('撤销修改提交 patch=null 而不是静默丢弃', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  delete edits.projects.P1;
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const body = calls.filter((c) => c.url === '/api/edits')[0].body;
  assert.deepStrictEqual(body.changes, [{ dataset: 'projects', rowKey: 'P1', patch: null }]);
});

test('issues 的下标编辑换算回 row_key', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  edits.issues[2] = { status: '已闭环' };
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const body = calls.filter((c) => c.url === '/api/edits')[0].body;
  assert.deepStrictEqual(body.changes, [
    { dataset: 'issues', rowKey: 'new-abc', patch: { status: '已闭环' }, version: 1 },
  ]);
});

test('新增问题走新增行接口，而不是当成对某一行的编辑', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  edits.issues[3] = { desc: '全新的问题', code: 'P1' };   // 下标 3 超出已有 3 行
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const rowCalls = calls.filter((c) => c.url === '/api/rows');
  assert.strictEqual(rowCalls.length, 1, '应调用新增行接口');
  assert.strictEqual(rowCalls[0].body.dataset, 'issues');
  assert.deepStrictEqual(rowCalls[0].body.payload, { desc: '全新的问题', code: 'P1' });
  assert.strictEqual(calls.filter((c) => c.url === '/api/edits').length, 0, '不应同时发编辑');
});

test('连续两次编辑不同的行，第二次不会重发第一次的内容', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  edits.projects.P2 = { name: '第一次' };
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  edits.goals['P1|获得批件'] = { status: '已完成' };
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const bodies = calls.filter((c) => c.url === '/api/edits').map((c) => c.body.changes);
  assert.deepStrictEqual(bodies[0], [{ dataset: 'projects', rowKey: 'P2', patch: { name: '第一次' }, version: 1 }]);
  assert.deepStrictEqual(bodies[1], [{ dataset: 'goals', rowKey: 'P1|获得批件', patch: { status: '已完成' }, version: 1 }]);
});

test('导入的整表发到底单接口，且不落本地', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  storage.setItem('pmc_ov_projects', JSON.stringify([{ code: 'P9' }]));
  const call = calls.filter((c) => c.url.indexOf('/api/datasets/') === 0)[0];
  assert.strictEqual(call.method, 'PUT');
  assert.deepStrictEqual(call.body.rows, [{ code: 'P9' }]);
  assert.strictEqual(storage.getItem('pmc_ov_projects'), null, '本地副本会在下次加载盖住服务端数据');
});

/* ---- 整表导入带上指纹（服务端那半在 tests/test_dataset_concurrency.py） ---- */

test('整表导入带上读到这张表时的指纹', () => {
  /* 不带的话服务端只能无条件覆盖：两个人各自开着页面，后导的那份把先导的整张表抹掉，
     不报错也不提示。2026-09-18 就这么丢了 17 行问题。 */
  const data = clone(BASE);
  data.datasetTokens = { projects: 'tok-p', issues: 'tok-i' };
  const { storage, calls } = makeEnv(data);
  storage.setItem('pmc_ov_projects', JSON.stringify([{ code: 'P9' }]));
  const call = calls.filter((c) => c.url.indexOf('/api/datasets/') === 0)[0];
  assert.strictEqual(call.body.baseToken, 'tok-p', '要带这张表自己的指纹，不是别的表的');
});

test('服务端没下发指纹时不硬编一个，让服务端按无条件覆盖处理', () => {
  const { storage, calls } = makeEnv(clone(BASE));      // BASE 里没有 datasetTokens
  storage.setItem('pmc_ov_projects', JSON.stringify([{ code: 'P9' }]));
  const call = calls.filter((c) => c.url.indexOf('/api/datasets/') === 0)[0];
  assert.ok(!('baseToken' in call.body), '瞎编一个指纹只会让每次导入都撞假冲突');
});

test('导入成功后换上新指纹，连导两次不会自己撞自己', async () => {
  /* 不换的话，第二次会拿着导入前的旧指纹去比，撞上自己刚造成的变化——
     报一个「已被其他人改过」的假冲突，而其实就是他自己。 */
  const data = clone(BASE);
  data.datasetTokens = { projects: 'tok-1' };
  const env = makeEnv(data);
  env.sandbox.fetch = function (url, options) {
    env.calls.push({ url, method: (options && options.method) || 'GET',
                     body: options && options.body ? JSON.parse(options.body) : null });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve({ rows: 1, token: 'tok-2' }) });
  };
  env.storage.setItem('pmc_ov_projects', JSON.stringify([{ code: 'P9' }]));
  await tick();
  env.storage.setItem('pmc_ov_projects', JSON.stringify([{ code: 'P9' }, { code: 'PA' }]));
  const puts = Array.from(env.calls).filter((c) => c.url.indexOf('/api/datasets/') === 0);
  assert.strictEqual(puts.length, 2, '两次导入都该发出去');
  assert.strictEqual(puts[1].body.baseToken, 'tok-2', '第二次要用服务端刚回的那个指纹');
});

test('日志只补发新增条目', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  storage.setItem('pmc_log', JSON.stringify([{ act: '登录' }, { act: '编辑项目' }]));
  const body = calls.filter((c) => c.url === '/api/log')[0].body;
  assert.strictEqual(body.entries.length, 1);
  assert.strictEqual(body.entries[0].act, '编辑项目');
});

test('本次会话新写的日志，操作人改成登录人姓名', () => {
  /* 看板的 log() 填的是「科室主任/化学研究一室」这种角色串，服务端不校验这一列。 */
  const { storage, calls } = makeEnv(clone(BASE));   // 预载的 log 是 1 条
  const log = JSON.parse(storage.getItem('pmc_log'));
  log.push({ act: '编辑项目', who: '科室主任/化学研究一室' });
  storage.setItem('pmc_log', JSON.stringify(log));
  const body = calls.filter((c) => c.url === '/api/log')[0].body;
  assert.strictEqual(body.entries.length, 1, '只补发新增的那条');
  assert.strictEqual(body.entries[0].who, '管静', '发给服务端的要是人名');
  assert.strictEqual(JSON.parse(storage.getItem('pmc_log'))[1].who, '管静', '日志页读的是本地这份');
});

test('服务端下发的日志原样保留——别人的操作不能记到我头上', () => {
  /* 日志按可见范围下发之后，里面本来就有别人的记录。一律改写成登录人姓名，
     就成了「谁看都是谁干的」——实测吴明蓉改的两行在罗洪浪的日志页上显示成罗洪浪。 */
  const data = clone(BASE);
  data.log = [
    { act: '编辑项目信息', who: '吴明蓉', det: 'GO086-1：修改 1 个字段' },
    { act: '导入底单', who: '胡和平', det: '成本底单' },
  ];
  const env = makeEnv(data);
  const local = JSON.parse(env.storage.getItem('pmc_log'));
  assert.deepStrictEqual(local.map((x) => x.who), ['吴明蓉', '胡和平'], '服务端给谁就是谁');
});

test('接着写新日志时，前面别人的记录仍然不动', () => {
  const data = clone(BASE);
  data.log = [{ act: '编辑项目信息', who: '吴明蓉' }];
  const env = makeEnv(data);
  const log = JSON.parse(env.storage.getItem('pmc_log'));
  log.push({ act: '新增问题', who: '科室主任/化学研究一室' });
  env.storage.setItem('pmc_log', JSON.stringify(log));
  assert.deepStrictEqual(
    JSON.parse(env.storage.getItem('pmc_log')).map((x) => x.who),
    ['吴明蓉', '管静'], '只有新写的那条改成登录人');
});

test('拿不到姓名时不改日志原值，不写空', () => {
  const data = clone(BASE);
  data.bootstrap.displayName = '';
  const { storage, calls } = makeEnv(data);
  storage.setItem('pmc_log', JSON.stringify([{ act: '登录', who: '科室主任' }, { act: '编辑项目', who: '科室主任' }]));
  const body = calls.filter((c) => c.url === '/api/log')[0].body;
  assert.strictEqual(body.entries[0].who, '科室主任');
  assert.strictEqual(JSON.parse(storage.getItem('pmc_log'))[1].who, '科室主任');
});

test('日志表的「角色」列改标题为「操作人」，因为值已经是人名', () => {
  const env = makeEnv(clone(BASE));
  const seen = [];
  env.sandbox.tbl = (id, cols) => { seen.push({ id, cols }); return ''; };
  env.sandbox.__fire('DOMContentLoaded');
  env.sandbox.tbl('log', [{ k: 't', t: '时间' }, { k: 'who', t: '角色' }, { k: 'act', t: '操作' }]);
  const columns = seen[0].cols;
  assert.strictEqual(columns[1].t, '操作人');
  assert.strictEqual(columns[1].k, 'who', '只换标题，排序键不能动');
  assert.deepStrictEqual([columns[0].t, columns[2].t], ['时间', '操作'], '别的列不动');
});

test('其它表格的列标题不受影响', () => {
  const env = makeEnv(clone(BASE));
  const seen = [];
  env.sandbox.tbl = (id, cols) => { seen.push({ id, cols }); return ''; };
  env.sandbox.__fire('DOMContentLoaded');
  env.sandbox.tbl('log', [{ k: 'who', t: '角色' }]);
  env.sandbox.tbl('dvall', [{ k: 'by', t: '批示人' }]);
  assert.strictEqual(seen[1].cols[0].t, '批示人');
});

test('删除本地键不会同步成服务端删除', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  storage.removeItem('pmc_edits_v4');
  assert.strictEqual(calls.length, 0, '“恢复内置数据”不应清空所有人的服务端编辑');
});

test('权限函数按宜搭权限位覆盖，而不是按角色名', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.isAll = () => 'V6原始';
  env.sandbox.canEdit = () => 'V6原始';
  env.sandbox.canDirect = () => 'V6原始';
  env.sandbox.__fire('DOMContentLoaded');
  assert.strictEqual(env.sandbox.isAll(), false, '科室主任没有查看全部权限');
  assert.strictEqual(env.sandbox.canEdit(), true);
  assert.strictEqual(env.sandbox.canDirect(), false);
});

test('可见范围显示为静态文本而不是下拉选择', () => {
  const env = makeEnv(clone(BASE));
  const wrap = { innerHTML: '' };
  env.sandbox.__elements.scopeWrap = wrap;
  env.sandbox.__fire('DOMContentLoaded');
  assert.ok(wrap.innerHTML.indexOf('化学研究一室') >= 0, '应显示服务端下发的科室');
  assert.ok(wrap.innerHTML.indexOf('<select') < 0, '不应再有可切换的下拉');
});

test('科室未解析时明确提示，而不是显示为可见全部', () => {
  const data = clone(BASE);
  data.bootstrap.dept = null;
  const env = makeEnv(data);
  const wrap = { innerHTML: '' };
  env.sandbox.__elements.scopeWrap = wrap;
  env.sandbox.__fire('DOMContentLoaded');
  assert.ok(wrap.innerHTML.indexOf('未能识别') >= 0);
});

/* ---- 退出登录 ---- */

/* 页头挂一个退出入口。/auth/logout 接口一直都在，但入口只写在无权限页上——
   有权限的人进来直接落在看板，既退不出去，也没法换个人在同一台电脑上登录
   （带着有效 cookie 访问 / 会被直接渲染成看板，走不到登录页）。 */
function headerWithScope(env) {
  const wrap = { innerHTML: '', nextSibling: null };
  const inserted = [];
  wrap.parentNode = { insertBefore: (node, before) => inserted.push({ node, before }) };
  env.sandbox.__elements.scopeWrap = wrap;
  return { wrap, inserted };
}

test('页头挂出退出登录入口', () => {
  const env = makeEnv(clone(BASE));
  const header = headerWithScope(env);
  env.sandbox.__fire('DOMContentLoaded');
  assert.strictEqual(header.inserted.length, 1, '应该往页头插一个节点');
  const link = header.inserted[0].node;
  assert.strictEqual(link.id, 'btnLogout');
  assert.strictEqual(link.textContent, '退出登录');
  assert.strictEqual(header.inserted[0].before, header.wrap.nextSibling,
    '插在可见范围标签后面，跟身份挨着，别挤到「导出月报」旁边去');
});

test('点退出登录：POST /auth/logout 带上 cookie，然后回登录页', async () => {
  const env = makeEnv(clone(BASE));
  const header = headerWithScope(env);
  env.sandbox.__fire('DOMContentLoaded');
  const link = header.inserted[0].node;

  const gone = [];
  env.sandbox.location = { set href(value) { gone.push(value); } };
  link.onclick({ preventDefault: () => {} });
  assert.strictEqual(link.textContent, '退出中…', '点下去要有反馈，别让人以为没响应');

  const call = Array.from(env.calls).filter((c) => c.url === '/auth/logout')[0];
  assert.ok(call, '应该调 /auth/logout：' + JSON.stringify(Array.from(env.calls).map((c) => c.url)));
  assert.strictEqual(call.method, 'POST');
  assert.strictEqual(call.credentials, 'same-origin', '不带 cookie 的话服务端不知道清谁的会话');
  await tick();
  assert.deepStrictEqual(Array.from(gone), ['/'], '清完会话回根路径，那里会渲染登录页');
});

test('退出接口失败也要放人走，不能卡在看板上', async () => {
  const env = makeEnv(clone(BASE));
  const header = headerWithScope(env);
  env.sandbox.__fire('DOMContentLoaded');
  const link = header.inserted[0].node;

  const gone = [];
  env.sandbox.location = { set href(value) { gone.push(value); } };
  env.sandbox.fetch = () => Promise.reject(new Error('断网了'));
  link.onclick({ preventDefault: () => {} });
  await tick();
  assert.deepStrictEqual(Array.from(gone), ['/'],
    'cookie 清没清成另说，停在一个退不出去的页面上更糟');
});

/* ---- 身份展示 ---- */

/* 模拟页头那段 DOM：<span class="ctl">角色 <select id="selRole"></select></span> */
test('「恢复内置数据」按钮对所有人都摘掉，管理员也不例外', () => {
  /* 服务端版数据在库里、所有人共用，这个动作做不到也不该做，按钮早就是空操作了。
     留着只是个看着吓人的清库开关。 */
  const page = '<div><button class="btn" onclick="doImport()">导入</button> ' +
    '<button class="btn gh" onclick="resetImport()">恢复内置数据</button></div>';
  for (const role of ['科室主任', 'Admin']) {
    const data = clone(BASE);
    data.bootstrap.role = role;
    const env = makeEnv(data);
    env.sandbox.pgData = () => page;
    withBoard(env);
    const html = env.sandbox.pgData();
    assert.strictEqual(html.indexOf('恢复内置数据'), -1, role + ' 也不该看到');
    assert.ok(html.indexOf('doImport()') >= 0, '同一行别的按钮不受影响：' + role);
  }
});

function headerWithRoleSelector() {
  const labelText = { nodeType: 3, nodeValue: '角色 ' };
  const select = { nodeType: 1, id: 'selRole' };
  const ctl = {
    childNodes: [labelText, select],
    replaceChild(next, previous) {
      const index = this.childNodes.indexOf(previous);
      this.childNodes[index] = next;
      next.parentNode = this;
    },
  };
  select.parentNode = ctl;
  return { labelText, select, ctl };
}

test('页头标签写登录人姓名，角色交给旁边的徽章表达', () => {
  const env = makeEnv(clone(BASE));
  const header = headerWithRoleSelector();
  env.sandbox.__elements.selRole = header.select;
  env.sandbox.__fire('DOMContentLoaded');
  assert.strictEqual(header.labelText.nodeValue, '管静 ', '「角色」应换成登录人姓名');
  assert.strictEqual(header.ctl.childNodes[1].textContent, '科室主任', '角色改为只读徽章');
});

test('拿不到姓名时退回「未授权」，而不是留一个空标签', () => {
  const data = clone(BASE);
  data.bootstrap.displayName = '';
  const env = makeEnv(data);
  const header = headerWithRoleSelector();
  env.sandbox.__elements.selRole = header.select;
  env.sandbox.__fire('DOMContentLoaded');
  assert.strictEqual(header.labelText.nodeValue, '未授权 ');
});

test('批示弹窗的批示人预填登录人姓名，而不是角色名，且锁成只读', () => {
  const env = makeEnv(clone(BASE));
  const field = { value: '科室主任' };
  env.sandbox.__elements.dvBy = field;
  env.sandbox.dvModal = () => {};
  env.sandbox.__fire('DOMContentLoaded');
  env.sandbox.dvModal();
  assert.strictEqual(field.value, '管静');
  assert.strictEqual(field.readOnly, true, '批示人会随记录落库，不能手改');
  assert.ok(field.title, '要说明为什么改不了');
});

test('反馈弹窗的反馈人同样只读；看板留空时补上登录人', () => {
  const env = makeEnv(clone(BASE));
  /* 非「项目负责人」角色，看板原来填的是空串。 */
  const field = { value: '' };
  env.sandbox.__elements.fbBy = field;
  env.sandbox.feedback = () => {};
  env.sandbox.__fire('DOMContentLoaded');
  env.sandbox.feedback(0);
  assert.strictEqual(field.value, '管静');
  assert.strictEqual(field.readOnly, true, '反馈人会随记录落库，不能手改');
});

test('回填历史反馈时保留原来的反馈人，不改写成当前登录人', () => {
  const env = makeEnv(clone(BASE));
  const field = { value: '张三' };
  env.sandbox.__elements.fbBy = field;
  env.sandbox.feedback = () => {};
  env.sandbox.__fire('DOMContentLoaded');
  env.sandbox.feedback(0);
  assert.strictEqual(field.value, '张三', '覆盖会把别人记的反馈算到我头上');
  assert.strictEqual(field.readOnly, true);
});

test('点「批示意见」按钮走的是改过的 dvModal，而不是 boot 时绑下的那份', () => {
  const env = makeEnv(clone(BASE));
  const field = { value: '科室主任' };
  env.sandbox.__elements.dvBy = field;
  /* 复现 boot() 那一刻：按钮按函数值绑好，全局函数还是原来那个。 */
  const button = { onclick: () => {} };
  env.sandbox.__elements.btnDv = button;
  env.sandbox.dvModal = button.onclick;
  env.sandbox.__fire('DOMContentLoaded');
  button.onclick();
  assert.strictEqual(field.value, '管静');
});

test('没有下达批示权限的人打开批示弹窗（页面里没有批示人输入框）不报错', () => {
  const env = makeEnv(clone(BASE));      // flags.direct = false，看板不渲染 #dvBy
  env.sandbox.dvModal = () => {};
  env.sandbox.__fire('DOMContentLoaded');
  env.sandbox.dvModal();
});

test('没有批示权限时 dvModal 不存在也不会报错', () => {
  const env = makeEnv(clone(BASE));
  delete env.sandbox.dvModal;
  env.sandbox.__fire('DOMContentLoaded');
  assert.strictEqual(env.sandbox.dvModal, undefined);
});

/* ---- 导入导出留档 ---- */

function withBoardFunctions(env) {
  const downloaded = [];
  env.sandbox.dl = (name, text) => downloaded.push({ name, text });
  env.sandbox.parseCSV = (text) => [['表头'], [text.slice(0, 5)]];
  env.sandbox.doImport = () => { downloaded.push({ name: '__doImport__' }); };
  env.sandbox.__fire('DOMContentLoaded');
  return downloaded;
}

test('导出走留档接口，并保留浏览器本地下载', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.edit = true;
  const downloaded = withBoardFunctions(env);
  env.sandbox.dl('底单全量_项目主数据底单_2026-08.csv', 'a,b\n1,2');
  assert.strictEqual(downloaded.length, 1, '本地下载仍应发生');
  const archive = env.calls.filter((c) => c.url === '/api/files')[0];
  assert.strictEqual(archive.body.category, 'dataset');
  assert.strictEqual(archive.body.dataset, '项目主数据底单');
  assert.strictEqual(archive.body.content, 'a,b\n1,2');
});

function exportClock(s, now) {
  s.__exportClock = now;
  s.Date = class extends Date {
    constructor(...args) { super(...(args.length ? args : [s.__exportClock])); }
    static now() { return new Date(s.__exportClock).getTime(); }
  };
}

test('导出命名：底单、模板、当前视图和日志用北京时间导出日，留档同名', () => {
  const env = makeEnv(clone(BASE)), s = env.sandbox;
  exportClock(s, '2026-10-22T02:00:00Z');
  s.S = {asOf: '2026-08'};
  const downloaded = withBoardFunctions(env);
  const names = ['底单全量_问题闭环底单', '空白模板_问题闭环底单', '驾驶舱_issues',
    '当前视图_问题闭环底单', '系统操作日志'];
  names.forEach(name => s.dl(name + '_2026-08.csv', '旧月份内容,2026-08'));
  assert.deepStrictEqual(downloaded.map(d => d.name), names.map(name => name + '_2026-10-22.csv'));
  assert.deepStrictEqual(env.calls.filter(c => c.url === '/api/files').map(c => c.body.filename),
    downloaded.slice(0, -1).map(d => d.name));
  assert.ok(downloaded.every(d => d.text === '旧月份内容,2026-08'));
  assert.strictEqual(s.S.asOf, '2026-08');
});

test('导出命名：北京时间跨日、跨年时按点击时刻计算', () => {
  const env = makeEnv(clone(BASE)), s = env.sandbox;
  const downloaded = withBoardFunctions(env);
  exportClock(s, '2026-09-30T16:01:00Z');
  s.dl('底单全量_项目主数据底单_2026-08.csv', 'a,b');
  exportClock(s, '2026-12-31T16:01:00Z');
  s.dl('底单全量_项目主数据底单_2026-08.csv', 'a,b');
  assert.deepStrictEqual(downloaded.map(d => d.name), [
    '底单全量_项目主数据底单_2026-10-01.csv', '底单全量_项目主数据底单_2027-01-01.csv']);
});

test('没有导出权限时不下载也不留档', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.edit = false;
  const downloaded = withBoardFunctions(env);
  env.sandbox.dl('底单全量_项目主数据底单_2026-08.csv', 'a,b');
  assert.strictEqual(downloaded.length, 0, '无权限不应下载');
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/files').length, 0);
});

test('月报导出按「导出月度报告」权限判定，而不是导入导出权限', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.edit = true;
  env.sandbox.__BRIDGE__.bootstrap.flags.exportMonthly = false;
  const downloaded = withBoardFunctions(env);
  env.sandbox.dl('月度工作报告_2026-08.doc', '<html></html>', 'application/msword');
  assert.strictEqual(downloaded.length, 0, '缺月报权限应拦下');
  env.sandbox.__BRIDGE__.bootstrap.flags.exportMonthly = true;
  env.sandbox.dl('月度工作报告_2026-08.doc', '<html></html>');
  assert.strictEqual(downloaded.length, 1);
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/files')[0].body.category, 'report');
});

test('导出自己的操作日志不需要额外权限，也不重复留档', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.edit = false;
  const downloaded = withBoardFunctions(env);
  env.sandbox.dl('系统操作日志_2026-08.csv', 't,who');
  assert.strictEqual(downloaded.length, 1);
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/files').length, 0);
});

/* ---------- 系统操作日志：字段级详情 ---------- */
/* 把 board.html 里的几个顶层函数放进同一个上下文，跑真货。 */
function boardBox(names, prelude) {
  const box = vm.createContext({ Math });
  if (prelude) vm.runInContext(prelude, box);
  names.forEach((n) => vm.runInContext(boardFn(n), box));
  return box;
}
const DIFF_FNS = ['logRaw', 'logVal', 'logField', 'diffLog'];
function getDiffLog() { return vm.runInContext('diffLog', boardBox(DIFF_FNS)); }

test('日志详情记到字段级：哪个字段从什么改成了什么', () => {
  const diffLog = getDiffLog();
  const F = [{ k: 'owner', t: '负责人' }, { k: 'yrB', t: '年度预算(万元)' }, { k: 'stage', t: '项目阶段' }];
  assert.strictEqual(
    diffLog(F, { owner: '张三', yrB: 120, stage: '小试' }, { owner: '李四', yrB: 120, stage: '中试' }),
    '负责人 张三 → 李四；项目阶段 小试 → 中试',
    '只列真改了的字段，没动的不出现');
  assert.strictEqual(diffLog(F, { owner: '张三' }, { owner: '张三' }), '',
    '没改就返回空串，调用方据此写「无字段变更」');
});

test('空值在日志里写「空」，不是 null/undefined', () => {
  const diffLog = getDiffLog();
  assert.strictEqual(diffLog([{ k: 'mkt', t: '申报市场' }], { mkt: null }, { mkt: '国内' }), '申报市场 空 → 国内');
  assert.strictEqual(diffLog([{ k: 'yrB', t: '年度预算(万元)' }], { yrB: 150 }, { yrB: null }), '年度预算(万元) 150 → 空');
});

test('长文本只截显示，比对走原值', () => {
  const diffLog = getDiffLog();
  const before = 'A'.repeat(59) + 'X';
  const after = 'A'.repeat(59) + 'Y';
  const out = diffLog([{ k: 'detail', t: '进度详情' }], { detail: before }, { detail: after });
  assert.ok(out, '尾巴上改了一个字也得记下来，不能因为前 40 字一样就判成没改');
  assert.ok(out.indexOf('…') >= 0, '展示仍要截断，否则一条日志能把表格撑爆');
});

test('顿号列表按整串比；字段名里的输入提示不进日志', () => {
  const diffLog = getDiffLog();
  const F = [{ k: 'tech', t: '工艺人员（顿号分隔）', li: 1 }];
  assert.strictEqual(diffLog(F, { tech: ['甲', '乙'] }, { tech: ['甲', '丙'] }), '工艺人员 甲、乙 → 甲、丙');
  assert.strictEqual(diffLog(F, { tech: [] }, { tech: ['甲'] }), '工艺人员 空 → 甲');
});

/* ---------- 系统操作日志：分页 ---------- */
function tblBox() {
  return boardBox(['esc', 'clamp', 'reg', 'tbl', 'pager'],
    'var SORT = {}, PAGE = {}, TBLREG = {}, REG = {}, REGN = 0;' +
    'function canEdit() { return false; } function render() {}');
}
function logRows(n) {
  const rows = [];
  for (let i = 1; i <= n; i++) rows.push({ t: String(i).padStart(2, '0'), det: 'd' + i });
  return rows;
}
const LOG_COLS = [{ k: 't', t: '时间' }, { k: 'det', t: '详情' }];

test('日志表分页：一页 20 条，页码越界钳回最后一页', () => {
  const box = tblBox();
  const tbl = vm.runInContext('tbl', box);
  const first = tbl('log', LOG_COLS, logRows(45), { pageSize: 20 });
  assert.ok(first.indexOf('>d20</td>') >= 0 && first.indexOf('>d21</td>') < 0, '第 1 页只到第 20 条');
  assert.ok(first.indexOf('第 <b>1</b> / 3 页　共 45 条') >= 0, first.slice(-260));
  vm.runInContext('PAGE.log = 2;', box);
  const second = tbl('log', LOG_COLS, logRows(45), { pageSize: 20 });
  assert.ok(second.indexOf('>d21</td>') >= 0 && second.indexOf('>d41</td>') < 0, '第 2 页是 21–40');
  vm.runInContext('PAGE.log = 99;', box);
  const last = tbl('log', LOG_COLS, logRows(45), { pageSize: 20 });
  assert.ok(last.indexOf('>d45</td>') >= 0 && last.indexOf('>d40</td>') < 0, '越界钳到第 3 页');
  assert.strictEqual(vm.runInContext('PAGE.log', box), 3, '钳完要写回去，否则下次翻页从 99 起算');
});

test('排序在全量上做，不是只排当前这一页', () => {
  const box = tblBox();
  const tbl = vm.runInContext('tbl', box);
  vm.runInContext('SORT.log = { k: "t", d: true }; PAGE.log = 1;', box);
  const html = tbl('log', LOG_COLS, logRows(45), { pageSize: 20 });
  assert.ok(html.indexOf('>d45</td>') >= 0, '倒序第 1 页应该是最后一条');
  assert.ok(html.indexOf('>d25</td>') < 0, '要是只排当前页，第 1 页还是 1–20，最新的一条永远翻不出来');
});

test('导入的原始 CSV 随整表一起送去留档', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.edit = true;
  env.sandbox.__elements.impFile = { files: [{ name: '我的底单.csv' }] };
  withBoardFunctions(env);
  env.sandbox.parseCSV('项目代码,项目名称\nP1,甲');
  env.storage.setItem('pmc_ov_projects', JSON.stringify([{ code: 'P1' }]));
  const call = env.calls.filter((c) => c.url.indexOf('/api/datasets/') === 0)[0];
  assert.strictEqual(call.body.sourceText, '项目代码,项目名称\nP1,甲');
  assert.strictEqual(call.body.filename, '我的底单.csv');
});

test('没有导入权限时 doImport 被拦下', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.edit = false;
  const downloaded = withBoardFunctions(env);
  env.sandbox.doImport();
  assert.strictEqual(downloaded.filter((d) => d.name === '__doImport__').length, 0);
});

/* ---- AI 分析 ---- */

/* 看板不参与测试，用最小替身模拟它那几个与 AI 相关的全局函数。 */
function withBoard(env) {
  const state = { renders: 0 };
  env.sandbox.AICACHE = {};
  /* 用例已经自己打过桩就别覆盖——桥接层是在 DOMContentLoaded 里包 toast 的，
     装好之后再换掉 window.toast 就把包装丢了。 */
  if (!env.sandbox.esc) env.sandbox.esc = (text) => String(text);
  if (!env.sandbox.toast) env.sandbox.toast = () => {};
  env.sandbox.log = () => {};
  env.sandbox.render = () => { state.renders += 1; };
  env.sandbox.closeModal = () => {};      // 桥接层要包它，用来补上弹窗期间欠下的重绘
  env.sandbox.runAI = function (key) {
    /* 与看板 runAI 同形：拼 prompt → callLocalAI → 写 AICACHE → render。 */
    return env.sandbox.callLocalAI('prompt-of-' + key).then((text) => {
      env.sandbox.AICACHE[key] = text;
    }).catch(() => {});
  };
  env.sandbox.__fire('DOMContentLoaded');
  return state;
}

const aiCalls = (env) => env.calls.filter((c) => c.url === '/api/ai/analyze');
const cacheCalls = (env) => env.calls.filter((c) => String(c.url).indexOf('/api/ai/analysis') === 0);

/* 渲染一次面板：第一次渲染停在「读取中…」，等读缓存返回后再取一次 HTML 才是最终样子。
   分析只由「重新分析」触发，所以用例里要真调模型就接着调 reanalyze。 */
async function paint(env, key, gen) {
  env.sandbox.aiBox(key, gen);
  await tick();
  return env.sandbox.aiBox(key, gen);
}

async function reanalyze(env, key, gen) {
  await paint(env, key, gen);
  env.sandbox.__aiReanalyze(key);
  await tick();
  return env.sandbox.aiBox(key, gen);
}

test('AI 配置不再从本地读取，也不再随看板写回服务端', () => {
  const env = makeEnv(clone(BASE), { pmc_ai: JSON.stringify({ url: 'http://localhost:11434' }) });
  assert.strictEqual(env.storage.getItem('pmc_ai'), null, '历史遗留的本地 AI 配置应被清掉');
  env.storage.setItem('pmc_ai', JSON.stringify({ url: 'http://x' }));
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/shared/ai').length, 0);
});

test('页头的「AI设置」改造成对话抽屉入口，而不是留一个没用的按钮', () => {
  const env = makeEnv(clone(BASE));
  const button = { textContent: 'AI设置', onclick: null, title: '' };
  env.sandbox.__elements.btnAI = button;
  withBoard(env);
  assert.ok(button.textContent.indexOf('AI 助手') >= 0, '模型地址改由后端配，这个入口该换成对话');
  assert.strictEqual(typeof button.onclick, 'function', 'onclick 是 boot() 按函数值绑的，必须直接改它');

  assert.strictEqual(env.made.cx.classList.contains('on'), false);
  button.onclick();
  assert.strictEqual(env.made.cx.classList.contains('on'), true, '点一下应该把抽屉打开');
});

test('渲染只读缓存，绝不触发分析——切页面也算渲染', async () => {
  const env = makeEnv(clone(BASE), null, { content: '整体状况：进度落后。' });
  withBoard(env);
  assert.strictEqual(aiCalls(env).length, 0, '打桩后 DOMContentLoaded 本身不应触发 AI');

  await paint(env, 'overview', () => RULE_HTML);
  await paint(env, 'overview', () => RULE_HTML);   // 又渲染一次：切筛选、切回来都算
  await paint(env, 'cost', () => RULE_HTML);
  assert.strictEqual(aiCalls(env).length, 0, '渲染路径一次都不该调模型');
  assert.strictEqual(cacheCalls(env).length, 2, '每页读一次缓存，读完记状态，不会反复读');
});

test('这一页还没有结论时用规则引擎兜底，并指路「重新分析」', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  const html = await paint(env, 'cost', () => RULE_HTML);
  assert.ok(html.indexOf('WT2206(178%)') >= 0, '规则引擎结论照常展示，面板不留白');
  assert.ok(html.indexOf('>规则引擎<') >= 0, '徽标说明这段不是 AI 写的');
  assert.ok(html.indexOf('本页还没有 AI 结论') >= 0);
  assert.ok(html.indexOf('重新分析') >= 0, '得让人知道去哪儿生成');
  assert.strictEqual(aiCalls(env).length, 0);
});

test('有上次的结论就直接显示，连模型都不用碰', async () => {
  const env = makeEnv(clone(BASE), null, { stored: '上次的结论：进度落后。', storedAt: '2026-09-16T01:23:00+00:00' });
  withBoard(env);
  const html = await paint(env, 'progress', () => RULE_HTML);
  assert.strictEqual(env.sandbox.AICACHE.progress, '上次的结论：进度落后。');
  assert.ok(html.indexOf('上次的结论：进度落后。') >= 0, '正文是缓存那一份');
  assert.ok(/分析于 \d\d-\d\d \d\d:\d\d/.test(html), '结论会一直用到下次重新分析，不标时间看不出新旧');
  assert.strictEqual(aiCalls(env).length, 0);
});

test('缓存里的结论按看板同一口径转义并保留换行', async () => {
  const env = makeEnv(clone(BASE), null, { stored: '结论一\n**加粗**<img src=x>' });
  withBoard(env);
  env.sandbox.esc = (text) => String(text)
    .replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  await paint(env, 'cost', () => RULE_HTML);
  assert.strictEqual(env.sandbox.AICACHE.cost, '结论一<br>加粗&lt;img src=x&gt;',
    '看板的 runAI 是 esc + <br>，读缓存这条路得对齐，否则换行塌掉、标签还会被当 HTML 执行');
});

test('换截止月要重读缓存，不能把上个月的结论留在面板上', async () => {
  const env = makeEnv(clone(BASE), null, { stored: '结论', storedAt: '2026-09-16T01:23:00+00:00' });
  withBoard(env);
  env.sandbox.S = { asOf: '2026-06' };
  await paint(env, 'cost', () => RULE_HTML);
  assert.strictEqual(cacheCalls(env).length, 1);

  env.sandbox.S.asOf = '2026-07';
  env.sandbox.AICACHE = {};     // 看板切月时会清 AICACHE，桥接层的状态得跟着重来
  await paint(env, 'cost', () => RULE_HTML);
  assert.strictEqual(cacheCalls(env).length, 2, '新月份是另一份结论，得重新读');
  assert.ok(cacheCalls(env)[1].url.indexOf('asOf=2026-07') > 0);
});

/* 规则引擎结论：看板在 aiBox(key, gen) 里以 thunk 形式交给桥接层。 */
const RULE_HTML = '<div>纳入统计 <b>75</b> 个项目。</div><ul>' +
  '<li>【超支】<b>12 个项目</b>立项预算使用率超 100%：WT2206(178%)</li>' +
  '<li>【预警】5 个项目使用率 80–100%，接近上限</li></ul>';

test('prompt 带上本页规则引擎要点，模型才有颗粒度可讲', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.aiFacts = () => '【口径】截止月 2026-09；可见项目 75 个。';
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.indexOf('【「成本分析」页要点】') >= 0, '要点要标明是哪一页');
  assert.ok(prompt.indexOf('WT2206(178%)') >= 0, '项目号这种颗粒度必须带进去');
  assert.ok(prompt.indexOf('· 【超支】12 个项目立项预算使用率超 100%') >= 0, 'li 转成一行一条，标签保留');
  assert.ok(prompt.indexOf('截止月 2026-09') >= 0, '带上本期口径');
  assert.ok(prompt.indexOf('不要编造') >= 0, '输出要求要跟着走');
  assert.strictEqual(prompt.indexOf('<'), -1, 'prompt 里不该残留 HTML 标签');
});

test('六个页签的 prompt 各不相同，不会共用一段口径摘要', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  await reanalyze(env, 'cost', () => RULE_HTML);
  await reanalyze(env, 'risk', () => '<div>风险要点</div>');
  const prompts = aiCalls(env).map((c) => c.body.prompt);
  assert.strictEqual(prompts.length, 2);
  assert.ok(prompts[0].indexOf('WT2206(178%)') >= 0);
  assert.ok(prompts[1].indexOf('风险要点') >= 0);
});

test('拿不到本页要点时退回看板原来那版 prompt', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  await reanalyze(env, 'cost');
  assert.strictEqual(aiCalls(env)[0].body.prompt, 'prompt-of-cost');
});

test('规则引擎生成器抛错时不带要点，也不影响分析', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  await reanalyze(env, 'cost', () => { throw new Error('boom'); });
  assert.strictEqual(aiCalls(env).length, 1);
  assert.strictEqual(aiCalls(env)[0].body.prompt, 'prompt-of-cost');
});

test('分析失败后补一次渲染，面板不会一直停在「分析中…」', async () => {
  const env = makeEnv(clone(BASE), null, { fail: '模型服务不可达或超时' });
  const state = withBoard(env);
  await paint(env, 'cost', () => RULE_HTML);
  const before = state.renders;
  await reanalyze(env, 'cost', () => RULE_HTML);
  assert.strictEqual(state.renders, before + 2,
    '开跑时刷一次（画成「分析中…」），失败时看板不刷，得由桥接层再补一次');
});

test('模型不可用时用规则引擎结论兜底，并说明来源', async () => {
  const env = makeEnv(clone(BASE), null, { fail: '模型服务不可达或超时' });
  withBoard(env);
  const html = await reanalyze(env, 'cost', () => RULE_HTML);
  assert.ok(html.indexOf('WT2206(178%)') >= 0, '应显示规则引擎结论');
  assert.ok(html.indexOf('>规则引擎<') >= 0, '徽标要说明来源是规则引擎');
  assert.ok(html.indexOf('AI 分析暂不可用') >= 0, '不静默降级');
});

test('拿到结论后面板渲染 AI 正文，之后怎么切都不再调模型', async () => {
  const env = makeEnv(clone(BASE), null, { content: '整体状况：进度落后。' });
  withBoard(env);
  const html = await reanalyze(env, 'overview', () => RULE_HTML);
  assert.strictEqual(env.sandbox.AICACHE.overview, '整体状况：进度落后。');
  assert.ok(html.indexOf('整体状况：进度落后。') >= 0, '应渲染 AI 正文');
  assert.ok(html.indexOf('规则引擎') < 0, '不应再出现规则引擎字样');

  await paint(env, 'overview', () => RULE_HTML);
  await paint(env, 'overview', () => RULE_HTML);
  assert.strictEqual(aiCalls(env).length, 1, '已有结论不应再触发');
});

test('模型输出的 markdown 加粗被剥掉，看板不会显示 ** 号', async () => {
  const env = makeEnv(clone(BASE), null, { content: '1. **启动分级追赶**：PMO 牵头\n## 小结' });
  withBoard(env);
  await reanalyze(env, 'progress', () => RULE_HTML);
  assert.strictEqual(env.sandbox.AICACHE.progress, '1. 启动分级追赶：PMO 牵头\n小结');
});

test('模型不可用时给出明确提示，且不会每次渲染都重打', async () => {
  const env = makeEnv(clone(BASE), null, { fail: '模型服务不可达或超时' });
  withBoard(env);
  await reanalyze(env, 'cost', () => RULE_HTML);
  assert.strictEqual(aiCalls(env).length, 1);

  const html = await paint(env, 'cost', () => RULE_HTML);
  assert.ok(html.indexOf('暂不可用') >= 0, '失败后应给出可读提示');
  await paint(env, 'cost', () => RULE_HTML);
  assert.strictEqual(aiCalls(env).length, 1, '服务挂着时不应反复重打');
});

test('只有点「重新分析」才调模型，且要求服务端跳过缓存', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  await paint(env, 'risk', () => RULE_HTML);
  assert.strictEqual(aiCalls(env).length, 0, '渲染阶段不调模型');

  await reanalyze(env, 'risk', () => RULE_HTML);
  const calls = aiCalls(env);
  assert.strictEqual(calls.length, 1);
  assert.ok(calls[0].body.prompt.indexOf('【「风险预警」页要点】') >= 0, '走的还是带要点的 prompt');
  assert.strictEqual(calls[0].body.refresh, true, '带 refresh 服务端才会重算，否则又回缓存');
});

test('失败后手动重试仍然可用', async () => {
  const env = makeEnv(clone(BASE), null, { fail: '模型服务不可达或超时' });
  withBoard(env);
  await reanalyze(env, 'issues', () => RULE_HTML);
  assert.strictEqual(aiCalls(env).length, 1);
  await reanalyze(env, 'issues', () => RULE_HTML);
  assert.strictEqual(aiCalls(env).length, 2, '失败态不该把重试一起锁死');
});

/* ---- AI 明细段 ---- */

const BOARD_DATA = {
  projects: [
    /* totR 是**现算**的（totS / totB），行上带的这个 999 是库里那一列的历史存量值，
       用来守住「不再读它」——明细段里该出现的是 12.3，不是 999。 */
    { code: 'WT2206', name: '硫代硫酸钠注射液', dept: '化学研究一室', owner: '杨琳', stage: '已获批',
      cr: 100, totB: 1000, totS: 123, totR: 999, yrB: 100, yrS: 20 },
    /* 没有立项总预算：使用率现算不出来，是「无预算」而不是某个数。 */
    { code: 'FC181', name: '头孢胶囊', dept: '化学研究二室', owner: '张瑜1', stage: '发补',
      cr: 50, totB: null, totS: 40, totR: null, yrB: null, yrS: 3 },
  ],
  issues: [{ code: 'FC181', cat: '进度', prio: '高', resp: '张瑜1', respDept: '化学研究二室',
    status: '', targetYm: '2026-09', desc: '设备交付延迟，需协调采购与工程' }],
  risks: [{ code: 'FC181', type: '设备交付进度', level: '', prob: null, impact: null,
    owner: '张瑜1', dept: '化学研究二室', status: '', desc: '滞后' }],
  goals: [{ code: 'WT2206', name: '硫代硫酸钠注射液', dept: '化学研究一室', owner: '杨琳', goal: '获得批件',
    planLast: '2026-02-28', fin: '2026-01-30', ontime: '按期', status: '已完成', inKpi: '是' }],
  depts: [{ dept: '化学研究一室', director: '王五', n: 27, inEff: true },
    { dept: '药理室', director: '李四', n: 5, inEff: false }],
  people: [{ name: '杨琳', dept: '化学研究一室', pos: '项目经理', inEff: true },
    { name: '李四', dept: '药理室', pos: '研究员', inEff: false }],
  /* 2026-09 进来的三块数据。不进夹具的话，「AI 看不看得到它们」就无从断言。 */
  nodes: [{ code: 'WT2206', seq: 1, node: '完成工艺验证', st: '2026-01-31', en: '2026-06-30',
    status: '进行中', bud: 498, spend: 5.4 }],
  deviation: [{ code: 'FC181', delay: '推后4个月', cause: '工艺难度', actDept: '一室',
    actOwner: '刘云龙', actDue: '2026-09-30', actDueRaw: '', actPct: 10,
    actProg: '知识萃取还在进行中' }],
  tasks: [{ code: 'FC181', ms: 6, work: '完成发补（第2项）', owner: '张瑜1', plan: '2026-10-31',
    latest: '2026-12-31', fin: null, ontime: '', status: '滞后', reason: '预计滞后3个月' }],
};

/* 看板给每张按项目过滤的底单都定义了一个可见范围函数，AI 明细只认这些函数——
   取不到就给空，不回退到原始数组（回退等于把全所数据塞进 prompt）。
   夹具站在 board.html 的位置上，所长能看全部，所以原样返回。
   要测越权就在用例里单独把其中一个换掉。 */
function installVis(env, data) {
  ['visProjects|projects', 'visGoals|goals', 'visIssues|issues', 'visRisks|risks',
   'visNodes|nodes', 'visTasks|tasks', 'visDeviation|deviation'].forEach((pair) => {
    const [fn, key] = pair.split('|');
    env.sandbox[fn] = () => data[key] || [];
  });
}

function withData(env, extra) {
  const data = clone(BOARD_DATA);
  env.sandbox.D = data;
  env.sandbox.S = Object.assign({ role: '所长', asOf: '2026-06' }, extra || {});
  installVis(env, data);
  withBoard(env);
  env.sandbox.aiFacts = () => '【口径】截止月 2026-09。';
  return data;
}

/* 从 prompt 的明细段里按**表头名**取某一行的某一列。
   写死列下标或整行文本的话，往明细里加一列就要改一串用例，而真正该守的是
   「这个值有没有正确地给到模型」，不是它排在第几格。 */
function detailCell(prompt, code, header) {
  const lines = String(prompt).split(String.fromCharCode(10));
  const head = lines.filter((l) => l.indexOf('项目号|') === 0)[0];
  assert.ok(head, '明细段里没有表头：' + String(prompt).slice(0, 300));
  const at = head.split('|').indexOf(header);
  assert.ok(at >= 0, '表头里没有「' + header + '」：' + head);
  const row = lines.filter((l) => l.indexOf(code + '|') === 0)[0];
  assert.ok(row, '明细段里没有 ' + code + ' 这一行');
  return row.split('|')[at];
}

test('明细段把项目逐行给模型，要点里被截断的名单有地方可查', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withData(env);
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.indexOf('【明细】') >= 0);
  assert.strictEqual(detailCell(prompt, 'WT2206', '项目名称'), '硫代硫酸钠注射液');
  assert.strictEqual(detailCell(prompt, 'WT2206', '负责人'), '杨琳');
  assert.strictEqual(detailCell(prompt, 'WT2206', '立项预算使用率%'), '12.3');
  assert.strictEqual(detailCell(prompt, 'FC181', '立项预算使用率%'), '-', '没有值的字段给横杠');
});

test('使用率旁边要给出算它的两个金额', async () => {
  /* 只给比率的代价：模型说得出 1141%，说不出超了多少钱，更判断不了这个比率
     成不成立——SU083-A 的立项总预算比它的期初结转还小，那不是超支，是分母不对。 */
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withData(env);
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.strictEqual(detailCell(prompt, 'WT2206', '立项总预算'), '1000');
  assert.strictEqual(detailCell(prompt, 'WT2206', '项目累计支出'), '123');
  const rate = Number(detailCell(prompt, 'WT2206', '立项预算使用率%'));
  const budget = Number(detailCell(prompt, 'WT2206', '立项总预算'));
  const spent = Number(detailCell(prompt, 'WT2206', '项目累计支出'));
  assert.strictEqual(Math.round(spent / budget * 1000) / 10, rate,
    '同一行里三个数必须自洽，否则模型拿它们互相印证会得出更离谱的结论');
});

test('明细段上限要够装下真实规模的项目明细', () => {
  /* 上限是个数字常量，夹具只有两行项目时怎么调都绿，所以这条直接守住它。

     2026-09-23 按库里真实的 76 个项目实测：加了「立项总预算」「项目累计支出」
     两列之后，明细段全长从 5,049 字涨到 5,952 字。上限留在 5000 的话装得下
     62/76 行——截掉 14 个项目，而这一段存在的理由就是「让模型点得出名字」，
     截掉的那些它一个都点不出来。

     下限取 5,900（实测值留一点余量）。真要往下调，先拿 76 个项目重新量一遍。 */
  const src = fs.readFileSync(path.join(__dirname, '..', 'static', 'bridge-ai.js'), 'utf8');
  const detail = Number((src.match(/var AI_DETAIL_LIMIT = (\d+)/) || [])[1]);
  const prompt = Number((src.match(/var AI_PROMPT_LIMIT = (\d+)/) || [])[1]);
  assert.ok(detail >= 5900,
    'AI_DETAIL_LIMIT = ' + detail + '，装不下 76 个项目的明细（实测需 5,952 字）');
  assert.ok(prompt <= 8000 - 300,
    'AI_PROMPT_LIMIT 要给服务端 MAX_PROMPT_CHARS = 8000 留余量');
  assert.ok(detail < prompt, '明细段上限不能比总长兜底还大');
});

test('明细段装得满时按整行截断，并说明截到第几行', async () => {
  /* 超了要整行截、并留一句「共 N 行、到第几行为止」——切半行的话模型会把
     残缺的项目号当成真的。这条用宽行把上限撑爆来验证截断本身还在工作。 */
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = clone(BOARD_DATA);
  data.projects = [];
  for (let i = 0; i < 200; i++) {
    data.projects.push({
      code: 'PJ' + String(1000 + i), name: '硫代硫酸钠注射液' + i,
      dept: '化学研究一室', owner: '杨琳', stage: '申报资料撰写及稳定性考察',
      prio: i + 1, prioCat: '（待）已申报', big: '制剂', sub: '复杂制剂', mkt: '中国',
      cr: 50, totB: 1832.96, totS: 2389.78, totR: 999, yrB: 77.5, yrS: 147.72,
    });
  }
  env.sandbox.D = data;
  env.sandbox.S = { role: '所长', asOf: '2026-06' };
  installVis(env, data);
  withBoard(env);
  env.sandbox.aiFacts = () => '【口径】截止月 2026-09。';
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(/（明细共 200 行，此处到第 \d+ 行为止）/.test(prompt), '截断要说清截到哪');
  assert.ok(prompt.length < 8000, '服务端 MAX_PROMPT_CHARS = 8000，超了整个请求 422');
  const lines = prompt.split(String.fromCharCode(10)).filter((l) => /^PJ\d+\|/.test(l));
  lines.forEach((l) => {
    assert.strictEqual(l.split('|').length, 15, '整行截断，不能切出半行：' + l);
  });
});

test('没有立项总预算的行，比率给横杠但金额照给', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withData(env);
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.strictEqual(detailCell(prompt, 'FC181', '立项预算使用率%'), '-');
  assert.strictEqual(detailCell(prompt, 'FC181', '立项总预算'), '-', '没填就是没填');
  assert.strictEqual(detailCell(prompt, 'FC181', '项目累计支出'), '40',
    '花了多少是知道的，别因为没预算就把它一起藏起来');
});

test('明细走看板的可见范围函数，不把越权项目塞进 prompt', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env, { role: '科室主任', dept: '化学研究一室' });
  env.sandbox.visProjects = () => [data.projects[0]];    // 看板按科室过滤后只剩一个
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.indexOf('WT2206') >= 0);
  assert.strictEqual(prompt.indexOf('FC181'), -1, '读 D.projects 就会漏出别的科室的项目');
});

test('问题页与风险页的明细带责任人和原始描述', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withData(env);
  await reanalyze(env, 'issues', () => '<div>问题要点</div>');
  await reanalyze(env, 'risk', () => '<div>风险要点</div>');
  const [issues, risk] = aiCalls(env).map((c) => c.body.prompt);
  assert.strictEqual(detailCell(issues, 'FC181', '责任人'), '张瑜1');
  assert.ok(detailCell(issues, 'FC181', '问题描述').indexOf('设备交付延迟') === 0,
    '描述给原文（长了才截断）');
  assert.strictEqual(detailCell(issues, 'FC181', '目标闭环月'), '2026-09');
  assert.strictEqual(detailCell(risk, 'FC181', '风险类型'), '设备交付进度');
  assert.strictEqual(detailCell(risk, 'FC181', '说明'), '滞后');
});

test('人员页明细给科室与人员，科室主任只看本科室', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env, { role: '科室主任', dept: '化学研究一室' });
  env.sandbox.visProjects = () => [data.projects[0]];
  await reanalyze(env, 'staff', () => '<div>人员要点</div>');
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.indexOf('【科室】科室|人数|主任') >= 0);
  assert.ok(prompt.indexOf('化学研究一室|27|王五') >= 0);
  assert.ok(prompt.indexOf('杨琳|化学研究一室|项目经理|是') >= 0);
  assert.strictEqual(prompt.indexOf('药理室'), -1, '别的科室不该出现在本科室主任的 prompt 里');
});

test('明细按行截断，prompt 总长不越过服务端 8000 上限', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env);
  const many = [];
  for (let i = 0; i < 400; i += 1) many.push(Object.assign({}, data.projects[0], { code: 'P' + i }));
  env.sandbox.visProjects = () => many;
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.length <= 8000, '超了服务端是 422，整个面板会直接失败，实际 ' + prompt.length);
  assert.ok(prompt.indexOf('此处到第') >= 0, '截断要说清楚');
  assert.ok(prompt.indexOf('【输出要求】') >= 0, '截断不能把输出要求挤掉');
});

test('看板数据还没注入时不带明细段，prompt 照样发得出去', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.strictEqual(prompt.indexOf('【明细】'), -1);
  assert.ok(prompt.indexOf('WT2206(178%)') >= 0, '要点段不受影响');
});

test('分析请求带上页签和截止月，缓存键才能跨数据变动复用', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.S = { asOf: '2026-06' };
  await reanalyze(env, 'cost', () => RULE_HTML);
  const body = aiCalls(env)[0].body;
  assert.strictEqual(body.page, 'cost');
  assert.strictEqual(body.asOf, '2026-06');
  assert.strictEqual(body.refresh, true);
});

test('读缓存用的页签与截止月，和写缓存是同一把钥匙', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.S = { asOf: '2026-06' };
  await paint(env, 'risk', () => RULE_HTML);
  const url = cacheCalls(env)[0].url;
  assert.ok(url.indexOf('page=risk') > 0, url);
  assert.ok(url.indexOf('asOf=2026-06') > 0, url);
});

test('刚算出来的结论也标上分析时间', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论', at: '2026-09-16T01:23:00+00:00' });
  withBoard(env);
  const html = await reanalyze(env, 'cost', () => RULE_HTML);
  assert.ok(/分析于 \d\d-\d\d \d\d:\d\d/.test(html), '结论会一直用到下次重新分析，不标时间看不出新旧');
});

/* ---- AI 对话抽屉 ---- */

/* SSE 打桩：按 chunks 逐块吐，stream 的每一块是「event: x\ndata: {...}\n\n」。 */
function sseBody(chunks) {
  const encoder = new TextEncoder();
  let i = 0;
  return {
    getReader() {
      return {
        read() {
          if (i >= chunks.length) return Promise.resolve({ done: true });
          return Promise.resolve({ done: false, value: encoder.encode(chunks[i++]) });
        },
      };
    },
  };
}

const sseDelta = (text) => 'event: delta\ndata: ' + JSON.stringify({ text }) + '\n\n';
const sseDone = () => 'event: done\ndata: {"chars":1}\n\n';
const sseError = (message) => 'event: error\ndata: ' + JSON.stringify({ message }) + '\n\n';

function withChat(env, chunks, status) {
  env.sandbox.TextDecoder = TextDecoder;
  env.sandbox.AbortController = AbortController;
  const nativeFetch = env.sandbox.fetch;
  env.sandbox.fetch = function (url, options) {
    if (url === '/api/ai/chat') {
      env.calls.push({ url, method: 'POST', body: JSON.parse(options.body) });
      if (status && status >= 400) {
        return Promise.resolve({ ok: false, status, json: () => Promise.resolve({ detail: '模型服务不可达或超时' }) });
      }
      return Promise.resolve({ ok: true, status: 200, body: sseBody(chunks || [sseDelta('好的'), sseDone()]) });
    }
    return nativeFetch.call(this, url, options);
  };
  withBoard(env);
  return env.made;
}

const chatCalls = (env) => env.calls.filter((c) => c.url === '/api/ai/chat');
/* 抽屉里最后一条消息就是本轮回答。 */
const lastMsg = (made) => made.cxMsgs.children[made.cxMsgs.children.length - 1];

/* 走真实入口：往输入框打字 + 回车，不给生产代码开测试后门。 */
function type(env, question) {
  const input = env.made.cxInput;
  input.value = question;
  input.onkeydown({ key: 'Enter', shiftKey: false, preventDefault() {} });
}

async function ask(env, question) {
  type(env, question);
  for (let i = 0; i < 12; i += 1) await tick();
}

test('提问把可见范围内的明细一起送给服务端，模型才答得出具体项目', async () => {
  const env = makeEnv(clone(BASE));
  const data = clone(BOARD_DATA);
  env.sandbox.D = data;
  env.sandbox.S = { role: '所长', asOf: '2026-06', page: 'issues' };
  /* AI 明细只认可见范围函数，取不到就给空。所长能看全部，原样返回。 */
  installVis(env, data);
  const made = withChat(env);
  env.sandbox.aiFacts = () => '【口径】截止月 2026-06。';

  await ask(env, '哪些项目超支了？');
  const body = chatCalls(env)[0].body;
  assert.strictEqual(body.question, '哪些项目超支了？');
  assert.strictEqual(body.page, 'issues', '当前页签当提示带过去');
  assert.strictEqual(body.asOf, '2026-06');
  assert.ok(body.context.indexOf('【口径】') >= 0, '汇总口径要带上，明细可能被截断');
  assert.ok(body.context.indexOf('WT2206|硫代硫酸钠注射液') >= 0, '项目明细');
  assert.ok(body.context.indexOf('【年度目标】') >= 0, '对话要能答年度目标，面板没有这一页');
  assert.ok(body.context.indexOf('【问题闭环】') >= 0);
  assert.ok(body.context.indexOf('【风险预警】') >= 0);
  assert.ok(body.context.indexOf('【科室编制与人员名册】') >= 0);
  assert.ok(nodeText(lastMsg(made)).indexOf('好的') >= 0, '回答要显示出来');
});

test('对话上下文走可见范围函数，不把越权项目送出去', async () => {
  const env = makeEnv(clone(BASE));
  const data = clone(BOARD_DATA);
  env.sandbox.D = data;
  env.sandbox.S = { role: '科室主任', dept: '化学研究一室', asOf: '2026-06' };
  withChat(env);
  env.sandbox.visProjects = () => [data.projects[0]];   // 看板按科室过滤后只剩一个
  env.sandbox.visGoals = () => [];
  env.sandbox.visIssues = () => [];
  env.sandbox.visRisks = () => [];

  await ask(env, '有哪些项目');
  const context = chatCalls(env)[0].body.context;
  assert.ok(context.indexOf('WT2206') >= 0);
  assert.strictEqual(context.indexOf('FC181'), -1, '直接读 D.projects 就会把别的科室的项目送出去');
  assert.strictEqual(context.indexOf('药理室'), -1, '人员段也按本科室过滤');
});

test('科室主任名单先保底，额度再紧也不能被挤掉', async () => {
  /* 2026-09-23：模型在超支建议里点名「化学研究三室（牛坡）、化学研究一室（李彬）」，
     两个名字上下文里根本没有。主任名单原本混在排最后的 staff 段里，额度不够整段跳过，
     模型手上没名单就从项目负责人里凑了几个。 */
  const env = makeEnv(clone(BASE));
  const data = clone(BOARD_DATA);
  env.sandbox.D = data;
  env.sandbox.S = { role: '所长', asOf: '2026-06' };
  withChat(env);
  installVis(env, data);
  await ask(env, '各科室主任是谁');
  const context = chatCalls(env)[0].body.context;
  assert.ok(context.indexOf('科室与主任名单') >= 0, '保底段必须在');
  assert.ok(context.indexOf('王五') >= 0, '主任名字要给到模型');
  assert.ok(context.indexOf('科室与主任名单') < context.indexOf('项目主数据'),
    '保底档排在竞争档前面');
});

test('额度只够一两段时，被丢掉的是后面的明细，不是主任名单', async () => {
  const env = makeEnv(clone(BASE));
  const data = clone(BOARD_DATA);
  env.sandbox.D = data;
  env.sandbox.S = { role: '所长', asOf: '2026-06' };
  withChat(env);
  installVis(env, data);
  /* 口径摘要撑到几乎占满额度：剩下的钱只够保底档。 */
  env.sandbox.aiFacts = () => '口'.repeat(57200);
  await ask(env, '各科室主任是谁');
  const context = chatCalls(env)[0].body.context;
  assert.ok(context.indexOf('王五') >= 0, '主任名单是保底的，额度再紧也得在');
  assert.strictEqual(context.indexOf('风险预警'), -1, '排在后面的明细段该被丢掉');
});

test('人员名册留在竞争档，不跟着保底', async () => {
  /* 名册是变长的（154 行）。保底它就会把项目明细挤掉，那是更严重的损失。 */
  const src = fs.readFileSync(path.join(__dirname, '..', 'static', 'bridge-ai.js'), 'utf8');
  const pinned = src.slice(src.indexOf('var CHAT_PINNED = ['),
                           src.indexOf('var CHAT_SECTIONS = ['));
  assert.ok(pinned.indexOf("'depts'") >= 0, '保底档要有科室表');
  assert.strictEqual(pinned.indexOf("'staff'"), -1, '人员名册不该进保底档');
});

test('保底的科室段只给科室与主任，不带人员名册', () => {
  const env = makeEnv(clone(BASE));
  const data = clone(BOARD_DATA);
  env.sandbox.D = data;
  env.sandbox.S = { role: '所长' };
  const lines = env.sandbox.__PMB__.detailLinesForTest('depts');
  assert.strictEqual(lines[0], '科室|人数|主任');
  assert.ok(lines.join('|').indexOf('王五') >= 0);
  assert.strictEqual(lines.join('|').indexOf('项目经理'), -1, '岗位是人员名册的列，不该混进来');
  assert.strictEqual(lines.join('|').indexOf('药理室'), -1, '口径同人员页：只算 inEff 的科室');
});

test('流式回答逐块渲染，markdown 拼成 DOM 而不是塞 innerHTML', async () => {
  const env = makeEnv(clone(BASE));
  const made = withChat(env, [
    sseDelta('### 结论\n'),
    sseDelta('- **WT2206** 超支 '),
    sseDelta('178%\n- FC181 无预算\n'),
    sseDone(),
  ]);

  await ask(env, '超支情况');
  const answer = lastMsg(made);
  assert.ok(nodeText(answer).indexOf('WT2206') >= 0);
  assert.strictEqual(nodeText(answer).indexOf('**'), -1, 'markdown 记号要吃掉，不能原样显示');
  assert.strictEqual(nodeText(answer).indexOf('###'), -1);
  const tags = answer.children.map((c) => c.tagName);
  assert.ok(tags.indexOf('H4') >= 0 || tags.indexOf('H5') >= 0, '### 要渲染成小标题');
  assert.ok(tags.indexOf('UL') >= 0, '要点要渲染成列表');
});

test('分块正好切在只有「- 」的那一瞬，页面不会转死', async () => {
  /* 2026-09-20 线上：回答里「**说明：**」后面接无序列表，抽屉渲染到这儿整页卡死。
     每来一块 delta 就把累计文本整篇重渲染一次，缓冲区停在「标记到了、正文还没到」
     的一瞬时，进列表的判断（标记 + 空白）和吃一行的判断（后面还得有正文）对不上，
     i 不推进，renderMarkdown 原地空转，主线程再也回不来，后面的 delta 也进不去。
     假 DOM 这里加个 createElement 预算：真空转会一直建 <ul>，撞上预算就抛错，
     用例是失败而不是把整个测试进程挂住。 */
  const env = makeEnv(clone(BASE));
  const made = withChat(env, [
    sseDelta('**说明：**\n'),
    sseDelta('- '),
    sseDelta('数据里只有使用率百分比\n- 超支最多的是 SU083-A\n'),
    sseDone(),
  ]);
  const createElement = env.sandbox.document.createElement;
  let budget = 20000;
  env.sandbox.document.createElement = function (tag) {
    if ((budget -= 1) < 0) throw new Error('renderMarkdown 空转了：建到两万个节点还没画完');
    return createElement.call(this, tag);
  };

  await ask(env, '哪些项目立项预算超支了');
  const answer = lastMsg(made);
  assert.ok(nodeText(answer).indexOf('数据里只有使用率百分比') >= 0, '卡住的话后面几块根本画不出来');
  assert.ok(nodeText(answer).indexOf('超支最多的是 SU083-A') >= 0);
  assert.ok(answer.children.map((c) => c.tagName).indexOf('UL') >= 0, '正文补齐后要是列表');
});

test('回答里的尖括号当文字渲染，不会变成标签', async () => {
  const env = makeEnv(clone(BASE));
  const made = withChat(env, [sseDelta('问题描述含 <img src=x onerror=alert(1)> 字样'), sseDone()]);
  await ask(env, '有什么问题');
  assert.ok(nodeText(lastMsg(made)).indexOf('<img src=x onerror=alert(1)>') >= 0,
    '原始数据里带尖括号很常见，必须走 textContent 而不是 innerHTML');
});

test('多轮对话把上一轮带上，但半截的回答不进历史', async () => {
  const env = makeEnv(clone(BASE));
  withChat(env, [sseDelta('第一轮答案'), sseDone()]);
  await ask(env, '第一个问题');
  await ask(env, '第二个问题');
  assert.deepStrictEqual(chatCalls(env)[1].body.history, [
    { role: 'user', content: '第一个问题' },
    { role: 'assistant', content: '第一轮答案' },
  ]);

  env.sandbox.fetch = ((native) => function (url, options) {
    if (url === '/api/ai/chat') {
      env.calls.push({ url, method: 'POST', body: JSON.parse(options.body) });
      return Promise.resolve({ ok: true, status: 200, body: sseBody([sseDelta('半截'), sseError('模型服务连接中断')]) });
    }
    return native.call(this, url, options);
  })(env.sandbox.fetch);
  await ask(env, '第三个问题');
  await ask(env, '第四个问题');
  const history = chatCalls(env)[3].body.history;
  assert.strictEqual(history.length, chatCalls(env)[2].body.history.length, '失败那轮不该让历史变长');
  assert.strictEqual(JSON.stringify(history).indexOf('半截'), -1,
    '中断的那轮不该进历史，否则模型会顺着残缺答案往下说');
});

test('流中途报错时把已生成的部分留住，并说明没答完', async () => {
  const env = makeEnv(clone(BASE));
  const made = withChat(env, [sseDelta('已经说到一半'), sseError('模型服务连接中断')]);
  await ask(env, '问点什么');
  const answer = lastMsg(made);
  assert.ok(nodeText(answer).indexOf('已经说到一半') >= 0, '已经生成的别丢');
  assert.ok(nodeText(answer).indexOf('未完整生成') >= 0);
  assert.ok(answer.classList.contains('err'));
});

test('请求直接失败时给出可读提示，而不是留空气泡', async () => {
  const env = makeEnv(clone(BASE));
  const made = withChat(env, null, 502);
  await ask(env, '问点什么');
  assert.ok(nodeText(lastMsg(made)).indexOf('模型服务不可达') >= 0);
});

test('上一条还在生成时不并发打模型', async () => {
  const env = makeEnv(clone(BASE));
  withChat(env);
  type(env, '第一个问题');
  type(env, '第二个问题');
  for (let i = 0; i < 12; i += 1) await tick();
  assert.strictEqual(chatCalls(env).length, 1);
});

/* ---- 弹窗开着时不许后台重绘 ---- */

/* 看板 render() 的第一行是 REG = {}，弹窗里每颗按钮的 onclick 都是 fire('rNNN')。
   读缓存返回后无条件 render 一次，就会把用户正开着的编辑弹窗打成哑巴。 */
function withModal(env, open) {
  const mask = { className: open ? 'on' : '' };
  mask.classList = {
    contains: (n) => mask.className.split(' ').includes(n),
    add(n) { mask.className = (mask.className + ' ' + n).trim(); },
    remove(n) { mask.className = mask.className.split(' ').filter((c) => c && c !== n).join(' '); },
    toggle(n, on) { if (on) this.add(n); else this.remove(n); },
  };
  env.sandbox.__elements.mask = mask;
  return mask;
}

test('弹窗开着的时候，读缓存回来不重绘——否则弹窗上的保存按钮会静默失效', async () => {
  const env = makeEnv(clone(BASE), null, { stored: '上次的结论' });
  withModal(env, true);
  const state = withBoard(env);
  const before = state.renders;
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  assert.strictEqual(state.renders, before, 'render() 会清空 REG，弹窗里的 fire(rNNN) 就找不到回调了');
});

test('弹窗一关就把欠的那次重绘补上', async () => {
  const env = makeEnv(clone(BASE), null, { stored: '上次的结论' });
  const mask = withModal(env, true);
  const state = withBoard(env);
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  const before = state.renders;
  mask.classList.remove('on');
  env.sandbox.closeModal();
  assert.strictEqual(state.renders, before + 1, '不然面板会一直停在「读取中…」');
});

test('没有弹窗时照常重绘', async () => {
  const env = makeEnv(clone(BASE), null, { stored: '上次的结论' });
  withModal(env, false);
  const state = withBoard(env);
  const before = state.renders;
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  assert.strictEqual(state.renders, before + 1);
});

/* ---- 过期文案 ---- */

test('编辑弹窗不再说「只保存在本机浏览器」——编辑早就落服务器了', () => {
  const env = makeEnv(clone(BASE));
  const shown = [];
  env.sandbox.modal = (title, html) => shown.push(html);
  withBoard(env);
  env.sandbox.modal('编辑年度目标进度',
    '<div class="hint">修改只保存在本机浏览器（覆盖层），不改动底单原文件；导出与日志会体现。清空实际完成日即视为未完成。</div>');
  assert.strictEqual(shown[0].indexOf('本机浏览器'), -1, '这句话会让人以为白改了');
  assert.ok(shown[0].indexOf('即时保存到服务器') >= 0);
  assert.ok(shown[0].indexOf('清空实际完成日即视为未完成') >= 0, '同一句里其余部分不能被吃掉');
});

test('「撤销本项目修改」按钮被摘掉，「保存」不受影响', () => {
  /* 它紧挨着「保存」，字面像是撤销刚才那一次改动，实际是把该项目历史上所有编辑
     一次清光再整页重载，而且没有二次确认。 */
  const env = makeEnv(clone(BASE));
  const shown = [];
  env.sandbox.modal = (title, html) => shown.push(html);
  withBoard(env);
  env.sandbox.modal('编辑项目信息 · SU083',
    '<div class="hint">保存后自动重算：立项/年度预算使用率。</div>' +
    "<button class='btn' onclick=\"fire('r12')\">保存</button> " +
    "<button class='btn gh' onclick=\"fire('r13')\">撤销本项目修改</button>");
  assert.strictEqual(shown[0].indexOf('撤销本项目修改'), -1);
  assert.ok(shown[0].indexOf('>保存</button>') >= 0, '同一行的保存按钮不能被顺手摘掉');
  assert.ok(shown[0].indexOf('保存后自动重算') >= 0, '提示文字也要留着');
});

test('年度目标弹窗的「撤销本条修改」也摘掉——表单系统里没有「退回我的全部修改」这个动作', () => {
  const env = makeEnv(clone(BASE));
  const shown = [];
  env.sandbox.modal = (title, html) => shown.push(html);
  withBoard(env);
  env.sandbox.modal('编辑年度目标进度',
    "<button class='btn' onclick=\"fire('r1')\">保存</button> " +
    "<button class='btn gh' onclick=\"fire('r2')\">撤销本条修改</button>");
  assert.strictEqual(shown[0].indexOf('撤销本条修改'), -1);
  assert.ok(shown[0].indexOf('>保存</button>') >= 0, '保存要留着');
});

test('按角色名写死的提示改成按权限位说话', () => {
  const env = makeEnv(clone(BASE));
  const said = [];
  const shown = [];
  env.sandbox.toast = (m) => said.push(m);
  env.sandbox.modal = (title, html) => shown.push(html);
  env.sandbox.tbl = () => '<div class="tw"><table></table></div>' +
    '<div class="sm muted">单击行看详情 ｜ 双击编辑需 PMO 或项目负责人角色</div>';
  withBoard(env);

  /* canEdit() 现在看的是宜搭的「填报任务 / 问题」权限位，科室主任有这个位也能编辑，
     再让人去要「PMO 或项目负责人角色」就是把人指到错的地方。 */
  env.sandbox.toast('需 PMO 或项目负责人角色才能编辑');
  env.sandbox.toast('正在调用本地 AI…');
  env.sandbox.toast('保存失败：本地存储已满');
  assert.strictEqual(said.filter((m) => m.indexOf('PMO 或项目负责人角色') >= 0).length, 0, said.join(' / '));
  assert.ok(said[0].indexOf('「填报任务 / 问题」权限') >= 0);
  assert.strictEqual(said[1].indexOf('本地'), -1, '模型早就搬到服务端了');
  assert.strictEqual(said[2].indexOf('本地存储'), -1, '编辑落服务器，跟本地配额无关');

  assert.strictEqual(env.sandbox.tbl('iss', [], []).indexOf('PMO 或项目负责人角色'), -1,
    '表格底下那行提示同样要改');

  env.sandbox.modal('下达批示', '<div class="hint">只有董事长 / 所长可下达批示。</div>');
  assert.strictEqual(shown[0].indexOf('只有董事长 / 所长'), -1, 'Admin 也有下达批示权限');
  assert.ok(shown[0].indexOf('「下达批示」权限') >= 0);
});

test('可见范围没解析出来时，不让人去点一个已经不存在的下拉', () => {
  /* 看板会说「请在右上角选择科室」，但那个下拉早被换成只读徽章了，照着做做不到。 */
  const data = clone(BASE);
  data.bootstrap.dept = null;          // 钉钉通讯录里没对上
  const env = makeEnv(data);
  const wrap = { innerHTML: '<div class="hint">请在右上角选择科室，以确定数据可见范围。</div>' };
  env.sandbox.__elements.wrap = wrap;
  withBoard(env);
  env.sandbox.render();
  assert.strictEqual(wrap.innerHTML.indexOf('请在右上角选择'), -1);
  assert.ok(wrap.innerHTML.indexOf('未能识别你的所属科室') >= 0);
  assert.ok(wrap.innerHTML.indexOf('FZ-权限配置表维护') >= 0, '要说清去哪儿改');
});

test('可见范围正常时不装这个补丁，render 不被包一层', () => {
  const env = makeEnv(clone(BASE));      // dept 是「化学研究一室」
  const wrap = { innerHTML: '<div class="hint">请在右上角选择科室，以确定数据可见范围。</div>' };
  env.sandbox.__elements.wrap = wrap;
  withBoard(env);
  env.sandbox.render();
  assert.ok(wrap.innerHTML.indexOf('请在右上角选择') >= 0, '正常情况下不该有额外开销');
});

test('要替换的原文必须在 board.html 里真实存在——换一版看板副本就会静默失效', () => {
  /* 这是文本替换，匹配不上就悄悄不生效、旧文案原地复活，页面上看不出任何异常。
     所以把「原文还在不在」钉成用例：换新版 V6 副本时这里先红，而不是等用户来问。 */
  const board = fs.readFileSync(path.join(__dirname, '..', 'static', 'board.html'), 'utf8');
  const froms = [...BRIDGE.matchAll(/from: '([^']+)'/g)].map((m) => m[1]);
  assert.ok(froms.length >= 2, '至少登记了编辑弹窗与导入面板两句');
  froms.forEach((text) => {
    assert.ok(board.includes(text), 'board.html 里找不到这句原文，替换会静默失效：' + text.slice(0, 30));
  });

  /* 要摘掉的按钮同理：按文字匹配，看板改一个字就摘不掉了，还不报错。 */
  /* 非贪婪要匹配到 `];`，不能只写 `]` —— 注释里的 EDITS.projects[code] 会先把它截断。 */
  const drops = (BRIDGE.match(/var DROP_BUTTONS = \[([\s\S]*?)\n\s*\];/) || ['', ''])[1];
  const labels = [...drops.matchAll(/^\s*'([^']+)'/gm)].map((m) => m[1]);
  assert.ok(labels.length >= 1, '至少登记了一颗要摘的按钮');
  labels.forEach((label) => {
    assert.ok(board.includes('>' + label + '</button>'),
      'board.html 里已经没有这颗按钮了，登记的文字该更新：' + label);
  });
  /* 反过来也查一遍：看板里凡是提「本机浏览器」的地方都得被登记，别漏第三处。 */
  const mentions = board.match(/[^'"<>]{0,10}本机浏览器[^'"<>]{0,60}/g) || [];
  mentions.forEach((seg) => {
    assert.ok(froms.some((f) => seg.includes(f) || f.includes(seg.trim())),
      '这句还在说数据只存在本机，但没登记替换：' + seg.trim().slice(0, 40));
  });
});

test('导入面板的「只影响本机浏览器」同样改掉', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.pgData = () => '<p>导入只影响本机浏览器，不改动原始底单文件。</p>';
  withBoard(env);
  const html = env.sandbox.pgData();
  assert.strictEqual(html.indexOf('本机浏览器'), -1);
  assert.ok(html.indexOf('整表覆盖服务器上的底单') >= 0);
});

/* ---- 问题台账：描述列换行 ---- */

test('问题描述整段展示，不再截成省略号', () => {
  const env = makeEnv(clone(BASE));
  const long = '双腔袋项目，1）要求任总下周拿出两套工艺（最终灭菌 vs 袋子辐照灭菌+无菌灌装）的详细工艺图、成本测算与风险评估；2）确认灌装线产能。';
  env.sandbox.esc = (text) => String(text);
  env.sandbox.issCols = () => [
    { k: 'desc', t: '问题描述', r: (r) => '<span class="el2" title="' + r.desc + '">' + r.desc + '</span>' },
    { k: 'resp', t: '责任人', r: (r) => '<span class="el sm">' + r.resp + '</span>' },
    { k: 'prio', t: '优先级', cls: 'ctr' },
  ];
  withBoard(env);

  const cols = env.sandbox.issCols();
  const desc = cols.filter((c) => c.k === 'desc')[0];
  const html = desc.r({ desc: long });
  assert.strictEqual(html.indexOf('el2'), -1, '.el2 是定宽 + nowrap + 省略号，正是要去掉的那个');
  assert.ok(html.indexOf('两套工艺') >= 0 && html.indexOf('确认灌装线产能') >= 0, '整段都要在');
  assert.strictEqual(desc.cls, 'iw-desc', '列宽与换行靠这个类名，配的 CSS 只作用于问题台账');

  const resp = cols.filter((c) => c.k === 'resp')[0];
  assert.strictEqual(resp.r({ resp: '胡和平、吴明蓉、管静' }).indexOf('class="el '), -1, '责任人常是多人串，也不该截');
  assert.strictEqual(cols.filter((c) => c.k === 'prio')[0].cls, 'ctr iw-prio', '原有的对齐类要保留');
});

test('定宽规则选得中 board.html 里真 tbl() 吐出来的那个容器', () => {
  /* 这条必须拿真 tbl() 跑。上一版用的是手写桩 '<div class="tw">'，而 board.html 的
     tbl() 早就改成吐 '<div class="tw" data-tbl="iss">' 了——桩没跟着改，桥接层那句
     html.replace 匹配不上、定宽静默失效，测试却一路绿着。现在规则直接选 data-tbl，
     桩也换成真货：board.html 再动这个容器，这里就会红。 */
  const env = makeEnv(clone(BASE));
  env.sandbox.esc = (text) => String(text);
  env.sandbox.canEdit = () => false;
  env.sandbox.TBLREG = {};
  env.sandbox.SORT = {};
  env.sandbox.issCols = () => [];          // widenIssueDesc 拿不到它就整段跳过，样式也不会注入
  vm.runInContext(boardFn('tbl'), env.context);
  withBoard(env);

  const html = env.sandbox.tbl('iss', [{ k: 'desc', t: '问题描述' }], [{ desc: '有一行才画得出表' }]);
  const container = /<div class="tw"[^>]*>/.exec(html);
  assert.ok(container, 'tbl() 应该吐出 .tw 容器：' + html.slice(0, 120));
  assert.ok(issueStyle(env).indexOf('.tw[data-tbl="iss"] table{table-layout:fixed;min-width:') >= 0,
    '注入的定宽规则长这样');
  assert.ok(/^<div class="tw"[^>]*\sdata-tbl="iss"/.test(container[0]),
    '规则靠 data-tbl 命中，真 tbl() 必须带这个属性：' + container[0]);
});

test('台账定宽的下限够放得下问题描述', () => {
  /* 固定布局下「问题描述」吃的是「容器宽 - 其余列合计」。钉钉内置浏览器左边多一条
     侧栏，容器比桌面窄一百多像素，这一列当场被压成一个字宽，表头文字都挤没了。
     下限就是为这个加的。以后加一列、或把哪一列调宽，这条会红——到时要么抬下限，
     要么从别处收，不能让描述列再被挤没。 */
  const css = fs.readFileSync(path.join(__dirname, '..', 'static', 'bridge-ui.js'), 'utf8');
  const floor = Number(css.split('table-layout:fixed;min-width:')[1].split('px')[0]);
  let fixed = 0;
  css.split('th.iw-').slice(1).forEach((part) => {
    const head = part.split('}')[0];
    if (head.indexOf('{width:') < 0) return;   // 换行规则那几条不带宽度，跳过
    fixed += Number(head.split('{width:')[1].split('px')[0]);
  });
  assert.ok(fixed > 0, '没解析到任何列宽');
  const desc = Number(css.split('th.iw-desc{width:')[1].split('px')[0]);
  assert.ok(desc >= 320, '问题描述至少 320px，现在是 ' + desc);
  assert.ok(floor >= fixed,
    '下限不能小于各列合计，否则固定布局会按比例把每列压窄（下限 ' + floor + '、合计 ' + fixed + '）');
});

test('描述里的尖括号照旧转义，换行改造不能顺手开个注入口', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.issCols = () => [
    { k: 'desc', t: '问题描述', r: (r) => '<span class="el2">' + env.sandbox.esc(r.desc) + '</span>' },
  ];
  withBoard(env);
  /* withBoard 把 esc 打成了恒等函数，转义用例得在它之后换成真的那版。这里必须用
     board.html 的真 esc：手抄一份的话，真 esc 哪天少转一个字符，这条注入防护照样绿。 */
  vm.runInContext(boardFn('esc'), env.context);
  const desc = env.sandbox.issCols().filter((c) => c.k === 'desc')[0];
  assert.strictEqual(desc.r({ desc: '<img src=x>' }), '&lt;img src=x&gt;');
  assert.strictEqual(desc.r({ desc: '" onerror="alert(1)' }), '&quot; onerror=&quot;alert(1)',
    '双引号也得转：描述是直接往 title="…" 里塞的');
});

/* ---- 成本底单下架 ---- */

test('成本底单从导入下拉里摘掉', () => {
  /* 下拉是 Object.keys(IMPMAP) 生成的，删掉键就没了。 */
  const env = makeEnv(clone(BASE));
  env.sandbox.IMPMAP = JSON.parse(JSON.stringify(IMPMAP_REAL));
  withBoard(env);
  assert.ok(!('成本底单' in env.sandbox.IMPMAP), Object.keys(env.sandbox.IMPMAP).join(' | '));
  assert.ok('项目主数据底单' in env.sandbox.IMPMAP, '别的底单不能跟着没了');
});

test('数据中心那张清单和导出按钮里的成本底单也摘掉', () => {
  /* 这两处是写死的字符串，不在 IMPMAP 里。 */
  const env = makeEnv(clone(BASE));
  env.sandbox.pgData = () => '<table><tr><td>项目主数据底单</td><td>75</td></tr>' +
    '<tr><td>成本底单</td><td>201</td><td><button>下载模板</button></td></tr></table>' +
    '<button class="btn gh" onclick="expCsv(\'cost\')">成本底单</button>' +
    '<button class="btn gh" onclick="expCsv(\'monthly\')">月度累计支出</button>';
  withBoard(env);
  const html = env.sandbox.pgData();
  assert.strictEqual(html.indexOf('成本底单'), -1, html);
  assert.ok(html.indexOf('项目主数据底单') >= 0, '只摘成本底单那一行');
  assert.ok(html.indexOf("expCsv('monthly')") >= 0, '别的导出按钮要留着');
});

/* ---- 筛选多选 + 科室排序（bridge 第 12 节） ---- */

/* 三个页面函数是整函数替换的，跑它们得把 V6 运行时那一圈全局函数都摆出来。
   先摆桩、再触发 DOMContentLoaded，多选替换和科室排序才装得上。 */
/* 抠出 board.html 里一个顶层 var 声明。跟 boardFn 同一个用意：跑真货。
   手抄一份 PRIO_CATS / DEV_COLS 的话，看板改了取值这里照样绿。 */
function boardVar(name) {
  const at = BOARD_HTML.indexOf('\nvar ' + name + ' = ');
  if (at < 0) throw new Error('board.html 里没有顶层 var ' + name + '()，接口已经变了');
  /* 数括号配平，不按行截：DEV_COLS 这种数组声明跨好几行，截一行拿到的是半截语法，
     报出来的是「Unexpected end of input」，跟真正的问题差着十万八千里。 */
  let depth = 0;
  let end = -1;
  for (let i = at; i < BOARD_HTML.length; i++) {
    const ch = BOARD_HTML[i];
    if (ch === '{' || ch === '[' || ch === '(') depth += 1;
    else if (ch === '}' || ch === ']' || ch === ')') depth -= 1;
    else if (ch === ';' && depth === 0) { end = i + 1; break; }
  }
  if (end < 0) throw new Error('找不到 var ' + name + ' 的结尾');
  const src = BOARD_HTML.slice(at + 1, end);
  /* 数括号不认字符串里的括号，抠多抠少都可能。编译一次当自检，
     宁可在这儿炸，也别把截了一半的源码塞进沙箱。 */
  new vm.Script(src, { filename: 'board.html:' + name });
  return src;
}

/* 页面函数要用到的 board.html 小件：优先度的筛选排序、纠偏取数、问题的年月筛选。
   页面测试要的是真实现，不是替身——打了桩，看板改了口径这几页照样绿。 */
const PAGE_FNS = ['projOf', 'devOf', 'prioSort', 'prioOfCode', 'gantSort', 'prioCell', 'prioRow',
                  'prioHit', 'withCtx', 'yearOf', 'monthOf', 'issueYears', 'zhSort'];
const PAGE_VARS = ['PRIO_CATS', 'MKTS', 'PRIO_COL', 'DEV_COLS', 'ISSUE_MONTHS'];

function withPages(env, extra) {
  env.sandbox.pgProgress = () => 'NATIVE_PROGRESS';
  env.sandbox.pgCost = () => 'NATIVE_COST';
  env.sandbox.pgStaff = () => 'NATIVE_STAFF';
  env.sandbox.pgIssues = () => 'NATIVE_ISSUES';
  env.sandbox.viewRows = () => [];
  Object.assign(env.sandbox, {
    esc: (s) => String(s == null ? '' : s),
    save: () => {},
    render: () => {},
    closeModal: () => {},
    kpi: (t, v, s) => '<div class="k">' + t + '|' + v + '|' + (s || '') + '</div>',
    sec: (t, body) => '<section>' + t + '|' + (body || '') + '</section>',
    tbl: () => '',
    fmt: (v) => (v == null ? '' : String(v)),
    sum: (rows, fn) => rows.reduce((a, r) => a + (fn(r) || 0), 0),
    by: () => () => 0,
    bar: (v) => 'b' + v,
    pc: (v) => (v == null ? '—' : v + '%'),
    isAll: () => true,
    uniq: (arr) => Array.from(new Set(arr)),
    chDonut: () => '', chHBar: () => '', chBar: () => '', chGantt: () => '',
    todoSpan: (c, t) => t,
    stTag: (s) => s,
    projModal: () => {}, editProject: () => {}, editGoal: () => {},
    editDept: () => {}, editPerson: () => {}, personDrill: () => {},
    costDrill: () => {}, drillGoals: () => {}, drill: () => {},
    reg: (fn) => 'R' + (withPages.regNo = (withPages.regNo || 0) + 1),
    fire: () => {},
    done: (g) => !!g.fin,
    dueBy: () => false,
    asOfEnd: () => new Date('2026-08-31T00:00:00'),
    achieveNow: () => [],
    aiProgress: () => '', aiCost: () => '', aiStaff: () => '',
    aiIssues: () => '',
    /* 问题闭环那一页要的：ym 判逾期、issCols 给表头，其余是同页的弹窗入口。 */
    ym: (v) => String(v || '').slice(0, 7),
    issCols: () => [],
    issDrill: () => {}, issDetail: () => {}, editIssue: () => {}, newIssue: () => {},
    lvTag: (v) => v,
    canEdit: () => false,
    projScore: () => 0,
    stageList: () => ['已获批', '发补阶段、已获批'],
    deptList: () => (env.sandbox.D.depts || []).filter((d) => d.inEff).map((d) => d.dept),
    visProjects: () => env.sandbox.D.projects || [],
    visGoals: () => env.sandbox.D.goals || [],
    visIssues: () => env.sandbox.D.issues || [],
    visRisks: () => [],
  }, extra || {});
  /* 项目进度和成本分析都要读 D.meta.subtypes 画「子类」下拉。用例大多只关心自己那几行
     数据，没给 meta 的补一个默认——否则每加一个用到它的筛选，所有夹具都得跟着改一遍。 */
  const bag = env.sandbox.D || (env.sandbox.D = {});
  bag.meta = Object.assign({ subtypes: { 制剂: ['普通制剂', '复杂制剂'], 原料药: ['原料药'] } },
    bag.meta || {});
  /* 优先度的筛选与列用 board.html 的真实现：桥接层的 multiCost / multiProgress 直接调它们，
     这里打桩的话，看板改了口径这两页照样绿。放在 Object.assign 之后——projOf 要读 D。 */
  PAGE_FNS.forEach((name) => vm.runInContext(boardFn(name), env.context));
  PAGE_VARS.forEach((name) => vm.runInContext(boardVar(name), env.context));
  env.sandbox.__fire('DOMContentLoaded');
  /* applyAI 会把 window.aiBox 换成走服务端的那个；页面测试只要个安静的替身。 */
  env.sandbox.aiBox = () => '';
  return env;
}

const MS_DEPTS = [
  { dept: '化学研究三室', inEff: true, n: 27 },
  { dept: '药理室', inEff: true, n: 4 },
  { dept: '化学研究一室', inEff: true, n: 49 },
  { dept: '(未分配·所级)', inEff: false, n: 3 },
  { dept: '化学研究四室', inEff: true, n: 31 },
  { dept: '化学研究二室', inEff: true, n: 34 },
];

test('科室按 一室→二室→三室→四室→药理室 排，未分配垫底', () => {
  /* 库里 depts 的行序是 三室/一室/二室/四室/药理室，装载顺序不该决定展示顺序。 */
  const env = makeEnv(clone(BASE));
  withPages(env, { D: { depts: JSON.parse(JSON.stringify(MS_DEPTS)) } });
  assert.deepStrictEqual(env.sandbox.D.depts.map((d) => d.dept), [
    '化学研究一室', '化学研究二室', '化学研究三室', '化学研究四室', '药理室', '(未分配·所级)',
  ]);
});

test('成本分析的科室是多选：勾一室和二室，三室的项目不进结果', () => {
  const env = makeEnv(clone(BASE));
  withPages(env, {
    D: {
      meta: { yearBudget: 1000, spendAll: 500, namedBudget: 800, otherBudget: 200,
              subtypes: { '制剂': ['普通制剂'], '原料药': ['改良新药'] } },
      projects: [
        { code: 'A1', name: '甲', dept: '化学研究一室', big: '制剂', sub: '普通制剂', totB: 10, totS: 5, totR: 50, yrB: 5, yrS: 3 },
        { code: 'A2', name: '乙', dept: '化学研究二室', big: '制剂', sub: '普通制剂', totB: 10, totS: 5, totR: 50, yrB: 5, yrS: 3 },
        { code: 'A3', name: '丙', dept: '化学研究三室', big: '原料药', sub: '改良新药', totB: 10, totS: 5, totR: 50, yrB: 5, yrS: 3 },
      ],
      depts: JSON.parse(JSON.stringify(MS_DEPTS)),
    },
    S: { f: { cdept: ['化学研究一室', '化学研究二室'] }, page: 'cost', asOf: '2026-08', role: '所领导' },
  });
  const html = env.sandbox.pgCost();
  assert.ok(html.indexOf('筛选出 <b>2</b> 个项目') >= 0, '一室+二室应筛出 2 个项目');
  assert.ok(html.indexOf('class="msel') >= 0, '下拉应换成多选控件');
  assert.ok(html.indexOf('value="化学研究二室" checked') >= 0, '二室那项应勾着');
  assert.strictEqual(html.indexOf("setF('cdept'"), -1, '旧的单选 select 不该再出现');
  /* 下拉里的科室顺序跟着排好 */
  const order = ['化学研究一室', '化学研究二室', '化学研究三室', '化学研究四室', '药理室']
    .map((d) => html.indexOf('value="' + d + '"'));
  assert.ok(order.every((i) => i >= 0), '五个科室都得在下拉里');
  assert.ok(order[0] < order[1] && order[1] < order[2] && order[2] < order[3] && order[3] < order[4],
    '顺序应为 一室→二室→三室→四室→药理室');
  /* 「导出当前视图」走同一条多选过滤 */
  assert.strictEqual(env.sandbox.viewRows('项目主数据底单').length, 2);
});

test('老状态里存的单值科室照样过滤（字符串当一项）', () => {
  const env = makeEnv(clone(BASE));
  withPages(env, {
    D: {
      meta: { subtypes: { '制剂': [], '原料药': [] } },
      projects: [
        { code: 'A1', dept: '化学研究一室', big: '制剂', sub: '' },
        { code: 'A3', dept: '化学研究三室', big: '制剂', sub: '' },
      ],
      depts: JSON.parse(JSON.stringify(MS_DEPTS)),
    },
    S: { f: { cdept: '化学研究一室' }, page: 'cost', asOf: '2026-08', role: '所领导' },
  });
  const html = env.sandbox.pgCost();
  assert.ok(html.indexOf('筛选出 <b>1</b> 个项目') >= 0);
  assert.ok(html.indexOf('化学研究一室<i class="msar"') >= 0, '按钮上直接显示那一个科室，箭头是 CSS 三角不是字符');
});

test('项目进度的科室和年度目标都是多选，KPI 小字写明等几项', () => {
  const env = makeEnv(clone(BASE));
  withPages(env, {
    D: {
      achieve: [{ goal: 'G1' }, { goal: 'G2' }],
      goals: [
        { code: 'A1', dept: '化学研究一室', goal: 'G1', inKpi: '是' },
        { code: 'A2', dept: '化学研究二室', goal: 'G2', inKpi: '是' },
        { code: 'A3', dept: '化学研究三室', goal: 'G1', inKpi: '是' },
      ],
      depts: JSON.parse(JSON.stringify(MS_DEPTS)),
      /* 年度目标身上没有优先度，筛选要回项目主数据上取，所以这张表必须在。 */
      projects: [{ code: 'A1' }, { code: 'A2' }, { code: 'A3' }],
    },
    S: { f: { pdept: ['化学研究一室', '化学研究二室'], pgoal: ['G1', 'G2'] }, page: 'progress', asOf: '2026-08', role: '所领导' },
  });
  const html = env.sandbox.pgProgress();
  assert.ok(html.indexOf('当前筛选出 <b>2</b> 项年度目标') >= 0, '三室那条不该进结果');
  assert.ok(html.indexOf('化学研究一室 等2个科室 · G1 等2项') >= 0, 'KPI 小字要点出选了几个');
  assert.ok(html.indexOf("mselClear('pdept','pgoal','gcat','gmkt','gbig','gsub')") >= 0,
    '清除筛选要一次清六个键：漏掉哪个，那个筛选就清不掉，而按钮说它清了');
  assert.ok(html.indexOf("setF('gran'") >= 0, '月度/季度/年度是视图切换，不能跟着变多选');
});

test('人员效率保留阶段多选，并用人效比双表替换投入交叉表', () => {
  const colsSeen = [];
  const env = makeEnv(clone(BASE));
  withPages(env, {
    tbl: (key, cols) => { colsSeen.push({key, titles:Array.from(cols, c => c.t)}); return ''; },
    D: {
      people: [],
      depts: [
        { dept: '化学研究一室', inEff: true, n: 10, director: '张三' },
        { dept: '化学研究二室', inEff: true, n: 5, director: '李四' },
      ],
      projects: [
        { code: 'A1', dept: '化学研究一室', stage: '发补阶段、已获批', team: ['甲'] },
        { code: 'A2', dept: '化学研究一室', stage: '已获批', team: ['甲'] },
        { code: 'A3', dept: '化学研究二室', stage: '待启动', team: ['乙'] },
      ],
    },
    S: { f: { sstage: ['已获批', '发补阶段、已获批'] }, page: 'staff', asOf: '2026-08', role: '所领导' },
  });
  const html = env.sandbox.pgStaff();
  assert.ok(html.indexOf('筛选出 <b>2</b> 个项目') >= 0, '「待启动」不该进结果');
  assert.deepStrictEqual(colsSeen.map(c => c.key), ['staffRatioSummary', 'staffRatioDetail', 'dept', 'ppl']);
  assert.ok(!html.includes('各科室 × 项目阶段 人员投入'));
  assert.ok(html.includes('各室项目综合工作量人效比'));
  assert.ok(html.includes('各室项目工作量明细'));
  assert.ok(!html.includes('返回人员效率'));
  assert.ok(colsSeen.find(c => c.key === 'dept').titles.includes('人均完成目标数'));
  assert.ok(!colsSeen.find(c => c.key === 'dept').titles.includes('人效比'));
});

test('人员效率两图取人效比总表，定位明细且缺失值不画成零', () => {
  const env = makeEnv(clone(BASE));
  let bars, ratios;
  withPages(env, {
    sec: (title, body, note) => title + body + (note || ''),
    chBar: rows => { bars = rows; return ''; },
    chHBar: rows => { ratios = rows; return ''; },
    D: {people:[], goals:[], projects:[], depts:[{dept:'化学研究一室',n:99,inEff:true}],
      staff_efficiency_summary:[
        {dept:'一室',headcount:51,actualHeadcount:49,researchN:13,ratio:2.15},
        {dept:'二室',headcount:36,actualHeadcount:33,researchN:9,ratio:1.93},
        {dept:'三室',actualHeadcount:28,researchN:4,ratio:null},
        {dept:'__all__',actualHeadcount:110,researchN:26,ratio:null}]},
    S:{f:{},page:'staff',role:'Admin',asOf:'2026-09'}
  });
  const html = env.sandbox.pgStaff();
  assert.deepStrictEqual(Array.from(bars, r => [r.label, r.value]), [['一室\n49人',13],['二室\n33人',9],['三室\n28人',4]]);
  assert.deepStrictEqual(Array.from(ratios, r => [r.label, r.value]), [['一室',2.15],['二室',1.93]]);
  assert.strictEqual(ratios[0].color, ratios[1].color, '不套用原年度目标的高低好坏着色');
  assert.ok(html.includes('三室：—'));
  const ratio = env.sandbox.__PMB__.staffEfficiency;
  bars[0].onClick();
  assert.strictEqual(ratio.filter.dept,'一室');
  assert.strictEqual(ratio.filter.stage,'在研');
  ratios[1].onClick();
  assert.strictEqual(ratio.filter.dept,'二室');
  assert.strictEqual(ratio.filter.stage,'');
  assert.ok(html.includes('人均完成目标数 = 已完成年度目标数'));
});

test('勾选项写进 S.f 并重画；面板在重画后还开着，点外面收起', () => {
  const env = makeEnv(clone(BASE));
  withPages(env, {
    D: {
      meta: { subtypes: { '制剂': [], '原料药': [] } },
      projects: [], depts: JSON.parse(JSON.stringify(MS_DEPTS)),
    },
    S: { f: {}, page: 'cost', asOf: '2026-08', role: '所领导' },
  });
  let renders = 0;
  env.sandbox.render = () => { renders += 1; };
  const checked = [{ value: '化学研究一室', checked: true }, { value: '化学研究二室', checked: true }];
  env.sandbox.mselPick({ target: { closest: () => ({ querySelectorAll: () => checked }) }, stopPropagation() {} }, 'cdept');
  assert.deepStrictEqual(Array.from(env.sandbox.S.f.cdept), ['化学研究一室', '化学研究二室']);
  assert.ok(renders >= 1, '勾一项就该重画');
  env.sandbox.mselToggle({ stopPropagation() {} }, 'cdept');
  assert.ok(env.sandbox.pgCost().indexOf('msel open') >= 0, '重画后面板应该还开着');
  env.sandbox.__fire('click');   // 没带 target 的点击 = 点到面板外面
  assert.strictEqual(env.sandbox.pgCost().indexOf('msel open'), -1, '点外面应收起');
  env.sandbox.mselAll({ stopPropagation() {} }, 'cdept');
  assert.strictEqual(env.sandbox.S.f.cdept, '', '「全部」= 清空筛选');
});

const MS_ISSUES = [
  { cat: '注册', status: '进行中', respDept: '化学研究一室', prio: '高', raiseYm: '2026-08', targetYm: '2026-09' },
  { cat: '注册', status: '已闭环', respDept: '化学研究一室', prio: '中', prog: 100 },
  { cat: '质量管理', status: '进行中', respDept: '化学研究二室', prio: '低' },
  { cat: '质量管理', status: '持续跟进', respDept: '化学研究二室', prio: '中' },
];

test('问题闭环的类别 / 状态 / 责任部门都是多选，三个条件同时生效', () => {
  const env = makeEnv(clone(BASE));
  withPages(env, {
    D: {
      issues: JSON.parse(JSON.stringify(MS_ISSUES)),
      meta: { issueCats: ['注册', '质量管理', '设备管理'] },
      depts: [],
    },
    S: { f: { cat: ['注册', '质量管理'], ist: ['进行中'], idept: ['化学研究二室'] },
         page: 'issues', asOf: '2026-08', role: '所领导' },
  });
  const html = env.sandbox.pgIssues();
  assert.ok(html.indexOf('筛选出 <b>1</b> 条') >= 0, '三个条件一起过，只剩「质量管理 / 进行中 / 二室」那一条');
  assert.ok(html.indexOf('class="msel') >= 0, '下拉应换成多选控件');
  ['cat', 'ist', 'idept'].forEach((k) => {
    assert.strictEqual(html.indexOf("setF('" + k + "'"), -1, '旧的单选 select 不该再出现：' + k);
  });
  assert.ok(html.indexOf("mselClear('cat','ist','idept','iyear','imonth','iperf')") >= 0,
    '清除筛选要一次清六个键：漏掉哪个，那个筛选就清不掉，而按钮说它清了');
  /* 「导出当前视图」走同一条多选过滤 */
  assert.strictEqual(env.sandbox.viewRows('问题闭环底单').length, 1);
});

test('问题状态的下拉选项照底单实际取值给，写死的两个值筛不出「持续跟进」', () => {
  const env = makeEnv(clone(BASE));
  withPages(env, {
    D: {
      issues: JSON.parse(JSON.stringify(MS_ISSUES)),
      meta: { issueCats: ['注册', '质量管理'] },
      depts: [],
    },
    S: { f: {}, page: 'issues', asOf: '2026-08', role: '所领导' },
  });
  const html = env.sandbox.pgIssues();
  assert.ok(html.indexOf('value="持续跟进"') >= 0, '底单里自造的状态也得能筛');
  assert.ok(html.indexOf('筛选出 <b>4</b> 条') >= 0, '不勾任何一项 = 不过滤');
});

const PERF_ISSUES = [
  { cat: '注册', status: '进行中', respDept: '化学研究一室', prio: '高', inPerf: '是' },
  { cat: '注册', status: '进行中', respDept: '化学研究一室', prio: '中', inPerf: '否' },
  /* 存量那 50 条就是这个样子：这一列压根不存在。空 ≠ 否。 */
  { cat: '质量管理', status: '进行中', respDept: '化学研究二室', prio: '低' },
];

function perfEnv(f) {
  const env = makeEnv(clone(BASE));
  withPages(env, {
    D: {
      issues: JSON.parse(JSON.stringify(PERF_ISSUES)),
      meta: { issueCats: ['注册', '质量管理'] },
      depts: [],
    },
    S: { f: f || {}, page: 'issues', asOf: '2026-08', role: '所领导' },
  });
  return env;
}

test('问题台账多出「纳入绩效考核」一列，没填的显示「未定」而不是「否」', () => {
  /* 一律显示成「否」的话，「还没人定」和「定了不纳考」就糊成了一件事，
     之后再也分不开——存量 50 条全是空的。 */
  const env = perfEnv();
  vm.runInContext(boardFn('issCols'), env.context);   // withPages 把它打了桩，这里要真货
  const cols = env.sandbox.issCols('2026-08');
  const col = cols.filter((c) => c.k === 'inPerf')[0];
  assert.ok(col, '台账该有这一列，实际有：' + cols.map((c) => c.k).join(','));
  assert.strictEqual(col.t, '纳入绩效考核');
  assert.ok(col.r({ inPerf: '是' }).indexOf('是') >= 0);
  assert.ok(col.r({}).indexOf('未定') >= 0, '空值该显示「未定」：' + col.r({}));
  assert.strictEqual(col.r({}).indexOf('否'), -1, '空值不能显示成「否」：' + col.r({}));
});

test('按「纳入绩效考核」筛：空的不算「否」', () => {
  assert.ok(perfEnv({ iperf: ['是'] }).sandbox.pgIssues().indexOf('筛选出 <b>1</b> 条') >= 0);
  assert.ok(perfEnv({ iperf: ['否'] }).sandbox.pgIssues().indexOf('筛选出 <b>1</b> 条') >= 0,
    '只该筛出明确填了「否」的那条，空的不算');
  assert.ok(perfEnv({}).sandbox.pgIssues().indexOf('筛选出 <b>3</b> 条') >= 0, '不勾 = 不过滤');
});

test('这个筛选的选项写死是/否，不从数据里采', () => {
  /* 采样的话，存量全空时会得到一个空下拉，谁也筛不了。 */
  const html = perfEnv().sandbox.pgIssues();
  assert.ok(html.indexOf('value="是"') >= 0 && html.indexOf('value="否"') >= 0, html.slice(0, 300));
});

test('老状态里存的问题筛选单值照样生效（字符串当一项）', () => {
  const env = makeEnv(clone(BASE));
  withPages(env, {
    D: {
      issues: JSON.parse(JSON.stringify(MS_ISSUES)),
      meta: { issueCats: ['注册', '质量管理'] },
      depts: [],
    },
    S: { f: { cat: '注册', ist: '', idept: '' }, page: 'issues', asOf: '2026-08', role: '所领导' },
  });
  const html = env.sandbox.pgIssues();
  assert.ok(html.indexOf('筛选出 <b>2</b> 条') >= 0);
  assert.ok(html.indexOf('注册<i class="msar"') >= 0, '按钮上直接显示那一个类别');
  assert.strictEqual(env.sandbox.viewRows('问题闭环底单').length, 2);
});

async function main() {
  for (const { name, fn } of TESTS) {
    try {
      await fn();
      passed += 1;
      console.log('  ✓ ' + name);
    } catch (error) {
      failed += 1;
      console.log('  ✗ ' + name + '\n      ' + error.message);
    }
  }
  console.log(`\n${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
}

main();


/* ---- 并发：行版本号 ---- */

test('提交编辑时带上这一行的版本号', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  edits.projects.P1 = { name: '改了' };        // rowVersions.projects[0] = 3
  edits.issues['1'] = { prog: 80 };            // rowVersions.issues[1] = 5
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const changes = calls.filter((c) => c.url === '/api/edits')[0].body.changes;
  const byKey = {};
  changes.forEach((c) => { byKey[c.rowKey] = c.version; });
  assert.strictEqual(byKey.P1, 3, '版本号按 rowKeys 的下标对齐取');
  assert.strictEqual(byKey['#7'], 5);
});

test('自己刚存成功就把版本号加一，同一次会话里连改两下不会自己撞自己', async () => {
  const env = makeEnv(clone(BASE));
  const edits = JSON.parse(env.storage.getItem('pmc_edits_v4'));
  edits.projects.P1 = { name: '第一次' };
  env.storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  await tick();
  edits.projects.P1 = { name: '第二次' };
  env.storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const bodies = env.calls.filter((c) => c.url === '/api/edits').map((c) => c.body.changes[0]);
  assert.strictEqual(bodies[0].version, 3);
  assert.strictEqual(bodies[1].version, 4, '不加一的话第二次必然 409');
});

test('撞上别人先改了（409）要提示并刷新，不能当成存好了', async () => {
  const env = makeEnv(clone(BASE));
  const said = [];
  env.sandbox.toast = (m) => said.push(m);
  let reloaded = false;
  env.sandbox.location = { reload() { reloaded = true; } };
  env.sandbox.setTimeout = (fn) => fn();
  const nativeFetch = env.sandbox.fetch;
  env.sandbox.fetch = function (url, options) {
    if (url === '/api/edits') {
      env.calls.push({ url, method: 'POST', body: JSON.parse(options.body) });
      return Promise.resolve({
        ok: false, status: 409,
        json: () => Promise.resolve({ detail: '这一行在你打开之后已被其他人修改，请刷新页面后重新填写。' }),
      });
    }
    return nativeFetch.call(this, url, options);
  };
  const edits = JSON.parse(env.storage.getItem('pmc_edits_v4'));
  edits.projects.P1 = { name: '我改的' };
  env.storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  for (let i = 0; i < 6; i += 1) await tick();
  assert.ok(said.some((m) => m.indexOf('已被其他人修改') >= 0), said.join(' / '));
  assert.strictEqual(reloaded, true, '屏幕上已经画成新值了，不刷新他会以为存上了');
});


/* ---- 立项预算使用率一律现算 ---- */

/* 改之前它是库里的存量列，四个写入口口径互不一致：项目详情弹窗保存会重算；导入月度
   底单和项目增删会重算，但分母为空时保留旧值；网格逐格编辑不重算——而分母 totB 恰恰
   在可写白名单里；整表导入则是文件带什么是什么。同一行里年度预算使用率是现算的，
   只有它读存量，跟 projects.cr 当年那个毛病一样。

   现在页面四处读取点与 AI 明细段读的都是 D.projects 上被改写后的那一列。 */

function withRates(rows) {
  const env = makeEnv(clone(BASE));
  env.sandbox.D = { projects: rows };
  env.sandbox.esc = (t) => String(t);
  env.sandbox.toast = () => {};
  env.sandbox.render = () => {};
  env.sandbox.closeModal = () => {};
  env.sandbox.__fire('DOMContentLoaded');
  return env;
}

test('使用率按 totS / totB 现算，库里存着的旧值不再被读', () => {
  const rows = [{ code: 'P1', totB: 1000, totS: 123, totR: 999 }];
  withRates(rows);
  assert.strictEqual(rows[0].totR, 12.3, '读到的必须是现算值，不是行上那个 999');
});

test('改了立项总预算，使用率跟着变——不必等任何一次重算', () => {
  const rows = [{ code: 'P1', totB: 1000, totS: 500, totR: 999 }];
  const env = withRates(rows);
  assert.strictEqual(rows[0].totR, 50);
  /* 在网格里把分母改小：这条路服务端不触发支出重算，改之前使用率会一直停在 50。 */
  rows[0].totB = 250;
  env.sandbox.__PMB__.init.liveBudgetRate();
  assert.strictEqual(rows[0].totR, 200, '分母变了，比率必须跟着变');
});

test('没有立项总预算就是「无预算」，不沿用此前算出过的值', () => {
  const rows = [
    { code: 'P1', totB: null, totS: 500, totR: 42 },
    { code: 'P2', totB: '', totS: 500, totR: 42 },
    { code: 'P3', totB: 0, totS: 500, totR: 42 },
  ];
  withRates(rows);
  rows.forEach((row) => {
    assert.strictEqual(row.totR, null,
      row.code + ' 的分母缺失，比率该是 null；给 0 的话看板会画一根 0% 的进度条，' +
      '「没预算」和「一分没花」在图上长得一模一样');
  });
});

test('没有累计支出也算不出比率', () => {
  const rows = [{ code: 'P1', totB: 1000, totS: null, totR: 42 }];
  withRates(rows);
  assert.strictEqual(rows[0].totR, null);
});

test('现算跑在读它的人之前', () => {
  const src = fs.readFileSync(path.join(__dirname, '..', 'static', 'bridge-core.js'), 'utf8');
  const list = src.slice(src.indexOf('var INIT_ORDER = ['));
  const at = (name) => list.indexOf("'" + name + "'");
  assert.ok(at('liveBudgetRate') > 0, 'liveBudgetRate 没进 INIT_ORDER');
  ['applyAI', 'multiSelectFilters', 'initGrid'].forEach((name) => {
    assert.ok(at('liveBudgetRate') < at(name),
      'liveBudgetRate 必须早于 ' + name + '，否则它读到的还是库里那一列');
  });
});

test('成本页的超支判定按现算值走', () => {
  /* bridge-ui 的超支筛选、TOP15 图、下钻表读的都是 p.totR。存量值说没超、现算说超了，
     三处会一起报错——这正是 2026-09-23 那次 AI 回答里 SU083-A 的形状。 */
  const rows = [
    /* SU083-A 的形状：分母 122.8 小于期初结转，比率上千。这里用整除的数，
       断言才不用去猜 toFixed(1) 的进位。 */
    { code: 'OVER', totB: 100, totS: 1141, totR: 50 },
    { code: 'FINE', totB: 1000, totS: 500, totR: 999 },
  ];
  withRates(rows);
  const over = rows.filter((p) => p.totR != null && p.totR > 100);
  assert.deepStrictEqual(over.map((p) => p.code), ['OVER'],
    '存量说没超、现算说超了，三处读取点会一起报错');
  assert.strictEqual(rows[0].totR, 1141);
  assert.strictEqual(rows[1].totR, 50);
});

test('提交编辑时把现算列剥掉——它已经不在服务端白名单里了', () => {
  /* saveProject() 会把自己算的 totR 一起写进 EDITS。带上去整批 422，
     项目详情弹窗保存直接打挂，而用户只看到一句「保存失败」。 */
  const { storage, calls } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  edits.projects.P1 = { name: '蔗糖铁', totB: 1832.96, totS: 2389.78, totR: 130.4, teamN: 3 };
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const change = calls.filter((c) => c.url === '/api/edits')[0].body.changes[0];
  assert.ok(!('totR' in change.patch), 'totR 不该发出去');
  assert.deepStrictEqual(Object.keys(change.patch).sort(),
    ['name', 'teamN', 'totB', 'totS'], '其余字段一个不能少');
});

test('新增行也剥，别从新建那条路漏出去', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  const edits = JSON.parse(storage.getItem('pmc_edits_v4'));
  edits.issues['9'] = { desc: '新问题' };            // 下标越界 → 走 /api/rows
  edits.projects.P9 = { name: '新项目', totR: 77 };
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const pushed = calls.filter((c) => c.url === '/api/edits')[0].body.changes
    .filter((c) => c.rowKey === 'P9')[0];
  assert.ok(!('totR' in pushed.patch));
});


/* ---- 支出列取自月度累计支出底单时置灰 ---- */

/* 假 input：够用就行，只要能读回 readOnly / title / style。 */
function fakeInput(env, id) {
  const node = { readOnly: false, title: '', style: { cssText: '' }, value: '' };
  node.parentNode = { insertBefore(child) { node.noteText = child.textContent; } };
  env.sandbox.__elements[id] = node;
  return node;
}

function withMonthly(env, monthly, asOf) {
  env.sandbox.D = { monthly: monthly, projects: [], issues: [], risks: [] };
  env.sandbox.S = { asOf: asOf || '2026-06' };
  env.sandbox.editProject = () => {};
  withBoard(env);
}

test('月度底单里有这个项目，两格一起置灰', () => {
  /* 值是服务端按各月投入加和出来的，手填进去下次导入就被重算顶掉。 */
  const env = makeEnv(clone(BASE));
  withMonthly(env, [{ ym: '2026-08', code: 'SU083', amt: 147.72 }]);
  const yrS = fakeInput(env, 'ep_yrS');
  const totS = fakeInput(env, 'ep_totS');
  env.sandbox.editProject('SU083');
  assert.strictEqual(yrS.readOnly, true);
  assert.strictEqual(totS.readOnly, true);
  assert.ok(yrS.title.indexOf('加和') >= 0, yrS.title);
  assert.ok(yrS.title.indexOf('被重算顶掉') >= 0, '得说清为什么不让填');
  assert.strictEqual(yrS.noteText, '按月度投入加和');
});

test('哪个月的行都算数——不再只看当前截止月', () => {
  /* 年度支出是各月加起来的，7 月有数、8 月没数，这一格照样由服务端说了算。 */
  const env = makeEnv(clone(BASE));
  withMonthly(env, [{ ym: '2026-07', code: 'SU083', amt: 147.72 }], '2026-08');
  const yrS = fakeInput(env, 'ep_yrS');
  env.sandbox.editProject('SU083');
  assert.strictEqual(yrS.readOnly, true);
});

test('合并代码的项目按子代码判定', () => {
  /* 项目主数据记 CR287/CA288，月度底单按财务的代码分开记。 */
  const env = makeEnv(clone(BASE));
  withMonthly(env, [{ ym: '2026-08', code: 'CA288', amt: 70.47 }]);
  const yrS = fakeInput(env, 'ep_yrS');
  env.sandbox.editProject('CR287/CA288');
  assert.strictEqual(yrS.readOnly, true);
});

test('月度底单里一行都没有的项目照旧能手填', () => {
  for (const monthly of [
    [{ ym: '2026-08', code: '别的项目', amt: 1 }],
    [],
  ]) {
    const env = makeEnv(clone(BASE));
    withMonthly(env, monthly);
    const yrS = fakeInput(env, 'ep_yrS');
    env.sandbox.editProject('AM059-A');
    assert.strictEqual(yrS.readOnly, false, JSON.stringify(monthly));
  }
});

test('置灰用 readOnly 而不是 disabled——saveProject 还要读这一格的值', () => {
  const env = makeEnv(clone(BASE));
  withMonthly(env, [{ ym: '2026-08', code: 'SU083', amt: 147.72 }]);
  const yrS = fakeInput(env, 'ep_yrS');
  yrS.value = '147.72';
  env.sandbox.editProject('SU083');
  assert.strictEqual(yrS.disabled, undefined, 'disabled 会让提交上去的那份表单缺这一列');
  assert.strictEqual(yrS.value, '147.72');
});


/* ---- 导入前校验：底单类型选错就挡下来 ---- */

/* 看板真实的 IMPMAP 片段（列名一字未改），校验完全依赖它。 */
const IMPMAP_REAL = {
  '项目主数据底单': { key: 'projects', m: {
    '项目代码': 'code', '项目名称': 'name', '项目大类': 'big', '项目子类': 'sub',
    '牵头科室': 'dept', '负责人': 'owner', '绩效满分(年度目标分)': 'pw',
    '立项总预算(万元)': 'totB', '项目累计支出(万元)': 'totS', '年度预算(万元)': 'yrB',
    '年度支出(万元)': 'yrS', '工艺人员': 'tech', '质量人员': 'qa', '药理人员': 'pharm',
    '项目阶段': 'stage', '申报市场(推断)': 'mkt', '规格(推断)': 'spec',
    '项目启动时间': 'start', '立项总工期(月)': 'dur', '批量': 'batch', '生产车间': 'shop' } },
  '成本底单': { key: 'cost', m: {
    '项目代码': 'code', '立项总预算(万元)': 'totB', '项目累计支出至6月(万元)': 'totS',
    '年度预算(万元)': 'yrB', '年度累计支出至6月(万元)': 'yrS' } },
  '月度累计支出底单': { key: 'monthly', m: {
    '项目代码': 'code', '月份(YYYY-MM)': 'ym',
    '年度累计支出(万元)': 'cum', '项目累计支出(万元)': 'tcum' } },
};

function withImport(env, type, csv) {
  /* 没有这个权限位的话，桥接层的权限包装会先把导入挡掉，测不到类型校验。 */
  env.sandbox.__BRIDGE__.bootstrap.flags.edit = true;
  const shown = [];
  const asked = [];
  const state = { native: 0 };
  env.sandbox.IMPMAP = JSON.parse(JSON.stringify(IMPMAP_REAL));
  /* 表头归一和 CSV 拆分都用看板的真货。手抄版漏了 BOM 剥离和引号内的逗号，
     Excel 另存的底单恰好这两样都有——拿手抄版测等于没测到真实输入。 */
  vm.runInContext(boardFn('normHdr'), env.context);
  vm.runInContext(boardFn('parseCSV'), env.context);
  env.sandbox.doImport = () => { state.native += 1; };
  env.sandbox.modal = (title, html) => shown.push(title + ' :: ' + html);
  env.sandbox.confirm = (msg) => { asked.push(msg); return false; };
  env.sandbox.esc = (x) => String(x);
  env.sandbox.__elements.impType = { value: type };
  env.sandbox.__elements.impText = { value: csv };
  withBoard(env);
  env.sandbox.doImport();
  return { shown: shown, asked: asked, native: state.native };
}

test('累计口径的老月度文件一律挡下，不管选的是哪张底单', () => {
  /* 两个坑叠在一起：① 2026-09-17 那次是把月度文件导进了项目主数据；
     ② 口径改成当月投入之后，一份「1-8月累计」会被当成「8月一个月花的」，
     年度支出翻好几倍还不报错。所以按文件自身的特征判，不看用户选了什么。 */
  const csv = '项目代码,月份(2026-08),年度累计支出(万元),项目累计支出(万元)\nLU172,2026-08,817.78,1058.06';
  for (const type of ['项目主数据底单', '月度累计支出底单']) {
    const env = makeEnv(clone(BASE));
    const r = withImport(env, type, csv);
    assert.strictEqual(r.native, 0, type + '：必须拦下，一行都不能写');
    assert.ok(r.shown[0].indexOf('累计口径') >= 0, r.shown[0]);
    assert.ok(r.shown[0].indexOf('本月投入(万元)') >= 0, '要告诉他现在的格式是什么');
  }
});

test('项目主数据自己那列「项目累计支出」不会被误判成老月度文件', () => {
  /* 项目主数据也有这一列，判据是两列都在 + 列数很少。 */
  const env = makeEnv(clone(BASE));
  const csv = '项目代码,项目名称,牵头科室,负责人,立项总预算(万元),项目累计支出(万元),年度预算(万元)\nLU172,注射用芦比替定,化学研究二室,李瑞如,1867.58,1052.39,949.93';
  const r = withImport(env, '项目主数据底单', csv);
  assert.deepStrictEqual(r.shown, [], '不能被当成老月度文件挡下');
  assert.strictEqual(r.asked.length, 1, '21 列只给了 7 列，缺列确认照弹');
});

test('选对了类型就放行', () => {
  const env = makeEnv(clone(BASE));
  const csv = '项目代码,月份(YYYY-MM),本月投入(万元)\nLU172,2026-08,10.39';
  const r = withImport(env, '月度累计支出底单', csv);
  assert.strictEqual(r.native, 1);
  assert.deepStrictEqual(r.shown, []);
  assert.deepStrictEqual(r.asked, []);
});

test('只改几列的部分导入不能被误拦', () => {
  /* 「项目代码 + 年度预算」同时像项目主数据和成本底单，打平——打平不拦，由人来定。 */
  const env = makeEnv(clone(BASE));
  const csv = '项目代码,年度预算(万元)\nLU172,100';
  const r = withImport(env, '成本底单', csv);
  assert.strictEqual(r.shown.length, 0, '没有哪张底单严格更像，不该拦');
});

test('类型对但缺列时要问一句——这正是「导入成功却不生效」的原因', () => {
  /* 事故 CSV 的 月份(YYYY-MM) 被人改成了 月份(2026-08)——那是字面量列名，不是占位符。
     3 列里只对上 2 列，ym 拿不到值，导入「成功」但这些钱不属于任何一个月。 */
  const env = makeEnv(clone(BASE));
  const csv = '项目代码,月份(2026-08),本月投入(万元)\nLU172,2026-08,10.39';
  const r = withImport(env, '月度累计支出底单', csv);
  assert.strictEqual(r.asked.length, 1, '要弹确认');
  assert.ok(r.asked[0].indexOf('月份(YYYY-MM)') >= 0, '要点名缺的是哪一列');
  assert.ok(r.asked[0].indexOf('不会报错但相关功能不生效') >= 0);
  assert.strictEqual(r.native, 0, '用例里选了取消，就不该往下走');
});

test('导月度支出会盖掉哪几个月，先说清楚再导', () => {
  /* 按 项目代码 + 月份 覆盖。月份填错、或拿旧模板重导，就会静默盖掉那个月已有的数，
     而年度支出是各月加起来的——盖掉一个月，总数少一截，页面上看不出来。 */
  const env = makeEnv(clone(BASE));
  env.sandbox.D = { monthly: [
    { code: 'LU172', ym: '2026-08', amt: 10.39 },
    { code: 'FD242', ym: '2026-08', amt: 5 },
    { code: 'LU172', ym: '2026-07', amt: 801.72 },
  ] };
  const csv = '项目代码,月份(YYYY-MM),本月投入(万元)\nLU172,2026-08,99';
  const r = withImport(env, '月度累计支出底单', csv);
  assert.strictEqual(r.asked.length, 1, '要先问一句');
  assert.ok(r.asked[0].indexOf('2026-08（库里 2 行，文件里 1 行）') >= 0, r.asked[0]);
  assert.strictEqual(r.asked[0].indexOf('2026-07'), -1, '这次没导 7 月，别把它也列出来');
  assert.strictEqual(r.native, 0, '用例里选了取消，就不该往下走');
});

test('导一个新月份不用问', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.D = { monthly: [{ code: 'LU172', ym: '2026-08', amt: 10.39 }] };
  const csv = '项目代码,月份(YYYY-MM),本月投入(万元)\nLU172,2026-09,7.2';
  const r = withImport(env, '月度累计支出底单', csv);
  assert.deepStrictEqual(r.asked, []);
  assert.strictEqual(r.native, 1);
});

test('还没读到文件内容时不拦，交给看板自己去读', () => {
  const env = makeEnv(clone(BASE));
  const r = withImport(env, '项目主数据底单', '');
  assert.strictEqual(r.native, 1, '看板读完文件会再调一次，那次才校验');
});

/* ---- 读不出表头时要说清原因，不能一律推给「选错底单类型」---- */

/* 2026-09-18 那次导入的密文（board_files id=57 留档原文的头几个字节）。
   本机 DLP 透明加密：Excel 保存 .csv / .xlsx 会自动加密，浏览器读到的是密文。 */
function cipherUpload() {
  const bytes = [0x88, 0x7d, 0x1c, 0x7b, 0xb9, 0x03, 0xb0, 0x00,
                 0x8c, 0xc3, 0xc5, 0x7a, 0x0e, 0x76, 0x06, 0x54, 0x56, 0x50];
  let out = '';
  for (let i = 0; i < 200; i++) out += String.fromCharCode(bytes[i % bytes.length]);
  return out;
}

test('加密的文件说清是加密，不要推给「选错底单类型」', () => {
  const env = makeEnv(clone(BASE));
  const r = withImport(env, '项目主数据底单', cipherUpload());
  assert.strictEqual(r.native, 0, '一行都不能写');
  assert.ok(r.shown[0].indexOf('加密') >= 0, '要点名加密：' + r.shown[0]);
  assert.ok(r.shown[0].indexOf('Excel 保存') >= 0, '要告诉他是 Excel 保存时加上的密');
  assert.ok(r.shown[0].indexOf('不要点「选择文件」') >= 0, '要给一条能马上走通的路');
  assert.strictEqual(r.shown[0].indexOf('选错了底单类型'), -1, '别再把人往类型上引');
});

test('GBK 另存的文件说清是编码，不能报成加密', () => {
  /* Excel「另存为 CSV」默认 ANSI/GBK。中文列名按 utf-8 读整片变成替换符，但一个控制字符
     都没有。下面是真实样本（月度底单的表头按 GBK 存、再按 utf-8 读）的前两行——
     注意整份文件里替换符只占 1.8%，判据必须落在首行上，所以这个样本不能被漏掉。
     两种原因的解决办法不一样，混在一起报等于没报。 */
  const env = makeEnv(clone(BASE));
  const gbk = '��Ŀ����,�·��(2026-08)\nLU172,2026-08,10';
  const r = withImport(env, '月度累计支出底单', gbk);
  assert.strictEqual(r.native, 0, '一行都不能写');
  assert.ok(r.shown[0].indexOf('UTF-8') >= 0, '要点名编码：' + r.shown[0]);
  assert.strictEqual(r.shown[0].indexOf('被加密'), -1, '这不是加密，别报成加密');
});

test('正常 CSV 不被这道新闸误伤', () => {
  /* 中文标点、引号、千分位逗号、字段内换行——判据只看裸控制字符和替换符，这些都不算。 */
  const env = makeEnv(clone(BASE));
  const csv = '项目代码,月份(YYYY-MM),本月投入(万元)\n' +
    'LU172,2026-08,10.39\n' +
    '"FD242","2026-08","1,234.56"\n' +
    'AB003,2026-08,"跨行\n备注"';
  const r = withImport(env, '月度累计支出底单', csv);
  assert.strictEqual(r.native, 1);
  assert.deepStrictEqual(r.shown, [], '正常中文 CSV 不该被当成密文');
});

test('表头一列都对不上时跟着停，不进合并', () => {
  /* 看板自己会弹「表头不匹配，未导入」并中止。桥接层要是接着往下走，就会把没变的行
     原样重写一遍、还往留档表塞一条认不出来的原文；界面上先弹「未导入」再弹
     「已合并 N 行」，自相矛盾。 */
  const env = makeEnv(clone(BASE));
  env.sandbox.D = { monthly: [{ code: 'LU172', ym: '2026-08', amt: 10.39 }] };
  const saved = [];
  env.sandbox.persist = (key) => saved.push(key);
  const r = withImport(env, '月度累计支出底单', '序号,姓名,部门\n1,张三,化学室');
  assert.strictEqual(r.native, 1, '放给看板，由它弹「表头不匹配」');
  assert.deepStrictEqual(saved, [], '一行都没导进去，不该走到合并 + persist');
});


/* ---- 一次导入只能推一次：两发 PUT 抢落库，后提交的那发会把要保留的行删光 ---- */

/* 问题闭环底单在 IMPMAP 里没有 cfg.id，看板走的一直是「整表替换」：D.issues 直接换成
   文件里的行，紧接着 persist 一发。桥接层再把库里原有的行并回去、补发第二发。
   服务端 replace_dataset 是「先删光再插」的单事务，两发并发时谁后提交谁说话。
   实测 2026-09-18 15:50：快照 68 行、合并也算出 68 行，但文件那发（50 行）后提交，
   18 行业务数据被删，库里只剩 50。 */
const IMPMAP_ISSUES = {
  '问题闭环底单': { key: 'issues', m: {
    '问题类别': 'cat', '问题处理优先级': 'prio', '项目代码': 'code', '问题描述': 'desc',
    '责任部门': 'respDept', '责任人': 'resp', '提出月(YYYY-MM)': 'raiseYm',
    '目标闭环月(YYYY-MM)': 'targetYm', '完成进度%': 'prog', '状态': 'status',
    '进度详情': 'detail' } },
};

/* 把看板那条路整个搭出来：doImport 赋 D[key] 再 persist，persist 走 localStorage，
   桥接层从 localStorage 上拦下来推服务端。 */
function withIssueImport(env, csv, existing, mutate) {
  env.sandbox.__BRIDGE__.bootstrap.flags.edit = true;
  const notes = [];
  env.sandbox.IMPMAP = JSON.parse(JSON.stringify(IMPMAP_ISSUES));
  vm.runInContext(boardFn('normHdr'), env.context);
  vm.runInContext(boardFn('parseCSV'), env.context);
  env.sandbox.num = boardNum;
  env.sandbox.esc = (x) => String(x);
  env.sandbox.toast = (m) => notes.push(m);
  env.sandbox.modal = (t) => notes.push('modal:' + t);
  env.sandbox.confirm = () => true;
  env.sandbox.render = () => {};
  env.sandbox.D = { issues: JSON.parse(JSON.stringify(existing)) };
  env.sandbox.persist = (key) => {
    env.sandbox.localStorage.setItem('pmc_ov_' + key, JSON.stringify(env.sandbox.D[key]));
  };
  env.sandbox.doImport = () => {
    if (mutate) return mutate(env.sandbox);
    const lines = env.sandbox.parseCSV(csv);
    const head = lines[0].map(env.sandbox.normHdr);
    const rows = lines.slice(1).map((cells) => {
      const row = {};
      head.forEach((h, i) => { row[env.sandbox.IMPMAP['问题闭环底单'].m[h] || h] = (cells[i] || '').trim(); });
      return row;
    }).filter((row) => row.code || row.desc);
    env.sandbox.D.issues = rows;
    env.sandbox.persist('issues');
  };
  env.sandbox.__elements.impType = { value: '问题闭环底单' };
  env.sandbox.__elements.impText = { value: csv };
  withBoard(env);
  env.sandbox.doImport();
  const puts = env.calls.filter((c) => c.url === '/api/datasets/issues');
  return { notes, puts };
}

/* 桥接层归一进度时借看板的 num 判「这一格有没有值」。原来这里手抄了一份实现，
   看板改了这边不会跟着改——直接把真货抠出来跑。 */
const boardNum = evalBoardFn('num');

const ISSUE_HEAD = '问题类别,项目代码,问题描述\n';
/* 合并主键是 项目代码+问题类别+问题描述，所以「改一行」= 三列都不变、改别的列。
   下面这份清单：文件里 2 行都能对上（算更新），SU083 那行文件里没有（要保住）。 */
const OLD_ISSUES = [
  { cat: '项目相关', code: 'LU172', desc: '老行一' },
  { cat: '项目相关', code: 'SU083', desc: '老行二' },
  { cat: 'AI相关', code: '', desc: '老行三' },
];
const IMPORT_ISSUES = ISSUE_HEAD + '项目相关,LU172,老行一\nAI相关,,老行三';

test('合并那条路只推一次，推的是合并后的行数', () => {
  /* 推两次就是两个并发 PUT。文件那发只有 2 行，合并后是 3 行；
     要是两发都发出去，谁后提交谁说了算，3 行随时可能被 2 行删掉。 */
  const env = makeEnv(clone(BASE));
  const r = withIssueImport(env, IMPORT_ISSUES, OLD_ISSUES);
  assert.strictEqual(r.puts.length, 1, '一次导入只该推一次，实际推了 ' + r.puts.length + ' 次');
  assert.strictEqual(r.puts[0].body.rows.length, 3, '推的必须是合并后的全量');
});

test('库里原本一行都没有时，这次导入照样要推上去', () => {
  /* 扣住看板那发之后，这一发就是唯一的一发。漏掉它，导入就是白导——
     界面上提示成功，库里一行没有。 */
  const env = makeEnv(clone(BASE));
  const r = withIssueImport(env, IMPORT_ISSUES, []);
  assert.strictEqual(r.puts.length, 1, '必须推一次');
  assert.strictEqual(r.puts[0].body.rows.length, 2, '推的就是文件里那 2 行');
});

test('界面上不能同时出现「已导入 N 行」和另一个对不上的行数', () => {
  const env = makeEnv(clone(BASE));
  const r = withIssueImport(env, IMPORT_ISSUES, OLD_ISSUES);
  assert.strictEqual(r.notes.filter((m) => m.indexOf('已导入 ') === 0).length, 0,
    '看板那句说的是文件里几行，不是最终结果，不该出现在屏幕上：' + JSON.stringify(r.notes));
  const merged = r.notes.filter((m) => m.indexOf('合并后共') >= 0)[0];
  assert.ok(merged, '要有条消息说清最后几行：' + JSON.stringify(r.notes));
  assert.ok(merged.indexOf('合并后共 3 行') >= 0, merged);
  assert.ok(merged.indexOf('库里原有 1 行不在这份文件里') >= 0, merged);
});

test('服务端那一行写中文底单名，不写 issues', () => {
  const env = makeEnv(clone(BASE));
  const r = withIssueImport(env, IMPORT_ISSUES, OLD_ISSUES);
  assert.strictEqual(r.puts.length, 1);
  return tick().then(() => {
    const saved = r.notes.filter((m) => m.indexOf('已保存到服务器') === 0)[0];
    assert.ok(saved, '要有保存回执：' + JSON.stringify(r.notes));
    assert.ok(saved.indexOf('问题闭环底单') >= 0, saved);
    assert.strictEqual(saved.indexOf('issues'), -1, saved);
  });
});

test('看板自己没导入成功时，不补推也不报合并', () => {
  /* 没权限那层包装在里圈，会原样返回。桥接层要是照样补推，就把没变的行重写一遍，
     还弹一句「已合并 N 行」——用户根本没导成。 */
  const env = makeEnv(clone(BASE));
  const r = withIssueImport(env, ISSUE_HEAD + '项目相关,LU172,老行一改', OLD_ISSUES,
    (s) => { s.toast('没有「导入 / 导出底单」权限，无法导入。'); });
  assert.deepStrictEqual(r.puts, [], '一行都没导进去，不该推');
  assert.strictEqual(r.notes.filter((m) => m.indexOf('合并后共') >= 0).length, 0, '不该报合并');
  assert.ok(r.notes.some((m) => m.indexOf('没有「导入 / 导出底单」权限') >= 0), '权限提示要留着');
});


/* ---- 月份归一 + 进度与状态对齐（bridge 第 13 节） ---- */

/* 底单里的月份是 Excel 另存 CSV 出来的：Excel 把「2026-08」当日期解析，导出时按自己的
   区域格式写回文本，同一列里就混进了 26-Aug / 26-9月 / 25-Oct。看板判逾期是
   `targetYm < cur` 的字符串比较，'26-9月' < '2026-08' 为假 —— 那一行的逾期判定直接失效。
   实测库里 50 行的提出月全是这种写法。 */
test('载入时把月份统一成 YYYY-MM，认不出的原样留着', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.num = boardNum;
  env.sandbox.D = { issues: [
    { raiseYm: '26-Aug', targetYm: '26-9月' },
    { raiseYm: '25-Oct', targetYm: '26-8' },
    { raiseYm: 'Aug-26', targetYm: '2026-8' },
    { raiseYm: '2026年8月', targetYm: '2026-08-15' },
    { raiseYm: '', targetYm: '待定' },
    { raiseYm: '2026-13', targetYm: '不认识的写法' },
  ] };
  withBoard(env);
  assert.deepStrictEqual(Array.from(env.sandbox.D.issues, (r) => r.raiseYm),
    ['2026-08', '2025-10', '2026-08', '2026-08', '', '2026-13'],
    '13 月不是月份，宁可原样留着也不猜');
  assert.deepStrictEqual(Array.from(env.sandbox.D.issues, (r) => r.targetYm),
    ['2026-09', '2026-08', '2026-08', '2026-08', '待定', '不认识的写法']);
});

/* ---- 负责人以项目主数据为准 ---- */

/* 年度目标 / 进度计划 / 风险各自存了一份 owner，导入时从项目主数据抄过来。改项目负责人
   只写 projects 一张表，这三张表还留着旧名字：2026-09-20 实测 PA280-A 改成刘慕华之后，
   项目详情弹窗是刘慕华，滞后清单还是刘劲菲。人员效率页按 goals.owner 归属，所以这些
   目标还一直算在前一个负责人头上。 */
function withOwners(extra, derived) {
  const data = clone(BASE);
  /* 哪几张表的哪几个字段跟着项目主数据走，由服务端下发（data/projects.py 的
     DERIVED_FROM_PROJECT）。夹具照抄那份，前端不该再有第二份清单。 */
  data.derivedFromProject = derived || {
    goals: ['owner', 'name', 'big', 'sub'],
    tasks: ['owner', 'big', 'sub'],
    risks: ['owner'],
  };
  const env = makeEnv(data);
  env.sandbox.num = boardNum;
  env.sandbox.D = Object.assign({
    projects: [
      { code: 'PA280-A', owner: '刘慕华', dept: '化学研究三室' },
      { code: 'GO086-1', owner: '张吉旺', dept: '化学研究一室' },
    ],
  }, extra);
  withBoard(env);
  return env.sandbox.D;
}

test('年度目标 / 进度计划 / 风险的负责人跟着项目主数据走', () => {
  const D = withOwners({
    goals: [{ code: 'PA280-A', owner: '刘劲菲' }],
    tasks: [{ code: 'PA280-A', owner: '刘劲菲' }],
    risks: [{ code: 'PA280-A', owner: '刘劲菲' }],
  });
  assert.strictEqual(D.goals[0].owner, '刘慕华', '滞后清单读的就是这个值');
  assert.strictEqual(D.tasks[0].owner, '刘慕华');
  assert.strictEqual(D.risks[0].owner, '刘慕华');
});

test('查不到项目的行保持原样，不要清空成空白', () => {
  /* 科室主任看到的 D.projects 只有本科室那些，别的科室的目标行照样在列表里。 */
  const D = withOwners({ goals: [{ code: '别的科室的项目', owner: '张三' }, { code: '', owner: '李四' }] });
  assert.deepStrictEqual(Array.from(D.goals, (r) => r.owner), ['张三', '李四']);
});

test('节点负责人不跟项目走——那是另一个人', () => {
  /* nodes.owner 是「这个节点谁负责」，库里有「临床部」「张瑜（项目经理）」这种值，
     按项目覆盖会把真信息抹掉。95 行实测差异里大半是这种。 */
  const D = withOwners({ nodes: [{ code: 'PA280-A', owner: '临床部' }] });
  assert.strictEqual(D.nodes[0].owner, '临床部');
});

test('科室不跟项目走——目标可以跨科室，项目只记牵头科室', () => {
  /* 实测 GO086-1：goals/risks 写「化学研究一室、二室」，projects 写「化学研究一室」。 */
  const D = withOwners({ goals: [{ code: 'GO086-1', owner: '张吉旺', dept: '化学研究一室、二室' }] });
  assert.strictEqual(D.goals[0].dept, '化学研究一室、二室');
});

test('项目主数据自己没填负责人时，不要拿空值去覆盖', () => {
  const D = withOwners({
    projects: [{ code: 'X1', owner: null }, { code: 'X2' }],
    goals: [{ code: 'X1', owner: '原来的人' }, { code: 'X2', owner: '另一个人' }],
  });
  assert.deepStrictEqual(Array.from(D.goals, (r) => r.owner), ['原来的人', '另一个人']);
});

test('进度 100% 和「已完成」都归到「已闭环」，进行中 / 持续跟进 不动', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.num = boardNum;
  env.sandbox.D = { issues: [
    { status: '进行中', prog: 100 },
    { status: '进行中', prog: '100' },
    { status: '进行中', prog: 90 },
    { status: '已完成', prog: null },
    { status: '持续跟进', prog: 30 },
    { status: '已闭环', prog: null },
    { status: '进行中', prog: null },
  ] };
  withBoard(env);
  assert.deepStrictEqual(Array.from(env.sandbox.D.issues, (r) => r.status),
    ['已闭环', '已闭环', '进行中', '已闭环', '持续跟进', '已闭环', '进行中'],
    '只往「已闭环」改，不反向填进度');
});

test('导入落库前也归一一次，不然库里又写回 26-Aug', () => {
  const env = makeEnv(clone(BASE));
  const csv = '问题类别,项目代码,问题描述,提出月(YYYY-MM),目标闭环月(YYYY-MM),完成进度%,状态\n' +
    '项目相关,LU172,老行一,26-Aug,26-9月,100,进行中';
  const r = withIssueImport(env, csv, []);
  assert.strictEqual(r.puts.length, 1);
  const row = r.puts[0].body.rows[0];
  assert.strictEqual(row.raiseYm, '2026-08');
  assert.strictEqual(row.targetYm, '2026-09');
  assert.strictEqual(row.status, '已闭环', '进度 100 的行落库时状态就该是「已闭环」');
});

test('描述里带逗号的行，整格被引号裹着，拆出来仍是一行一列不错位', () => {
  /* 底单是 Excel 另存的，问题描述里几乎条条有逗号，那一格就会被引号裹起来。
     这条用例原来拿手抄的 text.split(',') 跑，会把一行劈成三列、后面每列全错位，
     却照样绿着——现在 parseCSV 用的是 board.html 的真货，错位就露出来。 */
  const env = makeEnv(clone(BASE));
  const desc = '双腔袋项目，1）要求下周拿出两套工艺, 2）等车间运营成本估算';
  const csv = '问题类别,项目代码,问题描述,责任人,完成进度%,状态\n' +
    '项目相关,LU172,"' + desc + '",张文娟,60,进行中';
  const r = withIssueImport(env, csv, []);
  assert.strictEqual(r.puts.length, 1, '应该推一次：' + JSON.stringify(r.notes));
  const rows = r.puts[0].body.rows;
  assert.strictEqual(rows.length, 1);
  assert.strictEqual(rows[0].desc, desc, '引号里的逗号不该把描述切断');
  assert.strictEqual(rows[0].resp, '张文娟', '错位的话这一格会变成描述的后半截');
  assert.strictEqual(rows[0].status, '进行中', '最后一列还在原位，说明整行没有整体右移');
});


/* ---- 「恢复内置数据」必须有弹窗 ---- */

test('resetImport 仍替换成说明框——按钮摘了，但别的入口不能调到看板原版', () => {
  /* 看板原版的 resetImport 会清掉全部导入覆盖层和编辑再整页重载。按钮虽然摘了，
     控制台、或者以后换一版看板副本都可能调到它，所以这层替换必须留着。 */
  const env = makeEnv(clone(BASE));
  const shown = [];
  const toasted = [];
  env.sandbox.modal = (title, html) => shown.push({ title, html });
  env.sandbox.toast = (m) => toasted.push(m);
  withBoard(env);

  env.sandbox.resetImport();
  assert.strictEqual(shown.length, 1, '要弹窗，不能只 toast');
  assert.ok(shown[0].title.indexOf('没有执行任何操作') >= 0, shown[0].title);
  assert.ok(shown[0].html.indexOf('刚才什么都没有发生') >= 0, '得把「没发生」讲明白');
  assert.ok(shown[0].html.indexOf('restore_snapshot.py') >= 0, '要指出真正的回退路径');
  assert.strictEqual(toasted.length, 0, '别再用会消失的 toast 传达这件事');
});

test('它仍然是空操作，不碰任何数据', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.modal = () => {};
  env.sandbox.D = { projects: [{ code: 'P1' }], issues: [] };
  env.sandbox.EDITS = { projects: { P1: { name: '改过' } }, goals: {}, issues: {}, risks: {} };
  withBoard(env);
  const before = JSON.stringify([env.sandbox.D, env.sandbox.EDITS]);
  env.sandbox.resetImport();
  assert.strictEqual(JSON.stringify([env.sandbox.D, env.sandbox.EDITS]), before, '一个字节都不该动');
  assert.strictEqual(env.calls.filter((c) => c.method !== 'GET').length, 0, '也不该发任何写请求');
});


/* ---- 截止月固定为最新，页头下拉撤掉 ---- */

test('预载用服务端算出的最新月份，不沿用个人状态里存的旧月份', () => {
  /* 下拉撤掉之后，state.asOf 就是上次会话的残留。新数据导进来还停在老月份上，
     页面会一直显示过期口径。 */
  const data = clone(BASE);
  data.state.asOf = '2026-05';          // 上次会话停在 5 月
  data.defaultMonth = '2026-08';        // 服务端算出来最新是 8 月
  const { storage } = makeEnv(data);
  assert.strictEqual(JSON.parse(storage.getItem('pmc_state_v4')).asOf, '2026-08');
});

test('服务端算不出月份时，退回个人状态里的值', () => {
  const data = clone(BASE);
  data.state.asOf = '2026-05';
  data.defaultMonth = '';
  const { storage } = makeEnv(data);
  assert.strictEqual(JSON.parse(storage.getItem('pmc_state_v4')).asOf, '2026-05');
});

test('页头的「截止」整块摘掉', () => {
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  const env = makeEnv(data);
  let removed = null;
  const bar = { removeChild: (node) => { removed = node; } };
  const wrap = { className: 'ctl', parentNode: bar };
  env.sandbox.__elements.selMonth = { parentNode: wrap };
  env.sandbox.__elements.sfAsOf = { textContent: '' };
  withBoard(env);
  assert.strictEqual(removed, wrap, '「截止」两个字跟 select 是一块的，要一起摘掉');
});

test('左下角写「财务数据截止」——月份取自月度累计支出底单，是财务口径', () => {
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  const env = makeEnv(data);
  const label = { nodeType: 3, nodeValue: '数据截止 ' };
  env.sandbox.__elements.sidefoot = { firstChild: label };
  env.sandbox.__elements.sfAsOf = { textContent: '' };
  withBoard(env);
  assert.strictEqual(label.nodeValue, '财务数据截止 ');
});

test('左下角不再写两个日期', () => {
  /* 原本是 `meta.asOf + " / 2026-08"`：前者成本截止、后者写死的进度截止。 */
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  const env = makeEnv(data);
  const foot = { textContent: '2026-06 / 2026-08' };
  env.sandbox.__elements.sfAsOf = foot;
  withBoard(env);
  assert.strictEqual(foot.textContent, '2026-08');
});

test('KPI 卡底下那行「截止」小字删掉，三页都删', () => {
  /* 左下角已经报过一次截止月，卡片上每张再报一遍就是噪音。 */
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  const env = makeEnv(data);
  const card = (sub) => '<div class="kpi"><div class="vl">7</div><div class="sub">' + sub + '</div></div>';
  env.sandbox.pgStaff = () => card('截止 2026-08');
  env.sandbox.pgIssues = () => card('截止 2026-08');
  /* 数据中心那张写的是双口径：成本一个月、进度另一个月（V6 交付时成本只到 6 月）。 */
  env.sandbox.pgData = () => card('截止 2026-06（成本）/ 2026-08（进度）');
  withBoard(env);
  ['pgStaff', 'pgIssues', 'pgData'].forEach((page) => {
    const html = env.sandbox[page]();
    assert.strictEqual(html.indexOf('截止'), -1, page + ' 还留着截止小字：' + html);
    assert.ok(html.indexOf('<div class="vl">7</div>') >= 0, page + ' 把卡片本身删掉了');
  });
});

test('甘特图上那句「截止」不动', () => {
  /* 那是红虚线的标注，图上的标尺，删了就看不出线画在哪个月。 */
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  const env = makeEnv(data);
  env.sandbox.pgIssues = () => '<text fill="#d9534f">截止 2026-08</text>';
  withBoard(env);
  assert.ok(env.sandbox.pgIssues().indexOf('截止 2026-08') >= 0);
});


/* ---- 年度目标的「完成」判定 ---- */

/* 装上看板 board.html 里那三个原版函数，桥接层要覆盖的就是它们。 */
function withGoalJudgement(env, asOf) {
  env.sandbox.S = { asOf: asOf || '2026-08' };
  env.sandbox.asOfEnd = function () {
    const p = env.sandbox.S.asOf.split('-');
    return new Date(+p[0], +p[1], 0);
  };
  env.sandbox.done = function (g) {
    if (!g.fin) return false;
    return new Date(g.fin) <= env.sandbox.asOfEnd();
  };
  env.sandbox.dueBy = function (g) {
    const d = g.planLast || g.planFirst;
    return d ? new Date(d) <= env.sandbox.asOfEnd() : false;
  };
  withBoard(env);
  return env.sandbox;
}

test('完成日晚于财务截止月，仍然算完成', () => {
  /* 截止月跟着月度累计支出底单走，投入底单永远比进度晚一个月。原来的
     `fin <= asOfEnd()` 会把本月填的完成日判成未完成——保存成功却看不见。
     实测 2026-09-18：HY-2003-A(09-13)、MI283(09-30)、FD242-A(09-10) 三条。 */
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  const box = withGoalJudgement(makeEnv(data), '2026-08');
  assert.strictEqual(box.done({ fin: '2026-09-13' }), true, '9 月完成也要算完成');
  assert.strictEqual(box.done({ fin: '2026-08-20' }), true);
  assert.strictEqual(box.done({ fin: '' }), false, '没填完成日就是未完成');
  assert.strictEqual(box.done({}), false);
  assert.strictEqual(box.done({ fin: null }), false);
});

test('完成日正好是截止月最后一天，不能判成未完成', () => {
  /* `new Date('2026-08-31')` 按 ISO date-only 解析成 UTC 零点（+08:00 是当天 08:00），
     asOfEnd() 是本地零点，一比就成了「晚于截止」。 */
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  const box = withGoalJudgement(makeEnv(data), '2026-08');
  assert.strictEqual(box.done({ fin: '2026-08-31' }), true);
});

test('计划完成日正好是截止月最后一天，未完成就算滞后', () => {
  /* 同一个时区错位打在 dueBy 上：AB300、OZ278 计划完成 2026-08-31，未完成，
     却显示「进行中」。96 条年度目标里 85 条的计划日落在月末。 */
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  const box = withGoalJudgement(makeEnv(data), '2026-08');
  assert.strictEqual(box.dueBy({ planLast: '2026-08-31' }), true, '月末当天应判为已到期');
  assert.strictEqual(box.dueBy({ planLast: '2026-08-30' }), true);
  assert.strictEqual(box.dueBy({ planLast: '2026-09-01' }), false, '下个月的计划还没到期');
  assert.strictEqual(box.dueBy({ planFirst: '2026-08-31' }), true, 'planLast 为空时退回 planFirst');
  assert.strictEqual(box.dueBy({}), false, '两个计划日都没有就谈不上到期');
  assert.strictEqual(box.dueBy({ planLast: '' }), false);
});

test('编辑年度目标的提示写明「状态」不进表格', () => {
  /* g.status 全站只有编辑弹窗自己读一次（回显选中项），达成情况是算出来的。
     不写明白，选了「滞后完成」保存、表格的「达成情况」却纹丝不动，看上去就像没存上。 */
  const env = makeEnv(clone(BASE));
  env.sandbox.modal = (title, html) => html;      // 桥接层会包住它，改写里面的文案
  withBoard(env);
  const html = env.sandbox.modal('编辑年度目标进度',
    '<div class="hint">修改只保存在本机浏览器（覆盖层），不改动底单原文件；' +
    '导出与日志会体现。清空实际完成日即视为未完成。</div>');
  assert.ok(String(html).indexOf('「状态」只写进底单导出') >= 0, '提示里要说清楚：' + html);
  assert.ok(String(html).indexOf('由 计划完成日 + 实际完成日 推出') >= 0);
});


/* ---- 项目主数据：新增与删除（都在底单详情页的网格里） ---- */

const PROJECT_IMPMAP = {
  '项目主数据底单': { key: 'projects', id: 'code', m: {
    '项目代码': 'code', '项目名称': 'name', '项目大类': 'big',
    '牵头科室': 'dept', '负责人': 'owner', '项目阶段': 'stage' } },
};

function projectGridEnv(over) {
  const opts = over || {};
  const data = clone(BASE);
  Object.assign(data.bootstrap, opts.bootstrap || {});
  /* 新增项目看「编辑/导出」这一位；删项目看角色（Admin / PMO），是两个开关。 */
  data.bootstrap.flags.edit = opts.edit === undefined ? true : opts.edit;
  data.bootstrap.flags.projectAdmin =
    opts.projectAdmin === undefined ? true : opts.projectAdmin;
  data.rowKeys = { projects: opts.projects ? opts.projects.map((row) => row.code) : ['CR287/CA288'] };
  data.rowVersions = { projects: data.rowKeys.projects.map(() => 1) };
  data.editableFields = { projects: opts.editableFields || ['name', 'dept', 'owner', 'stage', 'big'] };
  if (opts.spendSources) data.spendSources = opts.spendSources;
  if (opts.financeAsOf) data.financeAsOf = opts.financeAsOf;
  /* 新建项目走专用接口，它只认这 6 个字段，多送一个直接 422。 */
  data.createFields = { projects: ['code', 'name', 'big', 'dept', 'owner', 'stage'] };
  data.requiredFields = { projects: ['code', 'name', 'dept', 'owner'] };
  data.cascadeDeleteDatasets = ['projects'];
  data.deletableDatasets = [];
  data.fieldRules = {
    'projects.big': { kind: 'enum', values: ['制剂', '原料药'] },
    name: { kind: 'text', max: 500 },
    yrB: { kind: 'num' }, yrS: { kind: 'num' }, totS: { kind: 'num' },
  };

  const env = makeEnv(data);
  const modals = [];
  const reloaded = [];
  const s = env.sandbox;
  s.location = { href: '', reload: () => { reloaded.push(1); } };
  if (opts.editProject) s.editProject = opts.editProject;
  if (opts.toast) s.toast = opts.toast;

  const impact = opts.impact || {
    code: 'CR287/CA288', name: '卡替拉韦/利匹韦林', exists: true,
    delete: { goals: 1, nodes: 10 }, km: { km_ref: 20, km_frm: 2 },
    keep: { monthly: 4, cost: 2 },
  };
  const nativeFetch = s.fetch;
  s.fetch = (url, options) => {
    if (String(url).indexOf('/api/projects/impact') === 0) {
      env.calls.push({ url, method: 'GET', body: null });
      return Promise.resolve({ ok: true, json: () => Promise.resolve(impact) });
    }
    return nativeFetch(url, options);
  };

  withGrid(env, {
    IMPMAP: opts.IMPMAP || PROJECT_IMPMAP,
    D: {
      projects: opts.projects || [{ code: 'CR287/CA288', name: '卡替拉韦/利匹韦林',
                   dept: '化学研究一室', owner: '李二永', stage: '申报阶段' }],
      monthly: opts.monthly || [],
      depts: [{ dept: '化学研究一室' }, { dept: '化学研究二室' }],
      people: [{ name: '杨琳' }, { name: '李二永' }],
    },
  });
  // 这一组要看弹窗的先后（先新增表单/确认框，再可能是错误框），所以收成数组。
  s.modal = (title, html) => { modals.push({ title, html }); };
  s.optsFor = (token) => {
    if (token === 'DEPT') return ['', '化学研究一室', '化学研究二室'];
    if (token === 'OWNER') return ['', '杨琳', '李二永'];
    return null;
  };
  return { env, s, modals, reloaded };
}

/* 从一段 HTML 里点某个按钮。reg 的 id 格式两套测试不一样，统一走 s.fire。 */
function fireButton(s, html, label) {
  const re = /fire\('([^']+)'\)[^>]*>([^<]*)<\/button>/g;
  let m;
  while ((m = re.exec(html))) {
    if (m[2].indexOf(label) >= 0) return s.fire(m[1]);
  }
  throw new Error('没找到按钮「' + label + '」：' + html.slice(0, 500));
}

/* 打开项目主数据的网格页，返回这一页的 HTML。 */
function openProjectGrid(s) {
  return openGrid(s, '项目主数据底单');
}

test('项目的新增与删除都在底单详情页里，数据中心不再单挂一节', () => {
  /* 两个入口写同一张表，谁也说不清该走哪条。统一到网格之后，
     数据中心那一节连同它的新建表单一起撤了。 */
  const ctx = projectGridEnv();
  const center = ctx.s.pgData();
  assert.strictEqual(center.indexOf('项目主数据管理'), -1, '旧的那一节该没了：' + center);
  const grid = openProjectGrid(ctx.s);
  assert.ok(grid.indexOf('+ 新增项目') >= 0, '入口在网格页顶上：' + grid.slice(0, 400));
  assert.ok(grid.indexOf('>删除</button>') >= 0, '每一行右边有删除');
});

test('没有「编辑/导出」权限，网格里不出现项目的新增与删除', () => {
  /* 看得见按钮就会有人点，而服务端一定会拒。 */
  const ctx = projectGridEnv({ edit: false, projectAdmin: false });
  const grid = openProjectGrid(ctx.s);
  assert.strictEqual(grid.indexOf('+ 新增项目'), -1);
  assert.strictEqual(grid.indexOf('>删除</button>'), -1);
});

test('有编辑权但不是 Admin / PMO：能新增项目，不能删', () => {
  /* 删项目是级联软删，连带这个项目的进度、目标、节点、问题、风险一起没。
     「编辑/导出」这一位 41 个人都有，其中 28 个是项目负责人——删不能挂在它上面。
     建项目则相反：建错了改掉就行，不是一个量级。 */
  const ctx = projectGridEnv({ edit: true, projectAdmin: false });
  const grid = openProjectGrid(ctx.s);
  assert.ok(grid.indexOf('+ 新增项目') >= 0, '新增只要「编辑/导出」：' + grid.slice(0, 300));
  assert.strictEqual(grid.indexOf('>删除</button>'), -1, '删除要 Admin / PMO 角色');
  assert.ok(grid.includes('>编辑</button>'), '有编辑权应有编辑入口');
});


test('项目底单逐行编辑复用已包装入口：有编辑权非管理用户能编辑不能删除', () => {
  const edited = [];
  const ctx = projectGridEnv({
    edit: true, projectAdmin: false,
    monthly: [{ code: 'CA288', ym: '2026-09', amt: 70.47 }],
    editProject: (code) => { edited.push(code); },
  });
  const yrS = fakeInput(ctx.env, 'ep_yrS');
  const totS = fakeInput(ctx.env, 'ep_totS');
  const grid = openProjectGrid(ctx.s);
  assert.ok(grid.includes('>编辑</button>'), '每个可编辑项目应有明确入口');
  assert.ok(grid.includes('<th class="gidx">操作</th>'));
  assert.ok(!grid.includes('>删除</button>'), '删除仍要求 Admin / PMO');
  fireButton(ctx.s, grid, '编辑');
  assert.deepStrictEqual(edited, ['CR287/CA288'], '完整代码传给 window.editProject');
  assert.strictEqual(yrS.readOnly, true, '底单入口仍经过支出来源锁定包装');
  assert.strictEqual(totS.readOnly, true);
});

test('项目底单没有编辑权时不出现逐行编辑入口', () => {
  const ctx = projectGridEnv({ edit: false, projectAdmin: false });
  assert.ok(!openProjectGrid(ctx.s).includes('>编辑</button>'));
});

['新增', '编辑', '删除'].forEach((action) => {
  ['pending', 'focused'].forEach((draft) => {
    test('项目底单' + action + '先阻止切换并保留其他行的' +
      (draft === 'pending' ? '待保存值' : '未失焦输入'), async () => {
      const edited = [], notices = [];
      const ctx = projectGridEnv({
        projects: [
          { code: 'OTHER', name: '其他项目', dept: '化学研究一室', owner: '杨琳' },
          { code: 'CR287/CA288', name: '卡替拉韦/利匹韦林',
            dept: '化学研究一室', owner: '李二永', stage: '申报阶段' },
        ],
        editProject: (code) => { edited.push(code); },
        toast: (message) => { notices.push(message); },
      });
      const grid = openProjectGrid(ctx.s);
      const input = cell('projects', 'CR287/CA288', 'name', 'pending-name');
      if (draft === 'pending') onGridChange(ctx.s, input);
      else ctx.s.document.activeElement = input;
      ctx.s.confirm = () => false;
      fireButton(ctx.s, grid, action === '新增' ? '+ 新增项目' : action);
      await tick();

      assert.ok(!ctx.modals.some((modal) => modal.html.includes('id="gNewGo"')),
        '先处理网格改动，再打开新增表单');
      assert.deepStrictEqual(edited, [], '不能在其他行草稿未处理时打开编辑');
      assert.strictEqual(ctx.env.calls.filter((call) =>
        String(call.url).includes('/api/projects/impact')).length, 0,
        '不能在其他行草稿未处理时开始删除');
      assert.strictEqual(ctx.env.calls.filter((call) =>
        call.url === '/api/edits' || call.url === '/api/projects').length, 0);
      assert.strictEqual(ctx.reloaded.length, 0);
      assert.ok(notices.some((message) => /未保存|没保存|先保存/.test(message)),
        '应说明先保存或主动放弃网格改动');
      const after = ctx.s.pgData();
      assert.ok(after.includes('1 处改动未保存'), '阻止或取消后脏状态仍在');
      assert.ok(after.includes('value="pending-name"'), '阻止或取消后新值仍在格子里');
      assert.strictEqual(ctx.s.D.projects.find((row) => row.code === 'CR287/CA288').name,
        '卡替拉韦/利匹韦林', '尚未保存的值不能先写进项目数据');

      saveNow(ctx.s);
      const changes = ctx.env.calls.filter((call) => call.url === '/api/edits')[0].body.changes;
      assert.deepStrictEqual(changes, [{
        dataset: 'projects', rowKey: 'CR287/CA288', patch: { name: 'pending-name' }, version: 1,
      }], '处理完阻断后仍能明确保存原来的草稿');
    });
  });
});

test('新增项目：按服务端的 payload 形状提交，且值去掉首尾空格', async () => {
  const ctx = projectGridEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '+ 新增项目');
  Object.assign(ctx.s.__elements, {
    gn_code: { value: ' NEW01 ' }, gn_name: { value: '新项目' }, gn_big: { value: '制剂' },
    gn_dept: { value: '化学研究一室' }, gn_owner: { value: ' 杨琳 ' }, gn_stage: { value: '' },
  });
  fireButton(ctx.s, ctx.modals[0].html, '新增');
  await tick();
  const call = ctx.env.calls.filter((c) => c.url === '/api/projects')[0];
  assert.ok(call, '没发出新增请求：' + JSON.stringify(ctx.env.calls.map((c) => c.url)));
  assert.deepStrictEqual(call.body, {
    payload: { code: 'NEW01', name: '新项目', big: '制剂',
               dept: '化学研究一室', owner: '杨琳' },
  }, '空着的项目阶段不送，专用接口对未知字段是报错不是忽略');
  ctx.s.__runTimers();
  assert.strictEqual(ctx.reloaded.length, 1, '新项目要整页重载才进得了 window.__DATA__');
});

test('新增项目：必填项没填就不发请求', async () => {
  const ctx = projectGridEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '+ 新增项目');
  Object.assign(ctx.s.__elements, {
    gn_code: { value: 'NEW01' }, gn_name: { value: '' }, gn_big: { value: '' },
    gn_dept: { value: '化学研究一室' }, gn_owner: { value: '' }, gn_stage: { value: '' },
  });
  fireButton(ctx.s, ctx.modals[0].html, '新增');
  await tick();
  assert.strictEqual(ctx.env.calls.filter((c) => c.url === '/api/projects').length, 0);
});

test('新增项目：值域外的项目大类在前端就被挡下，不去撞服务端', async () => {
  const ctx = projectGridEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '+ 新增项目');
  Object.assign(ctx.s.__elements, {
    gn_code: { value: 'NEW01' }, gn_name: { value: '新项目' }, gn_big: { value: '生物药' },
    gn_dept: { value: '化学研究一室' }, gn_owner: { value: '杨琳' }, gn_stage: { value: '' },
  });
  fireButton(ctx.s, ctx.modals[0].html, '新增');
  await tick();
  assert.strictEqual(ctx.env.calls.filter((c) => c.url === '/api/projects').length, 0);
});

test('科室主任新增时科室被锁死在本科室', () => {
  const ctx = projectGridEnv();      // BASE 就是 scope=dept / 化学研究一室
  fireButton(ctx.s, openProjectGrid(ctx.s), '+ 新增项目');
  const html = ctx.modals[0].html;
  assert.ok(html.indexOf('id="gn_dept" value="化学研究一室" readonly') >= 0,
    '科室应是只读的，让人填了再被服务端拒是最差的体验：' + html);
});

test('看得见全部项目的人可以自己选科室', () => {
  const ctx = projectGridEnv({ bootstrap: { scope: 'all', dept: null } });
  fireButton(ctx.s, openProjectGrid(ctx.s), '+ 新增项目');
  const html = ctx.modals[0].html;
  assert.strictEqual(html.indexOf('readonly'), -1, '不该锁死');
  assert.ok(html.indexOf('化学研究二室') >= 0, html);
});

test('删除项目：先取影响面，代码在查询参数里且做了 URL 编码', async () => {
  const ctx = projectGridEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '删除');
  await tick();
  const call = ctx.env.calls.filter((c) => String(c.url).indexOf('/api/projects/impact') === 0)[0];
  assert.ok(call, '没有先预演就要删：' + JSON.stringify(ctx.env.calls.map((c) => c.url)));
  assert.strictEqual(call.url, '/api/projects/impact?code=CR287%2FCA288',
    '项目代码里有斜杠，不编码会被路由当成路径');
});

test('删除项目：确认框把影响面摊开，没有具体数字的确认框等于没有确认框', async () => {
  const ctx = projectGridEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '删除');
  await tick();
  const html = ctx.modals[0].html;
  assert.ok(html.indexOf('年度目标 1 条') >= 0, html);
  assert.ok(html.indexOf('关键节点 10 条') >= 0);
  assert.ok(html.indexOf('关键指标台账 22 条') >= 0, '14 张台账合并成一个数报出来');
  assert.ok(html.indexOf('月度累计支出 4 条') >= 0, '财务底单要说明是保留的');
  assert.ok(html.indexOf('无法在页面上恢复') >= 0, '不可逆的操作得先说后果');
  assert.ok(html.indexOf('总数不变') >= 0, '财务底单留着，得让人知道全所口径不受影响');
  /* 确认框是给业务老师看的，只讲后果不讲机制。下面这几个词都是我们内部的叫法，
     写进去只会让人以为数据出了问题——哪个又被写回来了，这里就红。 */
  ['快照', '数据库', '孤儿'].forEach((word) => {
    assert.strictEqual(html.indexOf(word), -1, '确认框里不该出现内部说法：' + word);
  });
});

test('删除项目：确认之后才发 DELETE，代码同样编码', async () => {
  const ctx = projectGridEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '删除');
  await tick();
  assert.strictEqual(ctx.env.calls.filter((c) => c.method === 'DELETE').length, 0,
    '弹出确认框的那一刻还不能删');
  fireButton(ctx.s, ctx.modals[0].html, '确认删除');
  await tick();
  const call = ctx.env.calls.filter((c) => c.method === 'DELETE')[0];
  assert.ok(call, '确认之后没发删除请求');
  assert.strictEqual(call.url, '/api/projects?code=CR287%2FCA288');
});

test('删除项目：确认按钮按下就禁掉，手快点第二下不会发第二个 DELETE', async () => {
  /* 成功之后还要等 700ms 才 reload，这段时间按钮仍在页面上。软删幂等，重复请求不会
     多删东西，但第二个多半撞 404 弹出「删除失败」——明明删成功了却报错。 */
  const ctx = projectGridEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '删除');
  await tick();
  const button = { id: 'pmDelGo', disabled: false, textContent: '', style: {} };
  ctx.s.__elements.pmDelGo = button;

  fireButton(ctx.s, ctx.modals[0].html, '确认删除');
  assert.strictEqual(button.disabled, true, '按下之后就该禁掉');
  assert.strictEqual(button.textContent, '删除中…');
  fireButton(ctx.s, ctx.modals[0].html, '确认删除');      // 手快的第二下
  await tick();
  assert.strictEqual(ctx.env.calls.filter((c) => c.method === 'DELETE').length, 1,
    '只该发一个 DELETE');
});

test('删除项目：名下没有关联数据时也说得明白', async () => {
  const ctx = projectGridEnv({ impact: { code: 'CR287/CA288', delete: {}, km: {}, keep: {} } });
  fireButton(ctx.s, openProjectGrid(ctx.s), '删除');
  await tick();
  assert.ok(ctx.modals[0].html.indexOf('这个项目名下没有关联数据') >= 0, ctx.modals[0].html);
});


/* ---- AI 提示词里的完成率必须现算 ---- */

test('AI 提示词的目标完成率按当前 goals 现算，不读 projects.cr', async () => {
  /* projects.cr 是首次装载时的快照，页面从来不用它——表格和详情都走 projStat(code)。
     只有这份提示词还在读存量值，于是模型看到的完成率和人看到的是两个数：
     2026-09-18 实测真库 76 个项目里 12 个对不上，CA214 存 100 / 现算 0，FD242-A 反过来。
     项目删除会连带删年度目标，不现算只会更歪。 */
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env);
  data.projects[0].cr = 100;                       // 库里存的快照
  data.goals = data.goals.map((g) => (g.code === data.projects[0].code
    ? Object.assign({}, g, { fin: '' }) : g));     // 但这个项目一条都没完成
  /* 用看板真货，别手写一份近似实现。 */
  vm.runInContext(boardFn('projStat') + ';window.projStat = projStat;', env.context);
  env.sandbox.done = (goal) => !!String(goal.fin || '').trim();

  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.strictEqual(detailCell(prompt, data.projects[0].code, '目标完成率%'), '0',
    '应当是现算的 0，不是库里存的 100');
});

test('看板还没定义 projStat 时退回行上的值，不把明细段整段弄丢', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env);                      // 没注入 projStat
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.indexOf(data.projects[0].code + '|') >= 0, '明细段还得在');
});

/* ---- 年度目标下钻的汇总条 ---- */

/* 原先写的是「已完成 N ｜ 其中按期 N」：两个数相等时读着像同义反复——用户问的就是
   「已完成不就是按期么」。而且下面表格的「达成情况」有四种取值（按期 / 滞后完成 /
   进行中 / 滞后），汇总条只报两个半，对不上。 */
function goalDrillHead(rows) {
  const vm2 = require('vm');
  const box = vm2.createContext({});
  vm2.runInContext(boardFn('drillGoals'), box);
  /* 完成判定用桥接层覆盖后的口径：填了实际完成日即完成，不看截止月。 */
  box.done = (g) => !!(g && g.fin);
  box.dueBy = (g) => {
    const plan = g && (g.planLast || g.planFirst);
    return plan ? new Date(plan) <= new Date('2026-08-31') : false;
  };
  box.goalCols = () => [];
  box.projModal = () => {};
  box.editGoal = () => {};
  let head = '';
  box.drill = (t, c, r, o) => { head = o.head; };
  vm2.runInContext('drillGoals', box)('标题', rows);
  return head.replace(/<[^>]+>/g, '');
}

test('下钻汇总条的四个数和「达成情况」那一列一一对应，加起来等于总数', () => {
  /* 这组就是库里 goal='获得批件' 那 9 条的真实形态。 */
  const head = goalDrillHead([
    { code: 'WT2206', fin: '2026-01-30', planLast: '2026-02-28', ontime: '按期' },
    { code: 'CA026', fin: '2026-03-10', planLast: '2026-03-31', ontime: '按期' },
    { code: 'LA114', planLast: '2026-09-30' },        // 计划日还没到 → 进行中
    { code: 'LA231', planLast: '2026-12-31' },
    { code: 'FL058-1', planLast: '2026-12-31' },
    { code: 'ET142-1', planLast: '2026-12-31' },
    { code: 'FC181', planLast: '2026-06-30' },        // 计划日过了还没完成 → 滞后
    { code: 'WT2203', planLast: '2026-03-31' },
    { code: 'AM059', planLast: '2026-06-30' },
  ]);
  assert.strictEqual(head, '9 项目标 ｜ 已完成 2（按期 2 ｜ 滞后完成 0） ｜ 未完成 7（进行中 4 ｜ 滞后 3）');
  assert.strictEqual(head.indexOf('其中按期'), -1, '「已完成 N ｜ 其中按期 N」那个写法不要再回来');
});

test('已完成里分得出按期和滞后完成——这俩本来就不是一回事', () => {
  /* 用户问「已完成不就是按期么」：不是。拖过计划日才完成的算「滞后完成」，
     原来的汇总条把它藏在「已完成」里不单独报，才让人以为两者等同。 */
  const head = goalDrillHead([
    { code: 'A', fin: '2026-03-10', planLast: '2026-03-31', ontime: '按期' },
    { code: 'B', fin: '2026-05-20', planLast: '2026-03-31', ontime: '逾期' },
  ]);
  assert.strictEqual(head, '2 项目标 ｜ 已完成 2（按期 1 ｜ 滞后完成 1） ｜ 未完成 0（进行中 0 ｜ 滞后 0）');
});

test('一条都没有时四个数全是 0，不要出现空白或 NaN', () => {
  assert.strictEqual(goalDrillHead([]),
    '0 项目标 ｜ 已完成 0（按期 0 ｜ 滞后完成 0） ｜ 未完成 0（进行中 0 ｜ 滞后 0）');
});

/* 扫出源码里所有含「逾期」的字符串字面量，并把「底单口径的取值比较」放行。

   放行的判据是同一行里出现 ontime：g.ontime 这个字段存的值确实是「按期 / 逾期」，
   那是底单的写法，代码里要拿它做判断；不带 ontime 的就是往页面上写的标签。
   注释里用的是「逾期」（全角引号），不会被这条正则捞到。 */
function overdueLabels(src) {
  const bad = [];
  src.split(String.fromCharCode(10)).forEach((line, i) => {
    const hits = line.match(/'[^']*逾期[^']*'/g) || [];
    hits.forEach((lit) => {
      if (lit === "'逾期'" && line.indexOf('ontime') >= 0) return;
      bad.push((i + 1) + ': ' + lit);
    });
  });
  return bad;
}

test('同一件事全站一个名字：滞后完成 / 滞后，页面上不许出现「逾期」', () => {
  /* 四个标签是 按期 / 滞后完成 / 滞后 / 进行中。之前 board.html 改过了、bridge-ui.js 里
     那份 multiProgress 的副本没改，滞后清单照旧渲染「逾期」——而同一页的下钻弹窗写
     「滞后完成」，用户看到的就是同一件事两个名字，问「逾期到底是滞后完成还是没完成」。

     上一版这条只盯了列头和下钻标题两个写死的字符串，漏的正是滞后清单那两行。改成扫
     全部字面量：只要不是 `g.ontime === '逾期'` 这种取值比较，一律算漏到页面上。 */
  assert.ok(BRIDGE.indexOf("t: '其中滞后完成'") >= 0, '达成明细表的列头要用统一的叫法');
  assert.deepStrictEqual(overdueLabels(BRIDGE), [], 'bridge 里有「逾期」漏到页面标签上');
  assert.deepStrictEqual(overdueLabels(BOARD_HTML), [], 'board.html 里有「逾期」漏到页面标签上');
});

test('「已过期未完成」是「滞后」的另一个名字，两个不能并存', () => {
  /* 同一档数据，KPI 卡叫「已过期未完成」、表格标签叫「滞后」、甘特图例又叫
     「已过期未完成」，对不上号。统一到标签那个词。 */
  assert.strictEqual(BRIDGE.indexOf('已过期未完成'), -1);
  assert.strictEqual(BOARD_HTML.indexOf('已过期未完成'), -1);
});

/* ---- 系统日志页 ---- */

/* 原来这张表挂在「数据中心」最底下，和导入导出混在一起——它不是工具，是审计记录，
   里面有全所每个人的登录时间、来源 IP 和改动明细。拆成独立页签，只给管理员和 PMO。
   服务端已经收口（看不到的人 B.log 直接是空数组），这里只验前端这一半。 */
function withLogPage(env, extra) {
  if (!env.sandbox.S) env.sandbox.S = { page: 'overview', f: {} };
  env.sandbox.NAV = [{ k: 'overview', t: '项目总览', i: '▦' }, { k: 'data', t: '数据中心', i: '▤' }];
  env.sandbox.sec = (title, body, note) =>
    '<sec t="' + title + '" n="' + (note || '') + '">' + body + '</sec>';
  env.sandbox.tbl = (id, cols, rows) =>
    '<tbl cols="' + cols.map((c) => c.t).join(',') + '" n="' + rows.length + '">';
  env.sandbox.getLog = () => (extra && extra.log) || [];
  env.sandbox.pgData = () => (extra && extra.dataHtml) || '';
  const nativeFetch = env.sandbox.fetch;
  env.sandbox.fetch = (url, options) => {
    if (String(url).indexOf('/api/action-log') !== 0) return nativeFetch(url, options);
    env.calls.push({ url, method: 'GET', credentials: options && options.credentials });
    if (extra && extra.fetch) return extra.fetch(url);
    const items = ((extra && extra.log) || []).slice().reverse();
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ items,
      total: extra && extra.total != null ? extra.total : items.length, page: 1, pageSize: 20 }) });
  };
  withBoard(env);
  return env.sandbox;
}

function logSearchEnv(extra) {
  const data = clone(BASE);
  data.bootstrap.flags.viewLog = true;
  const env = makeEnv(data);
  vm.runInContext(boardFn('esc'), env.context);
  const box = withLogPage(env, extra);
  ['logFilters', 'logStartDate', 'logEndDate', 'logActor', 'logReset'].forEach((id) => {
    box.__elements[id] = { value: '', dataset: {} };
  });
  box.__elements.wrap = { innerHTML: '' };
  box.__elements.pgTitle = { textContent: '' };
  box.S = { page: 'log', f: {} };
  box.render();
  return { env, box, wrap: box.__elements.wrap };
}

function submitLog(box) { box.__elements.logFilters.onsubmit({ preventDefault() {} }); }
function clickLog(wrap, dataset) { wrap.onclick({ target: { closest: () => ({ dataset }) } }); }
const logQueries = (env) => env.calls.filter((c) => String(c.url).indexOf('/api/action-log') === 0);

test('有权限时，系统日志是独立页签，排在数据中心之后', () => {
  const data = clone(BASE);
  data.bootstrap.flags.viewLog = true;
  const box = withLogPage(makeEnv(data));
  assert.deepStrictEqual(box.NAV.map((n) => n.k), ['overview', 'data', 'log']);
  assert.strictEqual(box.NAV[2].t, '系统日志');
});

test('没权限时不挂页签', () => {
  const data = clone(BASE);
  data.bootstrap.flags.viewLog = false;
  const box = withLogPage(makeEnv(data));
  assert.deepStrictEqual(box.NAV.map((n) => n.k), ['overview', 'data']);
});

test('上次停在日志页、这次权限没了，退回总览而不是卡在空白页', () => {
  /* 换了个人登录、或者角色被调整。不兜住的话 render 会停在一张点不动的空页上。 */
  const data = clone(BASE);
  data.bootstrap.flags.viewLog = false;
  data.state = { page: 'log' };
  const env = makeEnv(data);
  env.sandbox.S = { page: 'log', f: {} };
  withLogPage(env);
  assert.strictEqual(env.sandbox.S.page, 'overview');
});

test('日志表带上来源 IP 一列，新的排在前面', async () => {
  const data = clone(BASE);
  data.bootstrap.flags.viewLog = true;
  const box = withLogPage(makeEnv(data), {
    log: [{ t: '08:00', who: '罗洪浪', act: '登录', det: '浏览器钉钉扫码', ip: '10.1.2.3' },
          { t: '09:00', who: '吴明蓉', act: '编辑项目信息', det: 'PA280-A', pg: '人员效率' }],
  });
  /* render 把页面写进 #wrap，假 DOM 里得先有这个节点。 */
  const wrap = { innerHTML: '' };
  box.__elements.wrap = wrap;
  box.__elements.pgTitle = { textContent: '' };
  box.S = { page: 'log', f: {} };
  box.render();
  await tick();
  const html = wrap.innerHTML;
  assert.ok(html.indexOf('来源 IP') >= 0, '列头要有 IP：' + html);
  assert.ok(html.indexOf('系统日志（2 条）') >= 0);
});

test('数据中心不再出现系统操作日志那一节', () => {
  /* 搬走了就得从原处摘掉，否则同一份日志两个地方显示，而且数据中心是所有人都能进的。 */
  const data = clone(BASE);
  data.bootstrap.flags.viewLog = false;      // 没权限时也要摘
  const box = withLogPage(makeEnv(data), {
    dataHtml: '<div class="sec"><h3>底单载入情况<span class="sp"></span></h3><div class="bd">保留</div></div>' +
      '<div class="sec"><h3>系统操作日志（304 条）<span class="sp"></span></h3><div class="bd">要摘掉</div></div>',
  });
  const html = box.pgData();
  assert.strictEqual(html.indexOf('系统操作日志'), -1, '这一节该摘掉：' + html);
  assert.ok(html.indexOf('底单载入情况') >= 0, '别的节不能误伤');
});



test('日志搜索：首屏查历史，日期和姓名组合查询并重置', async () => {
  const { env, box, wrap } = logSearchEnv();
  assert.ok(wrap.innerHTML.includes('开始日期') && wrap.innerHTML.includes('结束日期'));
  assert.ok(wrap.innerHTML.includes('加载中'));
  await tick();
  box.__elements.logStartDate.value = '2026-01-09';
  box.__elements.logEndDate.value = '2026-01-10';
  box.__elements.logActor.value = ' 张 ';
  submitLog(box);
  await tick();
  const query = new URL(logQueries(env).at(-1).url, 'http://local').searchParams;
  assert.strictEqual(query.get('actor'), '张');
  assert.strictEqual(query.get('start_date'), '2026-01-09');
  assert.strictEqual(query.get('end_date'), '2026-01-10');
  assert.strictEqual(query.get('page'), '1');
  assert.strictEqual(logQueries(env)[0].credentials, 'same-origin');
  box.__elements.logReset.onclick();
  await tick();
  const reset = new URL(logQueries(env).at(-1).url, 'http://local').searchParams;
  assert.ok(!reset.has('actor') && !reset.has('start_date') && !reset.has('end_date'));
  const count = logQueries(env).length;
  box.render();
  assert.strictEqual(logQueries(env).length, count, '普通重绘不能重复查询');
});

test('日志搜索：无匹配仍有控件，反向日期不发送请求', async () => {
  const { env, box, wrap } = logSearchEnv();
  await tick();
  assert.ok(wrap.innerHTML.includes('无符合条件的日志') && wrap.innerHTML.includes('logFilters'));
  box.__elements.logStartDate.value = '2026-10-21';
  box.__elements.logEndDate.value = '2026-10-20';
  submitLog(box);
  assert.strictEqual(logQueries(env).length, 1);
  assert.ok(wrap.innerHTML.includes('开始日期不能晚于结束日期'));
});

test('日志搜索：翻页与排序使用已应用条件，结果保持服务端顺序', async () => {
  const { env, box, wrap } = logSearchEnv({ total: 45, log: [
    { t: 'A', who: '服务端最后一条', act: '登录' }, { t: 'B', who: '服务端第一条', act: '登录' }] });
  await tick();
  box.__elements.logActor.value = '张';
  submitLog(box);
  await tick();
  box.__elements.logActor.value = '尚未查询';
  if (box.__elements.logActor.oninput) box.__elements.logActor.oninput();
  clickLog(wrap, { logPage: '2' });
  await tick();
  let query = new URL(logQueries(env).at(-1).url, 'http://local').searchParams;
  assert.strictEqual(query.get('page'), '2');
  assert.strictEqual(query.get('actor'), '张');
  clickLog(wrap, { logSort: 'who' });
  await tick();
  query = new URL(logQueries(env).at(-1).url, 'http://local').searchParams;
  assert.strictEqual(query.get('sort'), 'who');
  assert.strictEqual(query.get('page'), '1');
  assert.ok(wrap.innerHTML.indexOf('服务端第一条') < wrap.innerHTML.indexOf('服务端最后一条'));
});

test('日志搜索：迟到成功和错误不能覆盖最后一次查询', async () => {
  const pending = [];
  const { box, wrap } = logSearchEnv({ fetch: () => new Promise((resolve) => pending.push(resolve)) });
  box.__elements.logActor.value = '张三'; submitLog(box);
  box.__elements.logActor.value = '李四'; submitLog(box);
  pending[2]({ ok: true, json: () => Promise.resolve({ items: [{ who: '李四', act: '登录' }], total: 1, page: 1, pageSize: 20 }) });
  await tick();
  const latest = wrap.innerHTML;
  pending[1]({ ok: true, json: () => Promise.resolve({ items: [{ who: '张三' }], total: 1, page: 1, pageSize: 20 }) });
  pending[0]({ ok: false, status: 503, json: () => Promise.resolve({ detail: '旧请求失败' }) });
  await tick();
  assert.strictEqual(wrap.innerHTML, latest);
  assert.ok(latest.includes('李四') && !latest.includes('张三'));
});

test('日志搜索：失败可重试，离开页签后响应不覆盖当前页', async () => {
  let resolve;
  let fail = true;
  const { box, wrap } = logSearchEnv({ fetch: () => fail
    ? Promise.resolve({ ok: false, status: 503, json: () => Promise.resolve({ detail: '查询暂时不可用' }) })
    : new Promise((done) => { resolve = done; }) });
  await tick();
  assert.ok(wrap.innerHTML.includes('查询暂时不可用') && wrap.innerHTML.includes('logFilters'));
  fail = false;
  submitLog(box);
  box.S.page = 'overview';
  wrap.innerHTML = '其他页签';
  resolve({ ok: true, json: () => Promise.resolve({ items: [], total: 0, page: 1, pageSize: 20 }) });
  await tick();
  assert.strictEqual(wrap.innerHTML, '其他页签');
});

test('日志搜索：历史展示不写日志缓存，输入和单元格转义，导出保持原路径', async () => {
  const { env, box, wrap } = logSearchEnv({ log: [{ who: '<script>bad</script>', act: '登录', det: '<img>' }] });
  const original = env.storage.getItem('pmc_log');
  const bootstrapLog = JSON.stringify(box.__BRIDGE__.log);
  await tick();
  box.__elements.logActor.value = '\"><img>';
  submitLog(box);
  await tick();
  assert.ok(!wrap.innerHTML.includes('<script>') && !wrap.innerHTML.includes('<img>'));
  assert.ok(wrap.innerHTML.includes('&lt;script&gt;'));
  assert.ok(wrap.innerHTML.includes('onclick="expLog()"') && wrap.innerHTML.includes('最多 800 条'));
  assert.strictEqual(env.storage.getItem('pmc_log'), original);
  assert.strictEqual(JSON.stringify(box.__BRIDGE__.log), bootstrapLog);
  assert.strictEqual(env.calls.filter((c) => c.method === 'POST' && c.url === '/api/log').length, 0);
});

/* ---- 底单详情页（类 Excel 网格） ---- */

const GRID_IMPMAP = {
  '科室编制底单': { key: 'depts', m: { '科室': 'dept', '主任': 'director', '总人数': 'n' } },
  '月度累计支出底单': { key: 'monthly', m: { '项目代码': 'code', '月份(YYYY-MM)': 'ym', '本月投入(万元)': 'amt' } },
  '问题闭环底单': { key: 'issues', m: { '问题描述': 'desc', '提出月(YYYY-MM)': 'raiseYm',
                                  '目标闭环月(YYYY-MM)': 'targetYm', '完成进度%': 'prog' } },
};

function withGrid(env, opts) {
  const s = env.sandbox;
  /* 这几个用真货：网格要靠它们判断「值有没有真的变」「数字该存成什么」，
     手抄一份桩的话，看板改了口径这里照样绿。 */
  ['esc', 'num', 'logRaw', 'logVal', 'logField', 'reg', 'fire', 'fieldInput', 'zhSort'].forEach((name) => {
    vm.runInContext(boardFn(name), env.context);
  });
  vm.runInContext('var REG = {}, REGN = 0;', env.context);
  s.D = opts.D;
  s.IMPMAP = JSON.parse(JSON.stringify(opts.IMPMAP || GRID_IMPMAP));
  s.NUMF = { n: 1, amt: 1, prog: 1 };
  s.S = { page: 'data', asOf: '2026-08', f: {} };
  s.canEdit = () => opts.canEdit !== false;
  s.optsFor = () => null;
  s.scrollTo = () => {};
  s.confirm = () => true;
  s.modal = (title, body) => { s.__modal = { title, body }; };
  s.closeModal = () => { s.__modal = null; };
  s.csvForType = (type, rows) => 'CSV:' + type + ':' + rows.length;
  s.sec = (title, body) => '<div class="sec"><h3>' + title + '</h3><div class="bd">' + body + '</div></div>';
  /* 反映出列的 r()：用例要看底单名那一列渲染成了什么。 */
  s.tbl = (id, cols, rows) => rows
    .map((row) => cols.map((c) => (c.r ? c.r(row) : String(row[c.k]))).join('|'))
    .join('\n');
  s.pgData = () => opts.dataHtml || '<div class="sec"><h3>底单载入情况</h3><div class="bd">列表</div></div>';
  withBoard(env);
  return s;
}

/* 点开一张底单的网格页，返回这一页的 HTML。 */
function openGrid(s, sheetName) {
  const listed = s.tbl('ds', [{ k: 'n', t: '底单' }], [{ n: sheetName }]);
  const hit = /fire\('(r\d+)'\)/.exec(listed);
  assert.ok(hit, '底单名应该渲染成可点的链接：' + listed);
  s.fire(hit[1]);
  return s.pgData();
}

/* 取某一格的 input/select，用假 DOM 的 dataset 形状，够 onCellChange 用。 */
function cell(dataset, rowKey, field, value) {
  return { dataset: { gd: dataset, grk: rowKey, gk: field }, value: value,
           classList: { add() {}, remove() {}, toggle() {} } };
}

const DEPT_ROWS = () => [
  { dept: '化学研究三室', director: '甲', n: 10 },
  { dept: '化学研究一室', director: '乙', n: 20 },
  { dept: '化学研究二室', director: '丙', n: 30 },
];

function deptEnv(extra) {
  const data = clone(BASE);
  data.rowKeys = { depts: ['d-三室', 'd-一室', 'd-二室'] };
  data.rowVersions = { depts: [7, 8, 9] };
  data.editableFields = { depts: ['director', 'n'] };
  /* 与服务端 FIELD_RULES 同一份表，随 __BRIDGE__ 下发。 */
  data.fieldRules = {
    n: { kind: 'int', min: 0, max: 100000 },
    director: { kind: 'text', max: 500 },
  };
  data.deletableDatasets = [];
  Object.assign(data.bootstrap.flags, extra || {});
  return makeEnv(data);
}

function engineeringGridEnv(rows, role = '工程部') {
  const data = clone(BASE);
  data.bootstrap.configuredRole = role;
  data.bootstrap.allowedPages = ['engineering', 'data'];
  data.allowedDatasets = ['engineering_worklist'];
  data.editableFields = {engineering_worklist: ['sourceNo', 'importance', 'workItem', 'responsibleDept', 'owner', 'dueText', 'progressPct', 'progressNote']};
  data.createFields = data.editableFields;
  data.requiredFields = {engineering_worklist: ['workItem']};
  data.deletableDatasets = ['engineering_worklist'];
  data.rowKeys = {engineering_worklist: rows.map(r => r.id)};
  data.rowVersions = {engineering_worklist: rows.map((r, i) => i + 7)};
  data.fieldRules = {
    'engineering_worklist.progressPct': {kind: 'num', min: 0, max: 100},
    'engineering_worklist.workItem': {kind: 'text', max: 2000},
    'engineering_worklist.progressNote': {kind: 'text', max: 2000},
  };
  const env = makeEnv(data);
  env.sandbox.NAV = [{k: 'data', t: '数据中心'}];
  return {env, s: withGrid(env, {D: {engineering_worklist: rows}})};
}

for (const role of ['工程部', 'Admin']) test('工程部：' + role + '注册独立页面及9列标准映射', () => {
  const {env, s} = engineeringGridEnv([], role);
  assert.strictEqual(s.__PMB__.targetPage, 'engineering');
  assert.strictEqual(JSON.parse(env.storage.getItem('pmc_state_v4')).page, 'overview');
  assert.ok(s.NAV.some(item => item.k === 'engineering'));
  const mapping = s.IMPMAP['工程部工作清单'].m;
  assert.strictEqual(Object.keys(mapping).length, 9);
  assert.ok(!('区域' in mapping) && !('项目名称' in mapping));
  assert.strictEqual(mapping['项目'], 'workItem');
  assert.strictEqual(mapping['进度说明'], 'progressNote');
  assert.strictEqual(mapping['记录标识'], 'id');
  assert.ok(!s.NAV.some(item => item.k === 'it'));
});

for (const role of ['IT部', 'PMO']) test('工程部：' + role + '伪造页面代码仍不能注册入口', () => {
  const {s} = engineeringGridEnv([], role);
  assert.ok(!s.NAV.some(item => item.k === 'engineering'));
  assert.strictEqual(s.IMPMAP['工程部工作清单'], undefined);
});

const ENGINEERING_ROWS = () => [
  {id: 'E10', sourceNo: '10', projectName: '张项目', importance: '10', workItem: '通风整改', dueText: '2025.04.30（TBD）', progressPct: 100, progressNote: '第一行\n第二行'},
  {id: 'E2', sourceNo: '2', projectName: '阿项目', importance: '2', workItem: '设备处理', progressPct: 20},
  {id: 'E0', sourceNo: '', projectName: '波项目', importance: '', workItem: '新建配电房', progressPct: null},
];

test('工程部：两个入口同字段，隐藏源序号与ID，不套用IT字段及筛选', () => {
  const {env, s} = engineeringGridEnv(ENGINEERING_ROWS());
  const fromData = openGrid(s, '工程部工作清单');
  const fromPage = s.__PMB__.grid.html('engineering_worklist');
  for (const html of [fromData, fromPage]) {
    assert.ok(html.includes('共 3 行'));
    assert.ok(!html.includes('>序号<') && !html.includes('>记录标识<'));
    assert.ok(!html.includes('当前阶段') && !html.includes('id="gsite"'));
    assert.ok(html.includes('2025.04.30（TBD）'));
    assert.ok(html.includes('修改历史'));
    assert.strictEqual((html.match(/data-gsort=/g) || []).length, 7);
    assert.ok(!html.includes('区域') && !html.includes('项目名称'));
  }
  fireButton(s, fromData, '+ 新增一行');
  assert.ok(!s.__modal.body.includes('gn_area') && !s.__modal.body.includes('gn_projectName'));
  assert.ok(s.__modal.body.includes('gn_workItem'));
  ['q', 'csvForType'].forEach(name => vm.runInContext(boardFn(name), env.context));
  const csv = s.csvForType('工程部工作清单', s.D.engineering_worklist);
  const headers = csv.split('\n')[0].split(',');
  assert.strictEqual(headers.length, 9);
  assert.ok(!headers.includes('区域') && !headers.includes('项目名称'));
  assert.ok(!csv.includes('张项目'));
  assert.strictEqual(s.D.engineering_worklist[0].projectName, '张项目');
});

test('工程部：排序与跨页草稿保存保持原记录标识及版本', () => {
  const rows = Array.from({length: 55}, (_, i) => ({id: 'E' + (55 - i),
    workItem: '工作项' + (55 - i), projectName: '项目' + (55 - i), importance: String(55 - i), progressPct: 55 - i}));
  const {env, s} = engineeringGridEnv(rows);
  openGrid(s, '工程部工作清单');
  onGridChange(s, cell('engineering_worklist', 'E55', 'progressNote', '第一页草稿'));
  const sorted = Array.from(sortITGrid(s, 'importance').matchAll(/<textarea[^>]*data-grk="([^"]+)"[^>]*data-gk="workItem"/g), m => m[1]);
  assert.strictEqual(sorted.length, 50);
  assert.strictEqual(sorted[0], 'E1');
  assert.strictEqual(sorted[49], 'E50');
  const next = s.pgData().match(/onclick="fire\('([^']+)'\)"[^>]*>下一页 ›/);
  assert.ok(next, '存在第二页入口');
  s.fire(next[1]);
  assert.ok(s.pgData().includes('第一页草稿'));
  onGridChange(s, cell('engineering_worklist', 'E51', 'progressNote', '第二页草稿'));
  saveNow(s);
  assert.deepStrictEqual(env.calls.filter(c => c.url === '/api/edits')[0].body.changes,
    [{dataset: 'engineering_worklist', rowKey: 'E55', patch: {progressNote: '第一页草稿'}, version: 7},
     {dataset: 'engineering_worklist', rowKey: 'E51', patch: {progressNote: '第二页草稿'}, version: 11}]);
  assert.strictEqual(s.D.engineering_worklist[0].id, 'E55');
});


function itGridEnv(rows) {
  const data = clone(BASE);
  data.bootstrap.configuredRole = 'Admin';
  data.bootstrap.allowedPages = ['it', 'data'];
  data.allowedDatasets = ['it_projects'];
  data.editableFields = { it_projects: ['sourceNo', 'site', 'projectName', 'priority', 'currentStage', 'projectStatus', 'progressPct', 'remarks'] };
  data.rowKeys = { it_projects: rows.map(r => r.id) };
  data.rowVersions = { it_projects: rows.map((r, i) => i + 7) };
  data.fieldRules = {
    'it_projects.currentStage': {kind: 'enum', values: ['需求与方案', '开发与实施', '测试与验证', '上线试运行', '验收']},
    'it_projects.projectStatus': {kind: 'enum', values: ['正常', '项目暂停', '项目终止']},
    'it_projects.progressPct': {kind: 'num', min: 0, max: 100},
    'it_projects.priority': {kind: 'enum', values: ['高', '中', '低']},
  };
  const env = makeEnv(data);
  env.sandbox.NAV = [{k: 'data', t: '数据中心'}];
  return {env, s: withGrid(env, {D: {it_projects: rows}})};
}

const IT_SORT_ROWS = () => [
  {id: 'IT10', sourceNo: '10', projectName: '张项目', priority: '中', progressPct: 100},
  {id: 'IT2', sourceNo: '2', projectName: '阿项目', priority: '高', progressPct: 20},
  {id: 'IT0', sourceNo: '', projectName: '波项目', priority: '低', progressPct: null},
];

function sortITGrid(s, field) {
  const html = s.pgData();
  const tag = html.match(new RegExp('<button[^>]*data-gsort="' + field + '"[^>]*>'));
  assert.ok(tag, '列应有排序按钮：' + field);
  s.fire(/fire\('([^']+)'\)/.exec(tag[0])[1]);
  return s.pgData();
}

function itGridOrder(html) {
  return Array.from(html.matchAll(/<input[^>]*data-grk="([^"]+)"[^>]*data-gk="projectName"/g), m => m[1]);
}

test('IT工程：去掉可改列数，所有业务表头支持排序', () => {
  const {s} = itGridEnv(IT_SORT_ROWS());
  const html = openGrid(s, 'IT工程底单');
  assert.ok(html.includes('共 3 行'));
  assert.ok(!html.includes('可改 5 列'));
  assert.strictEqual((html.match(/data-gsort=/g) || []).length, 15);
  assert.ok(!html.includes('data-gsort="sourceNo"') && !html.includes('data-gk="sourceNo"'));
  assert.ok(html.includes('<th class="gidx">#</th>'));
  const dept = withGrid(deptEnv(), {D: {depts: DEPT_ROWS()}});
  assert.ok(!openGrid(dept, '科室编制底单').includes('data-gsort='), '其他底单保持原样');
});

test('网格导出命名：财务截止八月，问题底单导出使用十月日期', () => {
  const env = deptEnv();
  exportClock(env.sandbox, '2026-10-22T02:00:00Z');
  const s = withGrid(env, {D: {issues: [{desc: '问题内容', raiseYm: '2026-08'}]}});
  const html = openGrid(s, '问题闭环底单');
  const hit = /fire\('([^']+)'\)">⬇ 导出 Excel/.exec(html);
  assert.ok(hit);
  s.fire(hit[1]);
  const archive = env.calls.filter(c => c.url === '/api/files')[0].body;
  assert.strictEqual(archive.filename, '底单_问题闭环底单_2026-10-22.csv');
  assert.strictEqual(archive.dataset, 'issues');
  assert.strictEqual(s.S.asOf, '2026-08');
  assert.strictEqual(s.D.issues[0].raiseYm, '2026-08');
});

test('IT工程模板命名：空白和全量模板包含导出日期', () => {
  const {env, s} = itGridEnv(IT_SORT_ROWS());
  s.location = {href: ''};
  exportClock(s, '2026-10-22T02:00:00Z');
  s.csvTemplate('IT工程底单', 'blank');
  s.csvTemplate('IT工程底单');
  assert.deepStrictEqual(env.calls.filter(c => c.url === '/api/files').map(c => c.body.filename),
    ['空白模板_IT工程底单_2026-10-22.csv', '底单全量_IT工程底单_2026-10-22.csv']);
});

test('IT工程排序：数字按数值、空值末尾、优先级和中文按含义排列', () => {
  const {s} = itGridEnv(IT_SORT_ROWS());
  openGrid(s, 'IT工程底单');
  assert.deepStrictEqual(itGridOrder(sortITGrid(s, 'progressPct')), ['IT2', 'IT10', 'IT0']);
  const descending = sortITGrid(s, 'progressPct');
  assert.deepStrictEqual(itGridOrder(descending), ['IT10', 'IT2', 'IT0']);
  assert.ok(descending.includes('aria-sort="descending"'));
  assert.deepStrictEqual(itGridOrder(sortITGrid(s, 'priority')), ['IT2', 'IT10', 'IT0']);
  assert.deepStrictEqual(itGridOrder(sortITGrid(s, 'projectName')), ['IT2', 'IT0', 'IT10']);
  assert.deepStrictEqual(s.D.it_projects.map(r => r.id), ['IT10', 'IT2', 'IT0'], '不重排原始数据');
});

test('IT工程排序：先排全部记录再分页，搜索保留排序', () => {
  const rows = Array.from({length: 55}, (_, i) => ({id: 'IT' + (55 - i),
    sourceNo: String(55 - i), projectName: '项目' + (55 - i), progressPct: 55 - i}));
  const {s} = itGridEnv(rows);
  openGrid(s, 'IT工程底单');
  const order = itGridOrder(sortITGrid(s, 'progressPct'));
  assert.strictEqual(order.length, 50);
  assert.strictEqual(order[0], 'IT1');
  assert.strictEqual(order[49], 'IT50');
  s.__fireWith('compositionend', {target: {id: 'gq', value: '5'}});
  assert.deepStrictEqual(itGridOrder(s.pgData()), ['IT5', 'IT15', 'IT25', 'IT35', 'IT45', 'IT50', 'IT51', 'IT52', 'IT53', 'IT54', 'IT55']);
});

test('IT工程排序后编辑：保留未保存内容，仍提交原记录标识和版本', () => {
  const {env, s} = itGridEnv(IT_SORT_ROWS());
  openGrid(s, 'IT工程底单');
  sortITGrid(s, 'progressPct');
  onGridChange(s, cell('it_projects', 'IT10', 'projectName', '阿阿项目'));
  const html = sortITGrid(s, 'projectName');
  assert.strictEqual(itGridOrder(html)[0], 'IT10', '以格子中待保存的新值排序');
  assert.ok(html.includes('1 处改动未保存'));
  assert.strictEqual(env.calls.filter(c => c.url === '/api/edits').length, 0, '排序不触发写入');
  saveNow(s);
  assert.deepStrictEqual(env.calls.filter(c => c.url === '/api/edits')[0].body.changes,
    [{dataset: 'it_projects', rowKey: 'IT10', patch: {projectName: '阿阿项目'}, version: 7}]);
});


function filterITGrid(s, id, value) {
  onGridChange(s, {id: id, value: value, dataset: {}});
  return s.pgData();
}

const IT_FILTER_ROWS = () => [
  {id: 'CD0', sourceNo: '26', site: '成都', projectName: '成都零进度', progressPct: 0},
  {id: 'CD99', sourceNo: '27', site: ' 成都 ', projectName: '成都开发', progressPct: 99.5},
  {id: 'CD100', sourceNo: '28', site: '成都', projectName: '成都已完成', progressPct: 100},
  {id: 'CDM', sourceNo: '', site: '成都', projectName: '成都未填', progressPct: null},
  {id: 'NJ50', sourceNo: '30', site: '内江', projectName: '内江开发', progressPct: 50},
  {id: 'OTHER', sourceNo: '31', site: '成都研发中心', projectName: '其他基地', progressPct: 50},
  {id: 'EMPTY', sourceNo: '', site: '', projectName: '基地未填', progressPct: 50},
];

test('IT工程：工程与数据中心共用筛选控件，默认全部，其他底单不带IT条件', () => {
  const {s} = itGridEnv(IT_FILTER_ROWS());
  const html = openGrid(s, 'IT工程底单');
  const engineering = s.__PMB__.grid.html('it_projects');
  for (const current of [html, engineering]) {
    for (const id of ['gsite', 'gprogress']) {
      const select = new RegExp('<select[^>]*id="' + id + '"[^>]*>[\\s\\S]*?</select>').exec(current);
      assert.ok(select, id + '应为可操作下拉');
      assert.ok(/<option value=""[^>]*>[^<]*全部/.test(select[0]), '默认全部必须可选');
    }
  }
  assert.deepStrictEqual(itGridOrder(html), IT_FILTER_ROWS().map(r => r.id));
  s.D.depts = DEPT_ROWS();
  const other = openGrid(s, '科室编制底单');
  assert.ok(!other.includes('id="gsite"') && !other.includes('id="gprogress"'));
});

test('IT工程筛选：基地精确匹配、进度区间和搜索取交集，未填不当零', () => {
  const {s} = itGridEnv(IT_FILTER_ROWS());
  openGrid(s, 'IT工程底单');
  assert.deepStrictEqual(itGridOrder(filterITGrid(s, 'gsite', '成都')), ['CD0', 'CD99', 'CD100', 'CDM']);
  assert.deepStrictEqual(itGridOrder(filterITGrid(s, 'gprogress', 'lt100')), ['CD0', 'CD99']);
  s.__fireWith('compositionend', {target: {id: 'gq', value: '开发'}});
  assert.deepStrictEqual(itGridOrder(s.pgData()), ['CD99']);
  s.__fireWith('compositionend', {target: {id: 'gq', value: ''}});
  assert.deepStrictEqual(itGridOrder(filterITGrid(s, 'gprogress', '100')), ['CD100']);
  assert.deepStrictEqual(itGridOrder(filterITGrid(s, 'gprogress', '')), ['CD0', 'CD99', 'CD100', 'CDM']);
  assert.deepStrictEqual(itGridOrder(filterITGrid(s, 'gsite', '')), IT_FILTER_ROWS().map(r => r.id));
});

test('IT工程筛选：保存前无效或空进度只在全部，不匹配未完成或已完成', () => {
  const rows = [null, '', undefined, '100', true, -1, 101, NaN, Infinity]
    .map((progressPct, i) => ({id: 'BAD' + i, site: '成都', projectName: '旧值' + i, progressPct}));
  const {s} = itGridEnv(rows);
  openGrid(s, 'IT工程底单');
  assert.strictEqual(itGridOrder(s.pgData()).length, rows.length);
  for (const value of ['lt100', '100']) {
    const html = filterITGrid(s, 'gprogress', value);
    assert.deepStrictEqual(itGridOrder(html), []);
    assert.ok(html.includes('没有匹配的行'));
  }
});

test('IT工程筛选：先排序后分页，切换条件回第一页并显示匹配及原始行数', () => {
  const rows = Array.from({length: 55}, (_, i) => ({id: 'IT' + (55 - i),
    site: i < 52 ? '成都' : '内江', projectName: '项目' + (55 - i), progressPct: 55 - i}));
  const {s} = itGridEnv(rows);
  openGrid(s, 'IT工程底单');
  sortITGrid(s, 'progressPct');
  fireButton(s, s.pgData(), '下一页');
  assert.strictEqual(itGridOrder(s.pgData()).length, 5);
  const html = filterITGrid(s, 'gsite', '内江');
  assert.deepStrictEqual(itGridOrder(html), ['IT1', 'IT2', 'IT3']);
  assert.ok(html.includes('共 3 行') && html.includes('筛选自 55 行'));
  assert.ok(/<td class="gidx">1<\/td>/.test(html), '筛选后默认行号从第一页1开始');
  const empty = filterITGrid(s, 'gprogress', '100');
  assert.ok(empty.includes('共 0 行') && empty.includes('没有匹配的行'));
  filterITGrid(s, 'gsite', '');
  assert.strictEqual(itGridOrder(filterITGrid(s, 'gprogress', '')).length, 50);
});

test('IT工程筛选导出：包含跨页全部匹配记录及源序号，草稿值不混入', () => {
  const rows = Array.from({length: 55}, (_, i) => ({id: 'MATCH' + i,
    sourceNo: String(100 + i), site: '成都', projectName: '匹配' + i, progressPct: 55 - i}));
  rows.push({id: 'NJ', sourceNo: '999', site: '内江', projectName: '不导出内江', progressPct: 20},
    {id: 'DONE', sourceNo: '998', site: '成都', projectName: '不导出完成', progressPct: 100});
  const {env, s} = itGridEnv(rows);
  openGrid(s, 'IT工程底单');
  filterITGrid(s, 'gsite', '成都');
  filterITGrid(s, 'gprogress', 'lt100');
  sortITGrid(s, 'progressPct');
  onGridChange(s, cell('it_projects', 'MATCH0', 'projectName', '未保存名字'));
  vm.runInContext(boardFn('q') + '\n' + boardFn('csvForType'), env.context);
  fireButton(s, s.pgData(), '导出 Excel');
  const exported = env.calls.find(c => c.url === '/api/files').body;
  const csv = exported.content.split('\n');
  const headers = csv[0].split(',');
  assert.strictEqual(csv.length, 56, '导出全部55条匹配，不只当前50条');
  assert.ok(headers.includes('序号') && headers.includes('记录标识'));
  assert.ok(csv[1].includes('MATCH54') && csv[55].includes('MATCH0'), '导出沿用当前排序');
  assert.ok(csv[55].includes('100'), '源表序号保持原值，不能替换为显示行号');
  assert.ok(!exported.content.includes('未保存名字') && exported.content.includes('匹配0'));
  assert.ok(!exported.content.includes('不导出内江') && !exported.content.includes('不导出完成'));
  assert.strictEqual(env.calls.filter(c => c.url === '/api/edits').length, 0);
});

test('IT工程隐藏源序号只影响表格，新增表单仍有原业务字段', () => {
  const {s} = itGridEnv(IT_FILTER_ROWS());
  const html = openGrid(s, 'IT工程底单');
  assert.ok(!html.includes('data-gk="sourceNo"') && !html.includes('data-gsort="sourceNo"'));
  assert.strictEqual(s.IMPMAP['IT工程底单'].m['序号'], 'sourceNo');
  fireButton(s, html, '+ 新增一行');
  assert.ok(s.__modal.body.includes('id="gn_sourceNo"'), '源字段仍可选填');
  assert.ok(s.__modal.body.includes('>序号'), '新增仍使用中文字段名');
});

test('IT工程筛选：焦点中的文字先保留，隐藏行仍按原记录与版本保存', () => {
  const {env, s} = itGridEnv(IT_FILTER_ROWS());
  openGrid(s, 'IT工程底单');
  s.document.activeElement = cell('it_projects', 'CD0', 'projectName', '焦点尚未失焦的改动');
  const html = filterITGrid(s, 'gsite', '内江');
  s.document.activeElement = null;
  assert.deepStrictEqual(itGridOrder(html), ['NJ50']);
  assert.ok(html.includes('1 处改动未保存'), '隐藏草稿仍计入状态条');
  assert.strictEqual(env.calls.filter(c => c.url === '/api/edits').length, 0);
  saveNow(s);
  assert.deepStrictEqual(env.calls.filter(c => c.url === '/api/edits')[0].body.changes,
    [{dataset: 'it_projects', rowKey: 'CD0', patch: {projectName: '焦点尚未失焦的改动'}, version: 7}]);
});

test('IT工程筛选：隐藏行的校验错误仍阻止保存并能找回原输入', () => {
  const {env, s} = itGridEnv(IT_FILTER_ROWS());
  openGrid(s, 'IT工程底单');
  onGridChange(s, cell('it_projects', 'CD0', 'progressPct', '101'));
  const hidden = filterITGrid(s, 'gsite', '内江');
  assert.deepStrictEqual(itGridOrder(hidden), ['NJ50'], '错误所在成都行确实被隐藏');
  assert.ok(hidden.includes('1 处填得不对'));
  assert.strictEqual(/fire\('(r\d+)'\)">保存/.exec(hidden), null, '隐藏错误不能放行保存');
  const restored = filterITGrid(s, 'gsite', '成都');
  assert.ok(/data-grk="CD0"[^>]*data-gk="progressPct"[^>]*value="101"/.test(restored));
  assert.strictEqual(env.calls.filter(c => c.url === '/api/edits').length, 0);
});

test('IT工程筛选：进度草稿保存前不改变归属，保存后才按服务端结果重算', async () => {
  const rows = [{id: 'CD', site: '成都', projectName: '从50改100', progressPct: 50},
    {id: 'NJ', site: '内江', projectName: '内江项目', progressPct: 20}];
  const {env, s} = itGridEnv(rows);
  openGrid(s, 'IT工程底单');
  filterITGrid(s, 'gsite', '成都');
  filterITGrid(s, 'gprogress', 'lt100');
  onGridChange(s, cell('it_projects', 'CD', 'progressPct', '100'));
  assert.deepStrictEqual(itGridOrder(s.pgData()), ['CD'], '未保存仍按原50%归属');
  assert.ok(/data-gk="progressPct"[^>]*value="100"/.test(s.pgData()), '格子显示草稿100%');
  const fetch = s.fetch;
  s.fetch = (url, options) => {
    if (url !== '/api/edits') return fetch(url, options);
    env.calls.push({url, body: JSON.parse(options.body)});
    return Promise.resolve({ok: true, json: () => Promise.resolve({saved: 1,
      payload: {data: {it_projects: [{...rows[0], progressPct: 100}, rows[1]]},
        rowKeys: {it_projects: ['CD', 'NJ']}, rowVersions: {it_projects: [8, 8]}}})});
  };
  saveNow(s);
  await tick();
  assert.deepStrictEqual(itGridOrder(s.pgData()), []);
  assert.deepStrictEqual(itGridOrder(filterITGrid(s, 'gprogress', '100')), ['CD']);
  assert.strictEqual(s.D.it_projects[0].__rk, 'CD');
  assert.strictEqual(s.__PMB__.ROW_VERSIONS.it_projects[0], 8);
});

test('IT工程筛选：保存冲突后隐藏草稿仍可找回，已保存行和版本未变', async () => {
  const {env, s} = itGridEnv(IT_FILTER_ROWS());
  openGrid(s, 'IT工程底单');
  onGridChange(s, cell('it_projects', 'CD0', 'projectName', '冲突后保留这段输入'));
  filterITGrid(s, 'gsite', '内江');
  const fetch = s.fetch;
  s.fetch = (url, options) => url === '/api/edits'
    ? Promise.resolve({ok: false, status: 409, json: () => Promise.resolve({detail: '版本冲突'})})
    : fetch(url, options);
  saveNow(s);
  await tick();
  const hidden = s.pgData();
  assert.deepStrictEqual(itGridOrder(hidden), ['NJ50']);
  assert.ok(hidden.includes('1 处改动未保存'));
  const restored = filterITGrid(s, 'gsite', '成都');
  assert.ok(restored.includes('冲突后保留这段输入') && restored.includes('gbadrow'));
  assert.strictEqual(s.D.it_projects.find(r => r.id === 'CD0').projectName, '成都零进度');
  assert.strictEqual(s.__PMB__.ROW_VERSIONS.it_projects[0], 7);
});

test('IT工程筛选：重新打开或切换其他底单后恢复全部，不污染其他行集', () => {
  const {s} = itGridEnv(IT_FILTER_ROWS());
  openGrid(s, 'IT工程底单');
  filterITGrid(s, 'gsite', '内江');
  filterITGrid(s, 'gprogress', '100');
  assert.deepStrictEqual(itGridOrder(s.pgData()), []);
  assert.strictEqual(itGridOrder(openGrid(s, 'IT工程底单')).length, IT_FILTER_ROWS().length);
  filterITGrid(s, 'gsite', '成都');
  s.D.depts = DEPT_ROWS();
  const other = openGrid(s, '科室编制底单');
  assert.ok(other.includes('共 3 行') && !other.includes('id="gsite"'));
  assert.strictEqual(itGridOrder(openGrid(s, 'IT工程底单')).length, IT_FILTER_ROWS().length);
});

test('行的身份钉在行对象上，排过序也认得出自己是库里的哪一行', () => {
  /* sortDepts 会原地 sort D.depts。按下标去 ROW_KEYS 里取 row_key 的话，
     排完序改第一行，写进库的是「三室」那一行——静默改错行，最难查的一类。 */
  const s = withGrid(deptEnv(), { D: { depts: DEPT_ROWS() } });
  assert.deepStrictEqual(s.D.depts.map((r) => r.dept),
    ['化学研究一室', '化学研究二室', '化学研究三室'], '前提：sortDepts 确实排过序了');
  assert.deepStrictEqual(s.D.depts.map((r) => r.__rk), ['d-一室', 'd-二室', 'd-三室'],
    '排序只换位置，row_key 跟着行对象走');
});

test('改一格不会立刻写库，改动先攒着', () => {
  /* 自动保存等于没有「我还没想好」这个状态：删掉一个字就落库，也没有反悔的地方。 */
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  onGridChange(s, cell('depts', 'd-一室', 'n', '25'));
  s.__runTimers();          // 就算有定时器也不该提交
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 0, '不该提交');
  const row = s.D.depts.filter((r) => r.__rk === 'd-一室')[0];
  assert.strictEqual(row.n, 20, '也不该先改内存——没保存的东西不能影响别的页面');
  assert.ok(s.pgData().indexOf('1 处改动未保存') >= 0, '状态条要说清楚还有几处没存');
});

test('点保存才提交，带的是这一行自己的 row_key 和版本号，不是它现在排第几', () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  // 排序后第一行是「一室」，它在库里的 key 是 d-一室、版本号 8（不是下标 0 对应的 7）。
  onGridChange(s, cell('depts', 'd-一室', 'n', '25'));
  saveNow(s);
  const posted = env.calls.filter((c) => c.url === '/api/edits');
  assert.strictEqual(posted.length, 1, '点了保存才发一次：' + JSON.stringify(env.calls));
  assert.deepStrictEqual(posted[0].body.changes, [
    { dataset: 'depts', rowKey: 'd-一室', patch: { n: 25 }, version: 8 },
  ]);
  assert.strictEqual(posted[0].body.withPayload, true, '要请服务端把重算后的整份数据带回来');
});

test('值填得不对当场标红，并且按不下保存', () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  onGridChange(s, cell('depts', 'd-一室', 'n', '一百个人'));
  const html = s.pgData();
  assert.ok(html.indexOf('要填数字') >= 0, '格子上要写明哪里不对：' + html.slice(0, 300));
  assert.ok(html.indexOf('1 处填得不对') >= 0, '状态条要拦住');
  assert.strictEqual(/fire\('(r\d+)'\)">保存/.exec(html), null, '保存按钮必须是禁用的');
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 0);
});

test('改回原值等于没改：撤下待保存，也不记一条「20 → 20」', () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  onGridChange(s, cell('depts', 'd-一室', 'n', '25'));
  assert.ok(s.pgData().indexOf('1 处改动未保存') >= 0);
  onGridChange(s, cell('depts', 'd-一室', 'n', '20'));
  assert.ok(s.pgData().indexOf('改动会先攒着') >= 0, '回到「没有改动」的状态');
});

test('保存成功后，用服务端重算过的那份数据把全站刷一遍', () => {
  /* 改一笔月度投入会连带项目年度支出、成本页 KPI。只把改过的格子写回内存的话，
     别的页面停在改动之前——这正是「保存了但别处没变」的来源。 */
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS(), projects: [{ code: 'AA-1', yrS: 10 }] } });
  openGrid(s, '科室编制底单');
  env.sandbox.fetch = (url, options) => {
    env.calls.push({ url, body: options && options.body ? JSON.parse(options.body) : null });
    return Promise.resolve({
      ok: true,
      json: () => Promise.resolve({
        saved: 1,
        payload: {
          data: {
            depts: [{ dept: '化学研究一室', director: '甲', n: 25 }],
            projects: [{ code: 'AA-1', yrS: 110 }],
          },
          rowKeys: { depts: ['d-一室'], projects: ['AA-1'] },
          rowVersions: { depts: [9], projects: [2] },
        },
      }),
    });
  };
  onGridChange(s, cell('depts', 'd-一室', 'n', '25'));
  saveNow(s);
  return tick().then(() => {
    assert.strictEqual(s.D.projects[0].yrS, 110, '别的表也要跟着换成重算后的值');
    assert.deepStrictEqual(s.D.depts.map((r) => r.n), [25]);
    assert.strictEqual(s.D.depts[0].__rk, 'd-一室', '换完还要重新钉 row_key');
    assert.deepStrictEqual(s.__PMB__.ROW_VERSIONS.depts, [9], '版本号也要跟着服务端走');
    assert.ok(s.pgData().indexOf('改动会先攒着') >= 0, '存完就没有待保存的东西了');
  });
});

/* change 事件在假 DOM 里没有真正的派发，直接调那个委托监听器。 */
function onGridChange(s, el) {
  s.__fireWith('change', { target: el });
}

/* 点一下「保存」。按钮是每次渲染现挂的，所以先取一次最新 HTML 再取它的 reg id。 */
function saveNow(s) {
  const html = s.pgData();
  const hit = /fire\('(r\d+)'\)">保存/.exec(html);
  assert.ok(hit, '保存按钮应该是可点的：' + html.slice(0, 400));
  s.fire(hit[1]);
}

test('不在服务端白名单里的列渲染成只读，不给输入框', () => {
  /* 白名单只有 director / n。dept 是主键，改了这一行就换了身份——
     前端自己再判一遍的话，两边迟早对不上，用户改完才被 422 顶回来。 */
  const s = withGrid(deptEnv(), { D: { depts: DEPT_ROWS() } });
  const html = openGrid(s, '科室编制底单');
  assert.ok(html.indexOf('data-gk="director"') >= 0, '主任列可改');
  assert.ok(html.indexOf('data-gk="n"') >= 0, '总人数列可改');
  assert.strictEqual(html.indexOf('data-gk="dept"'), -1, '科室是主键，不该给输入框');
  assert.ok(html.indexOf('可改 2 列') >= 0, '表头上要说清能改几列：' + html.slice(0, 400));
});

test('保存失败时改动要留着，不能连人刚填的一屏一起清掉', async () => {
  /* 整批是一个事务，一行冲突等于一行都没写。清空待保存等于让他重填一遍。 */
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  env.sandbox.fetch = () => Promise.resolve({
    ok: false, status: 409,
    json: () => Promise.resolve({ detail: '这一行在你打开之后已被其他人修改，请刷新页面后重新填写。' }),
  });
  onGridChange(s, cell('depts', 'd-一室', 'n', '25'));
  onGridChange(s, cell('depts', 'd-二室', 'director', '新主任'));
  saveNow(s);
  await tick();
  const html = s.pgData();
  assert.ok(html.indexOf('2 处改动未保存') >= 0, '改动还在，可以改完再存一次：' + html.slice(0, 300));
  assert.strictEqual(s.D.depts.filter((r) => r.__rk === 'd-一室')[0].n, 20,
    '库里没写成功，内存也不能留下新值');
  assert.ok(html.indexOf('gbadrow') >= 0, '被拒的行要标红');
});

test('保存进行中，保存按钮按不动，不会发出第二份', async () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  let finish = null;
  env.sandbox.fetch = (url, options) => {
    env.calls.push({ url, body: options && options.body ? JSON.parse(options.body) : null });
    return new Promise((resolve) => { finish = resolve; });
  };
  onGridChange(s, cell('depts', 'd-一室', 'n', '25'));
  saveNow(s);
  const html = s.pgData();
  assert.ok(html.indexOf('正在保存') >= 0, '状态条要显示进行中：' + html.slice(0, 260));
  assert.strictEqual(/fire\('(r\d+)'\)">保存/.exec(html), null, '这期间按钮必须是禁用的');
  finish({ ok: true, json: () => Promise.resolve({ saved: 1 }) });
  await tick();
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 1, '只发一份');
});

test('可写的月份列给的是下拉，不是让人随手敲的文本框', () => {
  /* 格式错一个字符，这条问题就挂不到任何月份上，月报窗口里看不见它。 */
  const data = clone(BASE);
  data.rowKeys = { issues: ['#0', '#1'] };
  data.rowVersions = { issues: [1, 1] };
  data.editableFields = { issues: ['desc', 'raiseYm', 'targetYm', 'prog'] };
  data.fieldRules = {
    raiseYm: { kind: 'month' }, targetYm: { kind: 'month' },
    prog: { kind: 'num', min: 0, max: 100 }, desc: { kind: 'text', max: 2000 },
  };
  data.deletableDatasets = [];
  const env = makeEnv(data);
  const s = withGrid(env, {
    D: {
      issues: [{ desc: '甲', raiseYm: '2026-07', targetYm: '2026-09', prog: 50 },
               { desc: '乙', raiseYm: '2026-08', targetYm: '', prog: 0 }],
    },
  });
  const html = openGrid(s, '问题闭环底单');
  const cellAt = /data-gk="targetYm"[\s\S]*?<\/select>/.exec(html);
  assert.ok(cellAt, '目标闭环月应该渲染成 select：' + html.slice(0, 400));
  const opts = cellAt[0];
  assert.ok(opts.indexOf('2026-09') >= 0 && opts.indexOf('2026-07') >= 0, '数据里已有的月份要在');
  assert.ok(opts.indexOf('2026-01') >= 0 && opts.indexOf('2026-12') >= 0,
    '本年度 12 个月都要给，新一年的第一条问题也得有地方填');
  assert.ok(html.indexOf('选月份（YYYY-MM）') >= 0, '列头要写明格式');
});

test('月份是主键的那半边不给输入框', () => {
  const data = clone(BASE);
  data.rowKeys = { monthly: ['AA-1|2026-07', 'AA-1|2026-08'] };
  data.rowVersions = { monthly: [1, 1] };
  data.editableFields = { monthly: ['amt'] };
  data.fieldRules = { amt: { kind: 'num', min: -1000000, max: 1000000 }, ym: { kind: 'month' } };
  data.deletableDatasets = [];
  const s = withGrid(makeEnv(data), {
    D: { monthly: [{ code: 'AA-1', ym: '2026-07', amt: 1 }, { code: 'AA-1', ym: '2026-08', amt: 2 }] },
  });
  const html = openGrid(s, '月度累计支出底单');
  assert.ok(html.indexOf('data-gk="amt"') >= 0, '本月投入可改');
  assert.strictEqual(html.indexOf('data-gk="ym"'), -1, '月份是主键，改了等于换一行');
});

/* 长值列（多选组合、人员名单、长描述）与冻结列。 */
function longValueEnv() {
  const data = clone(BASE);
  data.rowKeys = { issues: ['#0'] };
  data.rowVersions = { issues: [1] };
  data.editableFields = { issues: ['cat', 'desc', 'tech', 'prog'] };
  data.fieldRules = {
    'issues.cat': { kind: 'enum', multi: true, values: ['甲类', '乙类', '丙类'] },
    desc: { kind: 'text', max: 2000 },      // 长描述
    tech: { kind: 'list' },                 // 顿号分隔的人名（真实规则里 tech/qa/pharm 就是这类）
    prog: { kind: 'num', min: 0, max: 100 },
  };
  data.deletableDatasets = [];
  const env = makeEnv(data);
  const s = withGrid(env, {
    IMPMAP: { '问题闭环底单': { key: 'issues', m: {
      '问题类别': 'cat', '问题描述': 'desc', '工艺人员': 'tech', '完成进度%': 'prog' } } },
    D: { issues: [{ cat: '甲类、乙类', desc: '很长的一段描述'.repeat(8), tech: ['张三', '李四'], prog: 30 }] },
  });
  return { env, s };
}

test('值长的列给 textarea，短的还是单行输入框', () => {
  /* 「甲类、乙类」这种多选组合和一长串人名，在一行输入框里被截掉一半，
     既看不全也不好改——截图里项目阶段那一列就是这样。 */
  const { s } = longValueEnv();
  const html = openGrid(s, '问题闭环底单');
  const tagOf = (field) =>
    (new RegExp('<(input|select|textarea)[^>]*data-gk="' + field + '"').exec(html) || [])[1];
  assert.strictEqual(tagOf('cat'), 'textarea', '多选的组合值');
  assert.strictEqual(tagOf('tech'), 'textarea', '顿号分隔的人名');
  assert.strictEqual(tagOf('desc'), 'textarea', '2000 字上限的描述');
  assert.strictEqual(tagOf('prog'), 'input', '进度是数字，一行足够');
  assert.ok(/data-gk="cat"[^>]*>甲类、乙类</.test(html), 'textarea 的值放在标签中间，不是 value=');
});

test('值长的格子挂上完整值的悬停提示', () => {
  const { s } = longValueEnv();
  const html = openGrid(s, '问题闭环底单');
  assert.ok(/title="[^"]*很长的一段描述很长的一段描述/.test(html), '光标移上去要能看见全文');
  assert.strictEqual(/<input[^>]*data-gk="prog"[^>]*title=/.test(html), false,
    '短值不必挂，挂了反而挡着');
});

test('textarea 里敲的回车：人名当分隔符，多选值直接去掉', () => {
  /* 换行在 textarea 里是很自然的输入。人名列当分隔符处理；
     多选的组合值是顿号分隔的一行，混进换行会让值域怎么都对不上。 */
  const { env, s } = longValueEnv();
  openGrid(s, '问题闭环底单');
  onGridChange(s, cell('issues', '#0', 'tech', '张三\n王五\n赵六'));
  onGridChange(s, cell('issues', '#0', 'cat', '甲类、\n丙类'));
  saveNow(s);
  const patch = env.calls.filter((c) => c.url === '/api/edits')[0].body.changes[0].patch;
  assert.deepStrictEqual(patch.tech, ['张三', '王五', '赵六'], '换行也是分隔符');
  assert.strictEqual(patch.cat, '甲类、丙类', '组合值里的换行要收掉');
});

test('前两列冻结：横着拉到最右边也知道这一行是谁的', () => {
  /* 26 列的项目主数据横着拉过去，不冻住就只剩一排数字，完全对不上人。 */
  const s = withGrid(deptEnv(), { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  const css = s.document.head.children
    .filter((n) => n.tagName === 'STYLE').map((n) => String(n.textContent || '')).join('\n');
  assert.ok(/th:nth-child\(1\),[^{]*td:nth-child\(1\)\{position:sticky;left:0/.test(css), css.slice(0, 200));
  assert.ok(/th:nth-child\(2\),[^{]*td:nth-child\(2\)\{position:sticky;left:48px/.test(css),
    '第二列的偏移必须等于第一列的宽度');
  assert.ok(/tbody td:nth-child\(1\),[^{]*\{background:#fff/.test(css),
    'sticky 是透明的，不给底色别的列会从底下穿过去');
  assert.ok(/tr:hover td:nth-child\(1\)/.test(css), '悬停色也要跟上，否则冻结的两列会脱节');
});

test('搜索框在重绘区之外，表格单独包一层', () => {
  /* 搜索框跟着整块重建的话，中文输入法打到一半的拼音会随旧 input 一起消失——
     候选还没上屏 DOM 就没了，用户看到的是「这个框打不了中文」。 */
  const s = withGrid(deptEnv(), { D: { depts: DEPT_ROWS() } });
  const html = openGrid(s, '科室编制底单');
  const searchAt = html.indexOf('id="gq"');
  const bodyAt = html.indexOf('id="gridBody"');
  assert.ok(searchAt >= 0 && bodyAt >= 0, '两个都得有：' + html.slice(0, 300));
  assert.ok(searchAt < bodyAt, '搜索框必须排在重绘区之前，否则它会被一起换掉');
});

test('搜索打中文：组合期间不动 DOM，选完词才筛选', () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  const body = { innerHTML: '原来的表格' };
  const counter = { textContent: '' };
  s.__elements.gridBody = body;
  s.__elements.gcount = counter;

  // 敲拼音：IME 组合中，input 会一路抛出来，这期间一下都不能动 DOM
  const box = { id: 'gq', value: 'huaxue' };
  s.__fireWith('input', { target: box, isComposing: true });
  s.__runTimers();
  assert.strictEqual(body.innerHTML, '原来的表格', '组合期间重绘就会把候选词打断');

  // 选完词上屏
  box.value = '化学研究一室';
  s.__fireWith('compositionend', { target: box });
  assert.ok(body.innerHTML.indexOf('化学研究一室') >= 0, '上屏就该筛出来：' + body.innerHTML);
  assert.ok(counter.textContent.indexOf('共 1 行') >= 0, '行数要跟着更新：' + counter.textContent);
  assert.ok(counter.textContent.indexOf('筛选自 3 行') >= 0, counter.textContent);
});

test('搜索有防抖：一个字一个字敲不会每次都重排 148 行', () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  const body = { innerHTML: '原来的表格' };
  s.__elements.gridBody = body;
  s.__elements.gcount = { textContent: '' };

  s.__fireWith('input', { target: { id: 'gq', value: '化' } });
  s.__fireWith('input', { target: { id: 'gq', value: '化学' } });
  s.__fireWith('input', { target: { id: 'gq', value: '化学研究二室' } });
  assert.strictEqual(body.innerHTML, '原来的表格', '防抖窗口里还不该重排');
  s.__runTimers();
  assert.ok(body.innerHTML.indexOf('化学研究二室') >= 0, '窗口过了按最后一次的值筛');
  assert.strictEqual(body.innerHTML.indexOf('化学研究一室'), -1, '只剩匹配的那一行');
});

test('未保存就想切页，先问一句', () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  onGridChange(s, cell('depts', 'd-一室', 'n', '25'));
  let asked = '';
  s.confirm = (text) => { asked = text; return false; };
  s.__fireWith('click', {
    target: { closest: (sel) => (sel === '#nav .nv' ? { tagName: 'DIV' } : null) },
    stopPropagation() {}, preventDefault() {},
  });
  assert.ok(asked.indexOf('1 处改动没保存') >= 0, '要说清楚会丢什么：' + asked);
  assert.ok(s.pgData().indexOf('1 处改动未保存') >= 0, '答「否」就留在原地，改动还在');
});

test('放弃修改会把攒着的改动全扔掉', () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  onGridChange(s, cell('depts', 'd-一室', 'n', '25'));
  onGridChange(s, cell('depts', 'd-二室', 'director', '新主任'));
  s.confirm = () => true;
  const hit = /fire\('(r\d+)'\)">放弃修改/.exec(s.pgData());
  assert.ok(hit, '有改动时「放弃修改」应该可点');
  s.fire(hit[1]);
  assert.ok(s.pgData().indexOf('改动会先攒着') >= 0, '回到没有改动的状态');
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 0, '放弃不该发请求');
});

test('改了几格点一次保存，一行一条 change，同一行的几格并成一个 patch', () => {
  const env = deptEnv();
  const s = withGrid(env, { D: { depts: DEPT_ROWS() } });
  openGrid(s, '科室编制底单');
  onGridChange(s, cell('depts', 'd-一室', 'director', '丁'));
  onGridChange(s, cell('depts', 'd-一室', 'n', '21'));
  onGridChange(s, cell('depts', 'd-二室', 'n', '31'));
  assert.ok(s.pgData().indexOf('3 处改动未保存（2 行）') >= 0, '按格数和行数分别报');
  saveNow(s);
  const posted = env.calls.filter((c) => c.url === '/api/edits');
  assert.strictEqual(posted.length, 1, '一次请求');
  assert.strictEqual(posted[0].body.changes.length, 2, '两行');
  const first = posted[0].body.changes.filter((c) => c.rowKey === 'd-一室')[0];
  assert.deepStrictEqual(first.patch, { director: '丁', n: 21 });
});

const DATA_CENTER_HTML =
  '<div class="sec"><h3>底单载入情况<span class="sp"></span></h3><div class="bd">保留</div></div>' +
  '<div class="grid2"><div class="sec"><h3>数据导入<span class="sp"></span></h3><div class="bd">' +
  '<div style="x">下载全量</div><div class="hint">只想更新几列？</div></div></div>' +
  '<div class="sec"><h3>数据导出<span class="sp"></span></h3><div class="bd">导出按钮</div></div></div>';

test('数据中心不再有通用的「数据导入 / 数据导出」两节', () => {
  /* 导入：八张底单里七张能在详情页逐行改，剩下月度累计支出那张搬进了它自己的详情页。
     留着通用入口的风险是选错底单类型——2026-09-17 出过一次，月度文件导进了项目主数据。
     导出：八个底单按钮走 toCSV()，表头是内部字段名、回导不了；网格页的导出用中文表头
     加真 xlsx，还能带搜索筛选。「月度工作报告」和页头右上角是同一个 previewReport()。 */
  [true, false].forEach((edit) => {
    const s = withGrid(deptEnv({ edit }), { D: { depts: DEPT_ROWS() }, dataHtml: DATA_CENTER_HTML });
    const html = s.pgData();
    assert.strictEqual(html.indexOf('数据导入'), -1, 'edit=' + edit + '：' + html);
    assert.strictEqual(html.indexOf('下载全量'), -1);
    assert.strictEqual(html.indexOf('数据导出'), -1, html);
    assert.strictEqual(html.indexOf('导出按钮'), -1);
    assert.strictEqual(html.indexOf('class="grid2"'), -1, '两栏容器空了也要收掉');
    assert.ok(html.indexOf('底单载入情况') >= 0, '前面的区块不能误伤');
  });
});

test('页头按钮接过「月度工作报告」的图标、名字和说明', () => {
  /* 它和被删掉的那个按钮是同一个 previewReport()，功能本来就一样。
     「导出月报」看不出点下去是先弹预览，所以名字和 📄 一起挪过来。 */
  const env = deptEnv();
  const button = { title: '', textContent: '导出月报' };
  env.sandbox.__elements.btnExp = button;
  withGrid(env, { D: { depts: DEPT_ROWS() } });
  assert.strictEqual(button.textContent, '📄 月度工作报告', button.textContent);
  assert.ok(button.title.indexOf('下月计划') >= 0, '那句说明要完整挪过来：' + button.title);
});

test('底单列表不再出现「下载模板」那一列', () => {
  /* 模板是给整表导入用的，导入已经收进各底单的详情页了。
     留着它只会把人往「下载 → 改 → 回导」那条老路上引。 */
  const s = withGrid(deptEnv(), { D: { depts: DEPT_ROWS() } });
  const listed = s.tbl('ds', [
    { k: 'n', t: '底单' }, { k: 'c', t: '行数' },
    { k: 'a', t: '操作', r: () => '<button>下载模板</button>' },
  ], [{ n: '科室编制底单', c: 3 }]);
  assert.strictEqual(listed.indexOf('下载模板'), -1, '这一列该整列去掉：' + listed);
  assert.ok(listed.indexOf('glink') >= 0, '底单名还是可点的');
});

/* ---- 项目详情弹窗里的「+ 新增」（关键节点 / 年度目标 / 问题） ---- */

const NODE_IMPMAP = {
  '关键节点底单': { key: 'nodes', m: {
    '项目代码': 'code', '节点序号': 'seq', '关键节点': 'node',
    '计划完成': 'en', '状态': 'status', '节点预算(万元)': 'bud' } },
  '年度目标明细底单': { key: 'goals', m: {
    '项目代码': 'code', '年度目标': 'goal', '计划完成(最晚)': 'planLast' } },
  '问题闭环底单': { key: 'issues', m: { '项目代码': 'code', '问题描述': 'desc' } },
};

function popupEnv(over) {
  const opts = over || {};
  const data = clone(BASE);
  data.bootstrap.flags.edit = opts.edit === undefined ? true : opts.edit;
  data.rowKeys = { nodes: ['IF145|1', 'IF145|2', 'SZ273|1'], goals: [], issues: [] };
  data.rowVersions = { nodes: [1, 1, 1], goals: [], issues: [] };
  data.editableFields = {
    nodes: ['node', 'en', 'status', 'bud'],
    goals: ['planLast'],
    issues: ['desc'],
  };
  data.deletableDatasets = ['issues', 'nodes'];
  data.fieldRules = {
    'nodes.seq': { kind: 'int', min: 1, max: 999 },
    'nodes.status': { kind: 'enum', values: ['待启动', '进行中', '已完成'] },
    'nodes.en': { kind: 'date' },
    bud: { kind: 'num', min: 0, max: 100000 },
    desc: { kind: 'text', max: 2000 },
  };
  const env = makeEnv(data);
  const s = withGrid(env, {
    IMPMAP: NODE_IMPMAP,
    D: {
      nodes: [{ code: 'IF145', seq: 1, node: '处方工艺开发', status: '已完成' },
              { code: 'IF145', seq: 2, node: '生产测试', status: '进行中' },
              { code: 'SZ273', seq: 1, node: '小试', status: '进行中' }],
      goals: [], issues: [], projects: [{ code: 'IF145' }],
    },
  });
  s.NUMF = { n: 1, amt: 1, prog: 1, seq: 1, bud: 1 };
  s.__reopened = [];
  s.projModal = (code) => { s.__reopened.push(code); };
  s.render = () => { s.__rendered = (s.__rendered || 0) + 1; };
  return { env, s };
}

/* 从 addHere() 给的那段 HTML 里点开新增，返回弹窗。 */
function openAdd(s, dataset, code) {
  const html = s.addHere(dataset, code);
  const hit = /fire\('(r\d+)'\)/.exec(html);
  assert.ok(hit, dataset + ' 的新增入口应该是可点的：' + html);
  s.fire(hit[1]);
  return s.__modal;
}

test('项目详情弹窗里三个区块都有新增入口，其它底单没有', () => {
  const { s } = popupEnv();
  ['nodes', 'goals', 'issues'].forEach((name) => {
    assert.ok(s.addHere(name, 'IF145').indexOf('+ 新增') >= 0, name + ' 该有入口');
  });
  /* 风险这次不开：弹窗里那张表是只读的，开了新增却删不掉、也改不了，更糟。 */
  assert.strictEqual(s.addHere('risks', 'IF145'), '', '风险不开新增');
  assert.strictEqual(s.addHere('projects', 'IF145'), '', '项目只在网格页建');
});

test('没有项目代码就不给新增入口', () => {
  /* 弹窗一定有 code，但 addHere 是暴露给模板的钩子——拿不到 code 时给出按钮，
     点下去建的是一条挂空的记录，只能去网格里删。 */
  const { s } = popupEnv();
  assert.strictEqual(s.addHere('nodes', ''), '');
});

test('只读角色看不到新增入口', () => {
  /* 真正的开关是 bootstrap.flags.edit：bridge-core 在 DOMContentLoaded 时把
     window.canEdit 整个换成 `() => !!FLAGS.edit`，夹具里另打的桩到这一步已经没了。 */
  const { s } = popupEnv({ edit: false });
  assert.strictEqual(s.addHere('nodes', 'IF145'), '');
});

test('从弹窗新增：项目代码预填并锁死，改不了', () => {
  /* 不锁的话，在 IF145 的详情里能建出一条挂给别的项目的节点——人以为加在当前项目上，
     它却出现在另一个项目的时间轴里。服务端也拦（_check_code_visible），但那是越权才拦，
     挂到自己看得见的另一个项目上照样过。 */
  const { s } = popupEnv();
  const modal = openAdd(s, 'nodes', 'IF145');
  assert.ok(modal.title.indexOf('IF145') >= 0, '标题带项目号：' + modal.title);
  const field = /<input id="gn_code"[^>]*>/.exec(modal.body);
  assert.ok(field, '该有项目代码这一格：' + modal.body.slice(0, 400));
  assert.ok(field[0].indexOf('value="IF145"') >= 0, '预填：' + field[0]);
  assert.ok(field[0].indexOf('readonly') >= 0, '锁死：' + field[0]);
});

test('从弹窗新增关键节点：序号默认给这个项目的 max+1', () => {
  /* 序号是主键的一半，填重了只会被唯一索引顶回来，报的是「新增失败，请稍后重试」，
     看不出是重号。IF145 有 1、2 两个节点，默认该是 3；别的项目的序号不算进来。 */
  const { s } = popupEnv();
  const modal = openAdd(s, 'nodes', 'IF145');
  const field = /<input id="gn_seq"[^>]*>/.exec(modal.body);
  assert.ok(field, '该有节点序号这一格：' + modal.body.slice(0, 600));
  assert.ok(field[0].indexOf('value="3"') >= 0, 'IF145 已有 1、2，默认该是 3：' + field[0]);
});

test('从弹窗新增：提交后回到项目详情，而不是把整页重画', async () => {
  /* 弹窗里没有 #gridBox，repaint() 会退回全局 render()，把项目详情一起关掉——
     人得从头再点一遍才知道加成功没有。 */
  const { env, s } = popupEnv();
  const modal = openAdd(s, 'nodes', 'IF145');
  s.__elements.gn_code = { value: 'IF145' };
  s.__elements.gn_seq = { value: '3' };
  s.__elements.gn_node = { value: '完成 PV' };
  s.__elements.gn_status = { value: '待启动' };
  fireButton(s, modal.body, '新增');
  await tick();
  const call = env.calls.filter((c) => String(c.url).indexOf('/api/rows') === 0)[0];
  assert.ok(call, '没发出新增请求：' + JSON.stringify(env.calls.map((c) => c.url)));
  const body = call.body;
  assert.strictEqual(body.dataset, 'nodes');
  assert.strictEqual(body.payload.code, 'IF145', '锁死的那一格也要送上去');
  assert.strictEqual(body.payload.seq, 3, '序号按数字送，不是字符串');
  assert.strictEqual(body.payload.node, '完成 PV');
  await tick();
  assert.deepStrictEqual(s.__reopened, ['IF145'], '该重新打开项目详情');
  assert.ok(!s.__rendered, '不该走全局 render()');
});

test('从弹窗新增：新行当场并进内存，弹窗里立刻看得见', async () => {
  const { env, s } = popupEnv();
  const modal = openAdd(s, 'nodes', 'IF145');
  s.__elements.gn_code = { value: 'IF145' };
  s.__elements.gn_seq = { value: '3' };
  s.__elements.gn_node = { value: '完成 PV' };
  fireButton(s, modal.body, '新增');
  await tick();
  await tick();
  const mine = s.D.nodes.filter((r) => r.code === 'IF145');
  assert.strictEqual(mine.length, 3, '本地该多一行：' + JSON.stringify(s.D.nodes));
  assert.strictEqual(mine[2].node, '完成 PV');
  assert.strictEqual(s.__PMB__.ROW_KEYS.nodes.length, 4,
    'rowKeys 要跟着登记（原本 3 行），新行才能接着改');
});

test('网格页的新增不受影响：没有预填、没有锁、建完还是重画网格', () => {
  /* 网格页没有「当前是哪个项目」这个上下文，项目代码照旧是个可选的下拉
     （SPEC.code 给的 CODE 选项），不是弹窗里那个锁死的只读框。 */
  const { s } = popupEnv();
  const grid = openGrid(s, '关键节点底单');
  assert.ok(grid.indexOf('+ 新增一行') >= 0, '网格页顶上的入口还在：' + grid.slice(0, 400));
  fireButton(s, grid, '+ 新增一行');
  const field = /<(?:input|select) id="gn_code"[^>]*>/.exec(s.__modal.body);
  assert.ok(field, '该有项目代码这一格：' + s.__modal.body.slice(0, 600));
  assert.strictEqual(field[0].indexOf('readonly'), -1, '网格页不该锁死：' + field[0]);
  assert.ok(/<input id="gn_seq"[^>]*value=""/.test(s.__modal.body),
    '网格页不预填序号——它不知道该给哪个项目算 max+1：' + s.__modal.body.slice(0, 600));
});

/* ---- 项目优先度：排序与两个筛选 ---- */

const PRIO_PROJECTS = [
  { code: 'LA114', name: '兰瑞肽', dept: '化学研究一室', big: '制剂', prio: 2,
    prioCat: '（待）已申报', mkt: '中国、欧洲、美国', totB: 100, totS: 10 },
  { code: 'GO086', name: '戈舍瑞林', dept: '化学研究一室', big: '制剂', prio: 1,
    prioCat: '在研', mkt: '中国、美国', totB: 100, totS: 10 },
  { code: 'OL311', name: '奥氮平', dept: '化学研究一室', big: '制剂', prio: 22,
    prioCat: '（待）已申报', mkt: '欧洲', totB: 100, totS: 10 },
  /* 库里 76 个项目有 14 个一个优先度都没有，排序和筛选都得容得下它们。 */
  { code: 'WT2206', name: '硫代硫酸钠', dept: '化学研究一室', big: '制剂', prio: null,
    prioCat: '', mkt: '中国', totB: 100, totS: 10 },
  /* 源表把名次写成文字的那种：名次留空，页面上就是一个「—」。原文不落库，
     由 load_priority.py 汇总上报，见 2026-09-24 删掉 prioRaw 那次变更。 */
  { code: 'HY-1030', name: '氟维司群', dept: '化学研究一室', big: '制剂', prio: null,
    prioCat: '在研', mkt: '美国', totB: 100, totS: 10 },
];

function prioEnv(filters) {
  const env = makeEnv(clone(BASE));
  const seen = [];
  withPages(env, {
    D: {
      meta: { yearBudget: 1000, spendAll: 500, namedBudget: 800, otherBudget: 200,
              subtypes: { '制剂': ['普通制剂'], '原料药': ['改良新药'] } },
      projects: JSON.parse(JSON.stringify(PRIO_PROJECTS)),
      depts: JSON.parse(JSON.stringify(MS_DEPTS)),
      goals: [], achieve: [],
    },
    S: { f: filters || {}, page: 'cost', asOf: '2026-08', role: '所领导' },
    /* 反映出成本明细那张表的列定义、进来的行和排序选项。 */
    tbl: (id, cols, rows, o) => { seen.push({ id, cols, rows, o: o || {} }); return ''; },
  });
  return { env, seen };
}

const costTable = (seen) => seen.filter((t) => t.id === 'cost')[0];

test('成本分析多出「优先度」列，且排在最前面', () => {
  const { env, seen } = prioEnv();
  env.sandbox.pgCost();
  const cols = costTable(seen).cols;
  assert.strictEqual(cols[0].k, 'prio', '优先度该是第一列：' + cols.map((c) => c.k).join(','));
  assert.strictEqual(cols[0].t, '优先度');
});

test('没有名次的项目排最后，不是排最前', () => {
  /* tbl() 对 null 当 -Infinity 处理。不垫底的话，升序点一下看到的是那 14 个
     没有优先度的项目，第 1 名反而要翻页找。 */
  const { env, seen } = prioEnv();
  env.sandbox.pgCost();
  const col = costTable(seen).cols[0];
  const rank = (code) => col.sv(PRIO_PROJECTS.filter((p) => p.code === code)[0]);
  assert.strictEqual(rank('GO086'), 1);
  assert.ok(rank('WT2206') > rank('OL311'), '没名次的要排在第 22 名之后');
});

test('名次为空就是一个「—」，不再有原文列兜底', () => {
  /* prioRaw 删掉之后，认不出数字的名次不落库。页面上只有两种形态：有名次、没名次。 */
  const { env, seen } = prioEnv();
  env.sandbox.pgCost();
  const col = costTable(seen).cols[0];
  const cell = (code) => col.r(PRIO_PROJECTS.filter((p) => p.code === code)[0]);
  assert.ok(cell('HY-1030').indexOf('—') >= 0, cell('HY-1030'));
  assert.ok(cell('WT2206').indexOf('—') >= 0, '什么都没有才给破折号：' + cell('WT2206'));
  assert.strictEqual(cell('GO086'), '<b>1</b>');
});

test('按排序类别筛：只勾「在研」，待申报的项目不进结果', () => {
  const { env, seen } = prioEnv({ pcat: ['在研'] });
  const html = env.sandbox.pgCost();
  assert.deepStrictEqual(costTable(seen).rows.map((r) => r.code), ['GO086', 'HY-1030']);
  assert.ok(html.indexOf('筛选出 <b>2</b> 个项目') >= 0, html.slice(0, 300));
});

test('按申报市场筛：mkt 是顿号分隔的多选，要按子串匹配', () => {
  /* projects.mkt 存的是「中国、欧洲、美国」这种组合。按等值匹配的话，
     只有单一市场的项目才筛得出来，三个市场的那些一个都不出现。 */
  const { seen, env } = prioEnv({ pmkt: ['欧洲'] });
  env.sandbox.pgCost();
  assert.deepStrictEqual(costTable(seen).rows.map((r) => r.code), ['LA114', 'OL311']);
});

test('两个筛选叠加是「且」，不是「或」', () => {
  const { seen, env } = prioEnv({ pcat: ['（待）已申报'], pmkt: ['欧洲'] });
  env.sandbox.pgCost();
  assert.deepStrictEqual(costTable(seen).rows.map((r) => r.code), ['LA114', 'OL311']);
  const other = prioEnv({ pcat: ['在研'], pmkt: ['欧洲'] });
  other.env.sandbox.pgCost();
  assert.deepStrictEqual(costTable(other.seen).rows.map((r) => r.code), [],
    '在研 + 欧洲：一个都没有');
});

test('一个都不勾就是不筛，所有项目都在', () => {
  const { seen, env } = prioEnv();
  env.sandbox.pgCost();
  assert.strictEqual(costTable(seen).rows.length, PRIO_PROJECTS.length);
});

test('清除筛选一次清掉五个键', () => {
  const { env } = prioEnv({ pcat: ['在研'] });
  const html = env.sandbox.pgCost();
  assert.ok(html.indexOf("mselClear('big','sub','cdept','pcat','pmkt')") >= 0,
    '漏掉哪个键，那个筛选就清不掉，而按钮说它清了：' + html.slice(0, 400));
});

test('滞后清单也带优先度列，值从它挂靠的项目上取', () => {
  /* 滞后清单是年度目标级的，行上本来没有这几列。抄错就是把 A 项目的名次
     显示在 B 项目的目标上。 */
  const env = makeEnv(clone(BASE));
  const seen = [];
  withPages(env, {
    D: {
      achieve: [],
      projects: JSON.parse(JSON.stringify(PRIO_PROJECTS)),
      goals: [
        { code: 'OL311', name: '奥氮平', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' },
        { code: 'GO086', name: '戈舍瑞林', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' },
      ],
      depts: JSON.parse(JSON.stringify(MS_DEPTS)),
    },
    S: { f: {}, page: 'progress', asOf: '2026-08', role: '所领导' },
    tbl: (id, cols, rows) => { seen.push({ id, cols, rows }); return ''; },
  });
  env.sandbox.pgProgress();
  const lag = seen.filter((t) => t.id === 'lag')[0];
  assert.ok(lag, '该画出滞后清单：' + seen.map((t) => t.id).join(','));
  assert.strictEqual(lag.cols[0].k, 'prio', '优先度该是第一列');
  const byCode = {};
  lag.rows.forEach((r) => { byCode[r.code] = r; });
  assert.strictEqual(byCode['OL311'].prio, 22, '各取各的项目的名次');
  assert.strictEqual(byCode['GO086'].prio, 1);
});

test('被角色锁掉的列，网格里要说清为什么变灰', () => {
  /* 不说一句的话，这几列在项目负责人眼里就是莫名其妙不能点了，会去问「是不是坏了」。
     话术由服务端下发（roleLockedNote），前端不再抄一份「哪几列被锁」的判断。 */
  const data = clone(BASE);
  data.rowKeys = { projects: ['P1'] };
  data.rowVersions = { projects: [1] };
  data.editableFields = { projects: ['name'] };     // 服务端已经把 prio 裁掉了
  data.roleLockedNote = { projects: '项目优先度由立项管理部按季度发布，只有管理员 / PMO 能改。' };
  data.deletableDatasets = [];
  data.fieldRules = { name: { kind: 'text', max: 500 } };
  const s = withGrid(makeEnv(data), {
    IMPMAP: { '项目主数据底单': { key: 'projects', id: 'code', m: { '项目代码': 'code', '项目名称': 'name', '优先度排序': 'prio' } } },
    D: { projects: [{ code: 'P1', name: '某项目', prio: 3 }] },
  });
  const grid = openGrid(s, '项目主数据底单');
  assert.ok(grid.indexOf('立项管理部') >= 0, '灰底说明里要点出原因：' + grid.slice(-500));
});

test('能改优先度的人看不到那句说明', () => {
  const data = clone(BASE);
  data.rowKeys = { projects: ['P1'] };
  data.rowVersions = { projects: [1] };
  data.editableFields = { projects: ['name', 'prio'] };
  data.roleLockedNote = {};                          // 服务端对管理员发的是空的
  data.deletableDatasets = [];
  data.fieldRules = { name: { kind: 'text', max: 500 } };
  const s = withGrid(makeEnv(data), {
    IMPMAP: { '项目主数据底单': { key: 'projects', id: 'code', m: { '项目代码': 'code', '项目名称': 'name', '优先度排序': 'prio' } } },
    D: { projects: [{ code: 'P1', name: '某项目', prio: 3 }] },
  });
  const grid = openGrid(s, '项目主数据底单');
  assert.strictEqual(grid.indexOf('立项管理部'), -1, '管理员不该看到这句：' + grid.slice(-400));
});

/* ---- 偏离分析与纠偏措施（deviation 底单） ---- */

const DEV_ROW = {
  code: 'GO086-1', delay: '推后4个月', cause: '工艺难度',
  reason: '研发遇到难点，技术问题暂未解决',
  rdAct: '1、本身项目难度3.6mg规格更大', njAct: '', promote: '【知识萃取】复杂制剂研发经验萃取',
  actDept: '一室', actOwner: '刘云龙、张吉旺',
  actDue: '2026-09-30', actDueRaw: '', actProg: '知识萃取还在进行中', actPct: 10,
};

function devBox(rows, opts) {
  const options = opts || {};
  const box = vm.createContext({ Math, console });
  vm.runInContext('var D = ' + JSON.stringify({ deviation: rows }) + ';', box);
  vm.runInContext('var REG = {}, REGN = 0;', box);
  box.canEdit = () => options.canEdit !== false;
  /* addHere 是桥接层装上去的钩子；单机版返回空串。这里给个可辨认的替身，
     用来断言「没记录时给的是新增入口」而不关心它长什么样。 */
  box.addHere = (dataset, code) => (box.canEdit() ? ' [ADD:' + dataset + ':' + code + ']' : '');
  ['esc', 'reg', 'fire', 'devOf', 'devDue', 'bar', 'pc', 'num', 'clamp', 'devBlock'].forEach(
    (name) => vm.runInContext(boardFn(name), box));
  return box;
}

test('有纠偏记录的项目，详情里多一块「偏离分析与纠偏措施」', () => {
  const box = devBox([DEV_ROW]);
  const html = vm.runInContext('devBlock("GO086-1")', box);
  ['偏离分析与纠偏措施', '推后4个月', '工艺难度', '研发遇到难点', '刘云龙、张吉旺',
   '2026-09-30', '【知识萃取】复杂制剂研发经验萃取'].forEach((piece) => {
    assert.ok(html.indexOf(piece) >= 0, '该出现「' + piece + '」：' + html.slice(0, 300));
  });
});

test('没有纠偏记录的项目只留一行入口，不铺整块', () => {
  /* 库里 76 个项目只有 21 个有纠偏记录。铺一个空的「暂无」区块，会让另外 55 个
     项目的详情都长一截；但入口必须留——不留的话这些项目只能去数据中心的底单里补，
     而那正是「在页面上改不了」的由来。 */
  const box = devBox([DEV_ROW]);
  const html = vm.runInContext('devBlock("LA114")', box);
  assert.ok(html.indexOf('[ADD:deviation:LA114]') >= 0, html);
  assert.strictEqual(html.indexOf('延迟情况'), -1, '不铺那张 kv 表：' + html);
});

test('只读角色：没记录时整块不出，有记录时不给编辑入口', () => {
  const box = devBox([DEV_ROW], { canEdit: false });
  assert.strictEqual(vm.runInContext('devBlock("LA114")', box), '');
  const filled = vm.runInContext('devBlock("GO086-1")', box);
  assert.ok(filled.indexOf('工艺难度') >= 0, '内容照样看得见');
  assert.strictEqual(filled.indexOf('✎ 编辑'), -1, '但不给编辑入口：' + filled);
});

test('有纠偏记录时，区块标题上带「✎ 编辑」', () => {
  const box = devBox([DEV_ROW]);
  const html = vm.runInContext('devBlock("GO086-1")', box);
  assert.ok(html.indexOf('✎ 编辑') >= 0, html.slice(0, 300));
});

test('源表里写 / 的段落不显示成一栏空措施', () => {
  /* 「内江基地措施：/」看着像填了，其实是没填。 */
  const box = devBox([Object.assign({}, DEV_ROW, { njAct: '/' })]);
  const html = vm.runInContext('devBlock("GO086-1")', box);
  assert.strictEqual(html.indexOf('内江基地措施'), -1, html);
});

test('预计完成时间是文字写法时照样显示出来', () => {
  /* 源表有 7 行写的是「已完成」「持续进行」，归一不出日期。显示成「—」的话，
     人会以为这条措施没定完成时间。 */
  const box = devBox([Object.assign({}, DEV_ROW, { actDue: '', actDueRaw: '持续进行' })]);
  const html = vm.runInContext('devBlock("GO086-1")', box);
  assert.ok(html.indexOf('持续进行') >= 0, html.slice(0, 400));
});

test('滞后清单带上原因大类与措施进度，值从纠偏底单上取', () => {
  const env = makeEnv(clone(BASE));
  const seen = [];
  withPages(env, {
    D: {
      achieve: [],
      projects: [{ code: 'GO086-1', prio: 1, prioCat: '在研', mkt: '中国' },
                 { code: 'LA114', prio: 2, prioCat: '（待）已申报', mkt: '中国' }],
      deviation: [DEV_ROW],
      goals: [
        { code: 'GO086-1', name: '戈舍瑞林', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' },
        { code: 'LA114', name: '兰瑞肽', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' },
      ],
      depts: JSON.parse(JSON.stringify(MS_DEPTS)),
    },
    S: { f: {}, page: 'progress', asOf: '2026-08', role: '所领导' },
    tbl: (id, cols, rows) => { seen.push({ id, cols, rows }); return ''; },
  });
  env.sandbox.pgProgress();
  const lag = seen.filter((t) => t.id === 'lag')[0];
  const keys = lag.cols.map((c) => c.k);
  assert.ok(keys.indexOf('cause') >= 0 && keys.indexOf('actPct') >= 0, keys.join(','));
  const byCode = {};
  lag.rows.forEach((r) => { byCode[r.code] = r; });
  assert.strictEqual(byCode['GO086-1'].cause, '工艺难度');
  assert.strictEqual(byCode['GO086-1'].actPct, 10);
  /* 没有纠偏记录的项目这两列必须是空的，不能串到上一行的值。 */
  assert.strictEqual(byCode['LA114'].cause, '');
  assert.strictEqual(byCode['LA114'].actPct, null);
});

/* ---- 问题闭环：按提出月的年 / 月筛选 ---- */

const YM_ISSUES = [
  { cat: '项目相关', status: '进行中', respDept: '一室', desc: 'a', raiseYm: '2025-07' },
  { cat: '项目相关', status: '进行中', respDept: '一室', desc: 'b', raiseYm: '2026-08' },
  { cat: '项目相关', status: '进行中', respDept: '一室', desc: 'c', raiseYm: '2026-08' },
  { cat: '知识萃取', status: '已闭环', respDept: '二室', desc: 'd', raiseYm: '2025-08' },
  /* 提出月是空的那种：有筛选条件时不该混进结果里。 */
  { cat: '项目相关', status: '进行中', respDept: '一室', desc: 'e', raiseYm: '' },
];

function ymEnv(filters) {
  const env = makeEnv(clone(BASE));
  const seen = [];
  withPages(env, {
    D: {
      issues: JSON.parse(JSON.stringify(YM_ISSUES)),
      meta: { issueCats: ['项目相关', '知识萃取'] },
      depts: JSON.parse(JSON.stringify(MS_DEPTS)), projects: [],
    },
    S: { f: filters || {}, page: 'issues', asOf: '2026-08', role: '所领导' },
    tbl: (id, cols, rows) => { seen.push({ id, rows }); return ''; },
  });
  return { env, seen };
}
const ledger = (seen) => seen.filter((t) => t.id === 'iss')[0];

test('问题闭环多出「提出年」「提出月」两个筛选，年份从底单里采', () => {
  /* 写死 2025/2026 的话，跨年之后新问题筛不出来，而且看不出是筛选的问题。 */
  const { env } = ymEnv();
  const html = env.sandbox.pgIssues();
  assert.ok(html.indexOf('提出年') >= 0 && html.indexOf('提出月') >= 0, html.slice(0, 500));
  assert.ok(html.indexOf('>2025<') >= 0 && html.indexOf('>2026<') >= 0, '年份选项来自数据');
});

test('按年筛：只看 2026 年提出的', () => {
  const { env, seen } = ymEnv({ iyear: ['2026'] });
  env.sandbox.pgIssues();
  assert.deepStrictEqual(ledger(seen).rows.map((r) => r.desc), ['b', 'c']);
});

test('按月筛：年份不限，看历年的同一个月', () => {
  /* 年和月各自独立。只勾 8月 就是跨年看 8 月——月度例会对比去年同期时要的就是这个。 */
  const { env, seen } = ymEnv({ imonth: ['8月'] });
  env.sandbox.pgIssues();
  assert.deepStrictEqual(ledger(seen).rows.map((r) => r.desc), ['b', 'c', 'd']);
});

test('年月同时勾就是「且」', () => {
  const { env, seen } = ymEnv({ iyear: ['2025'], imonth: ['8月'] });
  env.sandbox.pgIssues();
  assert.deepStrictEqual(ledger(seen).rows.map((r) => r.desc), ['d']);
});

test('提出月为空的条目，一旦设了年月条件就不该混进来', () => {
  const { env, seen } = ymEnv({ iyear: ['2026'] });
  env.sandbox.pgIssues();
  assert.strictEqual(ledger(seen).rows.filter((r) => r.desc === 'e').length, 0);
  const all = ymEnv();
  all.env.sandbox.pgIssues();
  assert.strictEqual(ledger(all.seen).rows.length, YM_ISSUES.length, '不筛的时候它还在');
});

test('月份筛选跟别的条件叠加', () => {
  const { env, seen } = ymEnv({ imonth: ['8月'], cat: ['知识萃取'] });
  env.sandbox.pgIssues();
  assert.deepStrictEqual(ledger(seen).rows.map((r) => r.desc), ['d']);
});

/* ---- 问题闭环开导入：xlsx 走服务端转 CSV，且是「合并」不是「覆盖」 ---- */

function importEnv(extra) {
  const data = clone(BASE);
  data.rowKeys = { issues: ['#0'], monthly: ['LA114|2026-08'] };
  data.rowVersions = { issues: [1], monthly: [1] };
  data.editableFields = { issues: ['desc', 'status'], monthly: ['amt'] };
  data.deletableDatasets = ['issues'];
  data.fieldRules = { desc: { kind: 'text', max: 2000 }, amt: { kind: 'num', min: -1e6, max: 1e6 } };
  Object.assign(data.bootstrap.flags, { edit: true, viewAll: true });
  const env = makeEnv(data);
  const s = withGrid(env, {
    IMPMAP: {
      '问题闭环底单': { key: 'issues', m: { '问题描述': 'desc', '状态': 'status' } },
      '月度累计支出底单': { key: 'monthly', m: { '项目代码': 'code', '月份(YYYY-MM)': 'ym', '本月投入(万元)': 'amt' } },
    },
    D: { issues: [{ code: '', cat: '', desc: '库里原有的一条', status: '进行中' }],
         monthly: [{ code: 'LA114', ym: '2026-08', amt: 1 }] },
  });
  Object.assign(s, extra || {});
  return { env, s };
}

function openImport(s, sheet) {
  const grid = openGrid(s, sheet);
  assert.ok(grid.indexOf('导入') >= 0, sheet + ' 该有导入入口：' + grid.slice(0, 400));
  fireButton(s, grid, '导入');
  return s.__modal;
}

test('问题闭环也能导入了，而且说的是「合并」不是「覆盖」', () => {
  /* 月例会决议一次十几条全是新行。照搬月度支出那句「替换掉现有的全部 N 行」，
     人按下去就是把库里 50 条问题全抹了。 */
  const { s } = importEnv();
  const modal = openImport(s, '问题闭环底单');
  assert.ok(modal.body.indexOf('合并') >= 0, modal.body.slice(0, 400));
  assert.strictEqual(modal.body.indexOf('替换掉现有的全部'), -1, '问题闭环不是整表覆盖');
  assert.ok(modal.body.indexOf('原样保留') >= 0, '得说清库里没被提到的行会留着');
  assert.ok(modal.body.indexOf('>合并导入</button>') >= 0, '按钮也得叫合并');
});

test('月度支出说明与实际主键合并行为一致', () => {
  const { s } = importEnv();
  const modal = openImport(s, '月度累计支出底单');
  assert.ok(modal.body.includes('未提到的月份原样保留'), modal.body.slice(0, 400));
  assert.ok(modal.body.includes('>合并导入</button>'));
});

test('选 .xlsx 时送服务端转 CSV，再走原来那条导入管线', async () => {
  /* 浏览器解不了 zip。另写一条落库路径的话，表头匹配、底单类型判错的拦截、
     按主键合并、留档全都绕过去了。 */
  const calls = [];
  const { env, s } = importEnv();
  openImport(s, '问题闭环底单');
  const box = { value: '' };
  s.__elements.impText = box;
  s.__elements.impFile = { files: [{ name: '月例会决议.xlsx' }] };
  s.FileReader = function () {
    this.readAsArrayBuffer = function () {
      this.result = new Uint8Array([0x50, 0x4b, 3, 4]).buffer;   // 'PK..'
      this.onload();
    };
  };
  s.btoa = (text) => 'B64:' + text.length;
  let imported = 0;
  s.doImport = () => { imported += 1; };
  const nativeFetch = s.fetch;
  s.fetch = (url, options) => {
    if (String(url) === '/api/import/xlsx') {
      calls.push(JSON.parse(options.body));
      return Promise.resolve({ ok: true, json: () => Promise.resolve(
        { csv: '问题描述,状态\n新的一条,进行中', sheet: '问题闭环', rows: 2 }) });
    }
    return nativeFetch(url, options);
  };
  fireButton(s, s.__modal.body, '合并导入');
  await tick(); await tick(); await tick();
  assert.strictEqual(calls.length, 1, '该把文件送去服务端：' + JSON.stringify(calls));
  assert.strictEqual(calls[0].filename, '月例会决议.xlsx');
  assert.ok(calls[0].contentB64, '内容按 base64 送');
  assert.strictEqual(box.value, '问题描述,状态\n新的一条,进行中', '转回来的 CSV 要落进输入框');
  assert.strictEqual(imported, 1, '然后走看板自己的 doImport');
});

test('选 .csv 时不绕服务端，照旧本地读', () => {
  const calls = [];
  const { s } = importEnv();
  openImport(s, '问题闭环底单');
  const box = { value: '' };
  s.__elements.impText = box;
  s.__elements.impFile = { files: [{ name: '问题闭环.csv' }] };
  s.FileReader = function () {
    this.readAsText = function () { this.result = '问题描述\n本地读的'; this.onload(); };
  };
  s.doImport = () => {};
  const nativeFetch = s.fetch;
  s.fetch = (url, options) => { calls.push(String(url)); return nativeFetch(url, options); };
  fireButton(s, s.__modal.body, '合并导入');
  assert.strictEqual(calls.filter((u) => u === '/api/import/xlsx').length, 0, 'CSV 不该绕服务端');
  assert.strictEqual(box.value, '问题描述\n本地读的');
});

/* ---- 甘特按优先度排 ---- */

function gantEnv(filters) {
  const env = makeEnv(clone(BASE));
  const charts = [];
  const goals = [];
  /* 造 100 项：甘特截断在 80，正好能测出「优先度第 1 的被截掉了」。 */
  for (let i = 0; i < 100; i += 1) {
    goals.push({ code: 'P' + i, name: 'n' + i, dept: '化学研究一室', goal: 'G1', inKpi: '是',
                 planLast: '2026-' + String((i % 12) + 1).padStart(2, '0') + '-01' });
  }
  /* P99 / P98 计划完成日排在最后（12月底），但优先度是第 1、第 2；P0 最早，没有优先度。 */
  goals[99].planLast = '2026-12-31';
  goals[98].planLast = '2026-12-30';
  const projects = goals.map((g, i) => ({ code: g.code, prio: i === 99 ? 1 : (i === 98 ? 2 : null) }));
  withPages(env, {
    D: { achieve: [], goals, projects, depts: JSON.parse(JSON.stringify(MS_DEPTS)), deviation: [] },
    S: { f: filters || {}, page: 'progress', asOf: '2026-08', role: '所领导' },
    chGantt: (rows) => { charts.push(rows); return ''; },
  });
  env.sandbox.pgProgress();
  return { env, rows: charts[0] || [] };
}

test('甘特默认还是按计划完成日排', () => {
  const { rows } = gantEnv();
  assert.strictEqual(rows.length, 80);
  assert.ok(rows[0].label.indexOf('P0 ') >= 0, '1月那条排最前：' + rows[0].label);
});

test('切到「按优先度」，第 1 名排最前，而不是被 80 项的上限截掉', () => {
  /* 这是这个开关存在的全部理由：100 项年度目标、甘特只画 80，按日期排的话
     优先度第 1 的 P99（12月）根本画不出来——筛了优先度却看不到它。 */
  const before = gantEnv().rows.map((r) => r.label);
  assert.strictEqual(before.filter((l) => l.indexOf('P99') >= 0).length, 0, '按日期排时它被截掉了');
  const { rows } = gantEnv({ gsort: 'prio' });
  assert.ok(rows[0].label.indexOf('P99') >= 0, '第 1 名该在最前：' + rows[0].label);
  assert.ok(rows[1].label.indexOf('P98') >= 0, rows[1].label);
});

test('按优先度排时，条上带出名次', () => {
  /* 不带的话，一排项目代码看不出为什么是这个顺序。 */
  const { rows } = gantEnv({ gsort: 'prio' });
  assert.ok(rows[0].label.indexOf('#1 ') === 0, rows[0].label);
  assert.strictEqual(rows[79].label.indexOf('#'), -1, '没有名次的不编一个出来：' + rows[79].label);
});

test('没有名次的排最后，且同名次内仍按计划完成日分先后', () => {
  const { rows } = gantEnv({ gsort: 'prio' });
  const noPrio = rows.slice(2);
  assert.ok(noPrio.every((r) => r.label.indexOf('#') !== 0), '第 3 条起都没有名次');
  assert.ok(noPrio[0].label.indexOf('P0 ') >= 0,
    '同为「没名次」时按日期排，1月那条在最前：' + noPrio[0].label);
});

test('画不下的项数说出来，而不是让人以为筛出来就这些', () => {
  const { env } = gantEnv({ gsort: 'prio' });
  const html = env.sandbox.pgProgress();
  assert.ok(html.indexOf('当前筛选出 100 项') >= 0, html.slice(html.indexOf('最多 80 项') - 80, 400));
});

/* ---- 项目详情弹窗：新增入口得挨着它作用的那张表 ---- */

function modalEnv(nodes) {
  const data = clone(BASE);
  data.rowKeys = { nodes: (nodes || []).map((n) => n.code + '|' + n.seq), goals: [], issues: [] };
  data.rowVersions = { nodes: (nodes || []).map(() => 1), goals: [], issues: [] };
  data.editableFields = { nodes: ['node'], goals: ['planLast'], issues: ['desc'] };
  data.deletableDatasets = [];
  data.fieldRules = {};
  const env = makeEnv(data);
  const shown = [];
  const s = withGrid(env, {
    IMPMAP: {
      '关键节点底单': { key: 'nodes', m: { '项目代码': 'code', '节点序号': 'seq', '关键节点': 'node' } },
      '年度目标明细底单': { key: 'goals', m: { '项目代码': 'code', '年度目标': 'goal' } },
      '问题闭环底单': { key: 'issues', m: { '项目代码': 'code', '问题描述': 'desc' } },
    },
    D: {
      projects: [{ code: 'IF145', name: '异环磷酰胺', big: '制剂', dept: '化学研究一室',
                   owner: '张瑜', stage: '发补阶段', tech: [], qa: [], pharm: [] }],
      nodes: nodes || [], goals: [], issues: [], risks: [], deviation: [],
    },
  });
  /* 弹窗里的图表和汇总不是这条用例要看的，给安静的替身；取数和排版用真货。 */
  Object.assign(s, {
    chTimeline: () => ((s.D.nodes || []).length ? '<svg id="tl"></svg>' : ''),
    projStat: () => ({ cr: null, done: 0, total: 0 }),
    projScore: () => null,
    todoSpan: () => '<span class="todo">待补</span>',
    stTag: (x) => x, lvTag: (x) => x,
    done: () => false, dueBy: () => false,
    bar: () => '', pc: () => '—', fmt: (v) => String(v == null ? '' : v),
    tbl: (id, cols, rows) => '<table id="' + id + '" data-rows="' + rows.length + '"></table>',
    modal: (title, html) => { shown.push({ title, html }); },
  });
  ['projOf', 'nodesOf', 'devOf', 'devBlock', 'prioCell', 'projModal', 'nodeTable']
    .forEach((name) => vm.runInContext(boardFn(name), env.context));
  vm.runInContext(boardVar('NODE_COL'), env.context);
  return { s, shown };
}

function nodeSection(html) {
  /* 关键节点那一块：从它的标题到下一个 .ph2 为止。 */
  const at = html.indexOf('关键节点（');
  assert.ok(at >= 0, '该有「关键节点（N）」这个标题：' + html.slice(0, 600));
  const next = html.indexOf('<div class="ph2">', at);
  return html.slice(at, next < 0 ? html.length : next);
}

test('关键节点的新增入口就在那张表的标题上，不在甘特图上方', () => {
  /* 原来它挂在「项目总进度时间轴」的标题上，中间隔着整张甘特图——人滚到节点表
     这里，看到的是一张没有任何入口的表。用例只断言 addHere() 会吐链接的话，
     这种「位置不对」一个都拦不住。 */
  const { s, shown } = modalEnv([{ code: 'IF145', seq: 1, node: '处方工艺开发', status: '已完成' }]);
  s.projModal('IF145');
  const section = nodeSection(shown[0].html);
  assert.ok(section.indexOf('+ 新增关键节点') >= 0, '入口要在这一块里：' + section);
  assert.ok(section.indexOf('<table id="nd') >= 0, '而且这一块里就是那张节点表：' + section);
});

test('时间轴和节点表是分开的两块，各自带标题', () => {
  const { s, shown } = modalEnv([{ code: 'IF145', seq: 1, node: '处方工艺开发' }]);
  const html = shown.length ? shown[0].html : (s.projModal('IF145'), shown[0].html);
  assert.ok(html.indexOf('<div class="ph2">项目总进度时间轴</div>') >= 0, html.slice(0, 800));
  assert.ok(html.indexOf('关键节点（1）') >= 0, '节点表的标题带条数');
  assert.ok(html.indexOf('项目总进度时间轴') < html.indexOf('关键节点（'), '时间轴在前');
});

test('一个节点都没有的项目，照样有标题和新增入口', () => {
  /* 76 个项目里 38 个没有关键节点——这里恰恰最需要补录。原来这个分支只有一句
     「暂无数据」，等于把没数据的项目锁死在没数据。 */
  const { s, shown } = modalEnv([]);
  s.projModal('IF145');
  const section = nodeSection(shown[0].html);
  assert.ok(section.indexOf('关键节点（0）') >= 0, section);
  assert.ok(section.indexOf('+ 新增关键节点') >= 0, '没数据时更要有入口：' + section);
  assert.ok(section.indexOf('暂无关键节点数据') >= 0, section);
  assert.strictEqual(shown[0].html.indexOf('项目总进度时间轴'), -1, '没有节点就不画时间轴');
});

test('年度目标和相关问题的入口也各自挨着自己的表', () => {
  const { s, shown } = modalEnv([]);
  s.projModal('IF145');
  const html = shown[0].html;
  /* 去掉标签、把连续空白压成一个，只看「标题 + 入口」是不是挨着。 */
  const flat = html.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ');
  ['年度目标（0） + 新增年度目标', '相关问题（0） + 新增问题'].forEach((piece) => {
    assert.ok(flat.indexOf(piece) >= 0, '该有「' + piece + '」：' + flat.slice(0, 900));
  });
});

/* ---- 纠偏措施：在项目详情页里直接改 ---- */

function editDevEnv() {
  const data = clone(BASE);
  data.rowKeys = { deviation: ['GO086-1'] };
  data.rowVersions = { deviation: [7] };
  data.editableFields = { deviation: ['actPct', 'actProg', 'actDue', 'actOwner'] };
  data.deletableDatasets = [];
  data.fieldRules = {};
  data.edits = {};
  const env = makeEnv(data);
  const shown = [];
  const s = env.sandbox;
  Object.assign(s, {
    D: { deviation: [JSON.parse(JSON.stringify(DEV_ROW))],
         projects: [{ code: 'GO086-1', name: '戈舍瑞林' }] },
    canEdit: () => true,
    toast: () => {}, log: () => {}, render: () => {}, closeModal: () => {},
    modal: (title, html) => { shown.push({ title, html }); },
    optsFor: () => [''],
    addHere: () => '',
    num: (v) => (v === '' || v == null ? null : +v),
    /* 假 DOM 按 id 存元素；看板的 $ 走 querySelector('#id')，这里给个等价的替身。 */
    $: (sel) => s.__elements[String(sel).replace(/^#/, '')] || null,
  });
  vm.runInContext('var REG = {}, REGN = 0;', env.context);
  ['esc', 'reg', 'fire', 'fieldInput', 'logRaw', 'logVal', 'logField', 'diffLog',
   'projOf', 'devOf', 'devDue', 'devBlock', 'bar', 'pc', 'clamp',
   'editDev', 'saveDev'].forEach((name) => vm.runInContext(boardFn(name), env.context));
  vm.runInContext(boardVar('DEV_FIELDS'), env.context);
  withBoard(env);
  s.EDITS = { goals: {}, issues: {}, projects: {}, risks: {}, deviation: {} };
  s.saveEdits = () => { s.localStorage.setItem('pmc_edits_v4', JSON.stringify(s.EDITS)); };
  return { env, s, shown };
}

test('项目详情里能直接改纠偏措施，12 个字段都在', () => {
  const { s, shown } = editDevEnv();
  s.editDev('GO086-1');
  const html = shown[0].html;
  ['延迟时间', '原因大类', '优化责任部门', '责任人', '预计完成时间', '完成进度%',
   '延迟原因', '研发措施', '内江基地措施', '可沉淀 / 推广事项', '落实进度详情'].forEach((label) => {
    assert.ok(html.indexOf(label) >= 0, '该有「' + label + '」：' + html.slice(0, 400));
  });
  assert.ok(html.indexOf('value="10"') >= 0 || html.indexOf('>10<') >= 0, '当前值要填进去');
});

test('日期和文字两个「预计完成时间」分开填', () => {
  /* 源表一列里混着日期和「已完成」「持续进行」。日期框只收真日期——
     往里填文字存不进去，而页面上看着像存了。 */
  const { s, shown } = editDevEnv();
  s.editDev('GO086-1');
  assert.ok(/<input id="ev_actDue" type="date"/.test(shown[0].html), shown[0].html.slice(0, 600));
  assert.ok(shown[0].html.indexOf('ev_actDueRaw') >= 0, '文字那格也在');
});

test('保存后推成 /api/edits，带上行版本号', async () => {
  /* 不落到覆盖层的话，页面上改完看着存上了，刷新就没了，一声不吭。 */
  const { env, s } = editDevEnv();
  s.editDev('GO086-1');
  Object.assign(s.__elements, {
    ev_delay: { value: '推后4个月' }, ev_cause: { value: '工艺难度' },
    ev_actDept: { value: '一室' }, ev_actOwner: { value: '刘云龙' },
    ev_actDue: { value: '2026-10-31' }, ev_actDueRaw: { value: '' },
    ev_actPct: { value: '60' }, ev_reason: { value: '研发遇到难点' },
    ev_rdAct: { value: '措施甲' }, ev_njAct: { value: '' },
    ev_promote: { value: '' }, ev_actProg: { value: '已完成知识萃取' },
  });
  s.saveDev('GO086-1');
  await tick();
  const call = env.calls.filter((c) => c.url === '/api/edits')[0];
  assert.ok(call, '没推出去：' + JSON.stringify(env.calls.map((c) => c.url)));
  const change = call.body.changes[0];
  assert.strictEqual(change.dataset, 'deviation');
  assert.strictEqual(change.rowKey, 'GO086-1', '主键就是项目代码');
  assert.strictEqual(change.version, 7, '带上版本号，两个人同时改才拦得住');
  assert.strictEqual(change.patch.actPct, 60, '进度按数字送，不是字符串');
  assert.strictEqual(change.patch.actDue, '2026-10-31');
  assert.strictEqual(s.D.deviation[0].actPct, 60, '内存里的那行也要跟着变');
});

test('没有纠偏记录时不让走编辑那条路', () => {
  /* 覆盖层只会把改动当成「改某一行」推上去，而这一行还不存在，
     服务端按「不在你的可见范围内」403——建一条得走 /api/rows。 */
  const { env, s } = editDevEnv();
  s.saveDev('还没有记录的项目');
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 0);
});

/* ---- 项目进度：按项目类型（大类 / 子类）筛 ---- */

function typeEnv(filters) {
  const env = makeEnv(clone(BASE));
  const seen = [];
  withPages(env, {
    D: {
      achieve: [],
      meta: { subtypes: { 制剂: ['普通制剂', '复杂制剂'], 原料药: ['原料药'] } },
      projects: [
        { code: 'LA114', big: '制剂', sub: '普通制剂' },
        { code: 'GO086', big: '制剂', sub: '复杂制剂' },
        { code: 'LA114-A', big: '原料药', sub: '原料药' },
        /* 子类没填的项目（库里真有，比如 WT2206）：不筛时要在，筛子类时不该混进来。 */
        { code: 'WT2206', big: '制剂', sub: '' },
      ],
      /* 都标成逾期，好让它们进滞后清单——用例要按行核对筛出来的是哪几个项目。 */
      goals: [
        { code: 'LA114', name: '兰瑞肽', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期',
          big: '原料药', sub: '原料药' },   /* ← 行上是过期快照，故意和项目主数据不一致 */
        { code: 'GO086', name: '戈舍瑞林', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' },
        { code: 'LA114-A', name: '兰瑞肽原料', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' },
        { code: 'WT2206', name: '硫代硫酸钠', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' },
      ],
      depts: JSON.parse(JSON.stringify(MS_DEPTS)), deviation: [],
    },
    S: { f: filters || {}, page: 'progress', asOf: '2026-08', role: '所领导' },
    tbl: (id, cols, rows) => { seen.push({ id, rows }); return ''; },
  });
  const html = env.sandbox.pgProgress();
  return { env, html, seen };
}
const lagOf = (seen) => (seen.filter((t) => t.id === 'lag')[0] || { rows: [] }).rows;

test('项目进度多出「大类」「子类」两个筛选，选项和成本分析一致', () => {
  const { html } = typeEnv();
  assert.ok(html.indexOf('大类') >= 0 && html.indexOf('子类') >= 0, html.slice(0, 600));
  ['制剂', '原料药', '普通制剂', '复杂制剂'].forEach((x) => {
    assert.ok(html.indexOf(x) >= 0, '该有选项「' + x + '」');
  });
});

test('按大类筛：只看原料药', () => {
  const { html } = typeEnv({ gbig: ['原料药'] });
  assert.ok(html.indexOf('当前筛选出 <b>1</b> 项年度目标') >= 0, html.slice(0, 500));
});

test('按子类筛：子类没填的项目不混进来', () => {
  const { html } = typeEnv({ gsub: ['普通制剂'] });
  assert.ok(html.indexOf('当前筛选出 <b>1</b> 项年度目标') >= 0, html.slice(0, 500));
});

test('大类子类取的是项目主数据，不是年度目标行上的旧快照', () => {
  /* 年度目标行自带 big / sub，是装载时抄过去的。项目改了子类它不跟着变——
     拿它筛，同一个项目在「项目进度」和「成本分析」两页会给出不一样的结果。
     夹具里 LA114 这条目标行上写着「原料药」，项目主数据是「制剂」。 */
  const asProject = typeEnv({ gbig: ['制剂'] });
  assert.ok(lagOf(asProject.seen).some((r) => r.code === 'LA114'),
    'LA114 的项目主数据是制剂，筛制剂时该在：' + JSON.stringify(lagOf(asProject.seen).map((r) => r.code)));
  const asStale = typeEnv({ gbig: ['原料药'] });
  assert.ok(!lagOf(asStale.seen).some((r) => r.code === 'LA114'),
    '不该因为目标行上写着「原料药」就被筛出来');
});

test('大类和子类跟别的筛选叠加，清除筛选一次清六个键', () => {
  const { html } = typeEnv({ gbig: ['制剂'], gsub: ['复杂制剂'], pdept: ['化学研究一室'] });
  assert.ok(html.indexOf('当前筛选出 <b>1</b> 项年度目标') >= 0, html.slice(0, 500));
  assert.ok(html.indexOf("mselClear('pdept','pgoal','gcat','gmkt','gbig','gsub')") >= 0,
    '漏掉哪个键，那个筛选就清不掉，而按钮说它清了');
});

/* ---- 派生列不止负责人：项目名、大类、子类同样跟着项目主数据走 ---- */

test('项目名跟着项目主数据走：一个项目不能在两个页面上叫两个名字', () => {
  /* 2026-09-22 实测 AV319：年度目标里是「AV319-AVACINCAPTAD PEGOL SODIUM玻璃体内注射液」、
     项目详情里是「VACINCAPTAD…」。下钻列表读 goals.name、详情弹窗读 projects.name，
     两边各存一份就会这样。 */
  const D = withOwners({
    projects: [{ code: 'AV319', owner: '张瑜1', name: '培阿普特玻璃体内注射液' }],
    goals: [{ code: 'AV319', owner: '张瑜1', name: 'AV319-AVACINCAPTAD PEGOL SODIUM玻璃体内注射液' }],
  });
  assert.strictEqual(D.goals[0].name, '培阿普特玻璃体内注射液');
});

test('大类 / 子类跟着走：项目建好之后补的子类，派生表里不能还停在空值', () => {
  /* 实测 24 行是这种：项目主数据有子类，年度目标 / 进度计划里是空的。
     结果是按子类筛选时这些项目一个都筛不出来，而页面上看不出为什么。 */
  const D = withOwners({
    projects: [{ code: 'WT2206', owner: '杨琳', big: '制剂', sub: '普通制剂' }],
    goals: [{ code: 'WT2206', owner: '杨琳', big: '制剂', sub: '' }],
    tasks: [{ code: 'WT2206', owner: '杨琳', big: '', sub: '' }],
  });
  assert.strictEqual(D.goals[0].sub, '普通制剂');
  assert.strictEqual(D.tasks[0].big, '制剂');
  assert.strictEqual(D.tasks[0].sub, '普通制剂');
});

test('主数据自己是空的就不覆盖：拿空值去盖派生表里已有的内容是净损失', () => {
  const D = withOwners({
    projects: [{ code: 'X1', owner: '', name: '', big: '', sub: '' }],
    goals: [{ code: 'X1', owner: '张三', name: '某项目', big: '制剂', sub: '普通制剂' }],
  });
  assert.deepStrictEqual(
    [D.goals[0].owner, D.goals[0].name, D.goals[0].big, D.goals[0].sub],
    ['张三', '某项目', '制剂', '普通制剂']);
});

test('风险表只跟负责人，不跟项目名', () => {
  /* 风险描述里的「项目名」是风险自己的事，跟着改会把人写的话改掉。
     DERIVED_FROM_PROJECT 里 risks 只列了 owner，这条守着别人顺手加字段。 */
  const D = withOwners({
    projects: [{ code: 'R1', owner: '李四', name: '正式名称' }],
    risks: [{ code: 'R1', owner: '张三', name: '风险自己的标题' }],
  });
  assert.strictEqual(D.risks[0].owner, '李四');
  assert.strictEqual(D.risks[0].name, '风险自己的标题');
});

test('规则整个由服务端下发，前端没有第二份清单', () => {
  /* 前端自己抄一份的话，后端加了字段前端还是旧的那几个——而且页面上看不出来。
     下发空表就该一个字段都不同步，这是这条依赖真实存在的证据。 */
  const D = withOwners({
    projects: [{ code: 'Z1', owner: '新负责人' }],
    goals: [{ code: 'Z1', owner: '旧负责人' }],
  }, {});
  assert.strictEqual(D.goals[0].owner, '旧负责人');
});

/* ---- 明细表默认按优先度升序 ---- */

test('成本明细默认按优先度升序，第 1 名在最前', () => {
  /* 原来默认按立项使用率降序。点表头照样能换回去，但打开这一页先看到的
     应该是「最该关注的项目」，不是「超支最多的项目」。 */
  const { env, seen } = prioEnv();
  env.sandbox.pgCost();
  const table = costTable(seen);
  assert.strictEqual(table.o.sort, 'prio');
  assert.strictEqual(table.o.desc, false, '升序——1 是最高优先级');
});

test('滞后清单默认也按优先度升序', () => {
  const env = makeEnv(clone(BASE));
  const seen = [];
  withPages(env, {
    D: {
      achieve: [], deviation: [],
      projects: [{ code: 'A', prio: 9 }, { code: 'B', prio: 1 }],
      goals: [{ code: 'A', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' },
              { code: 'B', dept: '化学研究一室', goal: 'G1', inKpi: '是', ontime: '逾期' }],
      depts: JSON.parse(JSON.stringify(MS_DEPTS)),
    },
    S: { f: {}, page: 'progress', asOf: '2026-08', role: '所领导' },
    tbl: (id, cols, rows, o) => { seen.push({ id, cols, rows, o }); return ''; },
  });
  env.sandbox.pgProgress();
  const lag = seen.filter((t) => t.id === 'lag')[0];
  assert.strictEqual(lag.o.sort, 'prio');
  assert.strictEqual(lag.o.desc, false);
});

/* ---- 下钻列表：优先度列 + desc 转发 ---- */

function drillBox() {
  const box = vm.createContext({ Math, console });
  vm.runInContext('var D = ' + JSON.stringify({
    projects: [{ code: 'A', prio: 9, name: '低优先' }, { code: 'B', prio: 1, name: '高优先' }],
  }) + ';var REG={},REGN=0;var SORT={},PAGE={},TBLREG={};', box);
  box.canEdit = () => false;
  box.stTag = (x) => x;
  box.done = () => false;
  box.dueBy = () => false;
  box.modal = (title, html) => { box.__modal = { title, html }; };
  ['esc', 'num', 'clamp', 'uniq', 'reg', 'fire', 'projOf', 'prioSort', 'prioCell', 'prioRow',
   'pager', 'tbl', 'drill', 'goalCols', 'drillGoals'].forEach(
    (name) => vm.runInContext(boardFn(name), box));
  vm.runInContext(boardVar('PRIO_COL'), box);
  return box;
}

test('下钻列表也带优先度列，且高优先的排最前', () => {
  /* 下钻弹窗（「M1 工艺路线 阶段的年度目标」那种）的行是年度目标，身上没有优先度——
     PRIO_COL 按 code 回项目主数据取，所以这一列不用先把字段抄到行上。 */
  const box = drillBox();
  vm.runInContext(`drillGoals('某阶段的年度目标', [
    { code: 'A', name: '低优先', goal: 'G1' },
    { code: 'B', name: '高优先', goal: 'G1' }
  ])`, box);
  const html = box.__modal.html;
  assert.ok(html.indexOf('优先度') >= 0, '该有这一列：' + html.slice(0, 400));
  assert.ok(html.indexOf('高优先') < html.indexOf('低优先'),
    '第 1 名要排在第 9 名前面：' + html.slice(html.indexOf('<tbody>'), html.indexOf('</tbody>')));
});

test('drill() 必须把 desc 转发给 tbl，否则升序一律变降序', () => {
  /* tbl 判的是 `o.desc !== false`。drill 不转发的话，调用方写的 desc:false
     到 tbl 手里是 undefined，undefined !== false 成立 → 降序。
     drillGoals 一直传着 desc:false 想把未完成排在最前，实际出来的是按期在最前。 */
  const box = drillBox();
  const seen = [];
  box.tbl = (id, cols, rows, o) => { seen.push(o); return ''; };
  vm.runInContext("drill('t', [], [], { sort: 'prio', desc: false })", box);
  assert.strictEqual(seen[0].desc, false, 'desc 没转发：' + JSON.stringify(seen[0]));
});


/* ---- AI 拿到的数据：2026-09 新增的三块必须进得去 ---- */

function chatCtx(env) {
  /* 对话抽屉每次实时拼上下文，不走缓存。这里只取拼好的那段文本。 */
  return env.sandbox.__PMB__.chatContextForTest
    ? env.sandbox.__PMB__.chatContextForTest() : null;
}

test('项目明细带上优先度、排序类别、大类子类、申报市场', async () => {
  /* 不给的话，「先看哪几个项目」「制剂里哪些超支」模型只能凭项目号猜。 */
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env);
  Object.assign(data.projects[0], { prio: 2, prioCat: '在研', big: '制剂', sub: '普通制剂', mkt: '中国、美国' });
  await reanalyze(env, 'cost', () => RULE_HTML);
  const prompt = aiCalls(env)[0].body.prompt;
  assert.strictEqual(detailCell(prompt, 'WT2206', '优先度'), '2');
  assert.strictEqual(detailCell(prompt, 'WT2206', '排序类别'), '在研');
  assert.strictEqual(detailCell(prompt, 'WT2206', '大类'), '制剂');
  assert.strictEqual(detailCell(prompt, 'WT2206', '申报市场'), '中国、美国');
  assert.strictEqual(detailCell(prompt, 'FC181', '优先度'), '未排序',
    '没排序的写「未排序」，不要给个横杠让模型当成 0');
});

test('问题明细带上提出月与完成进度', async () => {
  /* 页面上能按年 / 月筛问题，模型看不到提出月就答不了「9 月提出的那几条」。 */
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env);
  data.issues[0].raiseYm = '2026-09';
  data.issues[0].prog = 30;
  await reanalyze(env, 'issues', () => '<div>要点</div>');
  const prompt = aiCalls(env)[0].body.prompt;
  assert.strictEqual(detailCell(prompt, 'FC181', '提出月'), '2026-09');
  assert.strictEqual(detailCell(prompt, 'FC181', '完成进度%'), '30');
});

test('AI 明细能给出关键节点、纠偏措施、进度计划三张新表', () => {
  /* 这三块是 2026-09 进来的。不给的话，「这个项目卡在哪一步」「为什么偏了、纠到哪一步」
     模型一个字都答不上来——而这正是月例会上问得最多的两个问题。 */
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withData(env);
  const lines = env.sandbox.__PMB__.detailLinesForTest;
  assert.ok(lines, '桥接层要把 detailLines 暴露出来才好测');
  const nodes = lines('nodes').join(String.fromCharCode(10));
  assert.ok(nodes.indexOf('完成工艺验证') >= 0, nodes);
  assert.ok(nodes.indexOf('节点累计支出') >= 0, '表头要带节点预算与累计支出');
  const dev = lines('deviation').join(String.fromCharCode(10));
  assert.ok(dev.indexOf('工艺难度') >= 0 && dev.indexOf('刘云龙') >= 0, dev);
  const tasks = lines('tasks').join(String.fromCharCode(10));
  assert.ok(tasks.indexOf('完成发补（第2项）') >= 0 && tasks.indexOf('预计滞后3个月') >= 0, tasks);
});

test('对话抽屉把八张表都挂进上下文，且按问得最多的排在前面', () => {
  /* 额度不够时后面的段会被整段跳过，所以顺序就是优先级。 */
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withData(env);
  const sections = env.sandbox.__PMB__.chatSectionsForTest;
  assert.ok(sections, '桥接层要把 CHAT_SECTIONS 暴露出来才好测');
  const keys = sections.map((s) => s.key);
  assert.deepStrictEqual(Array.from(keys),
    ['cost', 'goals', 'issues', 'deviation', 'tasks', 'nodes', 'risk', 'staff']);
});

test('可见范围函数取不到时给空，不回退到原始数组', () => {
  /* 2026-09-22 实测到这条：新加的纠偏 / 进度计划 / 关键节点三段还没配可见范围函数时，
     pick() 回退读了 D.deviation，科室主任的对话上下文里出现了别的科室的项目号。
     少给数据是遗漏，多给是越权，两者不对等——所以这条路一律失败关闭。 */
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env);
  delete env.sandbox.visDeviation;          // 模拟「这张表还没配可见范围函数」
  const lines = env.sandbox.__PMB__.detailLinesForTest('deviation');
  assert.strictEqual(lines.length, 1, '只剩表头，一行数据都不给：' + lines.join(' / '));
  assert.ok(data.deviation.length > 0, '而原始数组里是有行的');
});

test('科室主任问话时，别的科室的关键节点 / 纠偏不进上下文', () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env, { role: '科室主任', dept: '化学研究一室' });
  /* 看板按科室过滤后，这三张表里 FC181 的行都不该留下。 */
  env.sandbox.visDeviation = () => [];
  env.sandbox.visTasks = () => [];
  env.sandbox.visNodes = () => data.nodes.filter((n) => n.code === 'WT2206');
  const lines = env.sandbox.__PMB__.detailLinesForTest;
  ['deviation', 'tasks'].forEach((key) => {
    assert.strictEqual(lines(key).length, 1, key + ' 该是空的');
  });
  const nodes = lines('nodes').join(String.fromCharCode(10));
  assert.ok(nodes.indexOf('WT2206') >= 0);
  assert.strictEqual(nodes.indexOf('FC181'), -1);
});


/* ---- 年度目标的四个参照列：选项从参照底单现取，按同一行里另一格收窄 ---- */

const GOAL_IMPMAP = {
  '年度目标明细底单': { key: 'goals', m: {
    '项目代码': 'code', '项目名称': 'name', '项目大类': 'big', '项目子类': 'sub',
    '年度目标': 'goal', '计划完成(最早)': 'planFirst', '计划完成(最晚)': 'planLast',
    'KPI分组': 'group', '是否纳入年度KPI': 'inKpi', '牵头科室': 'dept' } },
};

const ACHIEVE_ROWS = [
  { goal: '获得批件', big: '制剂', group: '获得批件', planN: 9 },
  { goal: '递交申报', big: '制剂', group: '申报与发补', planN: 15 },
  { goal: '递交CTD资料', big: '原料药', group: '申报与发补', planN: 9 },
  { goal: '完成工艺验证(原料药)', big: '原料药', group: '工艺验证', planN: 7 },
];

function goalEnv(over) {
  const opts = over || {};
  const data = clone(BASE);
  data.bootstrap.flags.edit = true;
  data.rowKeys = { goals: [], projects: ['IF145', 'HY-2003-A'] };
  data.rowVersions = { goals: [], projects: [1, 1] };
  data.editableFields = { goals: ['planLast', 'fin', 'status', 'ontime'] };
  /* 服务端按注册表算出的建行白名单：可写 ∪ 主键 ∪ 建行专用。
     「计划完成(最晚)」是可写列，在网格里改；其余是建行专用或主键。 */
  data.createFields = opts.createFields || {
    goals: ['code', 'goal', 'name', 'big', 'sub', 'dept', 'group', 'inKpi', 'planFirst', 'planLast'],
  };
  data.requiredFields = { goals: ['code', 'goal'] };
  data.fieldRules = {};
  const env = makeEnv(data);
  const s = withGrid(env, {
    IMPMAP: GOAL_IMPMAP,
    D: {
      goals: [],
      achieve: opts.achieve || ACHIEVE_ROWS,
      projects: [{ code: 'IF145', big: '制剂', sub: '复杂制剂' },
                 { code: 'HY-2003-A', big: '原料药', sub: '原料药' }],
      meta: { subtypes: { '制剂': ['固体制剂', '普通制剂', '复杂制剂', '改良新药'],
                          '原料药': ['辅料', '原料药'] } },
    },
  });
  vm.runInContext(boardFn('projOf'), env.context);
  return { env, s };
}

/* 弹窗里某一格的 <select>…</select> 之间那段；不是 select 就返回空串。 */
function selectOf(body, field) {
  const open = body.indexOf('<select id="gn_' + field + '"');
  if (open < 0) return '';
  const start = body.indexOf('>', open) + 1;
  const end = body.indexOf('</select>', start);
  return end < 0 ? '' : body.slice(start, end);
}

test('年度目标那一格给的是达成汇总里登记过的目标名，不是一个空输入框', () => {
  const { s } = goalEnv();
  const body = openAdd(s, 'goals', 'IF145').body;
  const options = selectOf(body, 'goal');
  assert.ok(options, '年度目标该是下拉，不是文本框：' + body.slice(0, 400));
  assert.ok(options.indexOf('获得批件') >= 0, options);
});

test('年度目标按大类收窄：制剂项目看不到原料药那几个目标', () => {
  /* 填错一个字这条目标就静默挂不上达成明细——achieveNow() 里是一句 if (!r) return。 */
  const { s } = goalEnv();
  const options = selectOf(openAdd(s, 'goals', 'IF145').body, 'goal');
  assert.ok(options.indexOf('递交申报') >= 0, '制剂的目标该在：' + options);
  assert.strictEqual(options.indexOf('递交CTD资料'), -1, '原料药的目标不该在：' + options);
});

test('大类子类按所属项目收窄，填不出与项目不一致的组合', () => {
  /* goals 行上的大类子类是装载期抄过去的快照。实测库里已经漂了 3 行：
     LA114 的三条年度目标写「普通制剂」，而项目主数据是「复杂制剂」。 */
  const { s } = goalEnv();
  const body = openAdd(s, 'goals', 'IF145').body;
  assert.ok(selectOf(body, 'big').indexOf('制剂') >= 0);
  assert.strictEqual(selectOf(body, 'big').indexOf('原料药'), -1, '不是这个项目的大类');
  assert.ok(selectOf(body, 'sub').indexOf('复杂制剂') >= 0);
  assert.strictEqual(selectOf(body, 'sub').indexOf('固体制剂'), -1, '不是这个项目的子类');
});

test('KPI分组的选项也从达成汇总取，新登记一个分组不用改代码', () => {
  const { s } = goalEnv({
    achieve: ACHIEVE_ROWS.concat([{ goal: '启动中试(制剂)', big: '制剂', group: '启动中试' }]),
  });
  const body = openAdd(s, 'goals', 'IF145').body;
  assert.ok(selectOf(body, 'group').indexOf('启动中试') >= 0, selectOf(body, 'group'));
  assert.ok(selectOf(body, 'goal').indexOf('启动中试(制剂)') >= 0, selectOf(body, 'goal'));
});

test('新增表单只出服务端建行时收的列', () => {
  /* 表单摆出来、服务端不收的格子，填了就是 422，而人看不出是哪几格惹的祸。
     2026-09-24 之前这张表把整 14 列都摆着，服务端只收其中 6 个。 */
  const { s } = goalEnv({ createFields: { goals: ['code', 'goal', 'big'] } });
  const body = openAdd(s, 'goals', 'IF145').body;
  assert.ok(body.indexOf('gn_goal') >= 0 && body.indexOf('gn_big') >= 0);
  assert.strictEqual(body.indexOf('gn_group'), -1, 'KPI分组不在白名单里就不该出：' + body.slice(0, 300));
  assert.strictEqual(body.indexOf('gn_dept'), -1, '牵头科室同理');
});

test('达成汇总还没登记过的目标名，网格里照样留着不被清空', () => {
  /* 回填进来的 13 种目标名（启动BE、完成备案…）没有对应的 achieve 行。
     打开网格就把它们置空的话，这 25 行会一次性失去身份。 */
  const { env, s } = goalEnv();
  s.D.goals = [{ code: 'IF145', goal: '启动BE', big: '制剂', __rk: 'IF145|启动BE' }];
  s.D.achieve = ACHIEVE_ROWS;
  env.sandbox.ROW_KEYS = { goals: ['IF145|启动BE'] };
  const html = openGrid(s, '年度目标明细底单');
  assert.ok(html.indexOf('启动BE') >= 0, '存量值得留着：' + html.slice(0, 500));
});

/* ---- 底单列定义的源码级检查（IMPMAP 解析完就看不出重名了） ---- */
const NEWLINE = '\n';
const SHEET_RE = /'[^']+': \{ key: '\w+'/;
const SHEET_NAME_RE = /'([^']+)': \{ key:/;
const SHEET_BODY_RE = /m: \{(.*)\} \},?\s*$/;
const LABEL_RE = /'([^']+)':\s*'[^']*'/g;
const LABEL_ONE_RE = /'([^']+)':/;

test('同一张底单里的列名两两不同', () => {
  /* IMPMAP 是对象字面量：键重了后写的覆盖先写的，那一列直接消失、还不报错。
     而它同时是网格列、导出表头和可回导列表——丢一列就是「导出即可回导」不成立。
     JS 解析完就看不出重名了，所以这条只能盯源码。 */
  const lines = BOARD_HTML.split(NEWLINE).filter((l) => SHEET_RE.test(l));
  assert.ok(lines.length >= 12, '应该找得到 12 张底单的定义，实际 ' + lines.length);
  lines.forEach((line) => {
    const sheet = SHEET_NAME_RE.exec(line)[1];
    const body = SHEET_BODY_RE.exec(line);
    assert.ok(body, sheet + ' 的列定义没解析出来');
    const labels = (body[1].match(LABEL_RE) || []).map((x) => LABEL_ONE_RE.exec(x)[1]);
    const dupes = labels.filter((x, i) => labels.indexOf(x) !== i);
    assert.deepStrictEqual(dupes, [], sheet + ' 有重名的列：' + dupes.join('、'));
  });
});

test('说明性文字那三列的列名不带「原文」字样', () => {
  /* 原来叫「状态原文」「起止时间(PPT原文)」「预计完成时间(原文)」。直接去掉「原文」
     会和同表的「状态」「预计完成时间」撞名，所以改叫「说明」，见上一条用例。 */
  const line = (name) => BOARD_HTML.split(NEWLINE)
    .filter((l) => l.indexOf("key: '" + name + "'") >= 0)[0];
  assert.ok(line('nodes').indexOf("'状态说明': 'statusRaw'") >= 0, line('nodes'));
  assert.ok(line('nodes').indexOf("'起止时间': 'raw'") >= 0, line('nodes'));
  assert.ok(line('deviation').indexOf("'预计完成时间说明': 'actDueRaw'") >= 0, line('deviation'));
  ['nodes', 'deviation'].forEach((name) => {
    assert.strictEqual(line(name).indexOf('原文'), -1, name + ' 还留着「原文」字样');
  });
});


/* ---- 导入的列类型判定：同一个字段名在不同底单里可以是完全不同的类型 ---- */

const IMPORT_RULES = {
  'issues.prio': { kind: 'enum', values: ['高', '中', '低'] },
  'projects.prio': { kind: 'int', min: 1, max: 999 },
  prio: { kind: 'int', min: 1, max: 999 },
  prog: { kind: 'num', min: 0, max: 100 },
  tech: { kind: 'list' },
};

const IMPORT_IMPMAP = {
  '问题闭环底单': { key: 'issues', m: {
    '问题类别': 'cat', '问题处理优先级': 'prio', '问题描述': 'desc', '完成进度%': 'prog' } },
  '项目主数据底单': { key: 'projects', id: 'code', m: {
    '项目代码': 'code', '优先度排序': 'prio', '工艺人员': 'tech' } },
};

function importKindEnv(over) {
  const opts = over || {};
  const data = clone(BASE);
  if (opts.noBridgeRules !== true) data.fieldRules = IMPORT_RULES;
  const env = makeEnv(data);
  const s = env.sandbox;
  s.__elements = {};
  s.__toasts = [];
  Object.assign(s, {
    D: { issues: [], projects: [], monthly: [] },
    IMPMAP: JSON.parse(JSON.stringify(IMPORT_IMPMAP)),
    NUMF: { prio: 1, prog: 1 },
    LISTF: { tech: 1 },
    toast: (m) => s.__toasts.push(String(m)),
    log: () => {}, render: () => {}, modal: () => {},
    persist: () => {}, applyMonthly: () => {},
    $: (sel) => s.__elements[String(sel).replace(/^#/, '')] || null,
  });
  s.IMPALIAS = {};   // 这几条用例自带 IMPMAP，没有历史列名要兼容
  ['num', 'parseCSV', 'normHdr', 'importKind', 'impNames', 'doImport']
    .forEach((n) => vm.runInContext(boardFn(n), env.context));
  return { env, s };
}

function runImport(s, type, csv) {
  s.__elements.impType = { value: type };
  s.__elements.impText = { value: csv };
  s.__elements.impFile = null;
  s.doImport();
}

test('导入的列类型按「底单.字段」判定，不按字段名一刀切', () => {
  /* projects.prio 是名次（整数），issues.prio 是「高/中/低」。只按字段名查的那张 NUMF
     里有 prio:1，于是 num('高') → null——2026-09-24 那次导入就是这么丢掉 26 行优先级的。 */
  const { s } = importKindEnv();
  assert.strictEqual(s.importKind('issues', 'prio'), 'enum');
  assert.strictEqual(s.importKind('projects', 'prio'), 'int');
  assert.strictEqual(s.importKind('issues', 'prog'), 'num', '没有点号键就退回按字段名');
  assert.strictEqual(s.importKind('issues', 'desc'), 'text', '都没登记就是文本');
});

test('没有服务端规则时退回老的按字段名两张表', () => {
  /* 单机版看板没有底单级的值域表，这条路得留着。 */
  const { s } = importKindEnv({ noBridgeRules: true });
  s.window.__BRIDGE__ = {};
  assert.strictEqual(s.importKind('issues', 'prio'), 'num');
  assert.strictEqual(s.importKind('projects', 'tech'), 'list');
});

test('同一份 CSV：问题闭环的「高」原样进库，项目主数据的「3」进库是数字', () => {
  const { s } = importKindEnv();
  runImport(s, '问题闭环底单', '问题类别,问题处理优先级,问题描述,完成进度%\n项目相关,高,甲问题,80');
  assert.strictEqual(s.D.issues.length, 1);
  assert.strictEqual(s.D.issues[0].prio, '高', '枚举列不能被解析成 null：' + JSON.stringify(s.D.issues[0]));
  assert.strictEqual(s.D.issues[0].prog, 80, '数值列照旧按数字解析');

  runImport(s, '项目主数据底单', '项目代码,优先度排序,工艺人员\nAA-1,3,张三、李四');
  const p = s.D.projects.filter((x) => x.code === 'AA-1')[0];
  assert.strictEqual(p.prio, 3, '同一个字段名在这张底单里是整数');
  assert.strictEqual(Array.from(p.tech).join('、'), '张三、李四', 'list 列仍按顿号拆开');
});

test('数值列里解析不出数字的格子会报出来，不静默留空', () => {
  /* 静默丢弃过一次就够了：那 26 行优先级是过了一天才从库里查出来的。 */
  const { s } = importKindEnv();
  runImport(s, '项目主数据底单', '项目代码,优先度排序\nAA-1,不推荐');
  assert.strictEqual(s.D.projects[0].prio, null);
  assert.ok(s.__toasts.some((m) => m.indexOf('解析不出数字') >= 0),
    '该有一条提示：' + JSON.stringify(s.__toasts));
});

test('进度列写成 90% 照样解析成 90', () => {
  const { s } = importKindEnv();
  runImport(s, '问题闭环底单', '问题类别,问题处理优先级,问题描述,完成进度%\n项目相关,中,乙问题,90%');
  assert.strictEqual(s.D.issues[0].prog, 90);
  assert.strictEqual(s.__toasts.filter((m) => m.indexOf('解析不出数字') >= 0).length, 0,
    '剥掉百分号之后是数字，不该报');
});


/* ---- 问题闭环：列名统一、列序、详情弹窗、旧表头仍能回导 ---- */

function issueImpmap() {
  const line = BOARD_HTML.split(NEWLINE).filter((l) => l.indexOf("key: 'issues'") >= 0)[0];
  const body = /m: \{(.*)\} \},?\s*$/.exec(line);
  assert.ok(body, '问题闭环底单的列定义没解析出来');
  return (body[1].match(/'([^']+)':\s*'([^']+)'/g) || [])
    .map((x) => /'([^']+)':\s*'([^']+)'/.exec(x)).map((m) => [m[1], m[2]]);
}

test('底单列名与问题台账列名逐列一致', () => {
  /* 同一份数据两处叫法不同，人对不上号。2026-09-24 之前 12 列里有 6 列对不上。 */
  const env = perfEnv();
  vm.runInContext(boardFn('issCols'), env.context);
  const ledger = {};
  env.sandbox.issCols('2026-08').forEach((c) => { ledger[c.k] = c.t; });
  const bad = issueImpmap()
    .filter(([label, field]) => ledger[field] && ledger[field] !== label)
    .map(([label, field]) => field + '：底单「' + label + '」≠ 台账「' + ledger[field] + '」');
  assert.deepStrictEqual(bad, [], bad.join('；'));
});

test('「纳入绩效考核」在台账与底单里都是最后一列', () => {
  const env = perfEnv();
  vm.runInContext(boardFn('issCols'), env.context);
  const cols = env.sandbox.issCols('2026-08');
  assert.strictEqual(cols[cols.length - 1].k, 'inPerf', '台账最后一列：' + cols.map((c) => c.k).join(','));
  const imp = issueImpmap();
  assert.strictEqual(imp[imp.length - 1][1], 'inPerf', '底单最后一列：' + imp.map((x) => x[1]).join(','));
});

test('问题详情弹窗里有「纳入绩效考核」，没填的显示「未定」', () => {
  /* add-issue-kpi-flag 把这一列加进了台账、编辑弹窗和新增表单，漏了详情弹窗——
     而台账上写着「单击看详情」，单击那条路才是最常走的。 */
  const env = perfEnv();
  const s = env.sandbox;
  const shown = [];
  Object.assign(s, {
    lvTag: (v) => String(v), stTag: (v) => String(v), bar: () => '', pc: () => '',
    canEdit: () => false, projModal: () => {},
    modal: (title, html) => shown.push({ title, html }),
  });
  ['esc', 'reg', 'fire', 'issDetail'].forEach((n) => vm.runInContext(boardFn(n), env.context));
  vm.runInContext('var REG = {}, REGN = 0;', env.context);

  s.D.issues = [{ cat: '注册', prio: '高', desc: '甲', inPerf: '是' }];
  s.issDetail(s.D.issues[0]);
  assert.ok(shown[0].html.indexOf('纳入绩效考核') >= 0, '详情该有这一行');
  assert.ok(/纳入绩效考核[\s\S]*?是/.test(shown[0].html), shown[0].html.slice(0, 400));

  s.D.issues = [{ cat: '注册', prio: '高', desc: '乙' }];
  s.issDetail(s.D.issues[0]);
  const html = shown[1].html;
  const cell = html.slice(html.indexOf('纳入绩效考核'), html.indexOf('纳入绩效考核') + 120);
  assert.ok(cell.indexOf('未定') >= 0, '没填该显示「未定」：' + cell);
  assert.strictEqual(cell.indexOf('否'), -1, '没填不能显示成「否」：' + cell);
});

test('列名改过之后，旧表头的文件仍然导得进去', () => {
  /* 底单列名同时是导出表头。改了名字，此前导出的文件回导会被判成「缺列」，
     导进去全是空——所以旧名字要留一份别名。 */
  const { s } = importKindEnv();
  s.IMPMAP = { '问题闭环底单': { key: 'issues', m: {
    '类别': 'cat', '优先级': 'prio', '问题描述': 'desc', '进度': 'prog' } } };
  s.IMPALIAS = { '问题闭环底单': {
    '类别': ['问题类别'], '优先级': ['问题处理优先级'], '进度': ['完成进度%'] } };
  runImport(s, '问题闭环底单', '问题类别,问题处理优先级,问题描述,完成进度%' + NEWLINE + '项目相关,高,老表头的一条,80');
  assert.strictEqual(s.D.issues.length, 1, '旧表头该认得出来：' + JSON.stringify(s.__toasts));
  assert.strictEqual(s.D.issues[0].cat, '项目相关');
  assert.strictEqual(s.D.issues[0].prio, '高');
  assert.strictEqual(s.D.issues[0].prog, 80);
});

test('台账里每一列都有对应的列宽规则', () => {
  /* 漏配一列，它就会和「问题描述」一起去分剩余空间，把描述挤成一列窄条。 */
  const env = perfEnv();
  vm.runInContext(boardFn('issCols'), env.context);
  const css = fs.readFileSync(path.join(__dirname, '..', 'static', 'bridge-ui.js'), 'utf8');
  const missing = env.sandbox.issCols('2026-08')
    .map((c) => c.k)
    .filter((k) => k !== 'desc')                 // desc 是有意留着吃剩余空间的那一列
    .filter((k) => css.indexOf('th.iw-' + k + '{') < 0);
  // issCols() 返回的是 vm 里的数组，deepStrictEqual 比原型会挂，比拼串。
  assert.strictEqual(Array.from(missing).join('、'), '', '这几列没配宽度');
});


/* ---- 新增表单只出服务端收的列；表头不再挂 ✎ ---- */

const ACHIEVE_IMPMAP = {
  '年度目标达成汇总底单': { key: 'achieve', m: {
    '年度目标': 'goal', '项目大类': 'big', 'KPI分组': 'group', '计划数': 'planN' } },
};

function achieveEnv(createFields) {
  const data = clone(BASE);
  data.bootstrap.flags.edit = true;
  data.rowKeys = { achieve: ['获得批件|制剂'] };
  data.rowVersions = { achieve: [1] };
  data.editableFields = { achieve: ['group'] };
  data.createFields = createFields === undefined ? { achieve: ['goal', 'big', 'group'] } : createFields;
  data.fieldRules = { 'achieve.big': { kind: 'enum', values: ['制剂', '原料药'] } };
  const env = makeEnv(data);
  const s = withGrid(env, {
    IMPMAP: ACHIEVE_IMPMAP,
    D: {
      achieve: [{ goal: '获得批件', big: '制剂', group: '获得批件', planN: 9 }],
      goals: [{ goal: '获得批件', big: '制剂' }, { goal: '完成备案', big: '制剂' },
              { goal: '启动BE', big: '原料药' }],
    },
  });
  return { env, s };
}

test('年度目标达成汇总的新增表单里没有「计划数」', () => {
  /* 计划数由服务端按当前目标行现算。表单摆出来、服务端不收，填了就是 422——
     实测：带 planN 提交 422「底单 achieve 不接受这些字段：planN」。 */
  const { s } = achieveEnv();
  const grid = openGrid(s, '年度目标达成汇总底单');
  fireButton(s, grid, '新增');
  const body = s.__modal.body;
  assert.ok(body.indexOf('gn_goal') >= 0 && body.indexOf('gn_big') >= 0);
  assert.strictEqual(body.indexOf('gn_planN'), -1, '计划数不该出现：' + body.slice(0, 400));
});

test('新增表单的提示不再把建行专用列一律叫「主键列」', () => {
  const { s } = achieveEnv();
  const grid = openGrid(s, '年度目标达成汇总底单');
  fireButton(s, grid, '新增');
  const body = s.__modal.body;
  assert.ok(body.indexOf('只有新增这一次能填') >= 0, body.slice(-400));
  assert.strictEqual(body.indexOf('计划数'), -1, '提示里也不该再点名计划数');
});

test('建行一个字段都不收的底单不给新增入口', () => {
  /* 成本、批示的数由别的底单算出来。给了入口只能弹一张空表单，
     而服务端那一关报的是「不支持行编辑」，对不上号。 */
  const { s } = achieveEnv({ achieve: [] });
  const grid = openGrid(s, '年度目标达成汇总底单');
  assert.strictEqual(grid.indexOf('+ 新增一行'), -1, '不该有新增按钮：' + grid.slice(0, 300));
});

test('底单网格的表头不再挂 ✎', () => {
  /* 可改不可改已经用灰底区分了（页脚也写着「灰底列不可改」），这个符号只是噪声。 */
  const { s } = achieveEnv();
  const grid = openGrid(s, '年度目标达成汇总底单');
  assert.strictEqual(grid.indexOf('✎'), -1, '表头里还有 ✎：' + grid.slice(0, 400));
});


test('年度目标那一格是可输入的下拉：给选项，但不锁死', () => {
  /* 年度目标底单那一列的选项来自达成汇总，达成汇总这一列的选项又来自年度目标底单。
     两边都做成纯下拉，新的目标类型就再也诞生不了——2026-09-24 想加「启动中试」时
     发现没地方建，就是这个问题。 */
  const { s } = achieveEnv();
  const grid = openGrid(s, '年度目标达成汇总底单');
  fireButton(s, grid, '新增');
  const body = s.__modal.body;
  assert.ok(/<input id="gn_goal"[^>]*list="dl_goal"/.test(body), '该是可输入的下拉：' + body.slice(0, 400));
  const dl = body.slice(body.indexOf('<datalist id="dl_goal">'));
  ['获得批件', '完成备案', '启动BE'].forEach((name) => {
    assert.ok(dl.indexOf('value="' + name + '"') >= 0, '选项里该有 ' + name + '：' + dl.slice(0, 300));
  });
});

test('KPI分组那一格也是可输入的：能打一个全新的分组', () => {
  /* 它原来走 SAMPLED 采样，只给得出库里已经有人用过的三个分组
     （工艺验证 / 申报与发补 / 获得批件）——新建目标类型时想给它一个新分组打不进去。 */
  const { s } = achieveEnv();
  const grid = openGrid(s, '年度目标达成汇总底单');
  fireButton(s, grid, '新增');
  const body = s.__modal.body;
  assert.ok(/<input id="gn_group"[^>]*list="dl_group"/.test(body),
    'KPI分组该是可输入的下拉，不是锁死的 select：' + body.slice(0, 500));
  const dl = body.slice(body.indexOf('<datalist id="dl_group">'));
  assert.ok(dl.indexOf('value="获得批件"') >= 0, '现有分组该在选项里：' + dl.slice(0, 200));
});

test('在年度目标里打一个全新的名字，照样提交得出去', async () => {
  const { env, s } = achieveEnv();
  const grid = openGrid(s, '年度目标达成汇总底单');
  fireButton(s, grid, '新增');
  s.__elements.gn_goal = { value: '启动中试(制剂)' };
  s.__elements.gn_big = { value: '制剂' };
  s.__elements.gn_group = { value: '启动中试' };      // 选项里没有的新分组
  fireButton(s, s.__modal.body, '新增');
  await tick();
  const call = env.calls.filter((c) => String(c.url).indexOf('/api/rows') === 0)[0];
  assert.ok(call, '没发出新增请求：' + JSON.stringify(env.calls.map((c) => c.url)));
  assert.strictEqual(call.body.dataset, 'achieve');
  assert.strictEqual(call.body.payload.goal, '启动中试(制剂)', '选项里没有的名字也得送上去');
  assert.strictEqual(call.body.payload.group, '启动中试', '新分组同样要送上去');
  assert.strictEqual(call.body.payload.planN, undefined, '计划数是现算的，不该出现在 payload 里');
});


/* ---- 责任人 / 责任部门：多值列用勾选面板 ---- */

const SIX = '胡和平、吴明蓉、管静、严建军、任永春、张文娟';

function multiEnv() {
  const data = clone(BASE);
  data.bootstrap.flags.edit = true;
  data.rowKeys = { issues: ['#0', '#1'] };
  data.rowVersions = { issues: [1, 1] };
  data.editableFields = { issues: ['resp', 'respDept', 'desc'] };
  data.fieldRules = { desc: { kind: 'text', max: 2000 } };
  const env = makeEnv(data);
  const s = withGrid(env, {
    IMPMAP: { '问题闭环底单': { key: 'issues', m: {
      '问题描述': 'desc', '责任部门': 'respDept', '责任人': 'resp' } } },
    D: {
      issues: [
        { desc: '甲', respDept: '化学研究一室', resp: SIX },
        { desc: '乙', respDept: '立项管理部、北美事业部', resp: '徐彬' },
      ],
    },
  });
  /* 人员名册里只有前两个人；管静、严建军、任永春、张文娟这四个是跨部门的，
     名册里没有——实测 31 个在用的名字里有 21 个是这种。 */
  s.optsFor = (token) => (token === 'OWNER'
    ? ['', '胡和平', '吴明蓉', '徐彬', '牛坡']
    : ['', '化学研究一室', '化学研究二室']);
  return { env, s };
}

/* 展开某一行某一列的勾选面板，返回这一页的 HTML。 */
function openPanel(s, label) {
  let html = openGrid(s, '问题闭环底单');
  const cell = html.slice(html.indexOf('data-gk="' + label + '"'));
  const hit = /fire\('(r\d+)'\)/.exec(cell);
  assert.ok(hit, label + ' 那一格没有可点的按钮：' + cell.slice(0, 300));
  s.fire(hit[1]);
  return s.pgData();
}

/* 面板里每一项的回调 id：按「id 紧跟着哪个名字」配对。
   往前切一段再找第一个 fire() 会切到上一项头上，点错人。 */
function panelPicks(html) {
  const map = {};
  const re = /fire\('(r\d+)'\)"><span>([^<]+)<\/span>/g;
  let m;
  while ((m = re.exec(html))) map[m[2]] = m[1];
  return map;
}

test('责任人是勾选面板，不是单选下拉', () => {
  /* 实测 76 行里 42 行的责任人含顿号，最多一行 6 个人。单选下拉一动就把多人打平成一个。 */
  const s = multiEnv().s;
  const html = openGrid(s, '问题闭环底单');
  const cell = html.slice(html.indexOf('data-gk="resp"') - 200, html.indexOf('data-gk="resp"') + 300);
  assert.ok(cell.indexOf('class="msel') >= 0, '该是多选控件：' + cell);
  assert.strictEqual(cell.indexOf('<select'), -1, '不该还是单选下拉：' + cell);
  assert.ok(html.indexOf(SIX) >= 0, '按钮上该把六个人都显示出来');
});

test('选项是「名册 ∪ 底单里已经出现过的」，名册外的名字也选得回来', () => {
  const s = multiEnv().s;
  const html = openPanel(s, 'resp');
  const pop = html.slice(html.indexOf('<div class="mpop">'));
  ['胡和平', '吴明蓉', '徐彬', '牛坡'].forEach((n) => {
    assert.ok(pop.indexOf('<span>' + n + '</span>') >= 0, '名册里的 ' + n + ' 该在');
  });
  ['管静', '严建军', '任永春', '张文娟'].forEach((n) => {
    assert.ok(pop.indexOf('<span>' + n + '</span>') >= 0, '名册里没有但底单在用的 ' + n + ' 也该在');
  });
});

test('取消一个人，其余五个还在', () => {
  const s = multiEnv().s;
  const picks = panelPicks(openPanel(s, 'resp'));
  assert.ok(picks['管静'], '没找到「管静」那一项：' + Object.keys(picks).join(','));
  s.fire(picks['管静']);
  const cell = s.pgData().slice(s.pgData().indexOf('data-gk="resp"'));
  assert.ok(cell.indexOf('胡和平、吴明蓉、严建军、任永春、张文娟') >= 0,
    '去掉管静之后其余五个该原样留着：' + cell.slice(0, 300));
});

test('同一个名字勾两次只存一次', () => {
  const s = multiEnv().s;
  const pick = (name) => {
    const picks = panelPicks(s.pgData());
    assert.ok(picks[name], '面板里没有 ' + name);
    s.fire(picks[name]);
  };
  openPanel(s, 'resp');
  pick('牛坡');                       // 勾上：加到末尾
  const after = s.pgData().slice(s.pgData().indexOf('data-gk="resp"'));
  assert.ok(after.indexOf(SIX + '、牛坡') >= 0, '先加到末尾：' + after.slice(0, 260));
  pick('牛坡');                       // 再点一次 = 取消，而不是加第二遍
  const cell = s.pgData().slice(s.pgData().indexOf('data-gk="resp"'));
  assert.ok(cell.indexOf(SIX) >= 0, '其余六个原样：' + cell.slice(0, 260));
  assert.strictEqual(cell.indexOf('、牛坡'), -1, '取消后值里不该还有牛坡：' + cell.slice(0, 260));
});

test('责任部门同样是勾选面板', () => {
  const s = multiEnv().s;
  const html = openGrid(s, '问题闭环底单');
  const cell = html.slice(html.indexOf('data-gk="respDept"') - 200,
                          html.indexOf('data-gk="respDept"') + 200);
  assert.ok(cell.indexOf('class="msel') >= 0, cell);
  assert.ok(html.indexOf('立项管理部、北美事业部') >= 0, '多值原样显示');
});


test('表头不跟着正文换行', () => {
  /* 正文要换行（描述两千字），表头不能——「问题描述」断成「问题描 / 述」之后，
     和同一页别的表头一比就是两个样子，弹窗里列更窄断得更难看。 */
  const css = fs.readFileSync(path.join(__dirname, '..', 'static', 'bridge-ui.js'), 'utf8');
  css.split('{white-space:normal').slice(0, -1).forEach((part) => {
    const sel = part.slice(part.lastIndexOf("'") + 1);
    assert.strictEqual(sel.indexOf('th.iw-'), -1, '换行规则不该带上表头：' + sel);
  });
});


test('提示行与分页条带归属标记，弹窗里排序才删得掉旧的', () => {
  /* tbl() 吐的是「表 + 分页 + 提示」三块，只有第一块在 .tw 里面。弹窗里点表头排序
     会就地重建这张表——换掉 .tw 的同时又追加一份分页与提示，而旧的那份还在。
     点一次排序多一行「单击行看详情」，点七次就是七行。 */
  const env = makeEnv(clone(BASE));
  env.sandbox.esc = (text) => String(text);
  env.sandbox.canEdit = () => true;
  env.sandbox.reg = () => 'r1';
  env.sandbox.clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  env.sandbox.TBLREG = {};
  env.sandbox.SORT = {};
  env.sandbox.PAGE = {};
  vm.runInContext(boardFn('pager'), env.context);
  vm.runInContext(boardFn('tbl'), env.context);

  const html = env.sandbox.tbl('drill_7', [{ k: 'k', t: '列' }],
    [{ k: 'a' }, { k: 'b' }, { k: 'c' }], { pageSize: 2, onRow: () => {} });
  assert.strictEqual(html.split('data-tbl-aux="drill_7"').length - 1, 2,
    '分页条和提示行各要一个标记：' + html.slice(-300));
  assert.ok(html.indexOf('单击行看详情') >= 0, '提示行本身还得在');
});

test('弹窗里排序先按标记清掉旧的分页与提示，再换表', () => {
  const src = BOARD_HTML.slice(BOARD_HTML.indexOf("box.closest('#modal')"));
  const body = src.slice(0, 900);
  const cut = body.indexOf('data-tbl-aux');
  const swap = body.indexOf('box.outerHTML');
  assert.ok(cut > 0, '该按 data-tbl-aux 找旧的那两块：' + body.slice(0, 200));
  assert.ok(swap > 0, '没找到换表那一句');
  assert.ok(cut < swap, '得先删旧的再换表，反了就等于没删');
});


/* ---- 中文选项按拼音排，不按字符编码 ---- */

const ZH_NAMES = ['高岚', '严建军', '黄丽莎', '安丽', '龙成全', '蔡刚', '黎霖', '鲜丽', '张锋'];

test('人名按拼音排，不是按字符编码', () => {
  /* 默认的 Array.sort() 是按码点排的，对读的人等于乱序——
     责任人那个面板里有 148 个名字，码点序下找一个人只能一行行扫。 */
  const box = boardBox(['zhSort'], '');
  const zhSort = vm.runInContext('zhSort', box);
  const got = Array.from(zhSort(ZH_NAMES)).join(' ');
  assert.strictEqual(got, '安丽 蔡刚 高岚 黄丽莎 黎霖 龙成全 鲜丽 严建军 张锋', got);
  assert.notStrictEqual(got, ZH_NAMES.slice().sort().join(' '), '不能还是码点序');
});

test('排序拿不到规则时原样返回，不把列表弄丢', () => {
  const box = boardBox(['zhSort'], '');
  const zhSort = vm.runInContext('zhSort', box);
  assert.strictEqual(Array.from(zhSort([])).length, 0);
  assert.strictEqual(Array.from(zhSort(null)).length, 0, 'null 也得回一个空数组');
});

test('责任人多选面板的选项按拼音排', () => {
  const s = multiEnv().s;
  const picks = panelPicks(openPanel(s, 'resp'));
  const shown = Object.keys(picks);
  const sorted = shown.slice().sort((a, b) => a.localeCompare(b, 'zh-Hans-CN'));
  assert.deepStrictEqual(shown, sorted, '面板里的顺序该就是拼音序：' + shown.join(' '));
});

test('人名列表一律走 zhSort，弹窗里的也不例外', () => {
  /* 拼音排序那轮只改了筛选框和多选面板，项目详情弹窗和科室下钻弹窗都漏了——
     同一份数据有三个出口（页面列表、下钻弹窗、详情弹窗），各由不同函数渲染，
     只改一处另两处会静默留在旧状态。这条扫全文，新加的人名列表漏排也会红。 */
  const bad = [];
  BOARD_HTML.split("join('、')").slice(0, -1).forEach((part) => {
    const near = part.slice(-140);
    const isPeople = ['.tech', '.qa', '.pharm', '.people'].some((k) => near.indexOf(k) >= 0);
    if (isPeople && near.indexOf('zhSort') < 0) bad.push(near.slice(-90));
  });
  assert.strictEqual(bad.join(' ｜ '), '', '这些人名列表没排序： ' + bad.join(' ｜ '));
});

test('科室下拉不按拼音排，保持一室→二室→…的业务顺序', () => {
  /* sortDepts 有意把它排成化学研究一室 → 二室 → … → 药理室。
     按拼音排会打乱它：化学研究一室/二室/三室 的拼音首字母全是 h。 */
  const src = BOARD_HTML.slice(BOARD_HTML.indexOf('function optsFor'));
  const line = src.slice(0, 600).split(NEWLINE).filter((l) => l.indexOf("'DEPT'") >= 0)[0];
  assert.ok(line, '没找到 DEPT 那一行');
  assert.strictEqual(line.indexOf('zhSort'), -1, '科室这一行不该动：' + line.trim());
  assert.strictEqual(line.indexOf('.sort('), -1, '它本来也没排序，走 D.depts 的既有顺序');
});


/* ---- 从项目详情进来的新增框要有回去的路 ---- */

test('项目详情里的新增框有「返回项目详情」，点它不提交', async () => {
  /* 弹窗只有一个 #modal，新增框把项目详情整个盖掉了。填完点新增会自动回去，
     但中途改主意关掉就回不去——得重新找到那个项目再点开。 */
  const { env, s } = popupEnv();
  const modal = openAdd(s, 'nodes', 'IF145');
  assert.ok(modal.body.indexOf('返回项目详情') >= 0, '该有返回按钮：' + modal.body.slice(-400));

  s.__reopened.length = 0;
  fireButton(s, modal.body, '返回项目详情');
  await tick();
  assert.deepStrictEqual(Array.from(s.__reopened), ['IF145'], '该重开这个项目的详情');
  assert.strictEqual(env.calls.filter((c) => String(c.url).indexOf('/api/rows') === 0).length, 0,
    '返回不该提交任何东西');
});

test('四个入口的新增框都有返回按钮', () => {
  const { s } = popupEnv();
  ['nodes', 'goals', 'issues'].forEach((name) => {
    const modal = openAdd(s, name, 'IF145');
    assert.ok(modal.body.indexOf('返回项目详情') >= 0, name + ' 的新增框该有返回按钮');
  });
});

test('数据中心网格里的新增框没有返回按钮', () => {
  /* 那儿本来就没有要返回的地方，多一个按钮只会让人以为点了会去哪儿。 */
  const { s } = achieveEnv();
  const grid = openGrid(s, '年度目标达成汇总底单');
  fireButton(s, grid, '新增');
  assert.strictEqual(s.__modal.body.indexOf('返回项目详情'), -1, s.__modal.body.slice(-300));
});


/* ---- 从项目详情点进去的编辑框也要有回去的路 ---- */

function backEnv() {
  const env = makeEnv(clone(BASE));
  const s = env.sandbox;
  const bd = { children: [], appendChild(n) { this.children.push(n); } };
  s.document.querySelector = (sel) => (sel === '#modal .bd' ? bd : null);
  s.__opened = [];
  s.modal = (title) => { s.__opened.push(title); };
  s.__reopened = [];
  s.projModal = (code) => { s.__reopened.push(code); s.modal('项目详情 · ' + code); };
  s.editGoal = () => { s.modal('编辑年度目标进度'); };
  s.editDev = () => { s.modal('编辑纠偏措施 · WT2206'); };
  s.__PMB__.init.addBackToProject();
  return { env, s, bd };
}

test('从项目详情点编辑，编辑框上挂「返回项目详情」，点它回到那个项目', () => {
  /* 弹窗只有一个 #modal，编辑框把项目详情整个盖掉了，关掉就得重新找那个项目。 */
  const { s, bd } = backEnv();
  s.projModal('WT2206');
  s.editGoal({});
  const btn = bd.children[bd.children.length - 1];
  assert.ok(btn && String(btn.textContent).indexOf('返回项目详情') >= 0,
    '该挂上返回按钮，实际挂了 ' + bd.children.length + ' 个');
  s.__reopened.length = 0;
  btn.onclick();
  assert.deepStrictEqual(Array.from(s.__reopened), ['WT2206'], '该回到这个项目');
});

test('纠偏措施那条路同样有', () => {
  const { s, bd } = backEnv();
  s.projModal('LA114');
  s.editDev('LA114');
  const btn = bd.children[bd.children.length - 1];
  assert.ok(btn && String(btn.textContent).indexOf('返回项目详情') >= 0);
  btn.onclick();
  assert.ok(Array.from(s.__reopened).indexOf('LA114') >= 0);
});

test('不是从项目详情点进去的，就不挂返回按钮', () => {
  /* 年度目标也能从下钻弹窗里点开。那时候「返回项目详情」会把人带到一个他没进过的项目。 */
  const { s, bd } = backEnv();
  s.modal('已完成的年度目标');        // 先开一个下钻弹窗
  s.editGoal({});
  assert.strictEqual(bd.children.length, 0, '不该挂按钮：' + bd.children.length);
});

test('从项目详情回来之后再点别处的编辑，也不挂', () => {
  const { s, bd } = backEnv();
  s.projModal('WT2206');
  s.editGoal({});                     // 这次该挂
  assert.strictEqual(bd.children.length, 1);
  s.modal('已完成的年度目标');        // 换成下钻弹窗
  s.editGoal({});                     // 这次不该挂
  assert.strictEqual(bd.children.length, 1, '记的是「上一个打开的弹窗是不是项目详情」');
});

/* ---- 月报使用独立的报告月份，下载仍经过真实权限包装 ---- */
function monthlyReportEnv(options) {
  const opts = options || {};
  const data = clone(BASE);
  data.defaultMonth = '2026-08';
  data.rowKeys = {};
  data.rowVersions = {};
  data.bootstrap.flags.viewAll = opts.viewAll !== false;
  data.bootstrap.flags.exportMonthly = opts.exportMonthly !== false;
  const env = makeEnv(data), s = env.sandbox;
  s.__clock = opts.now || '2026-10-21T02:00:00Z';
  s.Date = class extends Date {
    constructor(...args) { super(...(args.length ? args : [s.__clock])); }
    static now() { return new Date(s.__clock).getTime(); }
  };
  ['esc', 'num', 'fmt', 'pc', 'ym', 'addMonth', 'q', 'toCSV', 'monthlyData',
   'reportHTML', 'previewReport', 'exportReportDoc', 'exportMonthlyCsv'].forEach((name) => {
    vm.runInContext(boardFn(name), env.context);
  });
  s.S = { role: '所长', asOf: '2026-08', person: '', dept: '', f: {} };
  s.D = { meta: { yearBudget: 1000, spendAll: 200, namedBudget: 800, otherBudget: 200 },
    projects: [], goals: opts.goals || [
      { code: 'PREV', name: '九月计划', goal: '批件', inKpi: '是', planLast: '2026-09-30', fin: '' },
      { code: 'NOW', name: '十月完成', goal: '申报', inKpi: '是', planLast: '2026-10-20', fin: '2026-10-19' },
      { code: 'NEXT', name: '十一月计划', goal: '验证', inKpi: '是', planLast: '2026-11-01', fin: '' },
    ], issues: [], risks: [] };
  s.visGoals = () => s.D.goals;
  s.visIssues = () => s.D.issues;
  s.visRisks = () => s.D.risks;
  s.visCodes = () => ({ PREV: true, NOW: true, NEXT: true });
  s.getDirectives = () => [];
  s.portfolio = () => ({ planN: 3, finN: 1, onN: 1, sc: 1, pw: 3, P: s.D.projects });
  s.achieveNow = () => [];
  s.done = (g) => !!g.fin;
  s.asOfEnd = () => new s.Date(2026, 7, 31);
  s.dueBy = () => false;
  s.__downloads = [];
  s.dl = (name, text, mime) => s.__downloads.push({ name, text, mime });
  s.modal = (title, body) => { s.__modal = { title, body }; };
  s.__elements.btnExp = { onclick: s.previewReport };
  withBoard(env);
  s.__logs = [];
  s.log = (act, det) => s.__logs.push({ act, det });
  return { env, s };
}

test('月报：页头实际入口默认北京时间当月，不再跟随财务八月', () => {
  const { s } = monthlyReportEnv();
  s.__elements.btnExp.onclick();
  assert.ok(s.__modal.title.includes('2026-10'), s.__modal.title);
  assert.ok(s.__modal.body.includes('2026-09') && s.__modal.body.includes('2026-11'));
  assert.ok(s.__modal.body.includes('id="reportMonth"'));
});

test('月报：历史月份、跨年、空月份和再次打开', () => {
  const { s } = monthlyReportEnv();
  s.previewReport();
  s.reportMonthPick('2026-01');
  assert.ok(s.__modal.title.includes('2026-01'));
  assert.ok(s.__modal.body.includes('2025-12') && s.__modal.body.includes('2026-02'));
  assert.ok(s.__modal.body.includes('本月实际完成 <b>0</b> 项'));
  s.reportMonthPick('2026-09');
  assert.ok(s.__modal.title.includes('2026-09'));
  s.previewReport();
  assert.ok(s.__modal.title.includes('2026-10'));
});

test('月报：北京时间跨月默认值，已打开的预览与导出不随时钟跳月', () => {
  const { s } = monthlyReportEnv({ now: '2026-09-30T16:30:00Z' });
  s.previewReport();
  assert.ok(s.__modal.title.includes('2026-10'));
  s.__clock = '2026-10-31T16:30:00Z';
  s.exportReportDoc();
  s.exportMonthlyCsv();
  assert.ok(s.__downloads.every((d) => d.name.includes('2026-10')));
  s.previewReport();
  assert.ok(s.__modal.title.includes('2026-11'));
});

test('月报：预览、Word、CSV、归档与日志同月，不改财务口径', () => {
  const { s, env } = monthlyReportEnv();
  const original = JSON.stringify({ S: s.S, D: s.D });
  s.previewReport();
  s.reportMonthPick('2026-09');
  s.exportReportDoc();
  s.exportMonthlyCsv();
  assert.deepStrictEqual(s.__downloads.map((d) => d.name),
    ['月度工作报告_2026-09.doc', '月度报告数据明细_2026-09.csv']);
  [s.__modal.body, ...s.__downloads.map((d) => d.text)].forEach((text) => {
    assert.ok(text.includes('2026-08'), '须标出实际财务截止月');
    assert.ok(text.includes('非历史快照'));
    assert.ok(text.includes('2026-09'));
    assert.ok(!text.includes('十一月计划'), '报告窗口外的目标不可混进月度分组');
  });
  const archived = env.calls.filter((c) => c.url === '/api/files');
  assert.deepStrictEqual(archived.map((c) => c.body.content), s.__downloads.map((d) => d.text));
  assert.deepStrictEqual(s.__logs.map((x) => x.det), ['2026-09', '2026-09']);
  assert.strictEqual(JSON.stringify({ S: s.S, D: s.D }), original);
  assert.strictEqual(env.calls.filter((c) => ['/api/user-state', '/api/edits'].includes(c.url)).length, 0);
});

test('月报：报告月末到期，前一天与次月首日不被财务月影响', () => {
  const goals = [
    { code: 'A', name: '月末', planLast: '2026-10-31' },
    { code: 'B', name: '前一天', planLast: '2026-10-30' },
    { code: 'C', name: '次月首日', planLast: '2026-11-01' },
    { code: 'D', name: '九月遗留', planLast: '2026-09-30' },
  ].map((g) => Object.assign({ goal: '批件', inKpi: '是', fin: '' }, g));
  const { s } = monthlyReportEnv({ goals });
  s.previewReport();
  s.exportReportDoc(); s.exportMonthlyCsv();
  const doc = s.__downloads[0].text, csv = s.__downloads[1].text;
  assert.ok(doc.includes('滞后（计划 2026-09-30'));
  assert.ok(doc.includes('进行中（计划 2026-11-01'));
  assert.ok(csv.includes('2026-09-30,,滞后'));
  assert.ok(csv.includes('2026-11-01,,进行中'));
  const all = s.monthlyData('2026-10');
  all.duePrev = goals;
  const statuses = s.reportHTML(all).body;
  assert.ok(statuses.includes('滞后（计划 2026-10-31'));
  assert.ok(statuses.includes('滞后（计划 2026-10-30'));
  assert.ok(statuses.includes('进行中（计划 2026-11-01'));
  const month = s.__PMB__.init.initMonthlyReport;
  assert.strictEqual(typeof month, 'function', '初始化函数应由显式顺序安装');
});

test('月报：导出沿用月报权限，不把编辑权限当导出权限', () => {
  const { s, env } = monthlyReportEnv({ exportMonthly: false });
  s.previewReport(); s.exportReportDoc(); s.exportMonthlyCsv();
  assert.strictEqual(s.__downloads.length, 0);
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/files').length, 0);
});

test('月报：按当前授权记录生成历史月份，补录后可以重新计算', () => {
  const { s } = monthlyReportEnv({ viewAll: false });
  s.D.goals.push({ code: 'HIDDEN', name: '范围外项目', goal: '隐私', inKpi: '是',
    planLast: '2026-09-30', fin: '2026-09-20' });
  s.visGoals = () => s.D.goals.filter((g) => g.code !== 'HIDDEN');
  s.previewReport(); s.reportMonthPick('2026-09');
  assert.ok(!s.__modal.body.includes('范围外项目'));
  assert.ok(s.__modal.body.includes('本月实际完成 <b>0</b> 项'));
  s.D.goals[0].fin = '2026-09-30';
  s.reportMonthPick('2026-09');
  assert.ok(s.__modal.body.includes('本月实际完成 <b>1</b> 项'));
  s.exportMonthlyCsv();
  assert.ok(!s.__downloads[0].text.includes('范围外项目'));
});

test('责任人面板：展开关闭不制造改动，多人保存仍带正确主键和版本', () => {
  const { s, env } = multiEnv();
  const original = JSON.stringify(s.D.issues);
  const html = openPanel(s, 'resp');
  const cellPart = html.slice(html.indexOf('data-gk="resp"'));
  s.fire(/fire\('(r\d+)'\)/.exec(cellPart)[1]);
  assert.strictEqual(JSON.stringify(s.D.issues), original);
  assert.ok(s.pgData().includes('改动会先攒着'));
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 0);
  const picks = panelPicks(openPanel(s, 'resp'));
  s.fire(picks['管静']);
  saveNow(s);
  const changes = env.calls.filter((c) => c.url === '/api/edits')[0].body.changes;
  assert.deepStrictEqual(changes, [{
    dataset: 'issues', rowKey: '#0', version: 1,
    patch: { resp: '胡和平、吴明蓉、严建军、任永春、张文娟' },
  }]);
});

test('责任人面板：放弃恢复原多人值，名册外人名仍能重选', () => {
  const { s, env } = multiEnv();
  const picks = panelPicks(openPanel(s, 'resp'));
  s.fire(picks['管静']);
  fireButton(s, s.pgData(), '放弃修改');
  assert.ok(s.pgData().includes(SIX));
  const restored = panelPicks(s.pgData());
  assert.ok(restored['管静']);
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 0);
});

test('责任人面板：点外部立即收起，保留选择，原按钮一次点击即可重新展开', () => {
  const { s, env } = multiEnv();
  const picks = panelPicks(openPanel(s, 'resp'));
  s.fire(picks['牛坡']);
  const html = s.pgData();
  const buttonId = /fire\('(r\d+)'\)/.exec(html.slice(html.indexOf('data-gk="resp"')))[1];
  const host = makeNode('span');
  host.className = 'msel open';
  s.document.querySelector = (selector) => selector === '#gridBox .msel.open' ? host : null;
  let renders = 0;
  s.render = () => { renders += 1; };
  s.__fireWith('click', { target: { closest: () => null } });
  assert.ok(!s.pgData().includes('<div class="mpop">'), '点击外部后面板仍展开');
  assert.ok(!host.classList.contains('open'), '可见弹层的 open 类没有移除');
  assert.strictEqual(renders, 0, '收起不应重绘，避免丢掉外部输入框焦点');
  assert.ok(s.pgData().includes(SIX + '、牛坡'));
  assert.ok(s.pgData().includes('1 处改动未保存'));
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 0);
  s.fire(buttonId);
  assert.ok(s.pgData().includes('<div class="mpop">'), '收起后第一次点原按钮没有重新展开');
});

test('网格多选面板：点内部可连续选择，责任部门也支持点外部收起', () => {
  const { s, env } = multiEnv();
  openPanel(s, 'respDept');
  s.__fireWith('click', { target: {
    closest: (selector) => selector === '#gridBox .msel' ? {} : null,
  } });
  assert.ok(s.pgData().includes('<div class="mpop">'), '点内部不应收起');
  s.__fireWith('click', { target: { closest: () => null } });
  assert.ok(!s.pgData().includes('<div class="mpop">'), '责任部门点外部未收起');
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/edits').length, 0);
});


test('IT总览：沿用it页面授权，子视图可恢复，旧状态仍进工程', () => {
  const {s} = itGridEnv([{id:'IT1', projectName:'示例', currentStage:'系统测试', progressPct:50}]);
  s.__elements.wrap = {innerHTML:''}; s.__elements.pgTitle = {textContent:''}; s.save=()=>{};
  s.S.page='it'; s.S.f.itView='overview'; s.render();
  assert.ok(s.__elements.wrap.innerHTML.includes('IT 进度 · 在建项目总览'));
  assert.strictEqual(s.__elements.pgTitle.textContent,'IT项目总览');
  s.S.f.itView='unknown'; s.render();
  assert.ok(s.__elements.wrap.innerHTML.includes('it-engineering'));
  assert.strictEqual(s.S.f.itView,'engineering');
});
test('IT阶段与状态：历史值带标准含义，缺失状态显示正常但不制造草稿', () => {
  const {env,s}=itGridEnv([{id:'IT1',projectName:'项目',currentStage:'供应商进场，项目实施'}]);
  const html=openGrid(s,'IT工程底单');
  assert.ok(html.includes('开发与实施（历史值：供应商进场，项目实施）'));
  assert.ok(html.includes('<option selected>正常</option>'));
  s.document.activeElement=cell('it_projects','IT1','projectStatus','正常');
  let blocked=false;
  s.__fireWith('beforeunload',{preventDefault(){blocked=true;}});
  assert.strictEqual(blocked,false,'只聚焦正常状态不能凭空产生修改');
  assert.strictEqual(env.calls.filter(c=>c.url==='/api/edits').length,0);
});
test('未失焦的网格输入离开时也先确认，取消后草稿保留', () => {
  const env=deptEnv(), s=withGrid(env,{D:{depts:DEPT_ROWS()}});
  openGrid(s,'科室编制底单');
  s.document.activeElement=cell('depts','d-一室','n','25');
  let asked=false; s.confirm=()=>{asked=true;return false;};
  s.__fireWith('click',{target:{closest:sel=>sel==='#nav .nv'?{}:null},stopPropagation(){},preventDefault(){}});
  assert.ok(asked); assert.ok(s.pgData().includes('1 处改动未保存'));
});

test('历史阶段含首尾空白：只聚焦不会改原文或产生草稿', () => {
  const original = ' 供应商进场，项目实施 ';
  const {s} = itGridEnv([{id:'IT1', projectName:'项目', currentStage:original}]);
  openGrid(s,'IT工程底单');
  s.document.activeElement = cell('it_projects','IT1','currentStage',original);
  let blocked = false;
  s.__fireWith('beforeunload', {preventDefault(){blocked=true;}});
  assert.strictEqual(blocked,false);
});


function financeEditEnv() {
  const impmap = clone(PROJECT_IMPMAP);
  Object.assign(impmap['项目主数据底单'].m, {'年度预算':'yrB', '年度支出':'yrS', '项目累计支出':'totS'});
  const ctx = projectGridEnv({
    IMPMAP: impmap,
    spendSources: {'CR287/CA288': '2026-09'}, financeAsOf: '2026-09',
    editableFields: ['name', 'yrB', 'yrS', 'totS'],
    projects: [{code: 'CR287/CA288', name: '原项目', yrB: 300, yrS: 0, totS: 50}],
    editProject: (code) => {
      vm.runInContext('(' + boardFn('editProject') + ')(' + JSON.stringify(code) + ')', ctx.env.context);
    },
  });
  ctx.s.PROJ_FIELDS = [
    {k:'name', t:'项目名称'}, {k:'yrB', t:'年度预算', ty:'number'},
    {k:'yrS', t:'年度支出', ty:'number'}, {k:'totS', t:'项目累计支出', ty:'number'},
  ];
  ctx.s.projOf = (code) => ctx.s.D.projects.find(row => row.code === code);
  ctx.s.isBlank = (v) => v == null;
  ['name','yrB','yrS','totS'].forEach(k => {
    fakeInput(ctx.env, 'ep_' + k).value = ctx.s.D.projects[0][k];
  });
  return ctx;
}

test('基数为0也锁定弹窗支出，代码不可改，取消不发请求', () => {
  const ctx = financeEditEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '编辑');
  const html = ctx.modals[0].html;
  assert.ok(html.includes('id="gEditGo"'));
  assert.ok(!html.includes('ep_code'));
  assert.ok(ctx.s.__elements.ep_yrS.readOnly);
  assert.ok(!ctx.s.pgData().includes('data-gk="yrS"'), '网格支出也只读');
  assert.ok(ctx.s.__elements.ep_totS.title.includes('2026-09'));
  assert.ok(!ctx.s.__elements.ep_yrB.readOnly);
  fireButton(ctx.s, html, '取消');
  assert.strictEqual(ctx.env.calls.filter(c => c.url === '/api/edits').length, 0);
});

test('底单项目弹窗按打开时的版本提交预算，成功更新当前底单', async () => {
  const ctx = financeEditEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '编辑');
  ctx.s.__elements.ep_yrB.value = '400';
  const nativeFetch = ctx.s.fetch;
  ctx.s.fetch = (url, options) => {
    if (url !== '/api/edits') return nativeFetch(url, options);
    nativeFetch(url, options);
    return Promise.resolve({ok:true, json:() => Promise.resolve({payload:{
      data:{projects:[{code:'CR287/CA288', name:'原项目', yrB:400, yrS:0, totS:50}], monthly:[]},
      rowKeys:{projects:['CR287/CA288']}, rowVersions:{projects:[2]},
      spendSources:{'CR287/CA288':'2026-09'}, financeAsOf:'2026-09',
    }})});
  };
  fireButton(ctx.s, ctx.modals[0].html, '保存');
  await tick();
  assert.deepStrictEqual(ctx.env.calls.find(c => c.url === '/api/edits').body, {
    changes:[{dataset:'projects',rowKey:'CR287/CA288',version:1,patch:{yrB:400}}],with_payload:true,
  });
  assert.strictEqual(ctx.s.D.projects[0].yrB,400);
  assert.ok(ctx.s.pgData().includes('value="400"'));
  assert.strictEqual(ctx.s.__PMB__.ROW_VERSIONS.projects[0],2);
});

[409,503].forEach(status => test('项目弹窗HTTP ' + status + '保留填写内容及版本，不自动刷新', async () => {
  const ctx = financeEditEnv();
  fireButton(ctx.s, openProjectGrid(ctx.s), '编辑');
  ctx.s.__elements.ep_yrB.value = '444';
  let count = 0;
  ctx.s.closeModal = () => { throw new Error('失败不能关闭弹窗'); };
  ctx.s.fetch = () => {count++; return Promise.resolve({ok:false,status,
    json:() => Promise.resolve({detail:'这一行已被其他人修改'})});};
  fakeInput(ctx.env, 'gEditGo');
  fireButton(ctx.s, ctx.modals[0].html, '保存');
  await tick();
  ctx.s.__runTimers();
  assert.strictEqual(count,1);
  assert.strictEqual(ctx.s.__elements.ep_yrB.value,'444');
  assert.strictEqual(ctx.s.__elements.gEditGo.disabled,false);
  assert.strictEqual(ctx.reloaded.length,0);
  assert.strictEqual(ctx.s.D.projects[0].yrB,300);
}));

test('月度导入明确基数截止月与下月，当月投入采用合并', () => {
  const {s} = importEnv();
  s.__PMB__.B.financeAsOf = '2026-09';
  const modal = openImport(s, '月度累计支出底单');
  assert.ok(modal.body.includes('2026-09') && modal.body.includes('2026-10'));
  assert.ok(modal.body.includes('本月投入') && modal.body.includes('>合并导入</button>'));
});


test('新增项目代码可以填写新值，不受已有代码选项限制', () => {
  const ctx = projectGridEnv();
  ctx.s.optsFor = token => token === 'CODE' ? ['', 'CR287/CA288'] : null;
  fireButton(ctx.s, openProjectGrid(ctx.s), '+ 新增项目');
  assert.ok(ctx.modals[0].html.includes('<input id="gn_code"'));
  assert.ok(!ctx.modals[0].html.includes('<select id="gn_code"'));
});


['编辑', '删除'].forEach(action => test('同一项目已有pending时阻止' + action + '并保留草稿', async () => {
  const edited = [], notices = [];
  const ctx = projectGridEnv({editProject: code => edited.push(code), toast: message => notices.push(message)});
  const grid = openProjectGrid(ctx.s);
  onGridChange(ctx.s, cell('projects', 'CR287/CA288', 'name', '本行未保存名称'));
  fireButton(ctx.s, grid, action);
  await tick();
  assert.deepStrictEqual(edited, []);
  assert.strictEqual(ctx.env.calls.filter(c => String(c.url).includes('/api/projects/impact')).length, 0);
  assert.ok(ctx.s.pgData().includes('value="本行未保存名称"'));
  assert.ok(notices.some(m => m.includes('先保存')));
}));


test('项目负责人在网格使用勾选面板，增选一人保留原人并带主键版本', () => {
  const ctx=projectGridEnv({projects:[{code:'P1',owner:'张三、名册外甲',name:'项目'}]});
  ctx.s.optsFor = tok => tok==='OWNER' ? ['','张三','李四'] : null;
  let html=openProjectGrid(ctx.s);
  const part=html.slice(html.indexOf('data-gk="owner"'));
  assert.ok(part.includes('class="msbtn"'), '负责人不能仍为单选下拉');
  ctx.s.fire(/fire\('([^']+)'\)/.exec(part)[1]);
  const picks=panelPicks(ctx.s.pgData());
  assert.ok(picks['名册外甲'] && picks['李四']);
  ctx.s.fire(picks['李四']);
  saveNow(ctx.s);
  assert.deepStrictEqual(ctx.env.calls.find(c=>c.url==='/api/edits').body.changes,
    [{dataset:'projects',rowKey:'P1',version:1,patch:{owner:'张三、名册外甲、李四'}}]);
});

test('项目负责人编辑及新增表单均为多选，并保留名册外已选人', () => {
  const ctx=projectGridEnv();
  const html=ctx.s.fieldInput('ep_owner',{k:'owner',o:['OWNER']},'张三、名册外甲');
  assert.ok(html.includes('type="hidden"'));
  assert.ok(html.includes('type="checkbox"') && html.includes('名册外甲'));
  fireButton(ctx.s,openProjectGrid(ctx.s),'+ 新增项目');
  assert.ok(ctx.modals[0].html.includes('type="checkbox"'));
  assert.ok(!ctx.modals[0].html.includes('<select id="gn_owner"'));
});


test('人效比筛选后的明细保留原行键与读取版本', () => {
  const env = makeEnv({bootstrap:{scope:'own',flags:{edit:true}},
    rowKeys:{staff_efficiency_projects:['一室|B','二室|A']},
    rowVersions:{staff_efficiency_projects:[8,3]}});
  const w = env.sandbox;
  w.D = {staff_efficiency_projects:[{dept:'一室',stageCategory:'发补',sourceCode:'B'},
    {dept:'二室',stageCategory:'在研',sourceCode:'A'}]};
  w.S = {page:'staff',f:{}};
  const ratio = w.__PMB__.staffEfficiency;
  ratio.filter.dept = '二室';
  const rows = ratio.rows();
  assert.strictEqual(rows.length,1);
  assert.strictEqual(rows[0]._staffKey,'二室|A');
  assert.strictEqual(rows[0]._staffVersion,3);
  assert.strictEqual(w.D.staff_efficiency_projects.length,2);
});

test('人效比科室阶段定位不改变总表口径并支持清除', () => {
  const env = makeEnv({bootstrap:{scope:'dept',flags:{}}});
  const w = env.sandbox;
  w.D = {staff_efficiency_summary:[{dept:'一室',totalN:25}],staff_efficiency_projects:[]};
  w.S = {page:'staff',f:{}};
  let renders=0; w.render=()=>{renders++;};
  const ratio = w.__PMB__.staffEfficiency;
  ratio.locate('一室','发补');
  assert.strictEqual(ratio.filter.stage,'发补');
  assert.strictEqual(w.D.staff_efficiency_summary[0].totalN,25);
  ratio.locate('','');
  assert.strictEqual(ratio.filter.dept,'');
  assert.strictEqual(renders,2);
});


test('人效比负责人筛选共用服务端汇总，保留原始行键版本并与定位叠加', () => {
  const env = makeEnv({bootstrap:{scope:'all',flags:{}},
    rowKeys:{staff_efficiency_projects:['一室|A','二室|B','一室|C']},
    rowVersions:{staff_efficiency_projects:[8,3,6]}});
  const w=env.sandbox, ratio=w.__PMB__.staffEfficiency;
  w.D={staff_efficiency_projects:[{dept:'一室',sourceCode:'A',stageCategory:'在研'},
    {dept:'二室',sourceCode:'B',stageCategory:'在研'},{dept:'一室',sourceCode:'C',stageCategory:'发补'}],
    staff_efficiency_summary:[{dept:'一室',totalN:2}],staff_efficiency_owner_views:[
      {owner:'甲',rowKeys:['一室|A','一室|C'],summary:[{dept:'一室',totalN:2,ratio:9.8}]},
      {owner:'乙',rowKeys:['二室|B'],summary:[{dept:'二室',totalN:1,ratio:3.2}]}]};
  let renders=0;w.render=()=>renders++;
  ratio.selectOwner('甲');
  assert.strictEqual(ratio.rows().length,2);
  assert.strictEqual(ratio.rows()[1]._staffKey,'一室|C');
  assert.strictEqual(ratio.rows()[1]._staffVersion,6);
  assert.strictEqual(ratio.summary()[0].ratio,9.8);
  ratio.locate('一室','发补');
  assert.strictEqual(ratio.rows().length,1);
  assert.strictEqual(ratio.summary()[0].totalN,2,'定位不能缩小负责人总表');
  ratio.selectOwner('乙');
  assert.strictEqual(ratio.filter.dept,'');
  assert.strictEqual(ratio.filter.stage,'');
  assert.strictEqual(ratio.rows()[0]._staffKey,'二室|B');
  assert.strictEqual(ratio.summary()[0].ratio,3.2);
  ratio.selectOwner('无权姓名');
  assert.strictEqual(ratio.rows().length,0);
  assert.strictEqual(ratio.summary().length,0);
  ratio.selectOwner('');
  assert.strictEqual(ratio.rows().length,3);
  assert.strictEqual(ratio.summary()[0].totalN,2);
  assert.strictEqual(renders,5);
});
