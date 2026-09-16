/* 驾驶舱服务端桥接层。
 *
 * 看板 HTML 一个字未改；这里做四件事：
 *   1. 预载：把服务端的状态写进 localStorage，让看板顶层初始化直接读到正确数据；
 *   2. 拦截：包装 localStorage.setItem，把写入同步到后端；
 *   3. 后置：按宜搭权限位覆盖 isAll/canEdit/canDirect，身份类展示（页头、批示人 / 反馈人、日志操作人）统一成登录人；
 *   4. AI：把浏览器直连模型服务改成走服务端代理，面板打开即自动分析。
 *
 * 顺序很关键：看板顶层有 `JSON.parse(localStorage.getItem(LSK))` 这类同步初始化，
 * 所以预载必须发生在看板脚本之前；而函数覆盖要发生在它之后（函数声明会提升）。
 */
(function () {
  'use strict';

  var B = window.__BRIDGE__ || {};
  var BOOT = B.bootstrap || {};
  var FLAGS = BOOT.flags || {};
  var ROW_KEYS = B.rowKeys || {};
  var INDEXED = { issues: true, risks: true };   // 这两张表的编辑 key 是数组下标
  var EDIT_DATASETS = ['projects', 'goals', 'issues', 'risks'];

  var KEY_STATE = 'pmc_state_v4';
  var KEY_EDITS = 'pmc_edits_v4';
  var KEY_LOG = 'pmc_log';
  var KEY_DIRECTIVES = 'pmc_directives';
  var KEY_AI = 'pmc_ai';
  var OVERRIDE_PREFIX = 'pmc_ov_';

  var store = window.localStorage;
  var nativeSet = store.setItem.bind(store);
  var nativeGet = store.getItem.bind(store);
  var nativeRemove = store.removeItem.bind(store);

  var lastEdits = {};      // 上次同步后的 EDITS 快照，用于算增量
  var lastLogCount = 0;
  var lastImport = null;   // 最近一次导入的原始 CSV，供留档
  var pending = 0;

  /* 导出文件名 → 该走哪个权限位。名字前缀由看板的各个导出函数固定生成。 */
  var EXPORT_RULES = [
    { prefix: '月度', category: 'report', flag: 'exportMonthly' },
    { prefix: '填报日志', category: 'log', flag: null }
  ];

  function parse(text, fallback) {
    try { return JSON.parse(text); } catch (e) { return fallback; }
  }

  function notify(message, isError) {
    if (window.toast) window.toast(message);
    if (isError && window.console) console.error('[bridge] ' + message);
  }

  function post(path, body, onDone) {
    pending += 1;
    return fetch(path, {
      method: body && body.__method ? body.__method : 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify(body && body.__method ? body.data : body)
    }).then(function (response) {
      if (!response.ok) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          throw new Error(payload.detail || ('保存失败（HTTP ' + response.status + '）'));
        });
      }
      return response.json().catch(function () { return {}; });
    }).then(function (result) {
      pending -= 1;
      if (onDone) onDone(result);
      return result;
    }).catch(function (error) {
      pending -= 1;
      notify('未能保存到服务器：' + error.message + '。请刷新页面确认。', true);
      throw error;
    });
  }

  function put(path, data) {
    return post(path, { __method: 'PUT', data: data });
  }

  /* ---------- 1. 预载 ---------- */

  function serverEditsToBoardForm() {
    /* 服务端按 row_key 存编辑；看板对 issues/risks 用数组下标，需要换算。 */
    var source = B.edits || {};
    var output = { projects: {}, goals: {}, issues: {}, risks: {} };
    EDIT_DATASETS.forEach(function (name) {
      var patches = source[name] || {};
      if (!INDEXED[name]) {
        Object.keys(patches).forEach(function (key) { output[name][key] = patches[key]; });
        return;
      }
      var keys = ROW_KEYS[name] || [];
      Object.keys(patches).forEach(function (rowKey) {
        var index = keys.indexOf(rowKey);
        if (index >= 0) output[name][index] = patches[rowKey];
      });
    });
    return output;
  }

  function preload() {
    var state = B.state || {};
    /* 角色与可见范围一律以服务端为准，不接受本地残留值。 */
    nativeSet(KEY_STATE, JSON.stringify({
      page: state.page || 'overview',
      asOf: state.asOf || (B.defaultMonth || '2026-08'),
      f: state.f || {},
      role: BOOT.role || '',
      dept: BOOT.dept || '',
      person: BOOT.person || ''
    }));

    var edits = serverEditsToBoardForm();
    lastEdits = JSON.parse(JSON.stringify(edits));
    nativeSet(KEY_EDITS, JSON.stringify(edits));

    /* 库里已有的日志条目也是角色串，装载时一并改写，不然日志页要等下一次写日志才变。 */
    var log = B.log || [];
    lastLogCount = log.length;
    nativeSet(KEY_LOG, relabelLog(JSON.stringify(log)));
    nativeSet(KEY_DIRECTIVES, JSON.stringify(B.directives || []));

    /* AI 配置改成后端配置了；清掉历史遗留的本地配置，免得看起来还在生效。 */
    nativeRemove(KEY_AI);

    /* 底单已由服务端注入，本地残留的导入覆盖层必须清掉，否则会盖住服务端数据。 */
    for (var i = store.length - 1; i >= 0; i--) {
      var key = store.key(i);
      if (key && key.indexOf(OVERRIDE_PREFIX) === 0) nativeRemove(key);
    }
  }

  /* ---------- 2. 拦截写入 ---------- */

  function diffEdits(next) {
    /* 只提交发生变化的行；整表覆盖会让并发编辑互相抹掉对方的其它行。 */
    var changes = [];
    var creations = [];
    EDIT_DATASETS.forEach(function (name) {
      var before = lastEdits[name] || {};
      var after = next[name] || {};
      var keys = ROW_KEYS[name] || [];
      Object.keys(after).forEach(function (editKey) {
        if (JSON.stringify(before[editKey]) === JSON.stringify(after[editKey])) return;
        if (INDEXED[name]) {
          var index = Number(editKey);
          if (!(index < keys.length)) {
            creations.push({ dataset: name, editKey: editKey, index: index, payload: after[editKey] });
            return;
          }
          changes.push({ dataset: name, rowKey: keys[index], patch: after[editKey] });
        } else {
          changes.push({ dataset: name, rowKey: editKey, patch: after[editKey] });
        }
      });
      Object.keys(before).forEach(function (editKey) {
        if (editKey in after) return;
        var rowKey = INDEXED[name] ? keys[Number(editKey)] : editKey;
        if (rowKey) changes.push({ dataset: name, rowKey: rowKey, patch: null });
      });
    });
    return { changes: changes, creations: creations };
  }

  function syncEdits(raw) {
    var next = parse(raw, null);
    if (!next) return;
    var delta = diffEdits(next);
    lastEdits = JSON.parse(JSON.stringify(next));

    delta.creations.forEach(function (item) {
      post('/api/rows', { dataset: item.dataset, payload: item.payload }).then(function (result) {
        var keys = ROW_KEYS[item.dataset] || (ROW_KEYS[item.dataset] = []);
        while (keys.length < item.index) keys.push(null);
        keys[item.index] = result.rowKey;
      });
    });
    if (delta.changes.length) post('/api/edits', { changes: delta.changes });
  }

  function relabelLog(raw) {
    /* 看板的 log() 填的是 `S.role + '/' + (person 或 dept)`，操作人一列存下来是
       「科室主任/化学研究一室」这种角色串。服务端不校验这一列，改写只能在这儿做。
       日志页和导出的填报日志都读本地这份，所以要连着本地一起改。 */
    if (!BOOT.displayName) return raw;      // 拿不到姓名就保持原样，别写空
    var entries = parse(raw, null);
    if (!entries || !entries.length) return raw;
    return JSON.stringify(entries.map(function (entry) {
      return Object.assign({}, entry, { who: BOOT.displayName });
    }));
  }

  function syncLog(raw) {
    var entries = parse(raw, []);
    if (!entries.length) { lastLogCount = 0; return; }
    var added = entries.slice(lastLogCount);
    lastLogCount = entries.length;
    if (added.length) post('/api/log', { entries: added });
  }

  function syncOverride(key, raw) {
    var name = key.slice(OVERRIDE_PREFIX.length);
    var rows = parse(raw, null);
    if (!rows) return;
    var body = { rows: rows };
    if (lastImport) {
      /* 把导入的原始 CSV 一并送去留档，之后可以逐字回溯当时导入了什么。 */
      body.sourceText = lastImport.text;
      body.filename = lastImport.filename;
      lastImport = null;
    }
    put('/api/datasets/' + encodeURIComponent(name), body).then(function (result) {
      notify('已保存到服务器：' + name + ' ' + result.rows + ' 行');
    });
  }

  function install() {
    store.setItem = function (key, value) {
      if (key && key.indexOf(OVERRIDE_PREFIX) === 0) {
        /* 导入的整表不落本地：本地副本会在下次加载时盖住服务端数据。 */
        syncOverride(key, value);
        return;
      }
      if (key === KEY_LOG) value = relabelLog(value);
      nativeSet(key, value);
      if (key === KEY_EDITS) syncEdits(value);
      else if (key === KEY_STATE) put('/api/user-state', { state: parse(value, {}) });
      else if (key === KEY_LOG) syncLog(value);
      else if (key === KEY_DIRECTIVES) put('/api/shared/directives', { payload: parse(value, []) });
    };
    store.removeItem = function (key) {
      /* 删除一律只作用于本地：看板的“恢复内置数据”不应清空所有人的服务端编辑。 */
      nativeRemove(key);
    };
  }

  /* ---------- 3. 后置：权限与角色展示 ---------- */

  function exportRule(filename) {
    for (var i = 0; i < EXPORT_RULES.length; i++) {
      if (String(filename).indexOf(EXPORT_RULES[i].prefix) === 0) return EXPORT_RULES[i];
    }
    return { category: 'dataset', flag: 'importExport' };
  }

  function importFilename() {
    var input = document.getElementById('impFile');
    if (input && input.files && input.files[0]) return input.files[0].name;
    return '粘贴导入.csv';
  }

  function lockIdentity(id) {
    /* 批示人 / 反馈人会随记录存下来，可编辑就等于谁能手写谁署名，一律锁成只读。 */
    var input = document.getElementById(id);
    if (!input) return null;
    input.readOnly = true;
    input.title = '取自钉钉登录身份，不可修改';
    return input;
  }

  function applyPermissions() {
    window.isAll = function () { return !!FLAGS.viewAll; };
    window.canEdit = function () { return !!FLAGS.edit; };
    window.canDirect = function () { return !!FLAGS.direct; };

    window.resetImport = function () {
      notify('数据已存放在服务器，无法一键恢复内置数据；如需回退请重新导入底单。');
    };

    var nativeDoImport = window.doImport;
    window.doImport = function () {
      if (!FLAGS.importExport) { notify('没有「导入 / 导出底单」权限，无法导入。'); return; }
      return nativeDoImport.apply(this, arguments);
    };

    var nativeParseCSV = window.parseCSV;
    if (nativeParseCSV) {
      window.parseCSV = function (text) {
        /* 记下原文，等整表写入时一并送去留档；看板本身不保留原始文件。 */
        lastImport = { text: text, filename: importFilename() };
        return nativeParseCSV.apply(this, arguments);
      };
    }

    var nativeDvModal = window.dvModal;
    if (nativeDvModal) {
      window.dvModal = function () {
        var result = nativeDvModal.apply(this, arguments);
        var input = lockIdentity('dvBy');
        /* 看板原来填的是 S.role，会把「Admin」当成批示人写进批示记录。 */
        if (input) input.value = BOOT.displayName || '';
        return result;
      };
      /* boot() 里是按函数值绑的 onclick，只换 window.dvModal 改不到它，得重新绑一次。
         其余入口（kpi 回调、行内 onclick="dvModal()"）都是按名字查全局，不用管。 */
      var dvButton = document.getElementById('btnDv');
      if (dvButton) dvButton.onclick = window.dvModal;
    }

    var nativeFeedback = window.feedback;
    if (nativeFeedback) {
      window.feedback = function () {
        var result = nativeFeedback.apply(this, arguments);
        var input = lockIdentity('fbBy');
        /* 看板只在角色是「项目负责人」时才预填反馈人，其余角色留空；锁死之前得先补上登录人，
           否则这个框永远是空的。已有值的说明是历史记录，保留原值。 */
        if (input && !input.value) input.value = BOOT.displayName || '';
        return result;
      };
    }

    var nativeTbl = window.tbl;
    if (nativeTbl) {
      window.tbl = function (id, cols, rows, options) {
        /* 日志表 who 列原标题是「角色」——看板往里塞的本来就是角色串。值已经改成登录人姓名了，
           标题得跟着改。改的是标题，不是 k，那一列的排序照旧。 */
        if (id === 'log') {
          cols = cols.map(function (col) {
            return col.k === 'who' ? Object.assign({}, col, { t: '操作人' }) : col;
          });
        }
        return nativeTbl.call(this, id, cols, rows, options);
      };
    }

    var nativeDl = window.dl;
    if (nativeDl) {
      window.dl = function (name, text, mime) {
        var rule = exportRule(name);
        if (rule.flag && !FLAGS[rule.flag]) {
          notify('没有导出该文件的权限：' + name);
          return;
        }
        nativeDl.apply(this, arguments);
        if (rule.category === 'log') return;   // 操作日志本身不必再留一份档
        post('/api/files', {
          category: rule.category,
          dataset: String(name).split('_')[1] || null,
          filename: name,
          content: String(text == null ? '' : text)
        });
      };
    }
  }

  /* ---------- 4. AI 分析：服务端代调，前端只拿结论 ---------- */

  /* 看板原本在浏览器里直连模型服务，这条路走不通：模型服务不返回 CORS 头，
     浏览器 fetch 会被直接拦掉，所以面板永远只显示规则引擎的兜底文本。
     这里把 callLocalAI 改成走服务端代理，并让面板打开即自动分析。 */

  var AI_PANELS = ['overview', 'progress', 'cost', 'staff', 'issues', 'risk'];
  var AI_STATE = {};      // key -> 'running' | 'failed'；有结论时以 AICACHE 为准
  var activeAIKey = null;
  var forceNextAI = false;

  function cleanAI(text) {
    /* 模型会输出 markdown 加粗与标题，看板只做转义 + 换行，** 会原样显示。 */
    return String(text == null ? '' : text)
      .replace(/\*\*(.+?)\*\*/g, '$1')
      .replace(/^\s{0,3}#{1,6}\s*/gm, '')
      .trim();
  }

  function requestAI(prompt) {
    var force = forceNextAI;
    var key = activeAIKey;
    forceNextAI = false;
    activeAIKey = null;
    if (key) AI_STATE[key] = 'running';

    return fetch('/api/ai/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'same-origin',
      body: JSON.stringify({ prompt: String(prompt || ''), refresh: force })
    }).then(function (response) {
      if (!response.ok) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          throw new Error(payload.detail || ('HTTP ' + response.status));
        });
      }
      return response.json();
    }).then(function (result) {
      var content = cleanAI(result.content);
      if (!content) throw new Error('AI 没有返回内容');
      if (key) delete AI_STATE[key];    // 有结论就以 AICACHE 为准，别再拦住重算
      return content;
    }).catch(function (error) {
      /* 记成失败，避免服务不可用时每次 render 都重打一遍。手动「重新分析」仍可重试。 */
      if (key) AI_STATE[key] = 'failed';
      throw error;
    });
  }

  function aiBox(key, gen) {
    var cache = window.AICACHE || {};
    var content = cache[key];
    var state = AI_STATE[key];
    if (!content && !state) startAI(key, false);

    var pill = content ? 'AI 分析' : (state === 'failed' ? 'AI 不可用' : '分析中…');
    var body = content || (state === 'failed'
      ? 'AI 分析暂时不可用，可点右侧「重新分析」重试。'
      : '正在按本页数据调用 AI，约需数秒…');
    return '<div class="ai"><h4>🔎 AI 分析结论 <span class="pill">' + pill + '</span><span class="sp"></span>' +
      '<button class="btn gh" style="padding:3px 9px;font-size:11px" onclick="__aiReanalyze(\'' + key + '\')">重新分析</button></h4>' +
      '<div class="body">' + body + '</div></div>';
  }

  function startAI(key, force) {
    /* 一次只渲染一个 AI 面板（六页各一个），不需要并发控制。 */
    if (AI_PANELS.indexOf(key) < 0 || AI_STATE[key] === 'running') return;
    if (force) delete AI_STATE[key];
    AI_STATE[key] = 'running';
    activeAIKey = key;
    forceNextAI = !!force;
    window.runAI(key);      // 看板原函数：拼 prompt、写 AICACHE、重新渲染、记日志
  }

  function applyAI() {
    /* 设置弹窗改由后端配置，按钮摘掉。它在 boot() 里已绑过 onclick，此时移除是安全的。 */
    var button = document.getElementById('btnAI');
    if (button && button.parentNode) button.parentNode.removeChild(button);

    /* runAI 保持看板原样——prompt 拼装与「AI分析」日志都靠它，只换掉它调用的 callLocalAI。 */
    window.aiSettings = function () { notify('AI 服务由后端统一配置，无需在此设置。'); };
    window.callLocalAI = requestAI;
    window.aiBox = aiBox;
    window.__aiReanalyze = function (key) { startAI(key, true); };
  }

  function lockRoleSelector() {
    var select = document.getElementById('selRole');
    if (select) {
      var label = document.createElement('span');
      label.id = 'selRole';
      label.className = 'role-static';
      label.textContent = BOOT.role || '未授权';
      label.title = '角色由宜搭「FZ-权限配置表维护」决定';
      label.style.cssText = 'display:inline-block;padding:3px 10px;border:1px solid #cddcec;' +
        'border-radius:6px;background:#f2f7fd;color:#28476f;font-weight:600';
      select.parentNode.replaceChild(label, select);

      /* 紧跟其后的徽章已经写明角色了，标签再写「角色」是重复的，换成登录人姓名。 */
      var ctl = label.parentNode;
      for (var i = 0; i < ctl.childNodes.length; i++) {
        var node = ctl.childNodes[i];
        if (node.nodeType === 3 && node.nodeValue.indexOf('角色') >= 0) {
          node.nodeValue = node.nodeValue.replace('角色', BOOT.displayName || '未授权');
        }
      }
    }
    window.buildScope = function () {
      var wrap = document.getElementById('scopeWrap');
      if (!wrap) return;
      if (FLAGS.viewAll) wrap.innerHTML = '<span class="tag t-blue">可见全部项目</span>';
      else if (BOOT.scope === 'dept') {
        wrap.innerHTML = BOOT.dept
          ? '<span class="tag t-blue">本科室：' + BOOT.dept + '</span>'
          : '<span class="tag t-warn">未能识别所属科室，请联系管理员</span>';
      } else if (BOOT.scope === 'own') {
        wrap.innerHTML = '<span class="tag t-blue">本人项目：' + (BOOT.person || '—') + '</span>';
      } else wrap.innerHTML = '<span class="tag t-gray">无可见范围</span>';
    };
    window.buildScope();
  }

  preload();
  install();

  document.addEventListener('DOMContentLoaded', function () {
    applyPermissions();
    applyAI();
    lockRoleSelector();
    if (window.render) window.render();
  });
})();
