/* bridge.js 的行为测试：用 vm 模拟浏览器环境，不依赖真实浏览器。
 * 运行：node tests/bridge.test.js（在 board 目录下）
 *
 * 重点是增量 diff —— 算错会让并发编辑互相覆盖，或让编辑静默丢失。
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const BRIDGE = fs.readFileSync(path.join(__dirname, '..', 'static', 'bridge.js'), 'utf8');

let passed = 0;
let failed = 0;

/* 先收集再串行跑，好让 AI 那几条 await 异步返回。 */
const TESTS = [];
function test(name, fn) { TESTS.push({ name, fn }); }

const tick = () => new Promise((resolve) => setImmediate(resolve));

function makeEnv(bridgeData, presetStorage, ai) {
  const calls = [];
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
  const sandbox = {
    console,
    JSON,
    Number,
    Object,
    localStorage: storage,
    __calls: calls,
    __elements: elements,
    __fire(event) { (listeners[event] || []).forEach((fn) => fn()); },
    fetch(url, options) {
      const body = options && options.body ? JSON.parse(options.body) : null;
      calls.push({ url, method: (options && options.method) || 'GET', body });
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
      addEventListener(event, fn) { (listeners[event] = listeners[event] || []).push(fn); },
      getElementById(id) { return elements[id] || null; },
      createElement() { return { style: {}, setAttribute() {} }; },
    },
  };
  sandbox.window = sandbox;
  sandbox.window.__BRIDGE__ = bridgeData;
  const context = vm.createContext(sandbox);
  vm.runInContext(BRIDGE, context);
  return { context, storage, calls, sandbox };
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
    goals: ['P1|获批'],
    issues: ['#0', '#7', 'new-abc'],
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
    { dataset: 'projects', rowKey: 'P2', patch: { name: '新增的编辑' } },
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
    { dataset: 'issues', rowKey: 'new-abc', patch: { status: '已闭环' } },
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
  edits.goals['P1|获批'] = { status: '已完成' };
  storage.setItem('pmc_edits_v4', JSON.stringify(edits));
  const bodies = calls.filter((c) => c.url === '/api/edits').map((c) => c.body.changes);
  assert.deepStrictEqual(bodies[0], [{ dataset: 'projects', rowKey: 'P2', patch: { name: '第一次' } }]);
  assert.deepStrictEqual(bodies[1], [{ dataset: 'goals', rowKey: 'P1|获批', patch: { status: '已完成' } }]);
});

test('导入的整表发到底单接口，且不落本地', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  storage.setItem('pmc_ov_projects', JSON.stringify([{ code: 'P9' }]));
  const call = calls.filter((c) => c.url.indexOf('/api/datasets/') === 0)[0];
  assert.strictEqual(call.method, 'PUT');
  assert.deepStrictEqual(call.body.rows, [{ code: 'P9' }]);
  assert.strictEqual(storage.getItem('pmc_ov_projects'), null, '本地副本会在下次加载盖住服务端数据');
});

test('日志只补发新增条目', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  storage.setItem('pmc_log', JSON.stringify([{ act: '登录' }, { act: '编辑项目' }]));
  const body = calls.filter((c) => c.url === '/api/log')[0].body;
  assert.strictEqual(body.entries.length, 1);
  assert.strictEqual(body.entries[0].act, '编辑项目');
});

test('日志的操作人改写成登录人姓名，本地那份一起改', () => {
  const { storage, calls } = makeEnv(clone(BASE));
  storage.setItem('pmc_log', JSON.stringify([
    { act: '登录', who: '科室主任/化学研究一室' },
    { act: '编辑项目', who: '科室主任/化学研究一室' },
  ]));
  const body = calls.filter((c) => c.url === '/api/log')[0].body;
  assert.strictEqual(body.entries[0].who, '管静', '发给服务端的要是人名');
  const local = JSON.parse(storage.getItem('pmc_log'));
  assert.deepStrictEqual(local.map((x) => x.who), ['管静', '管静'], '日志页读的是本地这份');
});

test('装载时就把库里已有的日志条目改写掉，不用等下一次写日志', () => {
  const env = makeEnv(clone(BASE));
  assert.strictEqual(JSON.parse(env.storage.getItem('pmc_log'))[0].who, '管静');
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

/* ---- 身份展示 ---- */

/* 模拟页头那段 DOM：<span class="ctl">角色 <select id="selRole"></select></span> */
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
  env.sandbox.__BRIDGE__.bootstrap.flags.importExport = true;
  const downloaded = withBoardFunctions(env);
  env.sandbox.dl('底单全量_项目主数据底单_2026-08.csv', 'a,b\n1,2');
  assert.strictEqual(downloaded.length, 1, '本地下载仍应发生');
  const archive = env.calls.filter((c) => c.url === '/api/files')[0];
  assert.strictEqual(archive.body.category, 'dataset');
  assert.strictEqual(archive.body.dataset, '项目主数据底单');
  assert.strictEqual(archive.body.content, 'a,b\n1,2');
});

test('没有导出权限时不下载也不留档', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.importExport = false;
  const downloaded = withBoardFunctions(env);
  env.sandbox.dl('底单全量_项目主数据底单_2026-08.csv', 'a,b');
  assert.strictEqual(downloaded.length, 0, '无权限不应下载');
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/files').length, 0);
});

test('月报导出按「导出月度报告」权限判定，而不是导入导出权限', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.importExport = true;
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
  env.sandbox.__BRIDGE__.bootstrap.flags.importExport = false;
  const downloaded = withBoardFunctions(env);
  env.sandbox.dl('填报日志_2026-08.csv', 't,who');
  assert.strictEqual(downloaded.length, 1);
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/files').length, 0);
});

test('导入的原始 CSV 随整表一起送去留档', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.__BRIDGE__.bootstrap.flags.importExport = true;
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
  env.sandbox.__BRIDGE__.bootstrap.flags.importExport = false;
  const downloaded = withBoardFunctions(env);
  env.sandbox.doImport();
  assert.strictEqual(downloaded.filter((d) => d.name === '__doImport__').length, 0);
});

/* ---- AI 分析 ---- */

/* 看板不参与测试，用最小替身模拟它那几个与 AI 相关的全局函数。 */
function withBoard(env) {
  const state = { renders: 0 };
  env.sandbox.AICACHE = {};
  env.sandbox.esc = (text) => String(text);
  env.sandbox.toast = () => {};
  env.sandbox.log = () => {};
  env.sandbox.render = () => { state.renders += 1; };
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

test('AI 配置不再从本地读取，也不再随看板写回服务端', () => {
  const env = makeEnv(clone(BASE), { pmc_ai: JSON.stringify({ url: 'http://localhost:11434' }) });
  assert.strictEqual(env.storage.getItem('pmc_ai'), null, '历史遗留的本地 AI 配置应被清掉');
  env.storage.setItem('pmc_ai', JSON.stringify({ url: 'http://x' }));
  assert.strictEqual(env.calls.filter((c) => c.url === '/api/shared/ai').length, 0);
});

test('AI 设置按钮被摘掉，点击入口随之失效', () => {
  const env = makeEnv(clone(BASE));
  let removed = false;
  env.sandbox.__elements.btnAI = { parentNode: { removeChild() { removed = true; } } };
  withBoard(env);
  assert.strictEqual(removed, true, 'AI设置按钮应从页头移除');
});

test('面板打开即自动触发一次分析，不需要人点按钮', async () => {
  const env = makeEnv(clone(BASE), null, { content: '整体状况：进度落后。' });
  withBoard(env);
  assert.strictEqual(aiCalls(env).length, 0, '打桩后 DOMContentLoaded 本身不应触发 AI');

  env.sandbox.aiBox('overview');
  await tick();
  assert.strictEqual(aiCalls(env).length, 1);
  assert.strictEqual(aiCalls(env)[0].body.prompt, 'prompt-of-overview');
  assert.strictEqual(aiCalls(env)[0].body.refresh, false);
});

/* 规则引擎结论：看板在 aiBox(key, gen) 里以 thunk 形式交给桥接层。 */
const RULE_HTML = '<div>纳入统计 <b>75</b> 个项目。</div><ul>' +
  '<li>【超支】<b>12 个项目</b>立项预算使用率超 100%：WT2206(178%)</li>' +
  '<li>【预警】5 个项目使用率 80–100%，接近上限</li></ul>';

test('prompt 带上本页规则引擎要点，模型才有颗粒度可讲', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.aiFacts = () => '【口径】截止月 2026-09；可见项目 75 个。';
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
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
  env.sandbox.aiBox('cost', () => RULE_HTML);
  env.sandbox.aiBox('risk', () => '<div>风险要点</div>');
  await tick();
  const prompts = aiCalls(env).map((c) => c.body.prompt);
  assert.strictEqual(prompts.length, 2);
  assert.ok(prompts[0].indexOf('WT2206(178%)') >= 0);
  assert.ok(prompts[1].indexOf('风险要点') >= 0);
});

test('拿不到本页要点时退回看板原来那版 prompt', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.aiBox('cost');
  await tick();
  assert.strictEqual(aiCalls(env)[0].body.prompt, 'prompt-of-cost');
});

test('规则引擎生成器抛错时不带要点，也不影响分析', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.aiBox('cost', () => { throw new Error('boom'); });
  await tick();
  assert.strictEqual(aiCalls(env).length, 1);
  assert.strictEqual(aiCalls(env)[0].body.prompt, 'prompt-of-cost');
});

test('分析失败后立即重渲染一次，面板不会一直停在「分析中…」', async () => {
  const env = makeEnv(clone(BASE), null, { fail: '模型服务不可达或超时' });
  const state = withBoard(env);
  const before = state.renders;
  env.sandbox.aiBox('cost');
  await tick();
  assert.strictEqual(state.renders, before + 1, '看板的 runAI 失败不刷，得由桥接层补一次');
});

test('模型不可用时用规则引擎结论兜底，并说明来源', async () => {
  const env = makeEnv(clone(BASE), null, { fail: '模型服务不可达或超时' });
  withBoard(env);
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  const html = env.sandbox.aiBox('cost', () => RULE_HTML);
  assert.ok(html.indexOf('WT2206(178%)') >= 0, '应显示规则引擎结论');
  assert.ok(html.indexOf('>规则引擎<') >= 0, '徽标要说明来源是规则引擎');
  assert.ok(html.indexOf('AI 分析暂不可用') >= 0, '不静默降级');
});

test('面板重新渲染不会重复打模型，即使结论还没回来', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.aiBox('overview');
  env.sandbox.aiBox('overview');
  env.sandbox.aiBox('overview');
  await tick();
  assert.strictEqual(aiCalls(env).length, 1, '同一次分析只应发一个请求');
});

test('拿到结论后面板渲染 AI 正文，且不再自动重算', async () => {
  const env = makeEnv(clone(BASE), null, { content: '整体状况：进度落后。' });
  withBoard(env);
  env.sandbox.aiBox('overview');
  await tick();
  assert.strictEqual(env.sandbox.AICACHE.overview, '整体状况：进度落后。');

  const html = env.sandbox.aiBox('overview');
  assert.ok(html.indexOf('整体状况：进度落后。') >= 0, '应渲染 AI 正文');
  assert.ok(html.indexOf('规则引擎') < 0, '不应再出现规则引擎字样');
  await tick();
  assert.strictEqual(aiCalls(env).length, 1, '已有结论不应再触发');
});

test('模型输出的 markdown 加粗被剥掉，看板不会显示 ** 号', async () => {
  const env = makeEnv(clone(BASE), null, { content: '1. **启动分级追赶**：PMO 牵头\n## 小结' });
  withBoard(env);
  env.sandbox.aiBox('progress');
  await tick();
  assert.strictEqual(env.sandbox.AICACHE.progress, '1. 启动分级追赶：PMO 牵头\n小结');
});

test('模型不可用时给出明确提示，且不会每次渲染都重打', async () => {
  const env = makeEnv(clone(BASE), null, { fail: '模型服务不可达或超时' });
  withBoard(env);
  const first = env.sandbox.aiBox('cost');
  await tick();
  assert.strictEqual(aiCalls(env).length, 1);

  const html = env.sandbox.aiBox('cost');
  assert.ok(html.indexOf('AI 不可用') >= 0 || first.indexOf('分析中') >= 0);
  assert.ok(html.indexOf('暂时不可用') >= 0, '失败后应给出可读提示');
  await tick();
  assert.strictEqual(aiCalls(env).length, 1, '服务挂着时不应反复重打');
});

test('手动「重新分析」会绕过服务端缓存重算', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.aiBox('risk');
  await tick();
  env.sandbox.__aiReanalyze('risk');
  await tick();
  const calls = aiCalls(env);
  assert.strictEqual(calls.length, 2);
  assert.strictEqual(calls[0].body.refresh, false);
  assert.strictEqual(calls[1].body.refresh, true, '手动重算应要求服务端跳过缓存');
});

test('失败后手动重试仍然可用', async () => {
  const env = makeEnv(clone(BASE), null, { fail: '模型服务不可达或超时' });
  withBoard(env);
  env.sandbox.aiBox('issues');
  await tick();
  assert.strictEqual(aiCalls(env).length, 1);
  env.sandbox.__aiReanalyze('issues');
  await tick();
  assert.strictEqual(aiCalls(env).length, 2);
});

/* ---- AI 明细段 ---- */

const BOARD_DATA = {
  projects: [
    { code: 'WT2206', name: '硫代硫酸钠注射液', dept: '化学研究一室', owner: '杨琳', stage: '已获批',
      cr: 100, totR: 12.3, yrB: 100, yrS: 20 },
    { code: 'FC181', name: '头孢胶囊', dept: '化学研究二室', owner: '张瑜1', stage: '发补',
      cr: 50, totR: null, yrB: null, yrS: 3 },
  ],
  issues: [{ code: 'FC181', cat: '进度', prio: '高', resp: '张瑜1', respDept: '化学研究二室',
    status: '', targetYm: '2026-09', desc: '设备交付延迟，需协调采购与工程' }],
  risks: [{ code: 'FC181', type: '设备交付进度', level: '', prob: null, impact: null,
    owner: '张瑜1', dept: '化学研究二室', status: '', desc: '滞后' }],
  depts: [{ dept: '化学研究一室', director: '王五', n: 27, inEff: true },
    { dept: '药理室', director: '李四', n: 5, inEff: false }],
  people: [{ name: '杨琳', dept: '化学研究一室', pos: '项目经理', inEff: true },
    { name: '李四', dept: '药理室', pos: '研究员', inEff: false }],
};

function withData(env, extra) {
  env.sandbox.D = clone(BOARD_DATA);
  env.sandbox.S = Object.assign({ role: '所长', asOf: '2026-06' }, extra || {});
  withBoard(env);
  env.sandbox.aiFacts = () => '【口径】截止月 2026-09。';
  return env.sandbox.D;
}

test('明细段把项目逐行给模型，要点里被截断的名单有地方可查', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withData(env);
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.indexOf('【明细】') >= 0);
  assert.ok(prompt.indexOf('WT2206|硫代硫酸钠注射液|化学研究一室|杨琳|已获批|100|12.3|20') >= 0,
    '一行一条、字段用竖线分隔');
  assert.ok(prompt.indexOf('FC181|头孢胶囊|化学研究二室|张瑜1|发补|50|-|-') >= 0, '没有值的字段给横杠');
});

test('明细走看板的可见范围函数，不把越权项目塞进 prompt', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env, { role: '科室主任', dept: '化学研究一室' });
  env.sandbox.visProjects = () => [data.projects[0]];    // 看板按科室过滤后只剩一个
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.indexOf('WT2206') >= 0);
  assert.strictEqual(prompt.indexOf('FC181'), -1, '读 D.projects 就会漏出别的科室的项目');
});

test('问题页与风险页的明细带责任人和原始描述', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withData(env);
  env.sandbox.aiBox('issues', () => '<div>问题要点</div>');
  await tick();
  env.sandbox.aiBox('risk', () => '<div>风险要点</div>');
  await tick();
  const [issues, risk] = aiCalls(env).map((c) => c.body.prompt);
  assert.ok(issues.indexOf('FC181|进度|高|张瑜1|化学研究二室|未闭环|2026-09|设备交付延迟') >= 0);
  assert.ok(risk.indexOf('FC181|设备交付进度|-|-|-|张瑜1|化学研究二室|未处理|滞后') >= 0);
});

test('人员页明细给科室与人员，科室主任只看本科室', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  const data = withData(env, { role: '科室主任', dept: '化学研究一室' });
  env.sandbox.visProjects = () => [data.projects[0]];
  env.sandbox.aiBox('staff', () => '<div>人员要点</div>');
  await tick();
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
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  const prompt = aiCalls(env)[0].body.prompt;
  assert.ok(prompt.length <= 8000, '超了服务端是 422，整个面板会直接失败，实际 ' + prompt.length);
  assert.ok(prompt.indexOf('此处到第') >= 0, '截断要说清楚');
  assert.ok(prompt.indexOf('【输出要求】') >= 0, '截断不能把输出要求挤掉');
});

test('看板数据还没注入时不带明细段，prompt 照样发得出去', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  const prompt = aiCalls(env)[0].body.prompt;
  assert.strictEqual(prompt.indexOf('【明细】'), -1);
  assert.ok(prompt.indexOf('WT2206(178%)') >= 0, '要点段不受影响');
});

test('分析请求带上页签和截止月，缓存键才能跨数据变动复用', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.S = { asOf: '2026-06' };
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  const body = aiCalls(env)[0].body;
  assert.strictEqual(body.page, 'cost');
  assert.strictEqual(body.asOf, '2026-06');
  assert.strictEqual(body.refresh, false);
});

test('点「重新分析」才带 refresh，页签与月份照带', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论' });
  withBoard(env);
  env.sandbox.S = { asOf: '2026-06' };
  env.sandbox.aiBox('risk', () => RULE_HTML);
  await tick();
  env.sandbox.__aiReanalyze('risk');
  await tick();
  const calls = aiCalls(env);
  assert.strictEqual(calls[1].body.refresh, true);
  assert.strictEqual(calls[1].body.page, 'risk');
  assert.strictEqual(calls[1].body.asOf, '2026-06');
});

test('面板标出结论是什么时候分析的', async () => {
  const env = makeEnv(clone(BASE), null, { content: '结论', at: '2026-09-16T01:23:00+00:00' });
  withBoard(env);
  env.sandbox.aiBox('cost', () => RULE_HTML);
  await tick();
  const html = env.sandbox.aiBox('cost', () => RULE_HTML);
  assert.ok(html.indexOf('分析于 ') >= 0, '结论会一直用到下次重新分析，不标时间看不出新旧');
});

/* ---- 成本底单金额对齐项目主数据 ---- */

function withExport(env, projects, cost) {
  env.sandbox.D = { projects: projects, cost: cost };
  env.sandbox.csvForType = (type, rows) => JSON.stringify({ type: type, rows: rows });
  env.sandbox.__fire('DOMContentLoaded');
  return () => JSON.parse(env.sandbox.csvForType('成本底单', env.sandbox.D.cost)).rows;
}

test('导出成本底单时金额列取自项目主数据，两张底单对得上', () => {
  const env = makeEnv(clone(BASE));
  const rows = withExport(env,
    [{ code: 'HY-2003-A', totB: 1944, totS: 1798.22, yrB: null, yrS: 397.54 }],
    [{ code: 'HY-2003-A', totB: null, totS: 1798.22, yrB: null, yrS: 397.54 }])();
  assert.strictEqual(rows[0].totB, 1944, '成本底单缺的立项总预算要从项目主数据补上');
});

test('页面双击改过预算后，导出的成本底单跟着变', () => {
  const env = makeEnv(clone(BASE));
  const projects = [{ code: 'FC181', totB: 2801, totS: 4161.92, yrB: 128.38, yrS: 280.02 }];
  const exported = withExport(env, projects,
    [{ code: 'FC181', totB: 2801, totS: 4161.92, yrB: 128.38, yrS: 280.02 }]);
  projects[0].totB = 3200;    /* 编辑覆盖层只落在 D.projects 上 */
  assert.strictEqual(exported()[0].totB, 3200);
});

test('成本底单里项目主数据没有的成本代码原样保留', () => {
  const env = makeEnv(clone(BASE));
  const rows = withExport(env,
    [{ code: 'CR287/CA288', totB: 23764.23 }],
    [{ code: 'CR287', totB: 13976.17, totS: 45.68 }])();
  assert.strictEqual(rows[0].code, 'CR287');
  assert.strictEqual(rows[0].totB, 13976.17, '拆分记的成本行不能被合并项目的预算盖掉');
});

test('其它底单的导出不受影响', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.D = { projects: [{ code: 'A', totB: 1 }], cost: [] };
  let seen = null;
  env.sandbox.csvForType = (type, rows) => { seen = rows; return ''; };
  env.sandbox.__fire('DOMContentLoaded');
  const original = [{ code: 'A', totB: 999 }];
  env.sandbox.csvForType('项目主数据底单', original);
  assert.strictEqual(seen, original, '非成本底单应原样透传');
});

test('看板数据还没注入时导出不报错', () => {
  const env = makeEnv(clone(BASE));
  env.sandbox.csvForType = (type, rows) => JSON.stringify(rows);
  env.sandbox.__fire('DOMContentLoaded');
  assert.strictEqual(env.sandbox.csvForType('成本底单'), '[]');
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
