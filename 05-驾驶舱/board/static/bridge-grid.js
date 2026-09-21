/* 驾驶舱桥接层 · 底单详情页（类 Excel 网格）
 *
 * 数据中心那张「底单载入情况」表，每一行的底单名点进去就是这张底单的全量网格：
 * 可写的格子直接改，改完点「保存」一次性写库。
 *
 * 五条边界，都是故意的：
 * 1. **改了不自动存**。逐格自动提交等于没有「我还没想好」这个状态——删掉一个字
 *    就立刻落库，也没有反悔的地方。改动先攒着，标黄，点保存才写。
 * 2. **哪些列能改由服务端说了算**（__BRIDGE__.editableFields，就是后端的 EDITABLE_FIELDS）。
 * 3. **值的格式也由服务端说了算**（__BRIDGE__.fieldRules，就是后端的 FIELD_RULES）。
 *    前端照着同一份表当场标错，不另写一套——两套规则迟早对不上，那时候页面说
 *    「可以」、保存说「不行」，人只能一个个格子试。
 * 4. **行的身份靠 __rk，不靠下标**。sortDepts 会原地 sort D.depts，多选筛选会换掉
 *    行集合，按下标去 ROW_KEYS 里取，改的就是另一行了。
 * 5. **保存后整份数据重新拉一遍**。改一笔月度投入会连带项目年度支出、成本页 KPI、
 *    年度目标达成汇总；只更新改过的那一格，别的页面就停在改动之前。
 */
(function (PMB) {
  'use strict';
  if (!PMB) return;

  var B = PMB.B || {};
  var FLAGS = PMB.FLAGS || {};
  var ROW_KEYS = PMB.ROW_KEYS || {};
  var ROW_VERSIONS = PMB.ROW_VERSIONS || {};
  var EDITABLE = B.editableFields || {};
  var DELETABLE = B.deletableDatasets || [];
  var RULES = B.fieldRules || {};

  /* projects 有自己的新建/删除流程（bridge-projects.js 的「新建项目」），
     网格里再开一个入口，两条路写同一张表，谁也说不清该走哪条。 */
  var NO_CREATE = { projects: 1 };

  var PAGE_SIZE = 50;
  var G = { sheet: '', page: 1, q: '' };

  /* 攒着还没保存的改动：'dataset\u0000rowKey' → { dataset, rowKey, patch, before, cols } */
  var pending = {};
  /* 填得不对的格子：'dataset\u0000rowKey\u0000field' → 理由 */
  var errors = {};
  /* 上一次保存被服务端拒掉的行，画红边 */
  var badRows = {};
  var saving = false;

  function esc(v) { return window.esc ? window.esc(v) : String(v == null ? '' : v); }
  function qid(dataset, rowKey) { return dataset + '\u0000' + rowKey; }
  function cid(dataset, rowKey, field) { return dataset + '\u0000' + rowKey + '\u0000' + field; }
  function count(obj) { return Object.keys(obj).length; }

  /* ---------- 1. 行身份 ---------- */

  function tagRowKeys() {
    /* 在任何 init 动 D 之前，把库里的 row_key 钉到行对象上。对象引用不变，
       所以之后随便排序、筛选、复制到别的数组，这一行还认得出自己是哪一行。
       不可枚举：Object.assign / JSON.stringify / csvForType 都不该看见它。 */
    var D = window.D || {};
    Object.keys(ROW_KEYS).forEach(function (name) {
      var keys = ROW_KEYS[name] || [];
      var rows = D[name];
      if (!Array.isArray(rows) || !rows.length) return;
      if (rows.length !== keys.length && window.console) {
        // 对不上就别硬配：宁可这张表整张不可编辑，也不能把 A 行的改动写到 B 行上。
        console.warn('[grid] ' + name + ' 行数与 rowKeys 不一致（' +
          rows.length + ' vs ' + keys.length + '），该表不开放编辑');
        return;
      }
      rows.forEach(function (row, i) {
        if (row && typeof row === 'object') {
          Object.defineProperty(row, '__rk', {
            value: keys[i], writable: true, enumerable: false, configurable: true
          });
        }
      });
    });
  }

  function versionOf(dataset, rowKey) {
    var i = (ROW_KEYS[dataset] || []).indexOf(rowKey);
    var list = ROW_VERSIONS[dataset] || [];
    return (i >= 0 && i < list.length) ? list[i] : null;
  }

  function rowOf(dataset, rowKey) {
    var rows = (window.D || {})[dataset] || [];
    for (var i = 0; i < rows.length; i++) {
      if (rows[i] && rows[i].__rk === rowKey) return rows[i];
    }
    return null;
  }

  /* ---------- 2. 值的校验：与服务端 datasets.field_error 同构 ---------- */

  var DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
  var MONTH_RE = /^\d{4}-\d{2}$/;
  var MULTI_SEP = '、';

  /* '数据集.字段' 优先，再退回 '字段'——同名字段在不同底单里值域不一样：
     status 在年度目标是「已完成/滞后…」，在问题闭环是「进行中/已闭环」。 */
  function ruleFor(dataset, field) {
    return RULES[dataset + '.' + field] || RULES[field] || { kind: 'text', max: 500 };
  }

  function realDate(text, withDay) {
    var y = +text.slice(0, 4), m = +text.slice(5, 7), d = withDay ? +text.slice(8, 10) : 1;
    if (m < 1 || m > 12 || d < 1) return false;
    var probe = new Date(y, m - 1, d);
    return probe.getFullYear() === y && probe.getMonth() === m - 1 && probe.getDate() === d;
  }

  function valueError(dataset, field, value) {
    var rule = ruleFor(dataset, field);
    var kind = rule.kind;
    // 空值一律放行：清空一个格子是正常操作（撤销完成日、删掉备注）。
    if (value == null || value === '') return '';

    if (kind === 'enum') {
      if (typeof value !== 'string') return '要从给定的选项里选';
      var allowed = rule.values || [];
      var parts = rule.multi ? value.split(MULTI_SEP) : [value];
      var outside = [];
      for (var p = 0; p < parts.length; p++) {
        var one = parts[p].replace(/^\s+|\s+$/g, '');
        if (one && allowed.indexOf(one) < 0) outside.push(one);
      }
      return outside.length
        ? '「' + outside.join(MULTI_SEP) + '」不在可选范围内（' + allowed.join(MULTI_SEP) + '）'
        : '';
    }

    if (kind === 'num' || kind === 'int') {
      if (typeof value !== 'number' || isNaN(value)) return '要填数字';
      if (kind === 'int' && Math.floor(value) !== value) return '要填整数';
      if ('min' in rule && value < rule.min) return '不能小于 ' + rule.min;
      if ('max' in rule && value > rule.max) return '不能大于 ' + rule.max;
      return '';
    }
    if (kind === 'date' || kind === 'month') {
      if (typeof value !== 'string') return '日期要填文本';
      var withDay = kind === 'date';
      if (!(withDay ? DATE_RE : MONTH_RE).test(value)) {
        return '格式要写成 ' + (withDay ? 'YYYY-MM-DD' : 'YYYY-MM');
      }
      // 格式对不代表日子存在：2026-13-45 匹配得上正则。
      return realDate(value, withDay) ? '' : '不是一个真实存在的日期';
    }
    if (kind === 'list') {
      if (!Array.isArray(value)) return '要填一组人名';
      var total = 0;
      for (var i = 0; i < value.length; i++) {
        if (typeof value[i] !== 'string') return '人名要是文本';
        total += value[i].length;
      }
      return total > 500 ? '整体不能超过 500 字' : '';
    }
    if (typeof value !== 'string') return '要填文本';
    var max = rule.max || 500;
    return value.length > max ? '不能超过 ' + max + ' 字' : '';
  }

  /* ---------- 3. 列定义 ---------- */

  /* 列名、列序、字段名全部取自 IMPMAP——它同时也是导出表头，
     这样「网格里看到的」「导出的」「能回导的」三者永远是同一套列。 */
  function typeOf(dataset) {
    var map = window.IMPMAP || {};
    var names = Object.keys(map);
    for (var i = 0; i < names.length; i++) {
      if (map[names[i]] && map[names[i]].key === dataset) return names[i];
    }
    return '';
  }

  function datasetOf(type) {
    var cfg = (window.IMPMAP || {})[type];
    return cfg ? cfg.key : '';
  }

  /* 引用类字段的下拉：选项是活的（项目号、科室、人名随底单变），
     由看板的 optsFor() 现算。值域固定的那些不在这儿——它们走 ENUM_RULES。 */
  var SPEC = {
    code: { o: ['CODE'] },
    dept: { o: ['DEPT'] }, respDept: { o: ['DEPT'] },
    owner: { o: ['OWNER'] }, resp: { o: ['OWNER'] }, director: { o: ['OWNER'] }
  };

  /* 还没锁值域的低基数字段：选项从数据里采。锁了的走值域，见 colsOf。 */
  var SAMPLED = { status: 1, ontime: 1, cat: 1, prio: 1, level: 1, type: 1,
                  inKpi: 1, group: 1, pos: 1, ms: 1, mkt: 1, yrBelong: 1 };

  function sampleOpts(dataset, field) {
    var rows = (window.D || {})[dataset] || [];
    var seen = {}, out = [];
    for (var i = 0; i < rows.length; i++) {
      var v = rows[i] ? rows[i][field] : null;
      if (v == null || v === '' || typeof v === 'object') continue;
      var t = String(v);
      if (!seen[t]) { seen[t] = 1; out.push(t); }
      if (out.length > 12) return null;      // 基数太高，当自由文本
    }
    return out.length ? [''].concat(out.sort()) : null;
  }

  function monthOpts(dataset, field) {
    /* 月份不是随手写的文本：格式错一个字符，这笔钱就挂不到任何月份上，
       成本页和月报都看不见它。给下拉——数据里已有的月份，加上本年度 12 个月
       （新一年的第一笔投入总得有地方填）。 */
    var rows = (window.D || {})[dataset] || [];
    var seen = {};
    rows.forEach(function (row) {
      var v = String((row && row[field]) || '').trim();
      if (MONTH_RE.test(v)) seen[v] = 1;
    });
    var year = String((window.S && window.S.asOf) || '').slice(0, 4) ||
      String(new Date().getFullYear());
    for (var m = 1; m <= 12; m++) seen[year + '-' + (m < 10 ? '0' : '') + m] = 1;
    return [''].concat(Object.keys(seen).sort());
  }

  function colsOf(dataset) {
    var cfg = (window.IMPMAP || {})[typeOf(dataset)];
    if (!cfg) return [];
    var writable = EDITABLE[dataset] || [];
    return Object.keys(cfg.m).map(function (label) {
      var k = cfg.m[label];
      var spec = SPEC[dataset + '.' + k] || SPEC[k] || {};
      var rule = ruleFor(dataset, k);
      var col = { k: k, t: label, ro: writable.indexOf(k) < 0, kind: rule.kind, rule: rule };
      if (spec.o) col.o = spec.o;
      if (rule.kind === 'enum') {
        /* 值域锁住了，就照值域给下拉，不再从数据里采样——采样只能给出「已经有人填过的」，
           新值域项（比如风险等级三个值库里全是空的）永远选不到。
           多选的那几列（项目阶段、申报市场、项目来源）存的是顿号分隔的组合，
           下拉给不了任意组合，留文本框，靠校验拆开逐项挡。 */
        if (!rule.multi) col.o = ['' ].concat(rule.values || []);
      } else if (rule.kind === 'list') col.li = 1;
      else if (rule.kind === 'date') col.ty = 'date';
      else if (rule.kind === 'month' && !col.o) col.o = monthOpts(dataset, k);
      else if (rule.kind === 'num' || rule.kind === 'int') col.ty = 'number';
      if (!col.o && !col.ty && !col.li && rule.kind !== 'enum' && SAMPLED[k]) {
        var opts = sampleOpts(dataset, k);
        if (opts) col.o = opts;
      }
      return col;
    });
  }

  function colOf(dataset, field) {
    var list = colsOf(dataset);
    for (var i = 0; i < list.length; i++) {
      if (list[i].k === field) return list[i];
    }
    return null;
  }

  /* ---------- 4. 单元格 ---------- */

  function show(v, col) {
    if (col.li) return (v || []).join('、');
    return v == null ? '' : String(v);
  }

  function optionsFor(col, val) {
    var opts = (col.o.length === 1 && window.optsFor && window.optsFor(col.o[0]))
      ? window.optsFor(col.o[0]) : col.o.slice();
    var text = String(val == null ? '' : val);
    // 现有值不在选项里也得留着，否则一打开网格就把它改没了。
    if (text && opts.indexOf(text) < 0) opts.push(text);
    return opts.map(function (o) {
      return '<option' + (text === String(o) ? ' selected' : '') + '>' + esc(o) + '</option>';
    }).join('');
  }

  function canWrite() {
    return !!(window.canEdit && window.canEdit());
  }

  function cellHtml(dataset, row, col) {
    var rk = row.__rk;
    var held = rk ? pending[qid(dataset, rk)] : null;
    // 攒着的改动要画出来：重画（翻页、搜索、改完再回来）之后还得看得见自己改了什么。
    var v = (held && Object.prototype.hasOwnProperty.call(held.patch, col.k))
      ? held.patch[col.k] : row[col.k];

    if (col.ro || !rk || !canWrite()) {
      return '<td class="gro" title="' + esc(col.ro ? '这一列不可改' : '这一行不可改') + '">' +
        esc(show(v, col)) + '</td>';
    }
    var wrong = errors[cid(dataset, rk, col.k)];
    var dirty = held && Object.prototype.hasOwnProperty.call(held.patch, col.k);
    var cls = wrong ? ' gbad' : (dirty ? ' gdirty' : '');
    var at = ' data-gd="' + esc(dataset) + '" data-grk="' + esc(rk) + '" data-gk="' + esc(col.k) + '"' +
      ' class="' + (wrong ? 'gbad' : (dirty ? 'gdirty' : '')) + '"' +
      (wrong ? ' title="' + esc(wrong) + '"' : '');
    var body = col.o
      ? '<select' + at + '>' + optionsFor(col, v) + '</select>'
      : '<input' + at + (col.ty ? ' type="' + col.ty + '"' : '') +
        ' value="' + esc(show(v, col)) + '">';
    return '<td class="ged' + cls + '">' + body +
      (wrong ? '<span class="gwhy">' + esc(wrong) + '</span>' : '') + '</td>';
  }

  /* ---------- 5. 收改动（只攒，不提交） ---------- */

  function coerce(col, raw) {
    if (col.li) {
      return String(raw || '').split(/[、,，;；]/).map(function (x) { return x.trim(); })
        .filter(Boolean);
    }
    if (col.ty === 'number') {
      var text = String(raw == null ? '' : raw).trim();
      if (text === '') return null;
      var n = Number(text);
      // 不能退回 null：那样「填了字母」会被当成「清空」静默存下去。
      return isNaN(n) ? text : n;
    }
    return String(raw == null ? '' : raw).trim();
  }

  function onCellChange(el) {
    var dataset = el.dataset.gd, rowKey = el.dataset.grk, field = el.dataset.gk;
    var col = colOf(dataset, field);
    var row = rowOf(dataset, rowKey);
    if (!col || !row) return;

    var next = coerce(col, el.value);
    var id = qid(dataset, rowKey);
    var errId = cid(dataset, rowKey, field);
    var held = pending[id];
    var origin = (held && Object.prototype.hasOwnProperty.call(held.before, field))
      ? held.before[field] : row[field];

    var same = window.logRaw
      ? window.logRaw(origin, col.li) === window.logRaw(next, col.li)
      : String(origin) === String(next);

    if (same) {
      // 改回原样等于没改：把这一格从待保存里撤下来，别留一条「甲 → 甲」。
      delete errors[errId];
      if (held) {
        delete held.patch[field];
        delete held.before[field];
        delete held.cols[field];
        if (!count(held.patch)) delete pending[id];
      }
      paintCell(el, '');
      refreshBar();
      return;
    }

    var wrong = valueError(dataset, field, next);
    if (wrong) errors[errId] = wrong; else delete errors[errId];

    held = pending[id] || (pending[id] = { dataset: dataset, rowKey: rowKey,
                                           patch: {}, before: {}, cols: {} });
    if (!Object.prototype.hasOwnProperty.call(held.before, field)) held.before[field] = row[field];
    held.patch[field] = next;
    held.cols[field] = col;

    paintCell(el, wrong);
    refreshBar();
  }

  function paintCell(el, wrong) {
    if (!el.classList) return;
    el.classList.remove('gok');
    el.classList.toggle('gbad', !!wrong);
    el.classList.toggle('gdirty', !wrong);
    if (el.title !== undefined) el.title = wrong || '';
  }

  function commitFocused() {
    /* 光标还停在格子里的那一下改动，change 事件还没来。保存或重画之前先收掉，
       不然它随着 DOM 一起没了，用户以为改了。 */
    var el = document.activeElement;
    if (el && el.dataset && el.dataset.gk) onCellChange(el);
  }

  function dirtyRows() { return count(pending); }
  function dirtyCells() {
    return Object.keys(pending).reduce(function (sum, id) {
      return sum + count(pending[id].patch);
    }, 0);
  }

  function refreshBar() {
    /* 只换按钮条，不重画整张表——重画会让正在编辑的那一格失去焦点。 */
    var bar = document.getElementById('gsave');
    if (bar) bar.outerHTML = saveBarHtml();
  }

  /* ---------- 6. 保存 / 放弃 ---------- */

  function saveAll() {
    commitFocused();
    if (saving) return;
    if (count(errors)) {
      note('还有 ' + count(errors) + ' 处填得不对（红框），改好才能保存。', true);
      repaint();
      return;
    }
    var ids = Object.keys(pending);
    if (!ids.length) { note('没有要保存的改动。'); return; }

    var changes = ids.map(function (id) {
      var item = pending[id];
      return { dataset: item.dataset, rowKey: item.rowKey, patch: item.patch,
               version: versionOf(item.dataset, item.rowKey) };
    });
    var sent = pending;
    saving = true;
    refreshBar();

    PMB.post('/api/edits', { changes: changes, withPayload: true }).then(function (result) {
      ids.forEach(function (id) { logChange(sent[id]); });
      pending = {};
      errors = {};
      badRows = {};
      saving = false;
      var cells = changes.reduce(function (sum, c) { return sum + count(c.patch); }, 0);
      /* 整份数据重新拉一遍再画：改一笔月度投入会连带项目年度支出、成本页 KPI、
         年度目标达成汇总。只把改过的格子写回内存的话，别的页面停在改动之前。 */
      if (result && result.payload) applyPayload(result.payload);
      else if (window.render) window.render();
      note('已保存 ' + cells + ' 处改动，' + changes.length + ' 行已写入数据库。');
    }).catch(function (error) {
      /* 整批是一个事务，一行出错等于一行都没写。改动原样留在待保存里，
         人可以改完再存一次——清掉的话他刚填的一屏就没了。 */
      saving = false;
      ids.forEach(function (id) { badRows[id] = String((error && error.message) || '保存失败'); });
      note(String((error && error.message) || '保存失败') + ' 改动还留着，可以改完再存。', true);
      repaint();
    });
  }

  function discardAll() {
    commitFocused();
    if (!dirtyRows()) { note('没有未保存的改动。'); return; }
    if (!window.confirm('放弃这 ' + dirtyCells() + ' 处未保存的改动？')) return;
    pending = {};
    errors = {};
    badRows = {};
    repaint();
    note('已放弃未保存的改动。');
  }

  function applyPayload(payload) {
    /* 原地换内容，不换对象本身：window.D、PMB.ROW_KEYS 这些引用散在
       bridge-core / bridge-projects / km.js 里，换掉对象它们就还指着旧的那份。 */
    var D = window.D || {};
    var data = payload.data || {};
    Object.keys(data).forEach(function (name) {
      if (Array.isArray(D[name]) && Array.isArray(data[name])) {
        D[name].length = 0;
        Array.prototype.push.apply(D[name], data[name]);
      } else {
        D[name] = data[name];
      }
    });
    replaceInPlace(ROW_KEYS, payload.rowKeys);
    replaceInPlace(ROW_VERSIONS, payload.rowVersions);
    tagRowKeys();
    /* 载入时做过的那几道归一化得重做一遍：新数据是库里的原样，
       负责人还没从项目主数据同步过来，问题分类还没归一，科室还没排序。 */
    ['normalizeIssueData', 'syncOwnerFromProjects', 'sortDepts'].forEach(function (name) {
      var fn = PMB.init[name];
      if (fn) { try { fn(); } catch (e) { if (window.console) console.warn('[grid] ' + name, e); } }
    });
    if (window.render) window.render();
  }

  function replaceInPlace(target, source) {
    Object.keys(target).forEach(function (k) { delete target[k]; });
    Object.keys(source || {}).forEach(function (k) { target[k] = source[k]; });
  }

  function logChange(item) {
    /* 日志要能倒查「谁把哪个字段从什么改成了什么」，只记「改了 N 格」等于没记。 */
    if (!window.log || !window.logVal) return;
    var parts = Object.keys(item.patch).map(function (f) {
      var col = item.cols[f];
      return (window.logField ? window.logField(col.t) : col.t) + ' ' +
        window.logVal(item.before[f], col.li) + ' → ' + window.logVal(item.patch[f], col.li);
    });
    window.log('底单网格编辑', typeOf(item.dataset) + ' · ' + item.rowKey + '：' + parts.join('；'));
  }

  function note(message, isError) {
    if (window.toast) window.toast(message);
    if (isError && window.console) console.warn('[grid] ' + message);
  }

  /* ---------- 7. 网格页 ---------- */

  function visibleRows(dataset) {
    var rows = (window.D || {})[dataset] || [];
    var q = G.q.trim().toLowerCase();
    if (!q) return rows;
    var cols = colsOf(dataset);
    return rows.filter(function (row) {
      return cols.some(function (c) {
        return show(row[c.k], c).toLowerCase().indexOf(q) >= 0;
      });
    });
  }

  function saveBarHtml() {
    var cells = dirtyCells(), rows = dirtyRows(), wrong = count(errors);
    var h = '<div id="gsave" class="gsave' + (cells ? ' on' : '') + '">';
    if (saving) {
      h += '<span class="gstat">正在保存…</span>';
    } else if (wrong) {
      h += '<span class="gstat gerr">✗ ' + wrong + ' 处填得不对，改好才能保存</span>';
    } else if (cells) {
      h += '<span class="gstat">● ' + cells + ' 处改动未保存（' + rows + ' 行）</span>';
    } else {
      h += '<span class="gstat gmuted">改动会先攒着，点保存才写入数据库</span>';
    }
    h += '<span class="gsp"></span>';
    h += '<button class="btn gh"' + (cells && !saving ? ' onclick="fire(\'' +
      window.reg(discardAll) + '\')"' : ' disabled') + '>放弃修改</button> ';
    h += '<button class="btn"' + (cells && !saving && !wrong ? ' onclick="fire(\'' +
      window.reg(saveAll) + '\')"' : ' disabled') + '>保存' + (cells ? '（' + cells + '）' : '') + '</button>';
    return h + '</div>';
  }

  function gridHtml(dataset) {
    var cols = colsOf(dataset);
    if (!cols.length) return '<div class="empty">这张底单还没有列定义，无法在页面上编辑。</div>';
    var rows = visibleRows(dataset);
    var pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    if (G.page > pages) G.page = pages;
    var shown = rows.slice((G.page - 1) * PAGE_SIZE, G.page * PAGE_SIZE);
    var writable = (EDITABLE[dataset] || []).length;

    var h = '<div id="gridBox">';
    h += '<div class="gbar">' +
      '<button class="btn gh" onclick="fire(\'' + window.reg(closeSheet) + '\')">← 底单列表</button>' +
      '<input id="gq" placeholder="搜索本表…" value="' + esc(G.q) + '">' +
      '<span class="sm muted">共 ' + rows.length + ' 行' +
      (G.q ? '（筛选自 ' + ((window.D || {})[dataset] || []).length + ' 行）' : '') +
      '　可改 ' + writable + ' 列</span>' +
      '<span class="gsp"></span>' +
      (canWrite() && !NO_CREATE[dataset]
        ? '<button class="btn gh" onclick="fire(\'' + window.reg(function () { addRow(dataset); }) + '\')">+ 新增一行</button> '
        : '') +
      '<button class="btn gh" onclick="fire(\'' + window.reg(function () { exportSheet(dataset); }) + '\')">⬇ 导出 Excel</button>' +
      '</div>';

    if (canWrite()) h += saveBarHtml();
    else h += '<div class="hint">当前角色只读。编辑需要「填报任务 / 问题」权限。</div>';

    h += '<div class="gwrap"><table class="gtbl"><thead><tr><th class="gidx">#</th>' +
      cols.map(function (c) {
        return '<th class="' + (c.ro ? 'gro' : '') + '" title="' +
          esc(c.ro ? '只读列' : hintOf(c)) + '">' + esc(c.t) + (c.ro ? '' : ' ✎') + '</th>';
      }).join('') +
      (canDelete(dataset) ? '<th class="gidx"></th>' : '') +
      '</tr></thead><tbody>';

    if (!shown.length) {
      h += '<tr><td class="gempty" colspan="' + (cols.length + 2) + '">没有匹配的行</td></tr>';
    }
    shown.forEach(function (row, i) {
      var id = qid(dataset, row.__rk);
      var bad = badRows[id];
      var cls = bad ? ' class="gbadrow"' : (pending[id] ? ' class="gdirtyrow"' : '');
      h += '<tr' + cls + (bad ? ' title="' + esc(bad) + '"' : '') + '>' +
        '<td class="gidx">' + ((G.page - 1) * PAGE_SIZE + i + 1) + '</td>' +
        cols.map(function (c) { return cellHtml(dataset, row, c); }).join('') +
        (canDelete(dataset)
          ? '<td class="gidx">' + (row.__rk
            ? '<button class="btn gh gdel" onclick="fire(\'' +
              window.reg(function () { removeRow(dataset, row.__rk); }) + '\')">删</button>'
            : '') + '</td>'
          : '') +
        '</tr>';
    });
    h += '</tbody></table></div>';

    if (pages > 1) {
      h += '<div class="gpage">' +
        pageBtn('« 首页', 1, pages) + pageBtn('‹ 上一页', G.page - 1, pages) +
        '<span>第 <b>' + G.page + '</b> / ' + pages + ' 页</span>' +
        pageBtn('下一页 ›', G.page + 1, pages) + pageBtn('末页 »', pages, pages) +
        '</div>';
    }
    h += '<div class="hint">灰底列不可改：主键、系统算出来的（使用率、团队人数、完成度），' +
      '以及由别的底单顶掉的（项目支出来自月度投入）。' +
      '保存会写入数据库，并把用到这份数据的其它页面一起刷新。</div>';
    return h + '</div>';
  }

  function hintOf(col) {
    var rule = col.rule || {};
    if (col.kind === 'enum') {
      return (rule.multi ? '多选，顿号分隔。可选：' : '可选：') + (rule.values || []).join(MULTI_SEP);
    }
    if (col.kind === 'date') return '填 YYYY-MM-DD';
    if (col.kind === 'month') return '选月份（YYYY-MM）';
    if (col.kind === 'num' || col.kind === 'int') {
      var range = ('min' in rule ? rule.min : '') + '~' + ('max' in rule ? rule.max : '');
      return '填数字 ' + (range === '~' ? '' : range);
    }
    if (col.kind === 'list') return '多个人名用顿号分隔';
    return '可编辑';
  }

  function pageBtn(label, to, pages) {
    var on = to >= 1 && to <= pages && to !== G.page;
    return '<button class="btn gh"' + (on
      ? ' onclick="fire(\'' + window.reg(function () { G.page = to; repaint(); }) + '\')"'
      : ' disabled') + '>' + label + '</button>';
  }

  function canDelete(dataset) {
    return canWrite() && DELETABLE.indexOf(dataset) >= 0;
  }

  function repaint() {
    /* 只重画网格，不走全局 render()：整页重建会丢掉滚动位置和搜索框焦点。 */
    commitFocused();
    var box = document.getElementById('gridBox');
    if (!box) { if (window.render) window.render(); return; }
    box.outerHTML = gridHtml(G.sheet);
  }

  /* ---------- 8. 增删与导出 ---------- */

  function guardDirty(what) {
    if (!dirtyRows()) return true;
    return window.confirm('还有 ' + dirtyCells() + ' 处改动没保存，' + what + '会丢掉它们。继续？');
  }

  function addRow(dataset) {
    var cols = colsOf(dataset);
    var writable = EDITABLE[dataset] || [];
    // 建行时主键可写（服务端 _check_fields 的 creating 分支），之后就锁死了。
    var keys = cols.filter(function (c) { return c.ro && writable.indexOf(c.k) < 0; });
    var body = '<div class="efm">' + cols.map(function (c) {
      return '<label class="f"' + (c.li ? ' style="grid-column:span 2"' : '') + '>' + esc(c.t) +
        (window.fieldInput ? window.fieldInput('gn_' + c.k, c, null) : '') + '</label>';
    }).join('') + '</div>' +
      '<div class="hint">主键列（' + (keys.map(function (c) { return c.t; }).join('、') || '无') +
      '）只有新增这一次能填，建好之后不可改。新增会立即写入数据库。</div>' +
      '<button class="btn" onclick="fire(\'' + window.reg(function () { submitRow(dataset); }) + '\')">新增</button>';
    window.modal('新增一行 · ' + typeOf(dataset), body, true);
  }

  function submitRow(dataset) {
    var payload = {};
    var wrong = [];
    colsOf(dataset).forEach(function (c) {
      var el = document.getElementById('gn_' + c.k);
      if (!el) return;
      var v = coerce(c, el.value);
      if (c.li ? !v.length : (v === '' || v == null)) return;
      var why = valueError(dataset, c.k, v);
      if (why) wrong.push(c.t + ' ' + why); else payload[c.k] = v;
    });
    if (wrong.length) { note('填得不对：' + wrong.join('；'), true); return; }
    if (!Object.keys(payload).length) { note('一个字段都没填。'); return; }
    PMB.post('/api/rows', { dataset: dataset, payload: payload }).then(function (result) {
      var rowKey = result && result.rowKey;
      if (!rowKey) return;
      /* 本地补上这一行，顺带把 rowKey / 版本号登记好，新行立刻就能继续改。
         服务端给的版本号是 1（append_dataset_row 的默认值）。 */
      var rows = (window.D || {})[dataset] || ((window.D || {})[dataset] = []);
      Object.defineProperty(payload, '__rk', { value: rowKey, writable: true, enumerable: false, configurable: true });
      rows.push(payload);
      (ROW_KEYS[dataset] || (ROW_KEYS[dataset] = [])).push(rowKey);
      (ROW_VERSIONS[dataset] || (ROW_VERSIONS[dataset] = [])).push(1);
      if (window.log) window.log('底单新增行', typeOf(dataset) + ' · ' + rowKey);
      if (window.closeModal) window.closeModal();
      note('已新增一行。');
      repaint();
    });
  }

  function removeRow(dataset, rowKey) {
    if (!window.confirm('删除这一行？删除后不再出现在任何页面与导出里。')) return;
    var version = versionOf(dataset, rowKey);
    var url = '/api/rows/' + encodeURIComponent(dataset) + '/' + encodeURIComponent(rowKey) +
      (version == null ? '' : '?version=' + version);
    PMB.post(url, { __method: 'DELETE', data: null }).then(function () {
      var rows = (window.D || {})[dataset] || [];
      for (var i = 0; i < rows.length; i++) {
        if (rows[i] && rows[i].__rk === rowKey) { rows.splice(i, 1); break; }
      }
      var ki = (ROW_KEYS[dataset] || []).indexOf(rowKey);
      if (ki >= 0) {
        ROW_KEYS[dataset].splice(ki, 1);
        if (ROW_VERSIONS[dataset]) ROW_VERSIONS[dataset].splice(ki, 1);
      }
      delete pending[qid(dataset, rowKey)];
      if (window.log) window.log('底单删除行', typeOf(dataset) + ' · ' + rowKey);
      note('已删除。');
      repaint();
    });
  }

  function exportSheet(dataset) {
    if (!FLAGS.importExport) {
      note('导出底单需要「导入 / 导出底单」权限，请找管理员在权限表里勾上。');
      return;
    }
    if (dirtyRows()) {
      note('有 ' + dirtyCells() + ' 处改动还没保存，导出的是保存前的数据。', true);
    }
    var type = typeOf(dataset);
    var rows = visibleRows(dataset);          // 搜索过就导筛选后的，所见即所得
    var csv = window.csvForType(type, rows);
    var stamp = (window.S && window.S.asOf) || '';
    var filename = '底单_' + type + '_' + stamp + '.csv';
    /* 先留档拿到 fileId，再按 xlsx 取回来——服务端存的时候已经转过一份，
       下载到的是真 xlsx，不是改了扩展名的 CSV。 */
    PMB.post('/api/files', { category: 'dataset', dataset: dataset, filename: filename, content: csv })
      .then(function (result) {
        if (result && result.fileId) {
          window.location.href = '/api/files/' + result.fileId + '?fmt=xlsx';
          if (window.log) window.log('导出底单', type + '（' + rows.length + ' 行）');
        }
      });
  }

  /* ---------- 9. 接进数据中心 ---------- */

  function openSheet(dataset) {
    if (!guardDirty('切换底单')) return;
    G.sheet = dataset;
    G.page = 1;
    G.q = '';
    pending = {};
    errors = {};
    badRows = {};
    if (window.render) window.render();
    window.scrollTo(0, 0);
  }

  function closeSheet() {
    if (!guardDirty('返回列表')) return;
    pending = {};
    errors = {};
    badRows = {};
    G.sheet = '';
    if (window.render) window.render();
  }

  function patchDataCenter() {
    /* 底单名变成可点的链接。改 tbl 的列定义而不是事后替换 HTML 字符串：
       底单名里带括号、斜杠的话，字符串替换会误伤。 */
    var nativeTbl = window.tbl;
    if (nativeTbl) {
      window.tbl = function (id, cols, rows, options) {
        if (id === 'ds') {
          cols = cols.map(function (col) {
            if (col.k !== 'n') return col;
            return {
              k: col.k, t: col.t, cls: col.cls,
              sv: function (row) { return row.n; },
              r: function (row) {
                var dataset = datasetOf(row.n);
                if (!dataset || !colsOf(dataset).length) return esc(row.n);
                var writable = (EDITABLE[dataset] || []).length;
                return '<a class="glink" onclick="fire(\'' +
                  window.reg(function () { openSheet(dataset); }) + '\')">' + esc(row.n) + '</a>' +
                  (writable ? '' : ' <span class="sm muted">（只读）</span>');
              }
            };
          });
        }
        return nativeTbl.call(this, id, cols, rows, options);
      };
    }

    var nativePgData = window.pgData;
    if (nativePgData) {
      window.pgData = function () {
        if (G.sheet) return gridHtml(G.sheet);
        var html = nativePgData.apply(this, arguments);
        return hideImport(html);
      };
    }
  }

  function sectionRange(html, title) {
    /* 找出 sec(title, …) 那一整块的起止。按 <div> 配平数，不用正则：
       这些区块里嵌了好几层 div，非贪婪正则会在第一个 </div></div> 提前收尾，
       剩半截标签留在页面上。 */
    var at = html.indexOf('<h3>' + title);
    if (at < 0) return null;
    var head = html.lastIndexOf('<div class="sec">', at);
    if (head < 0) return null;
    var depth = 0, i = head;
    var open = /<div\b/g, close = /<\/div>/g;
    while (i < html.length) {
      open.lastIndex = i; close.lastIndex = i;
      var o = open.exec(html), c = close.exec(html);
      if (!c) return null;
      if (o && o.index < c.index) { depth += 1; i = o.index + 4; continue; }
      depth -= 1;
      i = c.index + 6;
      if (depth === 0) return [head, i];
    }
    return null;
  }

  function hideImport(html) {
    /* 导入改成 PMO / 管理员专用：底单现在在页面上直接改，普通人不该再碰整表覆盖——
       那是「这张表从现在起以这份为准」，一次点错就把别人当天的填报全抹了。
       权限位判定服务端也有（replace_dataset 要 PERM_IMPORT_EXPORT），这里只是别把
       按钮摆在没权限的人面前，让他填完一屏才被拒。 */
    if (FLAGS.importExport) return html;
    var range = sectionRange(html, '数据导入');
    if (!range) return html;
    return html.slice(0, range[0]) +
      '<div class="sec"><h3>数据导入<span class="sp"></span></h3><div class="bd">' +
      '<p class="sm muted">整表导入是 PMO / 管理员的通道。要改数据，点上面「底单载入情况」里的底单名，' +
      '进去直接改——改一格存一格，不会碰到别人的行。</p></div></div>' +
      html.slice(range[1]);
  }

  function installStyles() {
    var css =
      '.gbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px}' +
      '.gbar .gsp,.gsave .gsp{flex:1}' +
      '.gbar #gq{padding:4px 8px;font-size:12px;border:1px solid #cfe2f5;border-radius:4px;min-width:180px}' +
      '.gsave{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;' +
      'padding:7px 10px;border:1px solid #eef4fa;border-radius:4px;background:#fbfcfd}' +
      '.gsave.on{border-color:#e8a33d;background:#fffaf0}' +
      '.gsave .gstat{font-size:12px;color:#8a5a00;font-weight:600}' +
      '.gsave .gstat.gmuted{color:#8a99a8;font-weight:400}' +
      '.gsave .gstat.gerr{color:#d9534f}' +
      '.gwrap{overflow:auto;max-height:66vh;border:1px solid #e3eef8;border-radius:4px}' +
      '.gtbl{border-collapse:separate;border-spacing:0;font-size:12px;width:100%}' +
      '.gtbl th{position:sticky;top:0;z-index:2;background:#eaf3fb;color:#1f5c99;font-weight:600;' +
      'padding:6px 8px;text-align:left;white-space:nowrap;border-bottom:1px solid #cfe2f5}' +
      '.gtbl th.gro{color:#8a99a8;background:#f3f6f9}' +
      '.gtbl td{padding:2px 4px;border-bottom:1px solid #f0f5fa;vertical-align:middle}' +
      '.gtbl td.gro{padding:6px 8px;color:#5b6b7a;background:#fbfcfd;white-space:nowrap;' +
      'max-width:280px;overflow:hidden;text-overflow:ellipsis}' +
      '.gtbl td.gidx{padding:6px 8px;color:#9aa8b5;text-align:center;white-space:nowrap}' +
      '.gtbl td.gempty{padding:20px;text-align:center;color:#8a99a8}' +
      '.gtbl td.ged{position:relative}' +
      '.gtbl td.ged input,.gtbl td.ged select{width:100%;min-width:90px;box-sizing:border-box;' +
      'border:1px solid transparent;background:transparent;padding:4px 6px;font-size:12px;' +
      'font-family:inherit;border-radius:3px}' +
      '.gtbl td.ged input:hover,.gtbl td.ged select:hover{border-color:#cfe2f5;background:#fff}' +
      '.gtbl td.ged input:focus,.gtbl td.ged select:focus{outline:0;border-color:#4f91c9;' +
      'background:#fff;box-shadow:0 0 0 2px rgba(79,145,201,.15)}' +
      '.gtbl input.gdirty,.gtbl select.gdirty{border-color:#e8a33d!important;background:#fffaf0!important}' +
      '.gtbl input.gbad,.gtbl select.gbad{border-color:#d9534f!important;background:#fdf3f3!important}' +
      '.gtbl td.gbad .gwhy{display:block;font-size:10px;color:#d9534f;padding:1px 6px 2px}' +
      '.gtbl tr.gdirtyrow td.gidx{color:#e8a33d;font-weight:700}' +
      '.gtbl tr.gbadrow td{background:#fdf3f3}' +
      '.gtbl .gdel{padding:1px 7px;font-size:11px}' +
      '.gpage{display:flex;gap:6px;align-items:center;padding:8px 2px;font-size:12px;color:#666}' +
      '.glink{color:#1f5c99;cursor:pointer;text-decoration:underline}' +
      '.glink:hover{color:#d9534f}';
    var tag = document.createElement('style');
    tag.textContent = css;
    document.head.appendChild(tag);
  }

  function installEvents() {
    document.addEventListener('change', function (e) {
      var el = e && e.target;
      if (el && el.dataset && el.dataset.gk) onCellChange(el);
    });
    document.addEventListener('input', function (e) {
      var el = e && e.target;
      if (el && el.id === 'gq') {
        G.q = el.value;
        G.page = 1;
        repaint();
        var box = document.getElementById('gq');
        if (box) { box.focus(); if (box.setSelectionRange) box.setSelectionRange(box.value.length, box.value.length); }
      }
    });
    /* 左侧导航点「数据中心」该回到底单列表，而不是停在上次那张网格。
       捕获阶段：boot() 给 .nv 绑的是 onclick，晚于这里。 */
    document.addEventListener('click', function (e) {
      var target = e && e.target;
      var nav = target && target.closest ? target.closest('#nav .nv') : null;
      if (!nav) return;
      if (dirtyRows() && !guardDirty('离开这一页')) {
        if (e.stopPropagation) e.stopPropagation();
        if (e.preventDefault) e.preventDefault();
        return;
      }
      pending = {};
      errors = {};
      G.sheet = '';
    }, true);
    /* 关页面 / 刷新前拦一下。显式保存之后这个更要紧：改了一屏没点保存就关掉，
       不拦就是白改。 */
    window.addEventListener('beforeunload', function (e) {
      commitFocused();
      if (!dirtyRows()) return;
      e.preventDefault();
      e.returnValue = '';
    });
  }

  function initGrid() {
    installStyles();
    installEvents();
    patchDataCenter();
  }

  PMB.init.tagRowKeys = tagRowKeys;
  PMB.init.initGrid = initGrid;
})(window.__PMB__);
