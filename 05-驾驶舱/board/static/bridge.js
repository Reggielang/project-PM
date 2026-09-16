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

  var COST_DATASET = '成本底单';
  /* 成本底单除项目代码外就这四列，见看板的 IMPMAP['成本底单']。 */
  var COST_FIELDS = ['totB', 'totS', 'yrB', 'yrS'];

  function alignCost(rows) {
    var projects = {};
    ((window.D || {}).projects || []).forEach(function (item) { projects[item.code] = item; });
    return rows.map(function (row) {
      var source = projects[row.code];
      if (!source) return row;      // 成本底单里更细的成本代码（CR287、MT002-1 这类）原样保留
      var merged = Object.assign({}, row);
      COST_FIELDS.forEach(function (field) { merged[field] = source[field]; });
      return merged;
    });
  }

  function applyPermissions() {
    window.isAll = function () { return !!FLAGS.viewAll; };
    window.canEdit = function () { return !!FLAGS.edit; };
    window.canDirect = function () { return !!FLAGS.direct; };

    window.resetImport = function () {
      notify('数据已存放在服务器，无法一键恢复内置数据；如需回退请重新导入底单。');
    };

    /* 「恢复内置数据」只给管理员看。底单已经在服务器上，这个按钮对别人只剩下误导，
       留着像个人人都能按的清库开关。按钮是拼在 HTML 串里的（看板没给它 id），
       在页函数出口摘掉这一颗，比渲染完再扫 DOM 稳。 */
    var nativePgData = window.pgData;
    if (nativePgData) {
      window.pgData = function () {
        var html = nativePgData.apply(this, arguments);
        if (BOOT.role === 'Admin') return html;
        return html.replace(/<button[^>]*resetImport\(\)[^>]*>[\s\S]*?<\/button>/, '');
      };
    }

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

    var nativeCsvForType = window.csvForType;
    if (nativeCsvForType) {
      window.csvForType = function (type, rows) {
        /* 成本底单和项目主数据底单各存了一份金额，口径定为项目主数据为准。
           库里的历史缺口已由 scripts/sync_cost_from_projects.py 补齐，但双击编辑
           改的是编辑覆盖层（只落 D.projects）、导入项目主数据换的也只有 D.projects，
           成本底单那份不会跟着动——所以导出时按项目代码再对齐一次，两张表才不会又岔开。 */
        if (type === COST_DATASET) rows = alignCost(rows || (window.D || {}).cost || []);
        return nativeCsvForType.call(this, type, rows);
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
     这里把 callLocalAI 改成走服务端代理，并让面板打开即自动分析。

     还顺手补了 prompt：看板原来六个页签发的是同一段口径摘要，模型除了页签名没有任何
     本页数据，只能泛泛而谈。现在把该页规则引擎算出的要点一并带上，见 buildPrompt。 */

  var AI_PANELS = ['overview', 'progress', 'cost', 'staff', 'issues', 'risk'];
  var AI_LABELS = {
    overview: '项目总览', progress: '项目进度', cost: '成本分析',
    staff: '人员效率', issues: '问题闭环', risk: '风险预警'
  };
  var AI_STATE = {};      // key -> 'running' | 'failed'；有结论时以 AICACHE 为准
  var AI_AT = {};         // key -> 分析时间（服务端给的 ISO 串）；结论会跨数据变动复用，得让人看出新旧
  var lastAsOf = null;    // 截止月一变，上面两张表就得重来
  var AI_RULE = {};       // key -> { html, text }：本页的规则引擎结论，text 当 prompt 的数据段
  var AI_FACTS_LIMIT = 4000;
  var activeAIKey = null;
  var forceNextAI = false;

  function shortTime(iso) {
    /* 结论会一直用到下次「重新分析」，不标时间就看不出它是哪天算的。 */
    if (!iso) return '';
    var when = new Date(iso);
    if (isNaN(when.getTime())) return '';
    var pad = function (n) { return (n < 10 ? '0' : '') + n; };
    return pad(when.getMonth() + 1) + '-' + pad(when.getDate()) + ' ' +
      pad(when.getHours()) + ':' + pad(when.getMinutes());
  }

  function cleanAI(text) {
    /* 模型会输出 markdown 加粗与标题，看板只做转义 + 换行，** 会原样显示。 */
    return String(text == null ? '' : text)
      .replace(/\*\*(.+?)\*\*/g, '$1')
      .replace(/^\s{0,3}#{1,6}\s*/gm, '')
      .trim();
  }

  /* 看板给六个页签各配了一个「规则引擎」生成器，`aiBox(key, gen)` 的 gen 就是它。
     它算出来的正是这一页按真实数据得出的要点——项目号、科室、人名、各项比率都在里面——
     而且格式就是我们要的（一句话判断 + 【标签】分条动作）。所以：
       · 拿它当 prompt 的数据段，模型才有颗粒度可讲，不然六个页签只有一句口径摘要，只能泛泛而谈；
       · 模型不可用时拿原样的 html 兜底，面板不至于开天窗。 */
  function captureRule(key, gen) {
    if (typeof gen !== 'function') return;
    try {
      var html = gen();
      AI_RULE[key] = { html: html, text: factsText(html) };
    } catch (error) {
      AI_RULE[key] = null;
    }
  }

  function factsText(html) {
    /* 面板要的是 HTML，模型要的是纯文本。去掉标签，但保留分条：<li> 换成「· 」开头的一行。 */
    var text = String(html == null ? '' : html)
      .replace(/<li>/g, '\n· ')
      .replace(/<[^>]*>/g, '')
      .replace(/\n{3,}/g, '\n\n')
      .trim();
    return text.length > AI_FACTS_LIMIT ? text.slice(0, AI_FACTS_LIMIT) + '\n（要点过长，以上已截断）' : text;
  }

  /* 要点是规则引擎的结论，名单被 slice 过（「9 个项目：a、b、c、d、e」只列 5 个），
     模型会把列出的当成全部。所以除了要点，再给一份原始明细，让它有名单可点名。
     明细只取字段、拼行，不做任何聚合——聚合是规则引擎的事，这里再算一遍就是两套口径。 */
  var AI_DETAIL_LIMIT = 5000;    // 明细段上限；服务端 MAX_PROMPT_CHARS = 8000，超了整个请求 422
  var AI_PROMPT_LIMIT = 7600;    // 总长兜底，留给服务端校验一点余量

  function clip(text, n) {
    var s = String(text == null ? '' : text).replace(/\s+/g, ' ').trim();
    return s.length > n ? s.slice(0, n) + '…' : s;
  }

  function num(v, digits) {
    if (v == null || v === '') return '-';
    var n = +v;
    if (isNaN(n)) return '-';
    var p = Math.pow(10, digits == null ? 1 : digits);
    return String(Math.round(n * p) / p);
  }

  /* 明细一律走看板的可见范围函数，不能直接读 D.projects：
     科室主任、项目负责人的可见集合是 visProjects() 过滤出来的，读原始数组等于把全所数据
     塞给不该看的人。visIssues()/visRisks() 同理（内部还会按可见项目号再过滤一层）。 */
  function pick(fn, fallback) {
    try {
      return (typeof window[fn] === 'function' ? window[fn]() : fallback) || [];
    } catch (error) {
      return [];
    }
  }

  function detailLines(key) {
    var D = window.D || {}, S = window.S || {};
    if (key === 'issues') {
      return ['项目号|类别|优先级|责任人|责任科室|状态|目标闭环月|问题描述'].concat(
        pick('visIssues', D.issues).map(function (r) {
          return [r.code || '全所', r.cat || '-', r.prio || '-', r.resp || '-', r.respDept || '-',
            r.status || '未闭环', r.targetYm || '-', clip(r.desc, 45)].join('|');
        }));
    }
    if (key === 'risk') {
      return ['项目号|风险类型|等级|概率%|影响|责任人|科室|处置状态|说明'].concat(
        pick('visRisks', D.risks).map(function (r) {
          return [r.code || '—', r.type || '-', r.level || '-', num(r.prob, 0), num(r.impact, 0),
            r.owner || '-', r.dept || '-', r.status || '未处理', clip(r.desc, 30)].join('|');
        }));
    }
    if (key === 'staff') {
      /* 科室表的口径抄的是看板人员页：只算 inEff 的科室；科室主任只看本科室。 */
      var deps = (D.depts || []).filter(function (d) { return d.inEff; });
      var ppl = D.people || [];
      if (S.role === '科室主任' && S.dept) {
        deps = deps.filter(function (d) { return d.dept === S.dept; });
        ppl = ppl.filter(function (x) { return x.dept === S.dept; });
      }
      return ['【科室】科室|人数|主任'].concat(deps.map(function (d) {
        return [d.dept, d.n, d.director || '-'].join('|');
      })).concat(['【人员】姓名|科室|岗位|计入人效分母']).concat(ppl.map(function (x) {
        return [x.name, x.dept || '-', x.pos || '-', x.inEff ? '是' : '否'].join('|');
      }));
    }
    return ['项目号|项目名称|科室|负责人|阶段|目标完成率%|立项预算使用率%|年度预算使用率%'].concat(
      pick('visProjects', D.projects).map(function (p) {
        var yr = (p.yrB && p.yrS != null) ? num(p.yrS / p.yrB * 100, 1) : '-';
        return [p.code, p.name || '-', p.dept || '未定', p.owner || '未定', p.stage || '未定',
          num(p.cr, 1), num(p.totR, 1), yr].join('|');
      }));
  }

  function detailText(key, budget) {
    var lines;
    try {
      lines = detailLines(key);
    } catch (error) {
      return '';    // 明细是加分项，取不到就不带，别把整条 prompt 拖垮
    }
    if (!lines || lines.length < 2) return '';
    var limit = Math.min(AI_DETAIL_LIMIT, budget || AI_DETAIL_LIMIT);
    if (limit < 500) return '';     // 余量太小就不给明细，宁可少给也别挤掉输出要求
    var out = [], used = 0, i;
    for (i = 0; i < lines.length; i++) {
      if (out.length && used + lines[i].length + 1 > limit) break;
      out.push(lines[i]);
      used += lines[i].length + 1;
    }
    if (i < lines.length) out.push('（明细共 ' + (lines.length - 1) + ' 行，此处到第 ' + (out.length - 1) + ' 行为止）');
    return out.join('\n');
  }

  var AI_INSTRUCTIONS = [
    '【输出要求】',
    '1. 第一句先给整体判断，一句话说清现状与主要矛盾；随后用 4–6 条管理动作展开。',
    '2. 每条单独一行，以【标签】开头，标签 2–4 个字，如【超支】【督办】【预警】【治本】【数据】。',
    '3. 每条必须点名具体的项目号 / 科室 / 责任人，写清动作与责任方（谁、什么时候、做什么）；',
    '   责任方写岗位或科室（所长、PMO、化学研究一室、财务），不要写成「登录人」或 Admin 这类系统角色。',
    '4. 数字直接用上面数据里的原值，不要自己重算，更不要编造数据里没有的项目或人名。',
    '5. 要点段里「N 个……：a、b、c」的名单是节选，数量一律以「N 个」为准，不要按名单长度改写数量；',
    '   需要完整名单或某个项目 / 人的细节，去明细段查，不要凭印象补。',
    '6. 不要复述我给你的数据。判断要往前一步：分轻重缓急、指出根因、给出可执行动作。',
    '7. 明细段是用来点名的，不是用来抄的：只挑与判断直接相关的项目号 / 人名，不要罗列。',
    '8. 数据不足以支撑判断时，直接说明缺哪项数据、该由谁补，不要绕过去谈别的。',
    '9. 输出纯文本，一行一条，不要 markdown（** # - 这类符号都不要），不要表格。'
  ].join('\n');

  function buildPrompt(key, boardPrompt) {
    var rule = AI_RULE[key];
    if (!rule || !rule.text) return boardPrompt;   // 拿不到本页要点就退回看板原来那版 prompt
    var label = AI_LABELS[key] || key;
    var lines = ['你是制药企业研发项目管理专家。下面是一位管理者在自己可见范围内看到的真实看板数据。', '', '【本期口径】'];
    try {
      if (window.aiFacts) lines.push(window.aiFacts());
    } catch (error) {
      /* 口径摘要是加分项，拿不到就不带 */
    }
    lines.push('', '【「' + label + '」页要点】', rule.text);

    /* 服务端 MAX_PROMPT_CHARS = 8000，超了返回 422 而不是截断——整个面板直接失败。
       所以明细按剩余额度给：先留出已有段落和输出要求的位置，剩下的才是它的。 */
    var used = lines.join('\n').length + AI_INSTRUCTIONS.length + 40;
    var detail = detailText(key, AI_PROMPT_LIMIT - used);
    if (detail) {
      lines.push('', '【明细】当前账号可见范围内的全部原始记录，供点名用（要点段的口径优先于明细）。', detail);
    }
    lines.push('', AI_INSTRUCTIONS);
    return lines.join('\n');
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
      body: JSON.stringify({
        prompt: buildPrompt(key, String(prompt || '')),
        refresh: force,
        /* 缓存键用「页签 + 截止月 + 可见范围」在服务端算，跟数据无关：
           进页面读上次的结论，不重新调模型；点「重新分析」才带 refresh=true 重算。 */
        page: key || null,
        asOf: (window.S || {}).asOf || null
      })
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
      if (key) {
        delete AI_STATE[key];    // 有结论就以 AICACHE 为准，别再拦住重算
        AI_AT[key] = result.at || '';
      }
      return content;
    }).catch(function (error) {
      /* 记成失败，避免服务不可用时每次 render 都重打一遍。手动「重新分析」仍可重试。 */
      if (key) AI_STATE[key] = 'failed';
      /* 看板的 runAI 只在成功时 render，失败不刷，面板会一直停在「分析中…」；
         这里补一次，失败提示（或规则引擎兜底）才会露出来。 */
      if (window.render) window.render();
      throw error;
    });
  }

  function boardHTML(text) {
    /* 看板的 runAI 写 AICACHE 时是 esc() + <br>；读缓存这条路绕过了 runAI，
       得按同一口径格式化，否则换行会塌成一段、模型输出里的尖括号还会当标签渲染。 */
    var safe = window.esc ? window.esc(text) : String(text);
    return String(safe).replace(/\n/g, '<br>');
  }

  function loadCached(key) {
    /* 只读上次的结论，不调模型。看板每次 render 都会走 aiBox（切页面、改筛选都算一次），
       在这儿发起分析就等于「切一次页面算一次」。要不要重算交给用户点「重新分析」。 */
    AI_STATE[key] = 'loading';
    var query = '?page=' + encodeURIComponent(key) + '&asOf=' + encodeURIComponent((window.S || {}).asOf || '');
    fetch('/api/ai/analysis' + query, { credentials: 'same-origin' })
      .then(function (response) {
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.json();
      })
      .then(function (result) {
        if (result && result.content) {
          (window.AICACHE || (window.AICACHE = {}))[key] = boardHTML(cleanAI(result.content));
          AI_AT[key] = result.at || '';
          delete AI_STATE[key];
        } else {
          AI_STATE[key] = 'none';      // 这一页还没人分析过
        }
      })
      .catch(function () {
        AI_STATE[key] = 'none';        // 读缓存失败按「还没有结论」处理，面板照样给规则引擎兜底
      })
      .then(function () {
        if (window.render) window.render();
      });
  }

  function aiBox(key, gen) {
    /* 每次渲染都重取一次，筛选条件变了要点跟着变；gen 是纯计算，代价可忽略。 */
    captureRule(key, gen);

    /* 换了截止月就是另一份结论（缓存键里带 asOf）。看板切月时会清空 AICACHE，
       这两张表在桥接层，得跟着一起清，否则新月份永远停在旧状态上。 */
    var asOf = (window.S || {}).asOf || '';
    if (asOf !== lastAsOf) {
      lastAsOf = asOf;
      AI_STATE = {};
      AI_AT = {};
    }

    var cache = window.AICACHE || {};
    var content = cache[key];
    var state = AI_STATE[key];
    var rule = AI_RULE[key];
    if (!content && !state) loadCached(key);

    var pill, body;
    if (content) {
      pill = 'AI 分析';
      body = content;
    } else if (state === 'running') {
      pill = '分析中…';
      body = '正在按本页数据调用 AI，约需数秒…';
    } else if (state === 'failed') {
      pill = rule ? '规则引擎' : 'AI 不可用';
      body = rule
        ? rule.html + '<div class="sm muted" style="margin-top:6px">AI 分析暂不可用，以上是规则引擎按同一份数据给出的结论；可点右侧「重新分析」重试。</div>'
        : 'AI 分析暂时不可用，可点右侧「重新分析」重试。';
    } else if (state === 'none') {
      pill = rule ? '规则引擎' : '待分析';
      body = (rule ? rule.html : '') +
        '<div class="sm muted" style="margin-top:6px">本页还没有 AI 结论' +
        (rule ? '，以上是规则引擎按当前数据给出的结论' : '') +
        '；点右侧「重新分析」生成。</div>';
    } else {
      pill = '读取中…';
      body = '正在读取上次的分析结论…';
    }

    var stamp = content ? shortTime(AI_AT[key]) : '';
    return '<div class="ai"><h4>🔎 AI 分析结论 <span class="pill">' + pill + '</span>' +
      (stamp ? '<span class="sm muted" style="margin-left:8px;font-weight:400">分析于 ' + stamp + '</span>' : '') +
      '<span class="sp"></span>' +
      '<button class="btn gh" style="padding:3px 9px;font-size:11px" onclick="__aiReanalyze(\'' + key + '\')">重新分析</button></h4>' +
      '<div class="body">' + body + '</div></div>';
  }

  function startAI(key, force) {
    /* 只有「重新分析」按钮会走到这里；渲染路径一律只读缓存。 */
    if (AI_PANELS.indexOf(key) < 0 || AI_STATE[key] === 'running') return;
    AI_STATE[key] = 'running';
    activeAIKey = key;
    forceNextAI = !!force;
    if (window.render) window.render();   // 先把「分析中…」画出来，别让人以为按钮没反应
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
    /* 唯一触发真正分析的入口。渲染、切页面、切筛选都只读缓存，不调模型。 */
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
