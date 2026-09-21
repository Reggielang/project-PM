/* 驾驶舱桥接层 · 底单详情页（类 Excel 网格）
 *
 * 数据中心那张「底单载入情况」表，每一行的底单名点进去就是这张底单的全量网格：
 * 可写的格子直接改，离开格子就提交，不再走「下载模板 → Excel 改 → 回导」那一圈。
 *
 * 三条边界，都是故意的：
 * 1. **哪些列能改由服务端说了算**（__BRIDGE__.editableFields，就是后端的 EDITABLE_FIELDS）。
 *    前端再抄一份的话两边迟早对不上——用户改了半天，提交时才被 422 顶回来。
 * 2. **行的身份靠 __rk，不靠下标**。sortDepts 会原地 sort D.depts，多选筛选会换掉行集合，
 *    按下标去 ROW_KEYS 里取，改的就是另一行了。
 * 3. **不走 EDITS / localStorage**，直接 POST /api/edits。EDITS 那条路是为 V6 单机版的
 *    覆盖层模型留的，网格没有这个历史包袱，多绕一层只会多一处能对不上的地方。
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

  /* projects 有自己的新建/删除流程（bridge-projects.js 的「新建项目」），
     网格里再开一个入口，两条路写同一张表，谁也说不清该走哪条。 */
  var NO_CREATE = { projects: 1 };

  var PAGE_SIZE = 50;
  var G = { sheet: '', page: 1, q: '' };

  var queue = {};        // 待提交：'dataset\u0000rowKey' → { dataset, rowKey, patch }
  var timer = null;
  var badRows = {};      // 提交失败的行，画红边：'dataset\u0000rowKey' → 原因

  function $(sel) { return document.querySelector(sel); }
  function esc(v) { return window.esc ? window.esc(v) : String(v == null ? '' : v); }
  function qid(dataset, rowKey) { return dataset + '\u0000' + rowKey; }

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

  function bumpVersion(dataset, rowKey) {
    /* 自己刚写成功的那一版要记下来，否则同一格连改两下，第二下撞上自己造成的 409。 */
    var i = (ROW_KEYS[dataset] || []).indexOf(rowKey);
    var list = ROW_VERSIONS[dataset];
    if (i >= 0 && list && i < list.length) list[i] += 1;
  }

  /* ---------- 2. 列定义 ---------- */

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

  /* 显式类型：能确定的就写死，写不准的留给下面的采样。
     键是 '数据集.字段'，取不到再退回 '字段'。 */
  var SPEC = {
    'projects.start': { ty: 'date' },
    'goals.planFirst': { ty: 'date' },
    'goals.planLast': { ty: 'date' },
    'goals.fin': { ty: 'date' },
    /* tasks 的这三列历史上填过「已完成」「延至三季度」这类文字，不是纯日期，
       用 date 控件会把存量值显示成空白，看起来像数据丢了。 */
    'tasks.plan': {}, 'tasks.latest': {}, 'tasks.fin': {},
    'projects.big': { o: ['', '制剂', '原料药'] },
    'projects.sub': { o: ['SUB'] },
    'projects.stage': { o: ['STAGE'] },
    'projects.tech': { li: 1 }, 'projects.qa': { li: 1 }, 'projects.pharm': { li: 1 },
    code: { o: ['CODE'] },
    dept: { o: ['DEPT'] }, respDept: { o: ['DEPT'] },
    owner: { o: ['OWNER'] }, resp: { o: ['OWNER'] }, director: { o: ['OWNER'] }
  };

  /* 低基数字段：选项直接从当前数据里采，比写死一份枚举更不容易过时。 */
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

  function colsOf(dataset) {
    var cfg = (window.IMPMAP || {})[typeOf(dataset)];
    if (!cfg) return [];
    var writable = EDITABLE[dataset] || [];
    return Object.keys(cfg.m).map(function (label) {
      var k = cfg.m[label];
      var spec = SPEC[dataset + '.' + k] || SPEC[k] || {};
      var col = { k: k, t: label, ro: writable.indexOf(k) < 0 };
      if (spec.o) col.o = spec.o;
      if (spec.ty) col.ty = spec.ty;
      if (spec.li) col.li = 1;
      if (!col.o && (window.NUMF || {})[k]) col.ty = 'number';
      if (!col.o && !col.ty && !col.li && SAMPLED[k]) {
        var opts = sampleOpts(dataset, k);
        if (opts) col.o = opts;
      }
      return col;
    });
  }

  /* ---------- 3. 单元格 ---------- */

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

  function cellHtml(dataset, row, col) {
    var v = row[col.k];
    if (col.ro || !row.__rk || !canWrite()) {
      return '<td class="gro" title="' + esc(col.ro ? '这一列不可改' : '这一行不可改') + '">' +
        esc(show(v, col)) + '</td>';
    }
    var at = ' data-gd="' + esc(dataset) + '" data-grk="' + esc(row.__rk) + '" data-gk="' + esc(col.k) + '"';
    if (col.o) {
      return '<td class="ged"><select' + at + '>' + optionsFor(col, v) + '</select></td>';
    }
    return '<td class="ged"><input' + at + (col.ty ? ' type="' + col.ty + '"' : '') +
      ' value="' + esc(show(v, col)) + '"></td>';
  }

  function canWrite() {
    return !!(window.canEdit && window.canEdit());
  }

  /* ---------- 4. 改动入队与提交 ---------- */

  function coerce(col, raw) {
    if (col.li) {
      return String(raw || '').split(/[、,，;；]/).map(function (x) { return x.trim(); })
        .filter(Boolean);
    }
    if (col.ty === 'number') return raw === '' ? null : window.num(raw);
    return String(raw == null ? '' : raw).trim();
  }

  function rowOf(dataset, rowKey) {
    var rows = (window.D || {})[dataset] || [];
    for (var i = 0; i < rows.length; i++) {
      if (rows[i] && rows[i].__rk === rowKey) return rows[i];
    }
    return null;
  }

  function onCellChange(el) {
    var dataset = el.dataset.gd, rowKey = el.dataset.grk, field = el.dataset.gk;
    var col = colsOf(dataset).filter(function (c) { return c.k === field; })[0];
    var row = rowOf(dataset, rowKey);
    if (!col || !row) return;

    var next = coerce(col, el.value);
    var before = row[field];
    if (window.logRaw && window.logRaw(before, col.li) === window.logRaw(next, col.li)) {
      el.classList.remove('gdirty');
      return;      // 点进去又点出来，没真改，不提交也不记日志
    }

    /* 先写进内存再提交：别的页面（成本、进度）读的是同一个 D，
       等服务端回来再改的话，中间切页看到的还是旧值。提交失败会在下面回滚。 */
    row[field] = next;
    el.classList.add('gdirty');

    var id = qid(dataset, rowKey);
    var item = queue[id] || (queue[id] = { dataset: dataset, rowKey: rowKey, patch: {}, before: {}, cols: {} });
    if (!(field in item.before)) item.before[field] = before;
    item.patch[field] = next;
    item.cols[field] = col;

    delete badRows[id];
    if (timer) clearTimeout(timer);
    timer = setTimeout(flush, 400);      // 连着改几格合成一次请求
  }

  function flush() {
    timer = null;
    var ids = Object.keys(queue);
    if (!ids.length) return;
    var sent = queue;
    queue = {};

    var changes = ids.map(function (id) {
      var item = sent[id];
      return { dataset: item.dataset, rowKey: item.rowKey, patch: item.patch,
               version: versionOf(item.dataset, item.rowKey) };
    });

    PMB.post('/api/edits', { changes: changes }).then(function () {
      ids.forEach(function (id) {
        var item = sent[id];
        bumpVersion(item.dataset, item.rowKey);
        logChange(item);
      });
      mark(ids, 'ok');
      if (changes.some(function (c) { return c.dataset === 'monthly'; })) {
        // 月度投入改了，服务端跟着重算了项目支出；本地这份还是旧的。
        note('已保存。项目支出已在服务端重算，刷新页面后成本页才会更新。');
      }
    }).catch(function (error) {
      /* 整批是一个事务，一行冲突等于一行都没写。把内存里的乐观更新退回去，
         否则屏幕上是新值、库里是旧值，人会以为存上了。 */
      ids.forEach(function (id) {
        var item = sent[id];
        var row = rowOf(item.dataset, item.rowKey);
        var pending = queue[id];
        if (row) Object.keys(item.before).forEach(function (f) {
          /* 这一格在等服务端回话的工夫里又被改了一次，新值已经排在下一批里。
             照样回滚的话，库里最后是新值、屏幕上是老值——比不回滚还糟。 */
          if (pending && Object.prototype.hasOwnProperty.call(pending.patch, f)) return;
          row[f] = item.before[f];
        });
        badRows[id] = String((error && error.message) || '保存失败');
      });
      mark(ids, 'bad');
      note(String((error && error.message) || '保存失败') + ' 标红的行已还原成库里的值。', true);
      repaint();
    });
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

  function mark(ids, kind) {
    ids.forEach(function (id) {
      var parts = id.split('\u0000');
      var sel = '[data-gd="' + cssEsc(parts[0]) + '"][data-grk="' + cssEsc(parts[1]) + '"]';
      Array.prototype.forEach.call(document.querySelectorAll(sel), function (el) {
        el.classList.remove('gdirty');
        el.classList.toggle('gbad', kind === 'bad');
        if (kind === 'ok') {
          el.classList.add('gok');
          setTimeout(function () { el.classList.remove('gok'); }, 1200);
        }
      });
    });
  }

  function cssEsc(text) {
    return String(text).replace(/["\\]/g, function (c) { return '\\' + c; });
  }

  function note(message, isError) {
    if (window.toast) window.toast(message);
    if (isError && window.console) console.warn('[grid] ' + message);
  }

  /* ---------- 5. 网格页 ---------- */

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
      '<button class="btn" onclick="fire(\'' + window.reg(function () { exportSheet(dataset); }) + '\')">⬇ 导出 Excel</button>' +
      '</div>';

    if (!canWrite()) {
      h += '<div class="hint">当前角色只读。编辑需要「填报任务 / 问题」权限。</div>';
    }

    h += '<div class="gwrap"><table class="gtbl"><thead><tr><th class="gidx">#</th>' +
      cols.map(function (c) {
        return '<th class="' + (c.ro ? 'gro' : '') + '" title="' +
          esc(c.ro ? '只读列' : '可编辑') + '">' + esc(c.t) + (c.ro ? '' : ' ✎') + '</th>';
      }).join('') +
      (canDelete(dataset) ? '<th class="gidx"></th>' : '') +
      '</tr></thead><tbody>';

    if (!shown.length) {
      h += '<tr><td class="gempty" colspan="' + (cols.length + 2) + '">没有匹配的行</td></tr>';
    }
    shown.forEach(function (row, i) {
      var bad = badRows[qid(dataset, row.__rk)];
      h += '<tr' + (bad ? ' class="gbadrow" title="' + esc(bad) + '"' : '') + '>' +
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
    h += '<div class="hint">改完点一下别处即保存，绿框代表已写入库。灰底列不可改：主键、' +
      '系统算出来的（使用率、团队人数、完成度），以及由别的底单顶掉的（项目支出来自月度投入）。</div>';
    return h + '</div>';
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

  function commitFocused() {
    /* 光标还停在格子里的那一下改动，change 事件还没来。重画或离开页面之前先收掉，
       不然它随着 DOM 一起没了，用户以为改了。 */
    var el = document.activeElement;
    if (el && el.dataset && el.dataset.gk) onCellChange(el);
  }

  function repaint() {
    /* 只重画网格，不走全局 render()：整页重建会丢掉滚动位置和搜索框焦点。 */
    commitFocused();
    var box = document.getElementById('gridBox');
    if (!box) { if (window.render) window.render(); return; }
    box.outerHTML = gridHtml(G.sheet);
  }

  /* ---------- 6. 增删与导出 ---------- */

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
      '）只有新增这一次能填，建好之后不可改。</div>' +
      '<button class="btn" onclick="fire(\'' + window.reg(function () { submitRow(dataset); }) + '\')">新增</button>';
    window.modal('新增一行 · ' + typeOf(dataset), body, true);
  }

  function submitRow(dataset) {
    var payload = {};
    colsOf(dataset).forEach(function (c) {
      var el = document.getElementById('gn_' + c.k);
      if (!el) return;
      var v = coerce(c, el.value);
      if (c.li ? v.length : (v !== '' && v != null)) payload[c.k] = v;
    });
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

  /* ---------- 7. 接进数据中心 ---------- */

  function openSheet(dataset) {
    G.sheet = dataset;
    G.page = 1;
    G.q = '';
    badRows = {};
    if (window.render) window.render();
    window.scrollTo(0, 0);
  }

  function closeSheet() {
    if (timer) { clearTimeout(timer); flush(); }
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
      '.gbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}' +
      '.gbar .gsp{flex:1}' +
      '.gbar #gq{padding:4px 8px;font-size:12px;border:1px solid #cfe2f5;border-radius:4px;min-width:180px}' +
      '.gwrap{overflow:auto;max-height:70vh;border:1px solid #e3eef8;border-radius:4px}' +
      '.gtbl{border-collapse:separate;border-spacing:0;font-size:12px;width:100%}' +
      '.gtbl th{position:sticky;top:0;z-index:2;background:#eaf3fb;color:#1f5c99;font-weight:600;' +
      'padding:6px 8px;text-align:left;white-space:nowrap;border-bottom:1px solid #cfe2f5}' +
      '.gtbl th.gro{color:#8a99a8;background:#f3f6f9}' +
      '.gtbl td{padding:2px 4px;border-bottom:1px solid #f0f5fa;vertical-align:middle}' +
      '.gtbl td.gro{padding:6px 8px;color:#5b6b7a;background:#fbfcfd;white-space:nowrap;' +
      'max-width:280px;overflow:hidden;text-overflow:ellipsis}' +
      '.gtbl td.gidx{padding:6px 8px;color:#9aa8b5;text-align:center;white-space:nowrap}' +
      '.gtbl td.gempty{padding:20px;text-align:center;color:#8a99a8}' +
      '.gtbl td.ged input,.gtbl td.ged select{width:100%;min-width:90px;box-sizing:border-box;' +
      'border:1px solid transparent;background:transparent;padding:4px 6px;font-size:12px;' +
      'font-family:inherit;border-radius:3px}' +
      '.gtbl td.ged input:hover,.gtbl td.ged select:hover{border-color:#cfe2f5;background:#fff}' +
      '.gtbl td.ged input:focus,.gtbl td.ged select:focus{outline:0;border-color:#4f91c9;' +
      'background:#fff;box-shadow:0 0 0 2px rgba(79,145,201,.15)}' +
      '.gtbl .gdirty{border-color:#e8a33d!important;background:#fffaf0!important}' +
      '.gtbl .gok{border-color:#5cb85c!important;background:#f4fbf4!important}' +
      '.gtbl .gbad{border-color:#d9534f!important;background:#fdf3f3!important}' +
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
      var el = e.target;
      if (el && el.dataset && el.dataset.gk) onCellChange(el);
    });
    document.addEventListener('input', function (e) {
      var el = e.target;
      if (el && el.id === 'gq') {
        G.q = el.value;
        G.page = 1;
        repaint();
        var box = document.getElementById('gq');
        if (box) { box.focus(); box.setSelectionRange(box.value.length, box.value.length); }
      }
    });
    /* 左侧导航点「数据中心」该回到底单列表，而不是停在上次那张网格。
       捕获阶段：boot() 给 .nv 绑的是 onclick，晚于这里。 */
    document.addEventListener('click', function (e) {
      var target = e && e.target;
      var nav = target && target.closest ? target.closest('#nav .nv') : null;
      if (nav) G.sheet = '';
    }, true);
    /* 还有改动没提交就离开页面，浏览器会拦一下。400ms 的防抖窗口不长，但刚改完
       最后一格就按刷新是很常见的动作，不拦就是静默丢一格。 */
    window.addEventListener('beforeunload', function (e) {
      commitFocused();
      if (!Object.keys(queue).length) return;
      flush();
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
