/* 驾驶舱服务端桥接层。
 *
 * 看板 HTML 一个字未改；这里做十一件事：
 *   1. 预载：把服务端的状态写进 localStorage，让看板顶层初始化直接读到正确数据；
 *   2. 拦截：包装 localStorage.setItem，把写入同步到后端；
 *   3. 后置：按宜搭权限位覆盖 isAll/canEdit/canDirect，身份类展示（页头、批示人 / 反馈人、日志操作人）统一成登录人；
 *   4. AI 分析面板：改走服务端代理；渲染只读缓存，只有「重新分析」才调模型；
 *   5. AI 对话抽屉：页头右上角那颗按钮 + SSE 流式问答；
 *   6. 问题台账：描述列换行展示，去掉横向滚动条；
 *   7. 支出列取自月度累计支出底单时置灰，避免手填被静默顶掉；
 *   8. 问题 / 风险可以删除一行（软删除）；
 *   9. 导入前校验：底单类型选错、或缺列，先拦下来；
 *  10. 月度支出改成「每月导当月投入、服务端加和落库」，成本底单下架；
 *  11. 年度目标的「完成」判定不再受财务截止月约束。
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
  /* 行版本号，与 ROW_KEYS 同序。提交编辑时带上「我读到这一行时它是第几版」，
     服务端据此判断中途有没有别人改过；对不上就 409，让人刷新后重来。 */
  var ROW_VERSIONS = B.rowVersions || {};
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
  var holdOverride = false; // 接管合并期间为 true：看板自己那次 persist 只是中间态，先扣住
  var pending = 0;

  /* 导出文件名 → 该走哪个权限位。名字前缀由看板的各个导出函数固定生成。 */
  var EXPORT_RULES = [
    { prefix: '月度', category: 'report', flag: 'exportMonthly' },
    { prefix: '系统操作日志', category: 'log', flag: null }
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
      /* 页头的「截止」下拉已经撤掉，看板永远停在最新一个月。
         这里不能再沿用 state.asOf——那是上次会话存下来的旧月份，
         新数据导进来之后还停在老月份上，页面就一直显示旧口径。 */
      asOf: B.defaultMonth || state.asOf || '2026-08',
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

  function versionOf(dataset, index) {
    var list = ROW_VERSIONS[dataset] || [];
    return (index >= 0 && index < list.length) ? list[index] : null;
  }

  function bumpVersion(dataset, rowKey) {
    /* 自己刚写成功的那一版要记下来，否则同一次会话里连改两下，第二下就会撞上 409。 */
    var keys = ROW_KEYS[dataset] || [];
    var index = keys.indexOf(rowKey);
    var list = ROW_VERSIONS[dataset];
    if (index >= 0 && list && index < list.length) list[index] += 1;
  }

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
          changes.push({ dataset: name, rowKey: keys[index], patch: after[editKey],
            version: versionOf(name, index) });
        } else {
          changes.push({ dataset: name, rowKey: editKey, patch: after[editKey],
            version: versionOf(name, keys.indexOf(editKey)) });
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
    if (delta.changes.length) {
      post('/api/edits', { changes: delta.changes }).then(function () {
        delta.changes.forEach(function (item) { bumpVersion(item.dataset, item.rowKey); });
      }).catch(function (error) {
        /* 409 是「别人先改了」，不是故障。看板已经把新值画到屏幕上了，
           但库里不是这个值——必须让人看见，否则他会以为存上了。 */
        if (String(error && error.message).indexOf('已被其他人修改') >= 0) {
          notify('保存失败：这一行已被其他人修改。3 秒后自动刷新，请重新填写。', true);
          setTimeout(function () { location.reload(); }, 3000);
        }
      });
    }
  }

  function relabelLog(raw) {
    /* 看板的 log() 填的是 `S.role + '/' + (person 或 dept)`，操作人一列存下来是
       「科室主任/化学研究一室」这种角色串。服务端不校验这一列，改写只能在这儿做。
       日志页和导出的系统操作日志都读本地这份，所以要连着本地一起改。

       **只改本次会话新写的那几条**（下标 >= lastLogCount）。服务端下发的那些已经带着
       正确的操作人姓名了，从「日志按可见范围下发」之后它们还包含别人的记录——
       一律改写就会把所有人的操作都记到当前登录人头上（实测：吴明蓉改的两行
       在罗洪浪的日志页上显示成罗洪浪）。 */
    if (!BOOT.displayName) return raw;      // 拿不到姓名就保持原样，别写空
    var entries = parse(raw, null);
    if (!entries || !entries.length) return raw;
    return JSON.stringify(entries.map(function (entry, index) {
      return index < lastLogCount ? entry : Object.assign({}, entry, { who: BOOT.displayName });
    }));
  }

  function syncLog(raw) {
    var entries = parse(raw, []);
    if (!entries.length) { lastLogCount = 0; return; }
    var added = entries.slice(lastLogCount);
    lastLogCount = entries.length;
    if (added.length) post('/api/log', { entries: added });
  }

  function datasetLabel(name) {
    /* 屏幕上要出现的是用户自己选的那个「底单类型」，不是 issues 这种内部键名。
       底单名 → 数据集的对照就在看板的 IMPMAP 里，反向查一次；查不到就照原样显示。 */
    var map = window.IMPMAP || {};
    for (var type in map) {
      if (Object.prototype.hasOwnProperty.call(map, type) && map[type].key === name) return type;
    }
    return name;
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
      var done = '已保存到服务器：' + datasetLabel(name) + ' ' + result.rows + ' 行';
      if (result.spend) {
        /* 服务端按月度投入重算了项目支出并落库，浏览器里这份 D.projects 已经是旧的。
           不刷新的话页面显示的还是导入前的金额，看着就像「导入没生效」。 */
        notify(done + '；已重算 ' + result.spend.projects + ' 个项目的支出，正在刷新页面…');
        setTimeout(function () { location.reload(); }, 2500);
        return;
      }
      notify(done);
    });
  }

  function install() {
    store.setItem = function (key, value) {
      if (key && key.indexOf(OVERRIDE_PREFIX) === 0) {
        /* 导入的整表不落本地：本地副本会在下次加载时盖住服务端数据。 */
        if (holdOverride) return;   // 中间态，见 holdOverride 的说明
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
      /* 看板原版会清掉全部导入覆盖层和编辑然后整页重载。在服务端版里这个动作本来就
         做不到（数据在库里，不在浏览器），所以这里是空操作——但必须让人明确看到
         「什么都没发生」。原先只弹一个 2.8 秒就消失的 toast，太容易错过：
         按钮名字写着「恢复内置数据」，用户点完没看见提示会以为已经恢复了。 */
      window.modal('没有执行任何操作', '<div class="hint">' +
        '这个按钮来自单机版看板：当时数据存在你自己的浏览器里，点一下就能清空重来。' +
        '<br><br><b>现在数据在服务器上，所有人共用，一个人点按钮不可能、也不应该清掉大家的数据。' +
        '刚才什么都没有发生。</b></div>' +
        '<div class="ph2">真要回退，用这两条路</div>' +
        '<div class="plist">' +
        '<b>误导入整张底单</b>：服务端在每次整表导入前都自动存了覆盖前快照，' +
        '让管理员跑 <code>scripts/restore_snapshot.py</code> 按快照回退。<br>' +
        '<b>改错了某几行</b>：直接在页面上改回来。每次改动都记在操作日志里，' +
        '谁在什么时候改了什么都查得到。</div>' +
        '<div class="hint" style="margin-top:12px">注意：导入已经是「按主键增改」，' +
        '重新导一份底单不会把之前误删的行找回来——那种情况只能走快照。</div>');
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

    var nativeToast = window.toast;
    if (nativeToast) {
      window.toast = function (message) { return nativeToast.call(this, fixWording(message)); };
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
        return fixWording(nativeTbl.call(this, id, cols, rows, options));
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
    if (key === 'goals') {
      /* 只给对话抽屉用；六个分析面板没有「年度目标」这一页。 */
      return ['项目号|项目名称|科室|负责人|年度目标|计划完成日|实际完成日|是否按期|状态|计入考核'].concat(
        pick('visGoals', D.goals).map(function (g) {
          return [g.code, g.name || '-', g.dept || '-', g.owner || '-', g.goal || '-',
            g.planLast || '-', g.fin || '-', g.ontime || '-', g.status || '-', g.inKpi || '-'].join('|');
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

  function clipLines(lines, limit) {
    /* 按整行截断，不切半行——半行会让模型把残缺的项目号当成真的。 */
    var out = [], used = 0, i;
    for (i = 0; i < lines.length; i++) {
      if (out.length && used + lines[i].length + 1 > limit) break;
      out.push(lines[i]);
      used += lines[i].length + 1;
    }
    if (i < lines.length) out.push('（明细共 ' + (lines.length - 1) + ' 行，此处到第 ' + (out.length - 1) + ' 行为止）');
    return out.join('\n');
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
    return clipLines(lines, limit);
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
      repaint();
      throw error;
    });
  }

  function boardHTML(text) {
    /* 看板的 runAI 写 AICACHE 时是 esc() + <br>；读缓存这条路绕过了 runAI，
       得按同一口径格式化，否则换行会塌成一段、模型输出里的尖括号还会当标签渲染。 */
    var safe = window.esc ? window.esc(text) : String(text);
    return String(safe).replace(/\n/g, '<br>');
  }

  var repaintPending = false;

  function repaint() {
    /* 看板 render() 的第一行是 `REG = {}`，而弹窗里每颗按钮的 onclick 都是 `fire('rNNN')`
       ——从 REG 取回调。所以弹窗开着的时候 render 一次，弹窗上的「保存」「撤销本条修改」
       就全成了哑巴：fire 取不到回调，静默什么都不做，连 toast 都没有。
       读缓存是后台动作，不该把用户正在填的表单打废：先记账，等弹窗关了再画。 */
    var mask = document.getElementById('mask');
    if (mask && mask.classList.contains('on')) { repaintPending = true; return; }
    repaintPending = false;
    if (window.render) window.render();
  }

  function guardModalRepaint() {
    var nativeClose = window.closeModal;
    if (!nativeClose) return;
    window.closeModal = function () {
      var result = nativeClose.apply(this, arguments);
      if (repaintPending) repaint();
      return result;
    };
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
      .then(repaint);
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
    /* 「AI设置」按钮原来是让人填模型地址的，配置改到后端之后这个入口没意义了。
       但它的位置（页头右上角）正好，所以不摘掉，改造成对话抽屉的入口。
       它在 boot() 里按函数值绑过 onclick，所以要直接改 onclick，不能只换 window.aiSettings。 */
    var button = document.getElementById('btnAI');
    if (button) {
      button.textContent = '🤖 AI 助手';
      button.onclick = openChat;
      button.title = '就当前可见范围内的看板数据提问';
    }

    /* runAI 保持看板原样——prompt 拼装与「AI分析」日志都靠它，只换掉它调用的 callLocalAI。 */
    window.aiSettings = function () { notify('AI 服务由后端统一配置，无需在此设置。'); };
    window.callLocalAI = requestAI;
    window.aiBox = aiBox;
    /* 唯一触发真正分析的入口。渲染、切页面、切筛选都只读缓存，不调模型。 */
    window.__aiReanalyze = function (key) { startAI(key, true); };
  }

  /* ---------- 5. AI 对话抽屉 ---------- */

  /* 分析面板是「系统替你看六页数据」，对话是「你自己问」。两者共用同一份可见数据，
     但走不同接口：面板读缓存，对话每次都实时调模型（同一个问题不会问第二遍，缓存没意义）。
     答案边生成边显示——一段完整回答十几秒，等全好再显示会让人以为卡死。 */

  var CHAT_CONTEXT_LIMIT = 58000;    // 服务端 MAX_CONTEXT_CHARS = 60000，留点余量
  var CHAT_HISTORY_TURNS = 10;       // 服务端上限 12 条，这里按「轮」算，一轮两条
  var CHAT_SECTIONS = [
    { key: 'cost', title: '项目主数据（含预算使用率）' },
    { key: 'goals', title: '年度目标' },
    { key: 'issues', title: '问题闭环' },
    { key: 'risk', title: '风险预警' },
    { key: 'staff', title: '科室编制与人员名册' }
  ];
  var CHAT_EXAMPLES = [
    '哪些项目立项预算超支了？分别超了多少',
    '现在最该督办的三件事是什么',
    '有哪些问题已经过了目标闭环月还没闭环',
    '各科室的项目数和人数对不对得上'
  ];

  var chat = { open: false, controller: null, history: [], lastFocus: null };

  function chatContext() {
    /* 明细一律走 detailLines —— 它读的是 visProjects()/visIssues() 这些可见范围函数，
       而且 D 已经套过编辑覆盖层和月度累计，跟用户屏幕上的数字是同一份。
       在这儿另算一遍聚合就是两套口径，模型说的数会和面板对不上。 */
    var parts = [];
    try {
      if (window.aiFacts) parts.push('【口径】（汇总数字以这一段为准）\n' + window.aiFacts());
    } catch (error) { /* 口径摘要取不到就不带，明细照给 */ }

    var budget = CHAT_CONTEXT_LIMIT - parts.join('\n\n').length;
    CHAT_SECTIONS.forEach(function (section) {
      if (budget < 500) return;
      var lines;
      try {
        lines = detailLines(section.key);
      } catch (error) {
        return;
      }
      if (!lines || lines.length < 2) return;
      var text = clipLines(lines, budget);
      parts.push('【' + section.title + '】\n' + text);
      budget -= text.length + section.title.length + 6;
    });
    return parts.join('\n\n');
  }

  /* ---- markdown → DOM ---- */

  /* 模型会输出小标题、要点、加粗和表格。面板那边是纯文本渲染所以直接剥掉标记，
     抽屉这边自己控制渲染，值得认真画。一律用 createElement/textContent 拼，
     不碰 innerHTML —— 正文里带尖括号的原始数据不该有机会变成标签。 */
  function mdInline(target, source) {
    var text = String(source == null ? '' : source);
    var pattern = /(\*\*[^*\n]+?\*\*|`[^`\n]+?`)/g;
    var cursor = 0, match;
    while ((match = pattern.exec(text))) {
      if (match.index > cursor) target.appendChild(document.createTextNode(text.slice(cursor, match.index)));
      var token = match[0];
      var bold = token.slice(0, 2) === '**';
      var node = document.createElement(bold ? 'strong' : 'code');
      node.textContent = bold ? token.slice(2, -2) : token.slice(1, -1);
      target.appendChild(node);
      cursor = match.index + token.length;
    }
    if (cursor < text.length) target.appendChild(document.createTextNode(text.slice(cursor)));
  }

  function mdCells(line) {
    return String(line || '').trim().replace(/^\|/, '').replace(/\|$/, '').split('|')
      .map(function (cell) { return cell.trim(); });
  }

  function mdIsSeparator(line) {
    if (!line || line.indexOf('|') < 0) return false;
    var cells = mdCells(line);
    return cells.length > 0 && cells.every(function (cell) { return /^:?-{3,}:?$/.test(cell); });
  }

  function mdTable(target, headerLine, rows) {
    var wrap = document.createElement('div');
    wrap.className = 'cx-table';
    var table = document.createElement('table');
    var head = document.createElement('tr');
    var headers = mdCells(headerLine);
    headers.forEach(function (cell) {
      var th = document.createElement('th');
      mdInline(th, cell);
      head.appendChild(th);
    });
    var thead = document.createElement('thead');
    thead.appendChild(head);
    var tbody = document.createElement('tbody');
    rows.forEach(function (row) {
      var tr = document.createElement('tr');
      mdCells(row).slice(0, headers.length).forEach(function (cell) {
        var td = document.createElement('td');
        mdInline(td, cell);
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });
    table.appendChild(thead);
    table.appendChild(tbody);
    wrap.appendChild(table);
    target.appendChild(wrap);
  }

  function renderMarkdown(target, markdown) {
    var lines = String(markdown == null ? '' : markdown).replace(/\r/g, '').split('\n');
    while (target.firstChild) target.removeChild(target.firstChild);
    var i = 0;
    while (i < lines.length) {
      var line = lines[i];
      if (!line.trim()) { i += 1; continue; }

      var heading = line.match(/^\s*(#{1,4})\s+(.+?)\s*$/);
      if (heading) {
        var h = document.createElement(heading[1].length >= 3 ? 'h5' : 'h4');
        mdInline(h, heading[2]);
        target.appendChild(h);
        i += 1;
        continue;
      }

      if (line.indexOf('|') >= 0 && mdIsSeparator(lines[i + 1])) {
        var header = line, rows = [];
        i += 2;
        while (i < lines.length && lines[i].trim() && lines[i].indexOf('|') >= 0) rows.push(lines[i++]);
        mdTable(target, header, rows);
        continue;
      }

      if (/^\s*([-*+]|\d+[.、])\s+/.test(line)) {
        var ordered = /^\s*\d+[.、]\s+/.test(line);
        var list = document.createElement(ordered ? 'ol' : 'ul');
        while (i < lines.length) {
          var item = lines[i].match(/^\s*(?:[-*+]|\d+[.、])\s+(.+)$/);
          if (!item) break;
          var li = document.createElement('li');
          mdInline(li, item[1]);
          list.appendChild(li);
          i += 1;
        }
        target.appendChild(list);
        continue;
      }

      var paragraph = document.createElement('p');
      var first = true;
      while (i < lines.length && lines[i].trim() &&
             !/^\s*(#{1,4}\s|[-*+]\s|\d+[.、]\s)/.test(lines[i]) &&
             !(lines[i].indexOf('|') >= 0 && mdIsSeparator(lines[i + 1]))) {
        if (!first) paragraph.appendChild(document.createTextNode(' '));
        mdInline(paragraph, lines[i].trim());
        first = false;
        i += 1;
      }
      if (first) { i += 1; continue; }   // 一行都没吃进去就别死循环
      target.appendChild(paragraph);
    }
  }

  /* ---- 抽屉 ---- */

  var CHAT_CSS = [
    '#cxMask{position:fixed;inset:0;background:rgba(20,40,60,.35);z-index:70;display:none}',
    '#cxMask.on{display:block}',
    '#cx{position:fixed;top:0;right:0;bottom:0;width:min(520px,94vw);background:#fff;z-index:71;',
    '    display:none;flex-direction:column;box-shadow:-8px 0 30px rgba(0,0,0,.18)}',
    '#cx.on{display:flex}',
    '#cx .cx-head{padding:12px 16px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:10px}',
    '#cx .cx-head h3{margin:0;font-size:14.5px;color:var(--blue)}',
    '#cx .cx-head p{margin:2px 0 0;font-size:11px;color:var(--mut)}',
    '#cx .cx-x{margin-left:auto;cursor:pointer;border:0;background:none;color:var(--mut);font-size:20px;line-height:1}',
    '#cx .cx-eg{padding:9px 16px;border-bottom:1px solid var(--line);display:flex;flex-wrap:wrap;gap:6px;background:var(--bg)}',
    '#cx .cx-eg button{border:1px solid var(--line);background:#fff;color:var(--blue2);border-radius:12px;',
    '    padding:3px 10px;font-size:11px;cursor:pointer}',
    '#cx .cx-eg button:hover{background:var(--xlblue)}',
    '#cx .cx-msgs{flex:1;overflow:auto;padding:14px 16px;display:flex;flex-direction:column;gap:10px}',
    '#cx .cx-m{font-size:12.5px;line-height:1.65;border-radius:8px;padding:9px 12px;max-width:100%;word-break:break-word}',
    '#cx .cx-m.user{background:var(--blue2);color:#fff;align-self:flex-end;max-width:85%;white-space:pre-wrap}',
    '#cx .cx-m.bot{background:var(--xlblue);border:1px solid #cfe2f5;color:var(--txt)}',
    '#cx .cx-m.note{background:#fff;border:1px dashed var(--line);color:var(--mut);font-size:11.5px}',
    '#cx .cx-m.err{background:#fbe6e5;border:1px solid #f0c8c6;color:#a93b37}',
    '#cx .cx-m p{margin:0 0 6px} #cx .cx-m p:last-child{margin-bottom:0}',
    '#cx .cx-m h4,#cx .cx-m h5{margin:8px 0 4px;font-size:12.5px;color:var(--blue)}',
    '#cx .cx-m ul,#cx .cx-m ol{margin:4px 0;padding-left:20px} #cx .cx-m li{margin:2px 0}',
    '#cx .cx-m code{background:rgba(31,92,153,.1);border-radius:3px;padding:0 4px;font-size:11.5px}',
    '#cx .cx-table{overflow-x:auto;margin:6px 0}',
    '#cx .cx-table table{font-size:11.5px;background:#fff;border:1px solid var(--line)}',
    '#cx .cx-table th{position:static;padding:4px 8px;cursor:default;white-space:nowrap}',
    '#cx .cx-table td{padding:4px 8px}',
    '#cx .cx-dots i{display:inline-block;width:5px;height:5px;margin-right:3px;border-radius:50%;',
    '    background:var(--blue3);animation:cxb 1s infinite alternate}',
    '#cx .cx-dots i:nth-child(2){animation-delay:.2s} #cx .cx-dots i:nth-child(3){animation-delay:.4s}',
    '@keyframes cxb{from{opacity:.25}to{opacity:1}}',
    '#cx .cx-foot{border-top:1px solid var(--line);padding:10px 16px}',
    '#cx textarea{width:100%;box-sizing:border-box;border:1px solid var(--line);border-radius:6px;',
    '    padding:8px 10px;font-size:12.5px;font-family:inherit;resize:vertical;min-height:58px}',
    '#cx .cx-act{display:flex;align-items:center;gap:8px;margin-top:8px}',
    '#cx .cx-act .sm{margin-left:auto;color:var(--mut);font-size:11px}',
    '#cx .cx-stop{display:none} #cx.busy .cx-stop{display:inline-block}',
    '#cx.busy .cx-send{display:none}'
  ].join('\n');

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function buildChat() {
    var style = el('style');
    style.textContent = CHAT_CSS;
    document.head.appendChild(style);

    var mask = el('div');
    mask.id = 'cxMask';
    mask.onclick = closeChat;

    var box = el('aside');
    box.id = 'cx';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-label', 'AI 助手');

    var head = el('div', 'cx-head');
    var title = el('div');
    title.appendChild(el('h3', null, '🤖 AI 助手'));
    title.appendChild(el('p', null, '只读当前可见范围内的看板数据；结论仅供参考，不写回底单。'));
    var close = el('button', 'cx-x', '×');
    close.type = 'button';
    close.title = '关闭';
    close.onclick = closeChat;
    head.appendChild(title);
    head.appendChild(close);

    var examples = el('div', 'cx-eg');
    CHAT_EXAMPLES.forEach(function (question) {
      var item = el('button', null, question);
      item.type = 'button';
      item.onclick = function () { sendChat(question); };
      examples.appendChild(item);
    });

    var messages = el('div', 'cx-msgs');
    messages.id = 'cxMsgs';

    var foot = el('div', 'cx-foot');
    var input = el('textarea');
    input.id = 'cxInput';
    input.maxLength = 1000;
    input.placeholder = '问点什么…（Enter 发送，Shift+Enter 换行）';
    input.onkeydown = function (event) {
      if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendChat(); }
    };
    var actions = el('div', 'cx-act');
    var send = el('button', 'btn cx-send', '发送');
    send.type = 'button';
    send.onclick = function () { sendChat(); };
    var stop = el('button', 'btn gh cx-stop', '停止生成');
    stop.type = 'button';
    stop.onclick = function () { if (chat.controller) chat.controller.abort(); };
    var clear = el('button', 'btn gh', '清空');
    clear.type = 'button';
    clear.onclick = clearChat;
    actions.appendChild(send);
    actions.appendChild(stop);
    actions.appendChild(clear);
    actions.appendChild(el('span', 'sm', '最多 1000 字'));
    foot.appendChild(input);
    foot.appendChild(actions);

    box.appendChild(head);
    box.appendChild(examples);
    box.appendChild(messages);
    box.appendChild(foot);
    document.body.appendChild(mask);
    document.body.appendChild(box);

    document.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && chat.open) closeChat();
    });
    clearChat();
  }

  function chatMsg(kind, text) {
    var node = el('div', 'cx-m ' + kind);
    if (text != null) node.textContent = text;
    var list = document.getElementById('cxMsgs');
    list.appendChild(node);
    list.scrollTop = list.scrollHeight;
    return node;
  }

  function chatBusy(busy) {
    document.getElementById('cx').classList.toggle('busy', !!busy);
    document.getElementById('cxInput').disabled = !!busy;
  }

  function openChat() {
    chat.lastFocus = document.activeElement;
    chat.open = true;
    document.getElementById('cxMask').classList.add('on');
    document.getElementById('cx').classList.add('on');
    document.getElementById('cxInput').focus();
  }

  function closeChat() {
    /* 关抽屉就把没写完的流掐掉：留着它跑完既费额度，回来也没人看。 */
    if (chat.controller) chat.controller.abort();
    chat.open = false;
    document.getElementById('cxMask').classList.remove('on');
    document.getElementById('cx').classList.remove('on');
    if (chat.lastFocus && chat.lastFocus.focus) chat.lastFocus.focus();
  }

  function clearChat() {
    if (chat.controller) chat.controller.abort();
    chat.history = [];
    var list = document.getElementById('cxMsgs');
    while (list.firstChild) list.removeChild(list.firstChild);
    chatMsg('note', '可以问项目进度、预算超支、年度目标、问题闭环、风险和人员编制。' +
      '我只看得到你当前可见范围内的数据（' + (BOOT.displayName || '当前账号') + '·' + (BOOT.role || '—') + '）。');
    chatBusy(false);
  }

  function chatDelta(answer, payload) {
    answer.dataset.md = (answer.dataset.md || '') + (payload.text || '');
    renderMarkdown(answer, answer.dataset.md);
    var list = document.getElementById('cxMsgs');
    list.scrollTop = list.scrollHeight;
  }

  function chatEvent(block, answer) {
    /* SSE 一块是「event: x\ndata: {...}」，两个换行分块。 */
    var lines = block.split('\n');
    var name = '', data = '';
    lines.forEach(function (line) {
      if (line.indexOf('event:') === 0) name = line.slice(6).trim();
      else if (line.indexOf('data:') === 0) data = line.slice(5).trim();
    });
    if (!name || !data) return '';
    var payload;
    try { payload = JSON.parse(data); } catch (error) { return ''; }
    if (name === 'delta') chatDelta(answer, payload);
    if (name === 'error') {
      answer.classList.remove('bot');
      answer.classList.add('err');
      if (!answer.dataset.md) answer.textContent = payload.message || 'AI 服务暂不可用。';
      else renderMarkdown(answer, answer.dataset.md + '\n\n（本次回答未完整生成：' + (payload.message || '未知错误') + '）');
    }
    return name;
  }

  function sendChat(override) {
    if (chat.controller) return;      // 上一条还在跑，别并发打模型
    var input = document.getElementById('cxInput');
    var question = String(override || input.value || '').trim();
    if (!question) { input.focus(); return; }
    if (!override) input.value = '';
    if (!chat.open) openChat();

    chatMsg('user', question);
    var answer = chatMsg('bot');
    var dots = el('span', 'cx-dots');
    dots.appendChild(el('i'));
    dots.appendChild(el('i'));
    dots.appendChild(el('i'));
    answer.appendChild(dots);
    answer.appendChild(document.createTextNode(' 正在读当前看板数据…'));

    var controller = new AbortController();
    chat.controller = controller;
    chatBusy(true);
    var failed = false;

    fetch('/api/ai/chat', {
      method: 'POST',
      credentials: 'same-origin',
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question: question,
        context: chatContext(),
        history: chat.history,
        page: (window.S || {}).page || null,
        asOf: (window.S || {}).asOf || null
      })
    }).then(function (response) {
      if (!response.ok || !response.body) {
        return response.json().catch(function () { return {}; }).then(function (payload) {
          throw new Error(payload.detail || (response.status === 401
            ? '登录状态已失效，请重新从钉钉打开驾驶舱。' : 'AI 服务暂不可用（HTTP ' + response.status + '）。'));
        });
      }
      /* 只清累计文本，不动「正在读当前看板数据…」那行占位：首块实测要等两三秒
         （19500 字上下文），提前清掉会空着一个气泡，看着像卡住了。
         第一块 delta 到达时 renderMarkdown 会把占位一起换掉。 */
      answer.dataset.md = '';
      var reader = response.body.getReader();
      var decoder = new TextDecoder('utf-8');
      var buffer = '';
      function pump() {
        return reader.read().then(function (result) {
          if (result.done) {
            if (buffer.trim() && chatEvent(buffer, answer) === 'error') failed = true;
            return;
          }
          buffer += decoder.decode(result.value, { stream: true });
          var cut = buffer.indexOf('\n\n');
          while (cut !== -1) {
            if (chatEvent(buffer.slice(0, cut), answer) === 'error') failed = true;
            buffer = buffer.slice(cut + 2);
            cut = buffer.indexOf('\n\n');
          }
          return pump();
        });
      }
      return pump();
    }).catch(function (error) {
      failed = true;
      if (error && error.name === 'AbortError') {
        answer.classList.remove('bot');
        answer.classList.add('note');
        if (!answer.dataset.md) answer.textContent = '本次回答已停止。';
        else renderMarkdown(answer, answer.dataset.md + '\n\n（已停止生成）');
        return;
      }
      answer.classList.remove('bot');
      answer.classList.add('err');
      answer.textContent = error && error.message ? error.message : 'AI 服务暂不可用，请稍后重试。';
    }).then(function () {
      var text = String(answer.dataset.md || '').trim();
      /* 只有完整回答才进历史：把半截的答案带进下一轮，模型会顺着错的往下说。 */
      if (!failed && text) {
        chat.history = chat.history
          .concat([{ role: 'user', content: question }, { role: 'assistant', content: text }])
          .slice(-CHAT_HISTORY_TURNS * 2);
      }
      chat.controller = null;
      chatBusy(false);
      if (chat.open) document.getElementById('cxInput').focus();
    });
  }

  /* ---------- 10. 月度支出：每月导当月投入，服务端加和 ---------- */

  /* 口径 2026-09-18 改定。原来是这样的：月度底单存累计数（年度累计 / 项目累计），
     页面每次加载跑 applyMonthly() 取当月那一行盖到项目上——**只改内存不落库**。
     直接查底单表、走接口、AI 读到的都还是上一轮的数，和页面对不上。

     现在：底单每行 = 某项目某月的**当月投入**；年度支出、项目累计支出由服务端加和
     （data/spend.py），导入时就写回 projects。前端不再算，只负责别把旧口径的文件导进来。 */

  var MONTHLY_TYPE = '月度累计支出底单';
  var LEGACY_MONTHLY_COLS = ['年度累计支出(万元)', '项目累计支出(万元)'];
  var COST_TYPE = '成本底单';

  function monthsInCsv(text) {
    /* 只看月份那一列，够判断这次导入会盖掉哪几个月。 */
    if (!window.parseCSV) return [];
    var rows = window.parseCSV(String(text || ''));
    if (rows.length < 2) return [];
    var at = rows[0].map(window.normHdr).indexOf(window.normHdr('月份(YYYY-MM)'));
    if (at < 0) return [];
    var seen = {};
    rows.slice(1).forEach(function (row) {
      var ym = String(row[at] == null ? '' : row[at]).trim();
      if (ym) seen[ym] = (seen[ym] || 0) + 1;
    });
    return Object.keys(seen).sort().map(function (ym) { return { ym: ym, rows: seen[ym] }; });
  }

  function overwriteWarning(type, text) {
    /* 月度底单按 项目代码 + 月份 覆盖。导 9 月不会碰 8 月，但把月份填错、
       或者拿旧模板重导，就会静默盖掉那个月已有的数——年度支出是各月加起来的，
       盖错一个月，总数就少一截，页面上看不出来。 */
    if (type !== MONTHLY_TYPE) return null;
    var coming = monthsInCsv(text);
    if (!coming.length) return null;
    var have = {};
    ((window.D || {}).monthly || []).forEach(function (row) {
      if (row.ym) have[row.ym] = (have[row.ym] || 0) + 1;
    });
    var hit = coming.filter(function (item) { return have[item.ym]; });
    if (!hit.length) return null;
    return hit.map(function (item) {
      return item.ym + '（库里 ' + have[item.ym] + ' 行，文件里 ' + item.rows + ' 行）';
    });
  }

  function retypeMonthlyColumns() {
    var cfg = (window.IMPMAP || {})[MONTHLY_TYPE];
    if (!cfg) return;
    /* 重建而不是改键：这个对象的键序就是导出的列序。 */
    cfg.m = { '项目代码': 'code', '月份(YYYY-MM)': 'ym', '本月投入(万元)': 'amt' };
    if (window.NUMF) window.NUMF.amt = 1;      // 不登记就会当字符串存进去
  }

  function retireCostLedger() {
    /* 成本底单页面上没有任何地方读它（只有数据中心统计行数），值全是从项目主数据
       现算的。下架入口，库里 201 行保留不动——里面的期初已经搬进项目主数据了。 */
    if (window.IMPMAP) delete window.IMPMAP[COST_TYPE];
  }

  function stopClientSideMonthly() {
    /* 加和搬到服务端之后，这个函数再跑就是拿旧口径的字段去盖服务端算好的值。
       月度行现在没有 cum/tcum，它其实什么也盖不动，但留着会让人以为前端还在算。 */
    window.applyMonthly = function () {};
  }

  function legacyMonthlyFile(header) {
    /* 老文件给的是累计数。按当月投入加和的话，一份 1-8 月累计会被当成「8 月一个月花的」，
       年度支出直接翻好几倍——静默、且差一个量级，必须挡死。

       不看用户选了哪张底单：2026-09-17 那次事故就是把月度文件导进了项目主数据，
       所以按文件自身的特征判。项目主数据也有「项目累计支出(万元)」这一列，因此要两列
       都在、而且总列数很少才算命中——21 列的项目主数据文件不会被误伤。 */
    if (header.length > 6) return '';
    var seen = {};
    header.forEach(function (col) { seen[col] = 1; });
    var hit = LEGACY_MONTHLY_COLS.filter(function (col) { return seen[window.normHdr(col)]; });
    if (hit.length < LEGACY_MONTHLY_COLS.length) return '';
    return '这份文件是<b>累计口径</b>的老格式月度支出（有「' + esc(hit.join('」「')) + '」列）。' +
      '<div class="ph2">现在要的是什么</div><div class="plist">' +
      '每月导一次<b>当月投入</b>：项目代码 ｜ 月份(YYYY-MM) ｜ 本月投入(万元)<br>' +
      '年度支出和项目累计支出由服务端把各月加起来，不用再给累计数。</div>' +
      '<div class="hint" style="margin-top:12px">直接导进去的话，一份「1-8月累计」会被当成' +
      '「8月一个月花的」，年度支出会翻好几倍，而且不会报错。' +
      '在「' + esc(MONTHLY_TYPE) + '」上点「下载全量数据」就能看到新格式。</div>';
  }

  /* ---------- 6. 问题台账：描述列换行展示 ---------- */

  var STALE_HINTS = [
    {
      /* V6 是单机版，编辑只落 localStorage，所以原文写「只保存在本机浏览器」。
         现在编辑经桥接层落 board_row_edits，这句话会让人以为白改了——用户就是这么问的。 */
      from: '修改只保存在本机浏览器（覆盖层），不改动底单原文件；导出与日志会体现。',
      to: '修改即时保存到服务器，所有人可见；原始底单保留，误改可再填一次改回来。'
    },
    {
      /* 口径改了：底单存当月投入，年度/累计由服务端加和。 */
      from: '<b>月度累计支出</b>用「月度累计支出底单」，按 项目代码 + 月份 导入，切到对应月份即生效。',
      to: '<b>月度支出</b>每月导一次「本月投入」（项目代码 ｜ 月份 ｜ 本月投入），' +
        '年度支出与项目累计支出由服务端把各月加起来算，导完即生效。'
    },
    {
      from: '导入只影响本机浏览器，不改动原始底单文件。',
      to: '导入会整表覆盖服务器上的底单，所有人可见；覆盖前系统自动留一份快照可回退。'
    },
    {
      /* 编辑年度目标那个「状态」下拉是只写不读的：全站的表格与统计都用
         `实际完成日 + 计划完成日` 推「达成情况」，g.status 在看板脚本里只被这个下拉
         自己读一次（回显选中项），此外只进底单导出。不写明白的话，选了「滞后完成」
         保存、表格里的「达成情况」却纹丝不动，看上去就像没存上——用户就是这么问的。 */
      from: '清空实际完成日即视为未完成。',
      to: '清空实际完成日即视为未完成。表格里的「达成情况」由 计划完成日 + 实际完成日 推出；'
        + '这里的「状态」只写进底单导出，不影响表格与统计。'
    }
  ];

  /* 按钮文字 → 从哪个出口的 html 里摘掉。看板这些按钮既没 id 也没类名，
     onclick 又是 fire('rNNN') 这种每次都变的动态 id，只能按文字摘。 */
  var DROP_BUTTONS = [
    /* 「撤销本项目修改」：它紧挨着「保存」，字面像是撤销刚才那一次改动，实际是
       `delete EDITS.projects[code]` —— 把这个项目**历史上所有**编辑一次清光再整页重载，
       而且没有二次确认。用户认为没必要，摘掉。 */
    '撤销本项目修改',
    /* 「撤销本条修改」：同上，作用域是一条年度目标。在表单系统里「把我对这条记录的
       修改全部退回去」本来就不是一个动作——记录只有当前值，要改回去就再填一次。 */
    '撤销本条修改',
    /* 「恢复内置数据」：单机版用来清空浏览器里的数据重来。服务端版数据在库里、所有人共用，
       这个动作做不到也不该做，按钮早就是空操作了——留着只是个看着吓人的清库开关。
       整颗摘掉。window.resetImport 仍替换成说明框，防止别的入口（控制台、以后新版看板）
       调到看板原版那个真会清数据的实现。 */
    '恢复内置数据'
  ];

  /* 按角色名写死的提示。看板是单机版时 canEdit() 就是「PMO 或项目负责人」的同义词，
     现在判据换成了宜搭权限位——科室主任只要有「填报任务 / 问题」就能编辑，Admin 也能下达批示。
     再按角色名说话就是在误导人去要一个他并不需要的角色。 */
  var TEXT_FIXES = [
    /* 这一条同时覆盖「需 PMO 或项目负责人角色才能编辑」与「双击编辑需 PMO 或项目负责人角色」。 */
    { from: '需 PMO 或项目负责人角色', to: '需「填报任务 / 问题」权限' },
    { from: '只有董事长 / 所长可下达批示。', to: '需「下达批示」权限才能下达批示。' },
    /* 模型早就搬到服务端了，不是「本地 AI」。 */
    { from: '正在调用本地 AI…', to: '正在调用 AI，稍候…' },
    /* 编辑现在落服务器；localStorage 只是个镜像，跟用户说「本地存储已满」毫无意义。 */
    { from: '保存失败：本地存储已满', to: '保存失败，请刷新页面确认这次修改是否已生效' }
  ];

  function fixWording(text) {
    if (typeof text !== 'string') return text;
    TEXT_FIXES.forEach(function (fix) { text = text.split(fix.from).join(fix.to); });
    return text;
  }

  function fixScopeDeadEnd() {
    /* 科室/负责人解析不出来时，看板会让人「在右上角选择科室」——可右上角那个下拉
       已经被换成只读徽章了，照着做根本做不到。只有真的解析不出来时才装这个补丁。 */
    var stuck = (BOOT.scope === 'dept' && !BOOT.dept) || (BOOT.scope === 'own' && !BOOT.person);
    if (!stuck) return;
    var nativeRender = window.render;
    if (!nativeRender) return;
    var need = BOOT.scope === 'dept' ? '所属科室' : '本人身份';
    window.render = function () {
      var result = nativeRender.apply(this, arguments);
      var wrap = document.getElementById('wrap');
      if (wrap && wrap.innerHTML.indexOf('请在右上角选择') >= 0) {
        wrap.innerHTML = '<div class="hint">未能识别你的' + need +
          '，因此没有可见的项目。请联系管理员在宜搭「FZ-权限配置表维护」中确认你的授权，' +
          '科室则取自钉钉通讯录。</div>';
      }
      return result;
    };
  }

  function fixStaleHints() {
    /* 这些文案和按钮在看板里都是拼死的字符串，没有 id 也没有类名可以单独抓，
       所以在页面出口上统一处理：人员、问题、数据中心三页各带一行「截止」小字，
       导入面板在数据中心页，编辑弹窗走 modal()。 */
    ['pgStaff', 'pgIssues', 'pgData'].forEach(function (name) {
      var native = window[name];
      if (!native) return;
      window[name] = function () { return cleanHTML(native.apply(this, arguments)); };
    });
    var nativeModal = window.modal;
    if (nativeModal) {
      window.modal = function (title, html, wide) {
        return nativeModal.call(this, title, cleanHTML(html), wide);
      };
    }
  }

  /* KPI 小卡底下那行小字「截止 2026-08」在人员、问题、数据中心三页各有一处，数据中心那处
     还写成「截止 X（成本）/ 2026-08（进度）」——V6 交付时成本只到 6 月，所以两个口径分开报。
     月份现在只有一个值，左下角已经写了，卡片上再报一遍是噪音，整块删掉。
     甘特图上那句「截止 X」不动：那是红虚线的标注，属于图上的标尺，不是重复报日期。 */
  var ASOF_SUB = /<div class="sub">截止 [0-9]{4}-[0-9]{2}(（成本）[/] ?[0-9]{4}-[0-9]{2}（进度）)?<[/]div>/g;

  /* 成本底单下架：导入下拉是 Object.keys(IMPMAP) 生成的，删掉键就没了；
     但数据中心的底单清单和导出按钮是写死的字符串，只能在出口摘。 */
  var COST_ROW = /<tr[^>]*>(?:(?!<[/]tr>)[\s\S])*?成本底单(?:(?!<[/]tr>)[\s\S])*?<[/]tr>/g;
  var COST_EXPORT = /<button[^>]*expCsv\('cost'\)[^>]*>[^<]*<[/]button>\s*/g;

  function cleanHTML(html) {
    if (typeof html !== 'string') return html;
    html = html.replace(ASOF_SUB, '').replace(COST_ROW, '').replace(COST_EXPORT, '');
    html = fixWording(html);
    STALE_HINTS.forEach(function (hint) { html = html.split(hint.from).join(hint.to); });
    DROP_BUTTONS.forEach(function (label) {
      html = html.replace(new RegExp('<button[^>]*>' + label + '</button>\\s*', 'g'), '');
    });
    return html;
  }

  /* ---------- 7. 支出两列置灰：值由服务端加和得出 ---------- */

  /* 「年度支出」「项目累计支出」现在是服务端按月度投入算出来写进底单的（data/spend.py），
     手填进去，下次导月度支出就被重算顶掉，而且不报错、不提示。所以只要这个项目在月度
     底单里有行，这两格一律置灰；一行都没有的项目（AM059-A 这种）照旧能手填。 */
  var SPEND_FIELDS = [
    { id: 'ep_yrS', label: '年度支出' },
    { id: 'ep_totS', label: '项目累计支出' }
  ];

  /* 项目主数据把两个立项合成一个代码，月度底单按财务的成本代码分开记。
     和服务端 data/spend.py 的 MERGED_CODES 是同一张表，改一处要改两处。 */
  var MERGED_CODES = {
    'CR287/CA288': ['CR287', 'CA288'],
    'MT002-2/3': ['MT002-2', 'MT002-3']
  };

  function hasMonthlyRow(code) {
    var codes = MERGED_CODES[code] || [code];
    var rows = (window.D || {}).monthly || [];
    for (var i = 0; i < rows.length; i++) {
      if (codes.indexOf(rows[i].code) >= 0) return true;
    }
    return false;
  }

  function lockMonthlyFields() {
    var native = window.editProject;
    if (!native) return;
    window.editProject = function (code) {
      var result = native.apply(this, arguments);
      if (!hasMonthlyRow(code)) return result;
      SPEND_FIELDS.forEach(function (field) {
        var input = document.getElementById(field.id);
        if (!input) return;
        input.readOnly = true;
        input.style.cssText += ';background:#eef2f6;color:#6b7c8f;cursor:not-allowed';
        input.title = '由服务端按月度支出底单的各月投入加和得出，在这里改了下次导入会被重算顶掉';
        var label = input.parentNode;
        if (label && label.insertBefore) {
          var note = document.createElement('span');
          note.className = 'sm muted';
          note.style.marginLeft = '6px';
          note.textContent = '按月度投入加和';
          label.insertBefore(note, input);
        }
      });
      return result;
    };
  }

  /* ---------- 8. 删除一行（问题 / 风险） ---------- */

  function addDeleteButton() {
    /* 看板只有「新增」和「编辑」，误建的一条问题原本永远去不掉，只能改描述遮盖。
       项目与年度目标来自整表导入，不给删除入口——要去掉就重导底单，服务端也这么判。 */
    [['editIssue', 'issues', '问题'], ['editRisk', 'risks', '风险']].forEach(function (spec) {
      var native = window[spec[0]];
      if (!native) return;
      window[spec[0]] = function (row) {
        var result = native.apply(this, arguments);
        injectDelete(spec[1], row, spec[2]);
        return result;
      };
    });
  }

  function rowKeyOf(dataset, row) {
    var list = (window.D || {})[dataset] || [];
    var index = list.indexOf(row);
    return index >= 0 ? (ROW_KEYS[dataset] || [])[index] : null;
  }

  function injectDelete(dataset, row, label) {
    if (!FLAGS.edit) return;                       // 没有填报权限就没有删除权限
    var box = document.querySelector('#modal .bd');
    var rowKey = rowKeyOf(dataset, row);
    if (!box || !rowKey) return;
    var button = document.createElement('button');
    button.className = 'btn gh';
    button.type = 'button';
    button.textContent = '删除这条' + label;
    button.style.cssText = 'margin-left:8px;border-color:#d9534f;color:#d9534f';
    button.onclick = function () {
      /* 删除不可逆（页面上再也看不到），必须问一句——看板其它地方都没有二次确认，
         但那些都是改值，改错了还能再改回来。 */
      if (!window.confirm('确认删除这条' + label + '？删除后页面上不再显示。')) return;
      var index = (ROW_KEYS[dataset] || []).indexOf(rowKey);
      var version = versionOf(dataset, index);
      post('/api/rows/' + encodeURIComponent(dataset) + '/' + encodeURIComponent(rowKey) +
        (version == null ? '' : '?version=' + version), { __method: 'DELETE', data: null })
        .then(function () {
          notify('已删除');
          setTimeout(function () { location.reload(); }, 600);
        });
    };
    box.appendChild(button);
  }

  /* ---------- 8b. 项目主数据：新增与删除 ---------- */

  /* 建项目原本只有一条路：下载模板 → 填一行 → 整表导入。导入走的是「按主键增改」，
     文件里出现的新代码会直接 push 成新行——这个能力一直都在，只是没有入口。所以
     新增按同一个权限位（导入 / 导出底单）开一个入口，不放大任何人的能力；服务端
     另外要求新项目必须落在自己的可见范围内，科室主任只能建本科室的。

     删除是新能力：projects 原本不在 DELETABLE_DATASETS 里，误建的项目去不掉。
     服务端做级联软删，前端负责在按下去之前把影响面摊开——没有具体数字的确认框
     等于没有确认框。 */

  var PM_LABELS = {
    tasks: '进度计划', goals: '年度目标', nodes: '关键节点',
    issues: '问题', risks: '风险', monthly: '月度累计支出', cost: '成本底单'
  };

  function pmPhrases(map) {
    return Object.keys(map || {}).filter(function (k) { return map[k]; })
      .map(function (k) { return (PM_LABELS[k] || k) + ' ' + map[k] + ' 条'; });
  }

  function pmSum(map) {
    return Object.keys(map || {}).reduce(function (n, k) { return n + map[k]; }, 0);
  }

  function pmValue(id) {
    var el = document.getElementById(id);
    return el ? String(el.value || '').trim() : '';
  }

  function pmDatalist(id, values) {
    return '<datalist id="' + id + '">' + values.filter(Boolean).map(function (v) {
      return '<option value="' + window.esc(v) + '"></option>';
    }).join('') + '</datalist>';
  }

  function projectAdminSection() {
    var rows = ((window.D || {}).projects || []).slice().sort(function (a, b) {
      return String(a.code || '') < String(b.code || '') ? -1 : 1;
    });
    var head = '<div style="margin-bottom:10px">' +
      '<button class="btn" onclick="fire(\'' + window.reg(function () { newProjectModal(); }) +
      '\')">+ 新增项目</button>' +
      '<span class="sm muted" style="margin-left:8px">' +
      '只填代码、名称、科室、负责人等 6 项；预算、人员、规格在「项目总览」里双击补。' +
      '</span></div>';
    var table = window.tbl('pmadmin', [
      { k: 'code', t: '项目代码' },
      { k: 'name', t: '项目名称', r: function (r) { return '<span class="el">' + window.esc(r.name) + '</span>'; } },
      { k: 'dept', t: '牵头科室' },
      { k: 'owner', t: '负责人', cls: 'ctr' },
      { k: 'stage', t: '项目阶段', cls: 'ctr' },
      { k: 'act', t: '操作', cls: 'ctr', r: function (r) {
        return '<button class="btn gh" style="padding:2px 8px;font-size:11px;' +
          'border-color:#d9534f;color:#d9534f" onclick="fire(\'' +
          window.reg(function () { deleteProjectFlow(r.code, r.name); }) + '\')">删除</button>';
      } }
    ], rows, { sort: 'code', desc: false });
    return window.sec('项目主数据管理（' + rows.length + '）', head + table,
      '删除会连同该项目的进度计划、年度目标、关键节点、问题、风险与关键指标台账一并移除；' +
      '月度累计支出等财务底单保留不动。');
  }

  function newProjectModal() {
    if (!FLAGS.importExport) { notify('没有「导入 / 导出底单」权限，不能新增项目。'); return; }
    var depts = ((window.D || {}).depts || []).map(function (d) { return d.dept; });
    var owners = window.uniq(((window.D || {}).people || [])
      .map(function (p) { return p.name; }).filter(Boolean)).sort();
    var stages = window.uniq(((window.D || {}).projects || [])
      .map(function (p) { return p.stage; }).filter(Boolean)).sort();
    /* 科室主任只能建本科室的项目（服务端也这么判），把科室锁死比让他填错再被拒要好。 */
    var locked = BOOT.scope === 'dept' ? (BOOT.dept || '') : '';

    var h = '<div class="sumbar">新建的项目会立刻出现在所有人的看板上。' +
      '<br><span class="sm">代码一旦建好就不能改——它是这个项目在所有底单里的主键。</span></div>';
    h += '<div class="efm">' +
      '<label class="f">项目代码 <span class="todo">必填</span>' +
      '<input id="pm_code" placeholder="如 LU172、CR287/CA288"></label>' +
      '<label class="f w2">项目名称 <span class="todo">必填</span>' +
      '<input id="pm_name" placeholder="如 碘克沙醇注射液"></label>' +
      '<label class="f">项目大类<select id="pm_big">' +
      ['', '制剂', '原料药'].map(function (o) {
        return '<option>' + window.esc(o) + '</option>';
      }).join('') + '</select></label>' +
      '<label class="f">牵头科室 <span class="todo">必填</span>' +
      (locked
        ? '<input id="pm_dept" value="' + window.esc(locked) + '" readonly ' +
          'style="background:#eef2f6;color:#6b7c8f" title="你的权限只能建本科室的项目">'
        : '<select id="pm_dept">' + [''].concat(depts).map(function (o) {
            return '<option>' + window.esc(o) + '</option>';
          }).join('') + '</select>') +
      '</label>' +
      '<label class="f">负责人 <span class="todo">必填</span>' +
      '<input id="pm_owner" list="pm_owners" placeholder="名册里没有的人可直接填">' +
      pmDatalist('pm_owners', owners) + '</label>' +
      '<label class="f">项目阶段<input id="pm_stage" list="pm_stages" placeholder="可留空，之后再填">' +
      pmDatalist('pm_stages', stages) + '</label>' +
      '</div>';
    h += '<div class="hint">保存后这个项目的预算为空、团队只有负责人一人，' +
      '成本与人员效率页会按「机动预算、1 人」计入。到「项目总览」双击这一行补齐即可。</div>' +
      '<button class="btn" onclick="fire(\'' +
      window.reg(function () { saveNewProject(); }) + '\')">保存</button>';
    window.modal('新增项目', h, true);
  }

  function saveNewProject() {
    var payload = {
      code: pmValue('pm_code'), name: pmValue('pm_name'), big: pmValue('pm_big'),
      dept: pmValue('pm_dept'), owner: pmValue('pm_owner'), stage: pmValue('pm_stage')
    };
    var missing = [['code', '项目代码'], ['name', '项目名称'], ['dept', '牵头科室'],
                   ['owner', '负责人']].filter(function (f) { return !payload[f[0]]; });
    if (missing.length) {
      notify('还差：' + missing.map(function (f) { return f[1]; }).join('、'));
      return;
    }
    post('/api/projects', { payload: payload }).then(function (result) {
      if (window.closeModal) window.closeModal();
      notify('已新增项目 ' + result.code + '，正在刷新…');
      setTimeout(function () { location.reload(); }, 700);
    });
  }

  function deleteProjectFlow(code, name) {
    if (!FLAGS.importExport) { notify('没有「导入 / 导出底单」权限，不能删除项目。'); return; }
    fetch('/api/projects/impact?code=' + encodeURIComponent(code), { credentials: 'same-origin' })
      .then(function (response) {
        if (!response.ok) {
          return response.json().catch(function () { return {}; }).then(function (body) {
            throw new Error(body.detail || ('HTTP ' + response.status));
          });
        }
        return response.json();
      })
      .then(function (impact) { confirmDeleteProject(code, name, impact); })
      .catch(function (error) { notify('算不出这个项目的影响范围：' + error.message, true); });
  }

  function confirmDeleteProject(code, name, impact) {
    var goes = pmPhrases(impact.delete);
    var kmN = pmSum(impact.km);
    if (kmN) goes.push('关键指标台账 ' + kmN + ' 条');
    var stays = pmPhrases(impact.keep);

    var h = '<div class="sumbar">将删除项目 <b>' + window.esc(code) + '</b>　' +
      window.esc(name || impact.name || '') + '</div>';
    h += '<div class="hint" style="border-left:3px solid #d9534f">' +
      '<b>一并移除</b>：' + (goes.length ? goes.join('、') : '这个项目名下没有关联数据') +
      '</div>';
    if (stays.length) {
      h += '<div class="hint" style="margin-top:8px"><b>保留不动</b>：' + stays.join('、') +
        '。<br>财务底单是财务的账，看板不替财务销账——这些行会变成挂不到项目上的孤儿，' +
        '全所「年度已使用」的总数不变。</div>';
    }
    h += '<div class="hint" style="margin-top:8px">' +
      '删除后页面上不再显示。系统为每一行留了改动前快照，但<b>页面上没有恢复入口</b>，' +
      '要找回只能从数据库捞。确认代码没点错。</div>';
    h += '<div style="margin-top:12px">' +
      '<button class="btn" style="background:#d9534f;border-color:#d9534f" onclick="fire(\'' +
      window.reg(function () { doDeleteProject(code); }) + '\')">确认删除 ' + window.esc(code) +
      '</button> ' +
      '<button class="btn gh" onclick="fire(\'' +
      window.reg(function () { if (window.closeModal) window.closeModal(); }) + '\')">取消</button>' +
      '</div>';
    window.modal('删除项目 · ' + code, h, true);
  }

  function doDeleteProject(code) {
    post('/api/projects?code=' + encodeURIComponent(code), { __method: 'DELETE', data: null })
      .then(function () {
        if (window.closeModal) window.closeModal();
        notify('已删除项目 ' + code + '，正在刷新…');
        setTimeout(function () { location.reload(); }, 700);
      });
  }

  function addProjectAdmin() {
    /* 必须排在 fixStaleHints 之后：那个包装会把页面输出过一遍文案清洗，
       本节的文案是新写的，不需要也不应该被那些替换规则改动。 */
    if (!FLAGS.importExport) return;
    var native = window.pgData;
    if (!native) return;
    window.pgData = function () {
      return native.apply(this, arguments) + projectAdminSection();
    };
  }

  function widenIssueDesc() {
    /* 看板给问题描述套了 .el2（定宽 + 省略号），60 多条问题里大半看不全，
       列一多还挤出横向滚动条。改成定宽表格 + 描述列换行。

       整段文字的列（desc / detail）必须给换行规则：漏一个，那一列的 min-content
       就能顶到它的 max-width，把别的列挤没。进度详情列套过一次 .el2（nowrap +
       max-width:560px），问题描述当场被压成一个字宽。 */
    var nativeCols = window.issCols;
    if (!nativeCols) return;
    window.issCols = function (cur) {
      return nativeCols.call(this, cur).map(function (col) {
        if (col.k === 'desc') {
          return Object.assign({}, col, {
            cls: 'iw-desc',
            r: function (r) { return window.esc(r.desc == null ? '' : r.desc); }
          });
        }
        if (col.k === 'respDept' || col.k === 'resp') {
          /* 这两列原本也是 nowrap 省略号，责任人常常是「胡和平、吴明蓉、管静」这种多人串。 */
          return Object.assign({}, col, {
            cls: 'iw-' + col.k,
            r: function (r) { return '<span class="sm">' + window.esc(r[col.k] == null ? '' : r[col.k]) + '</span>'; }
          });
        }
        return Object.assign({}, col, { cls: (col.cls || '') + ' iw-' + col.k });
      });
    };

    var style = document.createElement('style');
    style.textContent = [
      /* 选 tbl() 自己吐的 data-tbl，不另外打标记：这条以前是在包装 tbl() 时用
         html.replace('<div class="tw">', …) 挂类名，后来 tbl() 给 div 加了 data-tbl
         属性，替换就再也匹配不上——不报错、测试也绿，定宽静默失效了两天。 */
      '.tw[data-tbl="iss"] table{table-layout:fixed}',
      'th.iw-desc,td.iw-desc,th.iw-detail,td.iw-detail{white-space:normal;word-break:break-word;line-height:1.55}',
      'th.iw-respDept,td.iw-respDept,th.iw-resp,td.iw-resp{white-space:normal;word-break:break-word}',
      'th.iw-prio{width:62px} th.iw-cat{width:74px} th.iw-code{width:76px}',
      'th.iw-respDept{width:132px} th.iw-resp{width:104px}',
      'th.iw-raiseYm{width:78px} th.iw-targetYm{width:84px}',
      'th.iw-prog{width:96px} th.iw-status{width:74px}',
      /* 详情列给个首选宽度，剩下的才留给问题描述那一列。 */
      'th.iw-detail{width:240px}'
    ].join('\n');
    document.head.appendChild(style);
  }

  /* ---------- 11. 年度目标的「完成」判定 ---------- */

  /* 看板原来判「完成」要求 实际完成日 ≤ 截止月最后一天：

         done(g) = g.fin && new Date(g.fin) <= asOfEnd()

     截止月自第 10 节起钉死在月度累计支出底单的最新月份，而投入底单永远比进度晚报一个月。
     于是本月填的完成日，在上个月的截止口径下一律判成「未完成」——页面上的症状就是
     「保存时提示已保存，再进来还是未完成、日期也不显示」。2026-09-18 实测：HY-2003-A
     （实际完成 09-13）、MI283（09-30）、FD242-A（09-10）三条都这样，且这三条的完成
     不计入 KPI 卡的「已完成 / 按期完成」与年度目标达成明细。

     实际完成日是既成事实，不该被财务截止月遮住：填了就算完成（2026-09-18 定）。
     成本数字与月报的上月/本月/下月窗口仍按截止月走，不动。 */

  /* dueBy() 继续按截止月判，但要修掉它的时区错位：`new Date('2026-08-31')` 按 ISO
     date-only 规则解析成 UTC 零点（+08:00 下是当天 08:00），而 asOfEnd() 走的是
     `new Date(y, m, 0)`，本地零点。两者一比，「计划完成日正好是截止月最后一天」就成了
     「还没到期」，未完成也只显示「进行中」而不是「滞后」（实测 AB300、OZ278）。
     96 条年度目标里 85 条的计划完成日落在月末，每个月都会踩到几条。 */
  function localDate(text) {
    var parts = String(text == null ? '' : text).slice(0, 10).split('-');
    if (parts.length !== 3) return null;
    var date = new Date(+parts[0], +parts[1] - 1, +parts[2]);
    return isNaN(date.getTime()) ? null : date;
  }

  function fixGoalCompletion() {
    if (!window.done || !window.asOfEnd) return;
    window.done = function (g) { return !!(g && g.fin); };
    window.dueBy = function (g) {
      var plan = localDate(g && (g.planLast || g.planFirst));
      return plan ? plan <= window.asOfEnd() : false;
    };
  }


  /* ---------- 9. 导入前校验：底单类型选错就挡下来 ---------- */

  /* 2026-09-17 出过一次事故：把「月度累计支出底单」导进了「项目主数据底单」，
     projects 的 75 行被 217 行月度数据整表覆盖。看板原本只在「一列都对不上」时才拦，
     部分匹配就照导——那次 4 列里对上了 2 列（项目代码、项目累计支出），于是放行了。
     这里按「这份 CSV 最像哪张底单」判定：别的底单明显更像，就不让导。 */

  function csvHeader(text) {
    var first = String(text || '').split(/\r?\n/)[0] || '';
    if (!window.parseCSV) return [];
    var rows = window.parseCSV(first);
    return (rows && rows[0]) ? rows[0].map(window.normHdr) : [];
  }

  function matchCounts(header) {
    /* 每张底单有多少列在这份 CSV 里出现了。列名用看板自己的 normHdr 归一。 */
    var norm = window.normHdr;
    var seen = {};
    header.forEach(function (h) { seen[h] = 1; });
    var out = [];
    Object.keys(window.IMPMAP || {}).forEach(function (type) {
      var cols = Object.keys(window.IMPMAP[type].m);
      var hit = cols.filter(function (c) { return seen[norm(c)]; });
      out.push({ type: type, hit: hit.length, total: cols.length, missing: cols.filter(function (c) {
        return !seen[norm(c)];
      }) });
    });
    return out;
  }

  /* 导入前的第一道闸：这份内容是不是「文本」。

     2026-09-18 出过一次：用户把 Excel 填好的 CSV 导进来，界面弹「表头不匹配，未导入」，
     列名看着又都对。真实原因是本机装了加密软件（深信服 DLP），Excel 保存 .csv / .xlsx
     时会自动加密，浏览器读到的是密文——按 utf-8 解码后满地是替换符和控制字符，表头当然
     认不出来。原来的提示把原因指向「选错底单类型」，把人往错的方向引。

     实测样本（board_files 的留档原文）：
       正常 CSV         控制字符 0%、首行替换符 0%
       DLP 密文 .csv    控制字符 99%                   ← 二进制，不是文本
       DLP 密文 .xlsx   控制字符 14%
       GBK 按 utf-8 读  控制字符 0%、首行替换符 50%    ← 编码不对，是另一种原因
     两种都读不出表头，但原因和解决办法完全不同，所以分开报。 */
  var REPLACEMENT_RATIO = 0.05;   // 首行里 U+FFFD 占比超过它 = 根本不是 utf-8
  var CONTROL_RATIO = 0.05;       // 裸控制字符占比超过它 = 根本不是文本

  function unreadableFile(text) {
    var head = String(text || '').slice(0, 2000);
    if (!head) return '';
    var control = 0, i;
    for (i = 0; i < head.length; i++) {
      var c = head.charCodeAt(i);
      if (c === 0 || c < 9 || (c > 13 && c < 32)) control += 1;
    }
    if (control / head.length > CONTROL_RATIO) {
      return '<div class="hint">这份内容读出来不是文本，是一堆二进制，认不出表头。</div>' +
        '<div class="ph2">最常见的原因：文件被加密了</div><div class="plist">' +
        '本机装了加密软件，<b>Excel 保存 .csv / .xlsx 时会自动加密</b>。' +
        '文件在 Excel 里看着正常，浏览器打开它读到的却是密文。<br>' +
        '（浏览器自己下载的文件不会被加密，所以「下载模板 → 直接导入」通常没事。）</div>' +
        '<div class="ph2">怎么办</div><div class="plist">' +
        '① 在 Excel 里全选 → 复制，粘到导入框的文本框里，<b>不要点「选择文件」</b>。<br>' +
        '② 或者找 IT 把 .csv 从这条加密策略里去掉。</div>';
    }
    /* 编码只看首行：中文列名都在首行，GBK 存的中文按 utf-8 读整片变成替换符。
       整份文件一起算会漏——底单里大部分是项目代码和数字（纯 ASCII），
       实测 2000 字符里只占 1.8%，而首行是 50%。要认得出表头，看的就是首行。 */
    var line = head.split(/\r?\n/)[0];
    var replacement = 0;
    for (i = 0; i < line.length; i++) {
      if (line.charCodeAt(i) === 0xfffd) replacement += 1;
    }
    if (line.length && replacement / line.length > REPLACEMENT_RATIO) {
      return '<div class="hint">这份内容不是 UTF-8 编码，读出来全是乱码，认不出表头。</div>' +
        '<div class="ph2">最常见的原因</div><div class="plist">' +
        'Excel「另存为 CSV」默认存成 ANSI / GBK，而导入只认 UTF-8。</div>' +
        '<div class="ph2">怎么办</div><div class="plist">' +
        '① 另存时选「CSV UTF-8(逗号分隔)」。<br>' +
        '② 或者直接在 Excel 里全选 → 复制，粘到导入框的文本框里。</div>';
    }
    return '';
  }

  function importBlocker(type, text) {
    /* 返回一段说明表示「挡下」，返回空串表示放行。 */
    var header = csvHeader(text);
    if (!header.length) return '';
    var counts = matchCounts(header);
    var mine = counts.filter(function (c) { return c.type === type; })[0];
    if (!mine) return '';
    var better = counts.filter(function (c) { return c.hit > mine.hit; })
      .sort(function (a, b) { return (b.hit - a.hit) || (b.hit / b.total - a.hit / a.total); });
    if (!better.length) return '';
    /* 只在「别的底单严格更像」时才拦。打平不拦——只改几列的部分导入很常见，
       那种 CSV 同时像好几张表，该由人来定。 */
    var best = better[0];
    return '你选的是「' + type + '」，但这份 CSV 的表头更像「' + best.type + '」。' +
      '<div class="ph2">列名匹配情况</div><div class="plist">' +
      '「' + esc(type) + '」对上 ' + mine.hit + ' / ' + mine.total + ' 列<br>' +
      '「' + esc(best.type) + '」对上 ' + best.hit + ' / ' + best.total + ' 列</div>' +
      '<div class="ph2">这份 CSV 的表头</div><div class="plist">' + esc(header.join(' ｜ ')) + '</div>';
  }

  function missingWarning(type, text) {
    /* 类型没选错，但缺列。缺的那列不会报错，只是静默不生效——
       事故那次的 月份(YYYY-MM) 被改成了 月份(2026-08)，导入「成功」却一行都没应用。 */
    var header = csvHeader(text);
    if (!header.length) return null;
    var mine = matchCounts(header).filter(function (c) { return c.type === type; })[0];
    return (mine && mine.missing.length && mine.hit) ? mine : null;
  }

  /* 导入一律「按主键增改」，绝不整表替换。

     看板原来的规则是 `if (cfg.id && missing.length) 合并 else 整表替换`——
     两个条件都满足才合并，而 9 张底单里只有项目主数据有主键，所以其余 8 张
     **永远整表替换**：下次只导 3 行，剩下 211 行就没了。而且触发合并的是
     「列不全」不是「行少」，项目主数据导 3 行 21 列照样清空另外 72 个项目。

     主键取自实测的唯一性（括号里是 唯一值/总行数）：
       projects code(75/75)       depts   dept(6/6)          monthly code+ym(214)
       goals    code+srcGoal(96)  tasks   code+ms+work(134)  people  工号(148)
       issues   code+cat+desc(66) risks   code+type+desc(31)
     nodes 没有唯一键，但它本来就不在 IMPMAP 里，不可导入。 */
  var MERGE_KEYS = {
    projects: ['code'],
    goals: ['code', 'srcGoal'],
    tasks: ['code', 'ms', 'work'],
    depts: ['dept'],
    people: ['no'],
    issues: ['code', 'cat', 'desc'],
    risks: ['code', 'type', 'desc'],
    monthly: ['code', 'ym']
  };

  function rowKeyOfImport(dataset, row) {
    var fields = MERGE_KEYS[dataset];
    if (!fields) return null;
    return fields.map(function (f) {
      return String(row[f] == null ? '' : row[f]).trim();
    }).join('|');
  }

  function mergeImported(dataset, before, incoming) {
    /* 文件里有的行按主键覆盖，文件里没有的行原样留着。
       空值不覆盖已有值——跟看板项目主数据那条合并路径同一口径，
       代价是没法用导入把某一格清空（要清空请在页面上改）。 */
    var out = before.slice();
    var at = {};
    out.forEach(function (row, i) {
      var k = rowKeyOfImport(dataset, row);
      if (k !== null && at[k] === undefined) at[k] = i;
    });
    var updated = 0, added = 0;
    incoming.forEach(function (row) {
      var k = rowKeyOfImport(dataset, row);
      var i = k === null ? undefined : at[k];
      if (i === undefined) {
        if (k !== null) at[k] = out.length;
        out.push(row);
        added += 1;
      } else {
        var merged = Object.assign({}, out[i]);
        Object.keys(row).forEach(function (f) {
          var v = row[f];
          if (v !== '' && v !== null && !(Array.isArray(v) && !v.length)) merged[f] = v;
        });
        out[i] = merged;
        updated += 1;
      }
    });
    return { rows: out, updated: updated, added: added };
  }

  function willBoardMerge(type, text) {
    /* 看板自己会合并的那条路径（只有项目主数据 + 缺列时成立），交给它，别插手。 */
    var cfg = (window.IMPMAP || {})[type];
    if (!cfg || !cfg.id) return false;
    var header = csvHeader(text);
    if (!header.length) return false;
    var seen = {};
    header.forEach(function (h) { seen[h] = 1; });
    return Object.keys(cfg.m).some(function (col) { return !seen[window.normHdr(col)]; });
  }

  function guardImport() {
    var nativeImport = window.doImport;
    if (!nativeImport) return;
    window.doImport = function () {
      var type = (document.getElementById('impType') || {}).value;
      var box = document.getElementById('impText');
      var text = box ? (box.value || '').trim() : '';
      /* 还没读到内容（选了文件但没读完）就先放行：看板读完文件会再调一次 doImport，
         那一次这里就能拿到正文了。 */
      if (!text || !type || !window.IMPMAP) return nativeImport.apply(this, arguments);

      /* 放在所有校验之前。加密或编码不对的内容，表头必然一列都对不上，后面那些检查
         只会报「表头不匹配」，把人往「选错底单类型」上引——真正的原因一个字都不提。 */
      var unreadable = unreadableFile(text);
      if (unreadable) {
        window.modal('这个文件读不出表头，未导入', unreadable);
        return;
      }

      var stale = legacyMonthlyFile(csvHeader(text));
      if (stale) {
        window.modal('底单格式已经变了，未导入', stale);
        return;
      }

      var overwrite = overwriteWarning(type, text);
      if (overwrite && !window.confirm('这份文件会覆盖已有月份的数据：\n' + overwrite.join('\n') +
        '\n\n年度支出是各月加起来的，盖掉一个月，总数就少一截。\n确定继续吗？')) return;

      var blocked = importBlocker(type, text);
      if (blocked) {
        window.modal('底单类型不对，已阻止导入', '<div class="hint">' + blocked + '</div>' +
          '<div class="hint" style="margin-top:12px">整表导入会覆盖整张底单。' +
          '请在上方「底单类型」里改选正确的那一张，再点导入。</div>');
        return;
      }

      var miss = missingWarning(type, text);
      if (miss) {
        /* 缺列不拦死，但必须让人看见：缺的列导进去是空的，对应功能会静默失效。 */
        var ok = window.confirm('这份 CSV 缺少「' + type + '」的 ' + miss.missing.length + ' 列：\n' +
          miss.missing.join('、') + '\n\n缺的列导入后是空值，不会报错但相关功能不生效。\n确定继续导入吗？');
        if (!ok) return;
      }

      /* 表头一列都对不上时，看板自己会弹「表头不匹配，未导入」并中止。这里必须跟着停：
         否则下面照样合并 + persist —— 把没变的行原样重写一遍、还往留档表塞一条认不出来
         的原文，界面上先弹「未导入」再弹「已合并 N 行」，自相矛盾。 */
      var mine = matchCounts(csvHeader(text)).filter(function (c) { return c.type === type; })[0];
      if (!mine || !mine.hit) {
        var skipped = nativeImport.apply(this, arguments);
        /* 看板刚把这份原文记进了 lastImport，但它一行都没导入。留着它，
           下一次成功导入的留档里会附上这一次的乱码。 */
        lastImport = null;
        return skipped;
      }

      var cfg = window.IMPMAP[type];
      var dataset = cfg && cfg.key;
      if (!dataset || !MERGE_KEYS[dataset] || willBoardMerge(type, text)) {
        /* 没登记主键、或看板自己就会合并的，走原路。 */
        return nativeImport.apply(this, arguments);
      }

      /* 接管整表替换那条路：先把现有行留一份，让看板照常解析，
         再按主键把解析结果并回去，最后重新落盘一次。

         **看板自己那一次 persist 必须扣住。** 它推的是「文件里那几行」，不是合并后的结果；
         两次都发出去就是两个并发 PUT 抢着落库——服务端 replace_dataset 是「先删光再插」的
         单事务，谁后提交谁说话，另一发的结果连痕迹都不留。实测 2026-09-18 15:50 那次：
         快照 68 行、合并也算出 68 行、屏幕上先弹「已保存 68 行」，但先发的那一发（50 行）
         后提交，18 行业务数据被删掉，库里只剩 50，界面上紧接着又弹一条「已保存 50 行」。 */
      var beforeRef = (window.D || {})[dataset];
      var before = JSON.parse(JSON.stringify(beforeRef || []));
      var result;
      /* 看板那句「已导入 X：N 行」说的是文件里读到几行，这条路里它不是最终结果，
         真实行数由下面那条合并消息给。两句一起弹，屏幕上就是两个对不上的数。 */
      var nativeToast = window.toast;
      if (nativeToast) {
        window.toast = function (message) {
          if (String(message).indexOf('已导入 ') !== 0) return nativeToast.apply(this, arguments);
        };
      }
      holdOverride = true;
      try {
        result = nativeImport.apply(this, arguments);
      } finally {
        holdOverride = false;
        if (nativeToast) window.toast = nativeToast;
      }
      /* 看板在前面拦下并原样返回了（没权限、表头不匹配……），一行都没动：
         既不用补推，也不能报「已合并」。 */
      if ((window.D || {})[dataset] === beforeRef) return result;

      var incoming = (window.D || {})[dataset] || [];
      var merged = mergeImported(dataset, before, incoming);
      /* 源文件是 Excel 另存出来的，月份还带着 26-Aug 这种写法。落库前统一一次，
         否则下次打开又得靠载入时那次归一兜着，库里始终是脏的。 */
      if (dataset === 'issues') merged.rows.forEach(normIssue);
      var kept = merged.rows.length - merged.updated - merged.added;
      window.D[dataset] = merged.rows;
      if (window.persist) window.persist(dataset);
      if (window.render) window.render();
      /* before 是空的（库里原本就没数据）时 kept 必然是 0，消息照样成立，不用分支。 */
      notify('「' + type + '」：文件里 ' + incoming.length + ' 行，更新 ' + merged.updated +
        ' 行、新增 ' + merged.added + ' 行；库里原有 ' + kept + ' 行不在这份文件里，原样保留。' +
        '合并后共 ' + merged.rows.length + ' 行，正在保存到服务器…');
      return result;
    };
  }

  function pinLatestMonth() {
    /* 页头那个「截止」下拉整块拿掉：月份跟着导入的数据走——B.defaultMonth 是月度累计支出
       底单里最大的 ym，预载时已经写进 S.asOf，看板永远停在最新一个月。留着下拉只会有人
       切到旧月份忘了切回来，对着过期数据下判断。 */
    var select = document.getElementById('selMonth');
    if (select && select.parentNode) {
      var wrap = select.parentNode;
      var host = wrap.className === 'ctl' ? wrap : select;   // 连「截止」两个字一起摘掉
      if (host.parentNode) host.parentNode.removeChild(host);
    }

    /* 左下角原本写的是 `meta.asOf + ' / 2026-08'`——前者是成本截止、后者是写死的进度截止。
       月度支出导进来之后是同一个月，全站只在这一处报截止月。 */
    var month = B.defaultMonth || '';
    var foot = document.getElementById('sfAsOf');
    if (foot && month) foot.textContent = month;

    /* 这个月份来自月度累计支出底单，是财务口径；进度类的数据并不按它截止。
       写「数据截止」会被读成「整个看板的数据只到这个月」。 */
    var box = document.getElementById('sidefoot');
    var label = box && box.firstChild;
    if (label && label.nodeType === 3) label.nodeValue = '财务数据截止 ';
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

  /* ---------- 12. 筛选下拉多选 + 科室排序 ---------- */

  /* 项目进度 / 成本分析 / 人员效率三页的筛选下拉，V6 是单选 <select>：想看一室和二室
     合起来的情况只能来回切。换成多选：按钮点开一列勾选项，勾几个按几个过滤；
     年度目标 / 大类 / 子类 / 项目阶段同理。问题闭环那页没在要求里，保持单选。
     S.f 里这几个键从字符串变成数组；'' 仍是「不过滤」，老状态里的单值按一项兼容。
     页面函数是整函数替换——过滤条件、KPI 小字、清除筛选都写在函数体里，包一层改不动。 */
  var MS_OPEN = null;   // 当前展开着哪个下拉；render() 重建页面后靠它把面板撑回去

  function msVal(v) { return Array.isArray(v) ? v : (v ? [v] : []); }
  /* 科室沿用 V6 的子串匹配语义，目标/大类/子类/阶段沿用精确匹配。 */
  function msSub(sel, v) {
    return !sel.length || sel.some(function (x) { return (v || '').indexOf(x) >= 0; });
  }
  function msEq(sel, v) { return !sel.length || sel.indexOf(v) >= 0; }
  function msLabel(sel, unit) {
    if (!sel.length) return '';
    return sel.length === 1 ? sel[0] : sel[0] + ' 等' + sel.length + unit;
  }

  function msel(k, allText, opts) {
    var sel = msVal(S.f[k]);
    var label = msLabel(sel, '项') || allText;
    var rows = opts.map(function (o) {
      return '<label class="mrow"><input type="checkbox" class="mopt" value="' + esc(o) + '"' +
        (sel.indexOf(o) >= 0 ? ' checked' : '') + ' onchange="mselPick(event,\'' + k + '\')"><span>' + esc(o) + '</span></label>';
    }).join('');
    return '<span class="msel' + (MS_OPEN === k ? ' open' : '') + '">' +
      /* 箭头用 CSS 三角形而不是「▾」：雅黑没有这个字形，从回退字体取的话
         大小和基线跟中文对不齐，看着就是飘在字旁边。 */
      '<button type="button" class="msbtn" onclick="mselToggle(event,\'' + k + '\')">' + esc(label) + '<i class="msar"></i></button>' +
      '<div class="mpop"><label class="mrow mclr-row"><input type="checkbox" class="mclr"' +
      (!sel.length ? ' checked' : '') + ' onchange="mselAll(event,\'' + k + '\')"><span>' + allText + '</span></label>' +
      rows + '</div></span>';
  }

  function injectMselCss() {
    var css = '.msel{position:relative;display:inline-block}' +
      '.msbtn{font:12px inherit;padding:4px 8px;border:1px solid var(--line);border-radius:5px;background:#fff;cursor:pointer;white-space:nowrap;color:inherit;' +
        'display:inline-flex;align-items:center;gap:6px}' +
      '.msbtn:hover{border-color:var(--blue3)}' +
      '.msar{width:0;height:0;border-left:4px solid transparent;border-right:4px solid transparent;' +
        'border-top:5px solid var(--mut);flex:none;transition:transform .15s}' +
      '.msel.open .msar{transform:rotate(180deg)}' +
      '.msel .mpop{display:none;position:absolute;z-index:90;top:calc(100% + 4px);left:0;min-width:100%;max-height:300px;overflow:auto;background:#fff;border:1px solid var(--line);border-radius:6px;box-shadow:0 8px 22px rgba(31,45,61,.16);padding:4px 0}' +
      '.msel.open .mpop{display:block}' +
      /* 写成 .msel .mrow 提高优先级：不然会被 .flt label（灰色、gap:5px）压回去。 */
      '.msel .mrow{display:flex;align-items:center;gap:7px;padding:4px 14px;font-size:12px;color:#2c3e50;cursor:pointer;white-space:nowrap;margin:0}' +
      '.msel .mrow:hover{background:#eef2f6}' +
      '.msel .mrow input{margin:0;flex:none}' +
      '.msel .mclr-row{border-bottom:1px solid var(--line);padding-bottom:6px;margin-bottom:2px;color:var(--mut)}';
    var el = document.createElement('style');
    el.textContent = css;
    if (document.head && document.head.appendChild) document.head.appendChild(el);
  }

  function sortDepts() {
    /* D.depts 的顺序来自装载时的行序（库里是 三室/一室/二室/四室/药理室）。科室下拉、
       人员效率的科室表、编辑表单都该按 一室→二室→三室→四室→药理室 排，
       兜底行（未分配·所级）排最后。只动展示顺序，不碰库。 */
    var CN = { '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10 };
    function rank(name) {
      var m = /^化学研究([一二三四五六七八九十]+)室$/.exec(name || '');
      if (m) return CN[m[1]] || 50;
      if (name === '药理室') return 90;
      return 99;
    }
    var depts = (window.D || {}).depts;
    if (Array.isArray(depts)) {
      depts.sort(function (a, b) { return rank(a && a.dept) - rank(b && b.dept); });
    }
  }

  /* ---- 项目进度（V6 pgProgress，科室/年度目标改多选） ---- */
  function multiProgress() {
    var fd = msVal(S.f.pdept), fg = msVal(S.f.pgoal), gran = S.f.gran || 'month';
    var allG = visGoals().filter(function (g) { return g.inKpi === '是'; });
    var G = allG.filter(function (g) { return msSub(fd, g.dept) && msEq(fg, g.goal); });
    var ach = achieveNow(fd.length ? visGoals().filter(function (g) { return msSub(fd, g.dept); }) : null)
      .filter(function (a) { return msEq(fg, a.goal); });
    var fin = G.filter(done), on = fin.filter(function (g) { return g.ontime !== '逾期'; });
    var planN = sum(ach, function (a) { return a.planN; });
    var rate = planN ? fin.length / planN * 100 : 0, onRate = fin.length ? on.length / fin.length * 100 : 0;
    var lag = G.filter(function (g) { return (!done(g) && dueBy(g)) || g.ontime === '逾期'; });
    var lagRate = G.length ? lag.length / G.length * 100 : 0;

    var goalNames = uniq(D.achieve.map(function (a) { return a.goal; }));
    var h = '<div class="flt">' +
      '<label>科室 ' + msel('pdept', '全部科室', deptList()) + '</label>' +
      '<label>年度目标 ' + msel('pgoal', '全部目标', goalNames) + '</label>' +
      '<span class="rs muted">当前筛选出 <b>' + G.length + '</b> 项年度目标' +
      ((fd.length || fg.length) ? ' <a href="javascript:;" onclick="mselClear(\'pdept\',\'pgoal\')">清除筛选</a>' : '') + '</span></div>';

    h += '<div class="kpis">' +
      kpi('年度计划目标', fmt(planN, 0), (msLabel(fd, '个科室') || '全所') + (fg.length ? ' · ' + msLabel(fg, '项目') : ''), '', '项') +
      kpi('已完成', fmt(fin.length, 0), '完成率 ' + pc(rate), rate >= 70 ? 'ok' : rate >= 45 ? 'warn' : 'bad', '项',
        function () { drillGoals('已完成的年度目标', fin); }) +
      kpi('按期完成', fmt(on.length, 0), '按期完成率 ' + pc(onRate), onRate >= 80 ? 'ok' : 'warn', '项',
        function () { drillGoals('按期完成的年度目标', on); }) +
      kpi('滞后', fmt(lag.length, 0), '滞后率 ' + pc(lagRate), lagRate >= 40 ? 'bad' : lagRate >= 20 ? 'warn' : 'ok', '项',
        function () { drillGoals('滞后的年度目标（逾期完成 + 已过期未完成）', lag); }) +
      '</div>';

    h += sec('年度目标达成明细', tbl('ach', [
      { k: 'goal', t: '年度目标' }, { k: 'big', t: '大类', cls: 'ctr' },
      { k: 'planN', t: '计划', cls: 'num' }, { k: 'finN', t: '实际完成', cls: 'num' },
      { k: 'onN', t: '其中按期', cls: 'num' }, { k: 'lateN', t: '其中逾期', cls: 'num' },
      { k: 'unfinN', t: '未完成', cls: 'num' },
      { k: 'rate', t: '完成率', cls: 'num', r: function (r) { return bar(r.rate) + ' ' + pc(r.rate); } },
      { k: 'onRate', t: '按期率', cls: 'num', r: function (r) { return pc(r.onRate); } },
      { k: 'group', t: 'KPI分组', cls: 'ctr' }
    ], ach, { sort: 'rate', desc: false, onRow: function (r) { drillGoals(r.goal + (fd.length ? ' · ' + msLabel(fd, '个科室') : ''), r.rows, 'KPI分组：' + r.group); } }),
      (fd.length || fg.length ? '已按筛选条件过滤' : '完成率 = 实际完成 ÷ 年度计划数'));

    var gRows = G.slice().sort(function (a, b) { return (a.planLast || '9') < (b.planLast || '9') ? -1 : 1; }).slice(0, 80)
      .map(function (g) {
        return { label: g.code + ' ' + g.goal, plan: g.planLast, fin: done(g) ? g.fin : null,
                 ontime: g.ontime, overdue: !done(g) && dueBy(g), onClick: function () { projModal(g.code); } };
      });
    h += '<div class="sec"><h3>项目进度甘特<span class="sp"></span>' +
      ['month', 'quarter', 'year'].map(function (x) {
        return '<span class="chip' + (gran === x ? ' on' : '') + '" onclick="setF(\'gran\',\'' + x + '\')">' + ({ month: '月度', quarter: '季度', year: '年度' })[x] + '</span>';
      }).join('') + '</h3><div class="bd">' + chGantt(gRows, gran) +
      '<div class="sm muted" style="margin-top:6px">跟随上方筛选，按计划完成日排序，最多 80 项</div></div></div>';

    var lagRows = lag.map(function (g) {
      var days = null;
      if (g.planLast) { var end = done(g) ? new Date(g.fin) : asOfEnd(); days = Math.round((end - new Date(g.planLast)) / 864e5); }
      return { code: g.code, name: g.name, goal: g.goal, dept: g.dept, owner: g.owner, planLast: g.planLast,
               fin: done(g) ? g.fin : '', st: done(g) ? '逾期完成' : '已过期未完成', days: days, _g: g };
    });
    h += sec('滞后清单（' + lagRows.length + ' 项）', tbl('lag', [
      { k: 'code', t: '项目代码' }, { k: 'name', t: '项目名称', r: function (r) { return '<span class="el">' + esc(r.name) + '</span>'; } },
      { k: 'goal', t: '年度目标' }, { k: 'dept', t: '科室' }, { k: 'owner', t: '负责人' },
      { k: 'planLast', t: '计划完成', cls: 'ctr' },
      { k: 'fin', t: '实际完成', cls: 'ctr', r: function (r) { return r.fin || '<span class="muted">未完成</span>'; } },
      { k: 'st', t: '状态', cls: 'ctr', r: function (r) { return stTag(r.st === '逾期完成' ? '逾期' : '滞后'); } },
      { k: 'days', t: '滞后天数', cls: 'num', r: function (r) { return r.days == null ? '—' : '<b style="color:' + (r.days > 60 ? '#d9534f' : r.days > 30 ? '#e8a33d' : '#6b7c8f') + '">' + r.days + '</b>'; } }
    ], lagRows, { sort: 'days', onRow: function (r) { projModal(r.code); }, onEdit: function (r) { editGoal(r._g); } }));

    h += aiBox('progress', function () { return aiProgress({ G: G, finN: fin.length, onN: on.length, planN: planN }, ach, lagRows, rate, onRate, lagRate); });
    return h;
  }

  /* ---- 成本分析（V6 pgCost，科室/大类/子类改多选） ---- */
  function multiCost() {
    var M = D.meta, P = visProjects();
    var big = msVal(S.f.big), sub = msVal(S.f.sub), cdept = msVal(S.f.cdept);
    var rows = P.filter(function (p) {
      return msEq(big, p.big) && msEq(sub, p.sub) && msSub(cdept, p.dept);
    });
    var totB = sum(rows, function (p) { return p.totB; }), totS = sum(rows, function (p) { return p.totS; });
    var yUse = M.yearBudget ? M.spendAll / M.yearBudget * 100 : 0;
    var over = rows.filter(function (p) { return p.totR != null && p.totR > 100; });
    var high = rows.filter(function (p) { return p.totR != null && p.totR >= 80 && p.totR <= 100; });
    function yr(p) { return (p.yrB && p.yrS != null) ? p.yrS / p.yrB * 100 : null; }
    var yOver = rows.filter(function (p) { return yr(p) != null && yr(p) > 100; });

    var h = '<div class="flt">' +
      '<label>科室 ' + msel('cdept', '全部科室', deptList()) + '</label>' +
      '<label>大类 ' + msel('big', '全部大类', ['制剂', '原料药']) + '</label>' +
      '<label>子类 ' + msel('sub', '全部子类', D.meta.subtypes['制剂'].concat(D.meta.subtypes['原料药'])) + '</label>' +
      '<span class="rs muted">筛选出 <b>' + rows.length + '</b> 个项目' +
      ((big.length || sub.length || cdept.length) ? ' <a href="javascript:;" onclick="mselClear(\'big\',\'sub\',\'cdept\')">清除筛选</a>' : '') + '</span></div>';

    h += '<div class="kpis">' +
      (isAll() ? kpi('年度总预算', fmt(M.yearBudget), '其中机动 ' + fmt(M.otherBudget) + ' 万元', '', '万元') : '') +
      (isAll() ? kpi('年度已使用', fmt(M.spendAll), '使用率 ' + pc(yUse) + '（全口径）', yUse >= 90 ? 'bad' : yUse >= 70 ? 'warn' : 'ok', '万元') : '') +
      kpi('立项总预算', fmt(totB), rows.length + ' 个项目', '', '万元') +
      kpi('立项累计支出', fmt(totS), '使用率 ' + pc(totB ? totS / totB * 100 : null), '', '万元') +
      kpi('立项超支项目', fmt(over.length, 0), '另有 ' + high.length + ' 个≥80%', over.length ? 'bad' : 'ok', '个',
        function () { costDrill('立项预算超支项目', over); }) +
      kpi('年度预算超支', fmt(yOver.length, 0), '年度使用率>100%', yOver.length ? 'bad' : 'ok', '个',
        function () { costDrill('年度预算超支项目', yOver); }) +
      '</div>';

    if (isAll()) {
      h += '<div class="grid2">' +
        sec('年度预算结构（万元）', chDonut([{ label: '已明确到项目', value: M.namedBudget, color: '#2e75b6' },
          { label: '其他预算(机动)', value: M.otherBudget, color: '#a5cbe9' }],
          { sz: 185, center: fmt(M.yearBudget, 0), sub: '年度总预算' })) +
        sec('立项预算使用率 TOP15', chHBar(rows.filter(function (p) { return p.totR != null; }).sort(by('totR', true)).slice(0, 15).map(function (p) {
          return { label: p.code, value: p.totR, color: p.totR > 100 ? '#d9534f' : p.totR >= 80 ? '#e8a33d' : '#4f91c9',
                   onClick: function () { projModal(p.code); } };
        }), { suf: '%', dec: 1, lw: 110, rowh: 21 }), '点条看项目详情') + '</div>';
    }

    h += sec('项目成本明细（' + rows.length + ' 个项目）', tbl('cost', [
      { k: 'code', t: '项目代码' }, { k: 'name', t: '项目名称', r: function (r) { return '<span class="el">' + esc(r.name) + '</span>'; } },
      { k: 'dept', t: '牵头科室' }, { k: 'big', t: '大类', cls: 'ctr' },
      { k: 'sub', t: '子类', cls: 'ctr', r: function (r) { return r.sub || todoSpan(r.code, '待定'); } },
      { k: 'totB', t: '立项总预算', cls: 'num', r: function (r) { return fmt(r.totB); } },
      { k: 'totS', t: '累计支出', cls: 'num', r: function (r) { return fmt(r.totS); } },
      { k: 'totR', t: '立项使用率', cls: 'num', r: function (r) { return r.totR == null ? '<span class="muted">无预算</span>' : bar(r.totR) + ' ' + pc(r.totR); } },
      { k: 'yrB', t: '年度预算', cls: 'num', r: function (r) { return r.yrB == null ? '<span class="tag t-gray">机动</span>' : fmt(r.yrB); } },
      { k: 'yrS', t: '年度支出', cls: 'num', r: function (r) { return fmt(r.yrS); } },
      { k: 'yrR', t: '年度预算使用率', cls: 'num', sv: function (r) { return yr(r); },
        r: function (r) { var v = yr(r); return v == null ? '<span class="muted">—</span>' : bar(v) + ' ' + pc(v); } }
    ], rows, { sort: 'totR', onRow: function (r) { projModal(r.code); }, onEdit: function (r) { editProject(r.code); } }),
      '金额单位：万元 ｜ 单击行看项目详情，双击可编辑预算等信息');

    h += aiBox('cost', function () { return aiCost(rows, over, high, yUse, yOver); });
    return h;
  }

  /* ---- 人员效率（V6 pgStaff，科室/项目阶段改多选） ---- */
  function multiStaff() {
    var sdept = msVal(S.f.sdept), sstage = msVal(S.f.sstage);
    var allP = visProjects(), deps = D.depts.filter(function (d) { return d.inEff; });
    if (S.role === '科室主任' && S.dept) deps = deps.filter(function (d) { return d.dept === S.dept; });
    if (sdept.length) deps = deps.filter(function (d) { return msSub(sdept, d.dept); });
    var P = allP.filter(function (p) {
      return msSub(sdept, p.dept) && msEq(sstage, p.stage || '');
    });
    var effN = sum(deps, function (d) { return d.n; });
    var stagesAll = stageList();

    var fh = '<div class="flt">' +
      '<label>科室 ' + msel('sdept', '全部科室', deptList()) + '</label>' +
      '<label>项目阶段 ' + msel('sstage', '全部阶段', stagesAll) + '</label>' +
      '<span class="rs muted">筛选出 <b>' + P.length + '</b> 个项目 / <b>' + deps.length + '</b> 个科室' +
      ((sdept.length || sstage.length) ? ' <a href="javascript:;" onclick="mselClear(\'sdept\',\'sstage\')">清除筛选</a>' : '') + '</span></div>';

    var perPerson = {};
    P.forEach(function (p) { (p.team || []).forEach(function (nm) { (perPerson[nm] = perPerson[nm] || { name: nm, projs: [], goals: 0, done: 0 }).projs.push(p.code); }); });
    visGoals().forEach(function (g) { var r = perPerson[g.owner]; if (r) { r.goals++; if (done(g)) r.done++; } });
    var people = Object.keys(perPerson).map(function (nm) {
      var r = perPerson[nm], pe = D.people.filter(function (x) { return x.name === nm; })[0] || {};
      r.n = r.projs.length; r.dept = pe.dept || ''; r.pos = pe.pos || ''; r.no = pe.no || '';
      r.rate = r.goals ? r.done / r.goals * 100 : null; return r;
    });

    var deptRows = deps.map(function (d) {
      var ps = P.filter(function (p) { return (p.dept || '').indexOf(d.dept) >= 0; });
      var gs = visGoals().filter(function (g) { return (g.dept || '').indexOf(d.dept) >= 0; });
      var dn = gs.filter(done).length;
      return { dept: d.dept, director: d.director, n: d.n, projN: ps.length, _ps: ps,
        eff: d.n ? ps.length / d.n : null, goals: gs.length, done: dn,
        gEff: d.n ? dn / d.n : null, rate: gs.length ? dn / gs.length * 100 : null,
        score: sum(ps, function (p) { return projScore(p); }) };
    });
    var avgEff = deptRows.length ? sum(deptRows, function (d) { return d.gEff; }) / deptRows.length : 0;
    var best = deptRows.slice().sort(by('gEff', true))[0], worst = deptRows.slice().sort(by('gEff'))[0];
    var topP = people.slice().sort(by('done', true))[0];

    var h = fh + '<div class="kpis">' +
      kpi('研发人员', fmt(effN, 0), deps.length + ' 个科室（所级 3 人不计入分母）', '', '人') +
      kpi('人均在研项目', effN ? (P.length / effN).toFixed(2) : '—', P.length + ' 个项目 ÷ ' + effN + ' 人', '', '项/人') +
      kpi('人均完成目标', effN ? (visGoals().filter(done).length / effN).toFixed(2) : '—', '截止 ' + S.asOf, '', '项/人') +
      (best ? kpi('人效最高科室', esc(best.dept.replace('化学研究', '')), '每人完成 ' + (best.gEff || 0).toFixed(2) + ' 项目标', 'ok') : '') +
      (topP ? kpi('个人产出第一', esc(topP.name), '完成 ' + topP.done + ' 项 ｜ 参与 ' + topP.n + ' 个项目', 'ok', '',
        function () { personDrill(topP); }) : '') +
      '</div>';

    /* ---- 科室 × 阶段 投入分析 ---- */
    var stages = sstage.length ? sstage : stagesAll;
    var cross = deptRows.map(function (d) {
      var o = { dept: d.dept, director: d.director, n: d.n, _cells: {} };
      stages.forEach(function (st) {
        var ps = d._ps.filter(function (p) { return (p.stage || '') === st; });
        var ppl = {}; ps.forEach(function (p) { (p.team || []).forEach(function (x) { ppl[x] = 1; }); });
        o._cells[st] = { projs: ps, n: ps.length, people: Object.keys(ppl) };
      });
      return o;
    });
    var crossCols = [{ k: 'dept', t: '科室' }, { k: 'n', t: '编制', cls: 'num' }];
    stages.forEach(function (st) {
      crossCols.push({
        k: 'st_' + st, t: st, cls: 'ctr',
        sv: function (r) { return r._cells[st].n; },
        r: function (r) {
          var c = r._cells[st];
          if (!c.n) return '<span class="muted">—</span>';
          return '<a href="javascript:;" onclick="fire(\'' + reg(function () {
            drill(r.dept + ' · ' + st + '（' + c.n + ' 个项目 / ' + c.people.length + ' 人）', [
              { k: 'code', t: '项目代码' }, { k: 'name', t: '项目名称', r: function (x) { return '<span class="el">' + esc(x.name) + '</span>'; } },
              { k: 'owner', t: '负责人', cls: 'ctr' }, { k: 'teamN', t: '团队人数', cls: 'num' },
              { k: 'tech', t: '工艺人员', r: function (x) { return '<span class="el2 sm">' + esc((x.tech || []).join('、')) + '</span>'; } },
              { k: 'qa', t: '质量人员', r: function (x) { return '<span class="el2 sm">' + esc((x.qa || []).join('、')) + '</span>'; } }
            ], c.projs, { head: '<div class="sumbar">投入人员共 <b>' + c.people.length + '</b> 人：' + esc(c.people.join('、')) + '</div>',
                          onRow: function (x) { projModal(x.code); } });
          }) + '\')"><b>' + c.n + '</b> 个<br><span class="sm muted">' + c.people.length + ' 人</span></a>';
        }
      });
    });
    h += sec('各科室 × 项目阶段 人员投入', tbl('cross', crossCols, cross, {}),
      '每格为「项目数 / 投入人数」，点击看具体项目与人员（同一人参与多项目只计一次）');

    h += '<div class="grid2">' +
      sec('各科室人数与在研项目数', chBar(deptRows.map(function (d) {
        return { label: d.dept.replace('化学研究', '') + '\n' + d.n + '人', value: d.projN,
          onClick: function () { drill(d.dept + ' 的在研项目', [
            { k: 'code', t: '项目代码' }, { k: 'name', t: '项目名称', r: function (x) { return '<span class="el">' + esc(x.name) + '</span>'; } },
            { k: 'stage', t: '阶段', cls: 'ctr' }, { k: 'owner', t: '负责人', cls: 'ctr' }, { k: 'teamN', t: '团队人数', cls: 'num' }
          ], d._ps, { onRow: function (x) { projModal(x.code); } }); } };
      }), { h: 205, dec: 0 }), '柱高=在研项目数，点击看清单') +
      sec('科室人效比（每人完成目标数）', chHBar(deptRows.slice().sort(by('gEff', true)).map(function (d) {
        return { label: d.dept, value: d.gEff, color: d.gEff >= avgEff ? '#2e9e6b' : '#e8a33d' };
      }), { dec: 2, lw: 130, rowh: 25 })) + '</div>';

    h += sec('科室效率明细', tbl('dept', [
      { k: 'dept', t: '科室' }, { k: 'director', t: '主任', cls: 'ctr' },
      { k: 'n', t: '总人数', cls: 'num' }, { k: 'projN', t: '在研项目', cls: 'num' },
      { k: 'eff', t: '人均项目', cls: 'num', r: function (r) { return r.eff == null ? '—' : r.eff.toFixed(2); } },
      { k: 'goals', t: '年度目标', cls: 'num' }, { k: 'done', t: '已完成', cls: 'num' },
      { k: 'rate', t: '完成率', cls: 'num', r: function (r) { return bar(r.rate) + ' ' + pc(r.rate); } },
      { k: 'gEff', t: '人效比', cls: 'num', r: function (r) { return r.gEff == null ? '—' : '<b>' + r.gEff.toFixed(2) + '</b>'; } },
      { k: 'score', t: '绩效得分', cls: 'num', r: function (r) { return fmt(r.score, 2); } }
    ], deptRows, { sort: 'gEff', onEdit: function (r) { editDept(D.depts.filter(function (d) { return d.dept === r.dept; })[0]); } }),
      '人效比 = 已完成年度目标数 ÷ 科室人数 ｜ 双击行可改主任 / 编制人数');

    h += sec('个人负荷与产出（' + people.length + ' 人参与项目）', tbl('ppl', [
      { k: 'name', t: '姓名' }, { k: 'no', t: '工号', cls: 'ctr' }, { k: 'dept', t: '科室' },
      { k: 'pos', t: '岗位', r: function (r) { return '<span class="el">' + esc(r.pos) + '</span>'; } },
      { k: 'n', t: '参与项目数', cls: 'num' }, { k: 'goals', t: '负责年度目标', cls: 'num' },
      { k: 'done', t: '已完成', cls: 'num' },
      { k: 'rate', t: '完成率', cls: 'num', r: function (r) { return r.rate == null ? '—' : bar(r.rate) + ' ' + pc(r.rate); } },
      { k: 'projs', t: '项目', r: function (r) { return '<span class="el sm muted">' + esc(r.projs.join('、')) + '</span>'; } }
    ], people, { sort: 'n', onRow: function (r) { personDrill(r); },
        onEdit: function (r) { editPerson(D.people.filter(function (x) { return x.name === r.name; })[0] || r); } }));

    h += aiBox('staff', function () { return aiStaff(deptRows, people, best, worst, avgEff); });
    return h;
  }

  /* ---- 问题闭环（V6 pgIssues，类别 / 状态 / 责任部门改多选） ---- */
  function multiIssues() {
    var I = visIssues();
    var fcat = msVal(S.f.cat), fst = msVal(S.f.ist), fdept = msVal(S.f.idept);
    var rows = I.filter(function (r) {
      return msEq(fcat, r.cat || '') && msEq(fst, r.status || '') && msSub(fdept, r.respDept || '');
    });
    var closed = I.filter(function (r) { return r.status === '已闭环'; });
    var cur = ym(S.asOf);
    var overdue = I.filter(function (r) { return r.status !== '已闭环' && r.targetYm && r.targetYm < cur; });
    var hi = I.filter(function (r) { return r.prio === '高' && r.status !== '已闭环'; });
    var cats = {}; I.forEach(function (r) { (cats[r.cat] = cats[r.cat] || []).push(r); });

    var h = '<div class="kpis">' +
      kpi('问题总数', fmt(I.length, 0), '截止 ' + S.asOf, '', '条', function () { issDrill('全部问题', I); }) +
      kpi('已闭环', fmt(closed.length, 0), '闭环率 ' + pc(I.length ? closed.length / I.length * 100 : 0),
          closed.length / (I.length || 1) >= .5 ? 'ok' : 'warn', '条', function () { issDrill('已闭环问题', closed); }) +
      kpi('高优先未闭环', fmt(hi.length, 0), '需重点督办', hi.length > 10 ? 'bad' : hi.length ? 'warn' : 'ok', '条',
          function () { issDrill('高优先级未闭环问题', hi); }) +
      kpi('已逾期', fmt(overdue.length, 0), '目标闭环月已过', overdue.length ? 'bad' : 'ok', '条',
          function () { issDrill('已逾期问题', overdue); }) +
      '</div>';

    var respDepts = uniq(I.map(function (r) { return (r.respDept || '').split('、')[0]; }).filter(Boolean)).sort();
    /* 状态取值照底单里实际写着的取。看板原来写死 ['进行中','已闭环']，底单里还有
       「持续跟进」这种自造的值，写死的话它们在这一页筛都筛不出来。 */
    var statuses = uniq(I.map(function (r) { return r.status; }).filter(Boolean));
    h += '<div class="flt">' +
      '<label>类别 ' + msel('cat', '全部类别', D.meta.issueCats) + '</label>' +
      '<label>状态 ' + msel('ist', '全部状态', statuses) + '</label>' +
      '<label>责任部门 ' + msel('idept', '全部部门', respDepts) + '</label>' +
      (canEdit() ? '<button class="btn" onclick="newIssue()">+ 新增问题</button>' : '') +
      '<span class="rs muted">筛选出 <b>' + rows.length + '</b> 条' +
      ((fcat.length || fst.length || fdept.length) ? ' <a href="javascript:;" onclick="mselClear(\'cat\',\'ist\',\'idept\')">清除筛选</a>' : '') +
      '</span></div>';

    h += '<div class="grid2">' +
      sec('问题类别分布', chHBar(Object.keys(cats).map(function (c) {
        return { label: c, value: cats[c].length, onClick: function () { issDrill('类别：' + c, cats[c]); } };
      }).sort(by('value', true)), { dec: 0, lw: 120, rowh: 22 }), '点条看清单') +
      sec('闭环进度分布', chBar([
        { label: '已闭环', value: closed.length, color: '#2e9e6b', onClick: function () { issDrill('已闭环问题', closed); } },
        { label: '进行中', value: I.length - closed.length - overdue.length, color: '#4f91c9', onClick: function () { issDrill('进行中问题', I.filter(function (r) { return r.status !== '已闭环' && !(r.targetYm && r.targetYm < cur); })); } },
        { label: '已逾期', value: overdue.length, color: '#d9534f', onClick: function () { issDrill('已逾期问题', overdue); } }
      ], { h: 200, dec: 0 })) + '</div>';

    h += sec('问题台账（' + rows.length + ' 条）', tbl('iss', issCols(cur), rows,
      { sort: 'prio', onRow: function (r) { issDetail(r); }, onEdit: function (r) { editIssue(r); } }),
      '默认按优先级 高→低 ｜ 单击看详情，双击可编辑反馈进度');

    h += aiBox('issues', function () { return aiIssues(I, hi, overdue, closed, cats); });
    return h;
  }

  /* ---- 当前视图导出也要按多选过滤（V6 viewRows） ---- */
  function multiViewRows(type) {
    if (type === '项目主数据底单') {
      var big = msVal(S.f.big), sub = msVal(S.f.sub), cdept = msVal(S.f.cdept);
      var rows = visProjects();
      if (S.page === 'cost') rows = rows.filter(function (p) {
        return msEq(big, p.big) && msEq(sub, p.sub) && msSub(cdept, p.dept); });
      return rows;
    }
    if (type === '年度目标明细底单') {
      var fd = msVal(S.f.pdept), fg = msVal(S.f.pgoal);
      return visGoals().filter(function (g) {
        return msSub(fd, g.dept) && msEq(fg, g.goal); });
    }
    if (type === '问题闭环底单') {
      var cat = msVal(S.f.cat), st = msVal(S.f.ist), idept = msVal(S.f.idept);
      return visIssues().filter(function (r) {
        return msEq(cat, r.cat || '') && msEq(st, r.status || '') && msSub(idept, r.respDept || ''); });
    }
    if (type === '风险预警底单') return visRisks();
    if (type === '人员名册底单') {
      var sdept = msVal(S.f.sdept);
      return D.people.filter(function (p) { return msSub(sdept, p.dept); });
    }
    return D[IMPMAP[type].key] || [];
  }

  function multiSelectFilters() {
    /* 面板里勾一项就存一项、重画一次；MS_OPEN 让重画后面板还开着。
       点到面板外面直接收起，不走 render()，免得踩到正开着的弹窗。 */
    if (!window.pgProgress || !window.pgCost || !window.pgStaff || !window.pgIssues || !window.viewRows) return;
    injectMselCss();
    window.mselToggle = function (ev, k) {
      if (ev && ev.stopPropagation) ev.stopPropagation();
      MS_OPEN = MS_OPEN === k ? null : k;
      if (window.render) window.render();
    };
    window.mselPick = function (ev, k) {
      if (ev && ev.stopPropagation) ev.stopPropagation();
      var vals = [];
      var box = ev && ev.target && ev.target.closest ? ev.target.closest('.msel') : null;
      if (box && box.querySelectorAll) {
        [].forEach.call(box.querySelectorAll('input.mopt:checked'), function (cb) { vals.push(cb.value); });
      }
      S.f[k] = vals;
      save(); render();
    };
    window.mselAll = function (ev, k) {
      if (ev && ev.stopPropagation) ev.stopPropagation();
      S.f[k] = '';
      save(); render();
    };
    window.mselClear = function () {
      for (var i = 0; i < arguments.length; i++) S.f[arguments[i]] = '';
      save(); render();
    };
    document.addEventListener('click', function (ev) {
      if (!MS_OPEN) return;
      if (ev && ev.target && ev.target.closest && ev.target.closest('.msel')) return;
      MS_OPEN = null;
      if (document.querySelector) {
        var open = document.querySelector('.msel.open');
        if (open) open.className = open.className.replace(/\s*open\b/, '');
      }
    });
    window.pgProgress = function () { return cleanHTML(multiProgress()); };
    window.pgCost = function () { return cleanHTML(multiCost()); };
    window.pgStaff = function () { return cleanHTML(multiStaff()); };
    window.pgIssues = function () { return cleanHTML(multiIssues()); };
    window.viewRows = multiViewRows;
  }

  /* ---------- 13. 问题闭环：月份归一 + 进度与状态对齐 ---------- */

  /* 底单里的月份是从 Excel 另存 CSV 出来的：Excel 把「2026-08」当日期解析，导出时按自己
     的区域格式写回文本，同一列里就混进了 26-Aug / 26-9月 / 25-Oct 好几种写法。看板判逾期
     是 `targetYm < cur` 的字符串比较，'26-9月' < '2026-08' 为假 —— 那一行的逾期判定直接
     失效，界面上看不出任何异常。实测库里 50 行的提出月全是这种写法。

     归一：认得出的写法写成 YYYY-MM，认不出的原样留着 —— 宁可显示得怪，也不猜一个月份
     写进底单。载入时归一一次（显示用），导入落库前再归一一次：源文件就是这么写的，
     不在入口拦下来，下次导入又把它写回库。 */
  var MONTH_EN = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };

  function ymText(year, month) {
    return (year >= 1900 && year <= 2999 && month >= 1 && month <= 12)
      ? year + '-' + (month < 10 ? '0' : '') + month : '';
  }

  function normYm(text) {
    var s = String(text == null ? '' : text).trim();
    if (!s) return '';
    var m = /^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*月?/.exec(s);      // 2026-08 / 2026年8月 / 2026-08-15
    if (m) return ymText(+m[1], +m[2]) || s;
    m = /^(\d{2})\s*[-/.]\s*(\d{1,2})\s*月?$/.exec(s);           // 26-8 / 26-9月
    if (m) return ymText(2000 + +m[1], +m[2]) || s;
    m = /^(\d{2})\s*[-/.]?\s*([A-Za-z]{3})/.exec(s);             // 26-Aug / 26Aug
    if (m) return ymText(2000 + +m[1], MONTH_EN[m[2].toLowerCase()]) || s;
    m = /^([A-Za-z]{3})[a-z]*\s*[-/.]?\s*(\d{2,4})$/.exec(s);    // Aug-26 / Aug 2026
    if (m) return ymText(+m[2] < 100 ? 2000 + +m[2] : +m[2], MONTH_EN[m[1].toLowerCase()]) || s;
    return s;
  }

  /* 进度 100% 就是干完了（2026-09-18 定）。只往「已闭环」一个方向改：拿「已闭环」反推
     100% 不成立 —— 带百分号的进度在导入时会被 num() 判成 null，那不是「没进度」。
     「已完成」和「已闭环」是同一件事的两种写法，底单里两种都有，一并归到「已闭环」：
     看板的闭环率只认后者，留着「已完成」它就是永远漏网的那一条。 */
  function normIssue(row) {
    if (!row) return row;
    var raise = normYm(row.raiseYm), target = normYm(row.targetYm);
    if (raise) row.raiseYm = raise;
    if (target) row.targetYm = target;
    var prog = window.num ? window.num(row.prog) : null;
    if (row.status !== '已闭环' && ((prog != null && prog >= 100) || row.status === '已完成')) {
      row.status = '已闭环';
    }
    return row;
  }

  function normalizeIssueData() {
    var rows = (window.D || {}).issues;
    if (Array.isArray(rows)) rows.forEach(normIssue);
  }

  preload();
  install();

  document.addEventListener('DOMContentLoaded', function () {
    applyPermissions();
    applyAI();
    buildChat();
    guardModalRepaint();
    fixGoalCompletion();
    normalizeIssueData();
    fixStaleHints();
    addProjectAdmin();
    fixScopeDeadEnd();
    lockMonthlyFields();
    addDeleteButton();
    guardImport();
    retypeMonthlyColumns();
    retireCostLedger();
    stopClientSideMonthly();
    pinLatestMonth();
    multiSelectFilters();
    sortDepts();
    widenIssueDesc();
    lockRoleSelector();
    if (window.render) window.render();
  });
})();
