/* 驾驶舱桥接层 · 核心：共享状态、写回通道、预载与权限覆盖。
 *
 * 顺序很关键：看板顶层有 `JSON.parse(localStorage.getItem(LSK))` 这类同步初始化，
 * 所以预载必须发生在看板脚本之前；而函数覆盖要发生在它之后（函数声明会提升）。
 *
 * 本文件之外还有四个：bridge-ai / bridge-import / bridge-projects / bridge-ui。
 * 它们只通过 window.__PMB__ 取共享状态，并把启动函数挂回 PMB.init；
 * 真正决定谁先跑的是下面那张 INIT_ORDER，不是 script 标签的先后。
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
  /* 每张底单一个指纹，随首屏下发。整表导入时原样带回去，服务端比对不上就拒绝覆盖。
     行版本号管不到这件事：它拦的是「两个人改同一行」，而整表导入是把整张表换掉。 */
  var DATASET_TOKENS = B.datasetTokens || {};
  var INDEXED = { issues: true, risks: true };   // 这两张表的编辑 key 是数组下标
  /* 走 EDITS 覆盖层同步的底单。弹窗里的编辑都写这里，localStorage 一动就被拦下来
     推成 POST /api/edits——版本号校验、409 冲突提示都在那条路上。
     漏登记一张的结果是：页面上改完看着存上了，刷新就没了，一声不吭。 */
  var EDIT_DATASETS = ['projects', 'goals', 'issues', 'risks', 'deviation'];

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


  /* 跨文件共享面。除了挂在这上面的，各文件之间互不可见。
     holdOverride / lastImport 是**可变**的：bridge-import.js 写、本文件读，
     所以必须挂在对象上，不能让各文件各拿一份局部副本。 */
  var PMB = window.__PMB__ = {
    B: B, BOOT: BOOT, FLAGS: FLAGS, ROW_KEYS: ROW_KEYS, ROW_VERSIONS: ROW_VERSIONS,
    parse: parse, notify: notify, post: post, put: put, exportDate: exportDate,
    lastImport: null,    // 最近一次导入的原始 CSV，供留档
    holdOverride: false, // 接管合并期间为 true：看板自己那次 persist 只是中间态，先扣住
    init: {}             // 各文件的启动函数，按 INIT_ORDER 调用
  };

  /* 通用数字格式化。AI 明细段与筛选页都在用，所以放在核心里。 */
  function num(v, digits) {
    if (v == null || v === '') return '-';
    var n = +v;
    if (isNaN(n)) return '-';
    var p = Math.pow(10, digits == null ? 1 : digits);
    return String(Math.round(n * p) / p);
  }

  /* ---------- 1. 预载 ---------- */

  function serverEditsToBoardForm() {
    /* 服务端按 row_key 存编辑；看板对 issues/risks 用数组下标，需要换算。 */
    var source = B.edits || {};
    /* 按 EDIT_DATASETS 现建，不写死键名：加一张表时漏改这里，它的覆盖层就没地方落。 */
    var output = {};
    EDIT_DATASETS.forEach(function (name) { output[name] = {}; });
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
    var allowed = Array.isArray(BOOT.allowedPages) ? BOOT.allowedPages : null;
    var first = allowed && allowed.length ? allowed[0] : 'overview';
    var target = allowed && allowed.indexOf(state.page) < 0 ? first : (state.page || first);
    PMB.targetPage = target;
    /* 原版 boot() 只认识七个内置 key。仅有动态页时先用安全的占位 key 完成同步
       启动，等 km/log 安装后再显示目标页；主内容在此期间不可见。 */
    var preloadPage = (target === 'km' || target === 'log' || target === 'it' || target === 'engineering') ? 'overview' : target;
    if (allowed) {
      document.documentElement.style.visibility = 'hidden';
    }
    /* 角色与可见范围一律以服务端为准，不接受本地残留值。 */
    nativeSet(KEY_STATE, JSON.stringify({
      page: preloadPage,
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

  /* 现算出来的列不往服务端发。

     saveProject() 会把它自己算的 totR 一起写进 EDITS，而 totR 已经不在服务端的可写
     白名单里了——带上它整批编辑会被判未登记字段，422，项目详情弹窗的保存直接打挂，
     而用户看到的只是「保存失败」。剥掉之后其余字段照常走。

     只在提交这一步剥，不动 EDITS 本身：那是看板自己的结构，动它会牵出一串。 */
  var DERIVED_ONLY_FIELDS = { projects: ['totR'] };

  function stripDerived(name, patch) {
    var drop = DERIVED_ONLY_FIELDS[name];
    if (!drop || !patch || typeof patch !== 'object') return patch;
    var out = null;
    Object.keys(patch).forEach(function (key) {
      if (drop.indexOf(key) >= 0) return;
      if (!out) out = {};
      out[key] = patch[key];
    });
    return out || {};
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
            creations.push({ dataset: name, editKey: editKey, index: index,
              payload: stripDerived(name, after[editKey]) });
            return;
          }
          changes.push({ dataset: name, rowKey: keys[index], patch: stripDerived(name, after[editKey]),
            version: versionOf(name, index) });
        } else {
          changes.push({ dataset: name, rowKey: editKey, patch: stripDerived(name, after[editKey]),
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
      if (index < lastLogCount) return entry;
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
    /* 带上读到这张表时的指纹。服务端比对不上会退 409，整表不写——这比静默把别人
       刚导的一整张表抹掉强。拿不到指纹（老页面）就不带，服务端按无条件覆盖处理。 */
    if (DATASET_TOKENS[name]) body.baseToken = DATASET_TOKENS[name];
    if (PMB.lastImport) {
      /* 把导入的原始 CSV 一并送去留档，之后可以逐字回溯当时导入了什么。 */
      body.sourceText = PMB.lastImport.text;
      body.filename = PMB.lastImport.filename;
      PMB.lastImport = null;
    }
    var pendingImport = put('/api/datasets/' + encodeURIComponent(name), body).then(function (result) {
      /* 换上写完之后的新指纹，否则同一个页面连导两次，第二次会拿着旧指纹去比，
         撞上自己刚造成的变化，报一个「被别人改过」的假冲突。 */
      if (result.token) DATASET_TOKENS[name] = result.token;
      var done = '已保存到服务器：' + datasetLabel(name) + ' ' + result.rows + ' 行';
      if (result.spend) {
        /* 服务端按月度投入重算了项目支出并落库，浏览器里这份 D.projects 已经是旧的。
           不刷新的话页面显示的还是导入前的金额，看着就像「导入没生效」。 */
        notify(done + '；已重算 ' + result.spend.projects + ' 个项目的支出，正在刷新页面…');
        setTimeout(function () { location.reload(); }, 2500);
        return;
      }
      notify(done);
      if (name === 'it_projects' || name === 'engineering_worklist') location.reload(); // 取回服务端生成的标识与版本。
    });
    // 工程部导入被拒时，请求助手已显示原因，保留原页面数据等待重试。
    if (name === 'engineering_worklist') pendingImport.catch(function () {});
  }

  function install() {
    store.setItem = function (key, value) {
      if (key && key.indexOf(OVERRIDE_PREFIX) === 0) {
        /* 导入的整表不落本地：本地副本会在下次加载时盖住服务端数据。 */
        if (PMB.holdOverride) return;   // 中间态，见 PMB.holdOverride 的说明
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

  // 快照文件使用导出当天的北京时间日期，与财务截止月分开。
  function exportDate() {
    var parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit'
    }).formatToParts(new Date());
    var date = {};
    parts.forEach(function (p) { date[p.type] = p.value; });
    return date.year + '-' + date.month + '-' + date.day;
  }

  function exportRule(filename) {
    for (var i = 0; i < EXPORT_RULES.length; i++) {
      if (String(filename).indexOf(EXPORT_RULES[i].prefix) === 0) return EXPORT_RULES[i];
    }
    return { category: 'dataset', flag: 'edit' };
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
    if (BOOT.issueAllProjects) {
      window.visIssues = function () { return D.issues; };
      window.projModal = function () { notify('IT 部仅可查看问题闭环。'); };
      if (S.f && S.f.cat && D.meta.issueCats.indexOf(S.f.cat) < 0) {
        S.f.cat = '';
        save();
      }
    }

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
      if (!FLAGS.edit) { notify('没有「编辑/导出」权限，无法导入。'); return; }
      return nativeDoImport.apply(this, arguments);
    };

    var nativeParseCSV = window.parseCSV;
    if (nativeParseCSV) {
      window.parseCSV = function (text) {
        /* 记下原文，等整表写入时一并送去留档；看板本身不保留原始文件。 */
        PMB.lastImport = { text: text, filename: importFilename() };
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
      window.toast = function (message) { return nativeToast.call(this, PMB.fixWording(message)); };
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
        return PMB.fixWording(nativeTbl.call(this, id, cols, rows, options));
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
        if (rule.category !== 'report') {
          name = String(name).replace(/_\d{4}-\d{2}(?:-\d{2})?(?=\.[^.]+$)/, '_' + exportDate());
        }
        nativeDl.call(this, name, text, mime);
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


  /* 立项预算使用率一律现算，不读库里那一列。

     改之前它是存量列，有四个写入口、口径互不一致：项目详情弹窗保存会重算；导入月度
     底单和项目增删会重算，但分母为空时**保留旧值**；网格逐格编辑不重算——而分母
     totB 恰恰在可写白名单里；整表导入则是文件带什么是什么。同一行明细里，年度预算
     使用率是现算的（yrS / yrB），只有它读存量，跟 projects.cr 当年那个毛病一样。

     现算之后写入口归零：服务端不再产出它，白名单里也没有它了。页面四处读取点
     （下钻表、详情弹窗、成本页 KPI、TOP15 图）与 AI 明细段读到的都是这里改写后的值，
     所以不必逐处去包 board.html 里的函数——那几处有两个在写死的字符串里，
     逐处包要动 cleanHTML 的正则，换新版看板副本时最容易静默失效。

     分母缺失时置 null 而不是 0：看板对 null 显示「无预算」，对 0 会画一根 0% 的进度条，
     「没预算」和「一分没花」在图上长得一模一样。 */
  function liveBudgetRate() {
    var rows = (window.D || {}).projects;
    if (!Array.isArray(rows)) return;
    rows.forEach(function (row) {
      if (!row || typeof row !== 'object') return;
      var budget = Number(row.totB);
      var total = Number(row.totS);
      var ok = row.totB != null && row.totB !== '' && budget &&
        row.totS != null && row.totS !== '' && !isNaN(total);
      row.totR = ok ? +(total / budget * 100).toFixed(1) : null;
    });
  }

  PMB.num = num;
  PMB.versionOf = versionOf;
  PMB.init.applyPermissions = applyPermissions;
  PMB.init.liveBudgetRate = liveBudgetRate;

  /* 启动顺序照搬拆分前那张表，一个字没动——它是承重的：
     applyPermissions 要早于 km.js 的监听器，render 必须最后。
     某个文件没加载时对应的名字取不到，跳过即可，不影响其余。

     后加的两个各有各的位置：tagRowKeys **必须第一个**——它按下标把 row_key 钉到
     行对象上，而 sortDepts 会原地 sort D.depts，排过之后下标就对不上了；
     initGrid **必须最后**——它包 tbl 与 pgData，得包在其余包装的外面，
     网格页才能整页接管，不被日志清洗那一层挤进来。 */
  var INIT_ORDER = [
    'tagRowKeys',
    /* liveBudgetRate 必须早于所有读 totR 的人：applyAI 的明细段、bridge-ui 的超支
       筛选与 TOP15 图、以及最后那次 render()。它只改 D.projects 上的一列，
       不动下标，所以排在 tagRowKeys 之后是安全的。 */
    'liveBudgetRate',
    'applyPermissions', 'applyAI', 'buildChat', 'guardModalRepaint',
    'fixGoalCompletion', 'initMonthlyReport', 'normalizeIssueData', 'syncFromProjects', 'fixStaleHints',
    'fixScopeDeadEnd', 'lockMonthlyFields', 'addDeleteButton', 'addBackToProject', 'guardImport',
    'retypeMonthlyColumns', 'retireCostLedger', 'stopClientSideMonthly', 'pinLatestMonth',
    'multiSelectFilters', 'initProjectOwners', 'sortDepts', 'widenIssueDesc', 'lockRoleSelector',
    'addLogout', 'addLogPage', 'initGrid', 'initIT', 'initEngineering', 'initStaffEfficiency'
  ];

  preload();
  install();

  document.addEventListener('DOMContentLoaded', function () {
    INIT_ORDER.forEach(function (name) {
      var fn = PMB.init[name];
      if (fn) fn();
    });
    if (window.render) window.render();
  });
})();
