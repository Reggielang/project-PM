/* 关键指标模块（V8）前端。
 *
 * 和 bridge.js 一样，看板 HTML 一个字未改：这里只做三件事——
 *   1. 往 NAV 里塞一个页签，并包一层 window.render 接管它的渲染；
 *   2. 在页头右上角插一个到期预警铃铛（需求 3）；
 *   3. 台账一律按需拉取（决策 1），进哪个项目的哪个专项才发哪个请求。
 *
 * 为什么必须包 render：看板的 render() 里那句
 *     body = ({ overview: pgOverview, …, data: pgData })[S.page]();
 * 是**硬编码**的页面映射，新页签的 key 不在里面会直接抛 TypeError。
 * 只往 NAV 里 push 是不够的，这一点踩过。
 *
 * 样式全用看板已有的类（.sec/.tw/.tag/.chip/.kpi/.bar/.hint/.empty/.btn），
 * 只补矩阵、进度链、铃铛三处专用样式，配色取看板的 CSS 变量，不另起一套。
 */
(function () {
  'use strict';

  var PAGE = 'km';
  var B = window.__BRIDGE__ || {};
  var FLAGS = (B.bootstrap || {}).flags || {};

  var META = null;          // /api/km/meta 的结果
  var ALERTS = { alerts: [], counts: {} };
  var ROWS = {};            // "模块|项目代码" → 行数组，按需拉来就缓存
  var ST = { proj: '', mod: 'ref', loading: false, err: '', showGray: false };
  var BELL = { scope: 'all', level: 'all', search: '', open: Object.create(null) };
  var EDIT = null;          // 详情弹窗里正在编辑的那一行

  function $(s) { return document.querySelector(s); }
  function $$(s) { return Array.prototype.slice.call(document.querySelectorAll(s)); }
  function esc(v) {
    return String(v == null ? '' : v).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  }
  function toast(m) { if (window.toast) window.toast(m); }
  function mod(k) {
    var list = (META && META.modules) || [];
    for (var i = 0; i < list.length; i++) if (list[i].key === k) return list[i];
    return null;
  }
  function cacheKey(m, code) { return m + '|' + code; }
  function chainKey(m) {
    /* 进度链存在哪个字段里由 schema 决定（真实字段是 steps），不能硬编码。 */
    for (var i = 0; i < (m.fields || []).length; i++) {
      if (m.fields[i].kind === 'chain') return m.fields[i].key;
    }
    return '';
  }
  function normChain(value, length) {
    /* 与服务端 km.normalize_chain 同语义：定长日期数组，空串=未完成；
     * 旧版本存的是"完成到第 N 步"的整数，这里一并升级，免得老行显示成一步没做。 */
    var out = [], i;
    for (i = 0; i < length; i++) out.push('');
    if (typeof value === 'number') return out;
    if (Object.prototype.toString.call(value) === '[object Array]') {
      for (i = 0; i < Math.min(value.length, length); i++) {
        var it = value[i];
        out[i] = String((it && (it.date || it.d)) || (typeof it === 'string' ? it : '') || '').trim();
      }
    }
    return out;
  }
  function today() {
    var d = new Date();
    return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
  }

  /* ---------- 请求 ---------- */

  function api(path, options) {
    return fetch(path, Object.assign({
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' }
    }, options || {})).then(function (r) {
      if (r.ok) return r.json();
      return r.json().catch(function () { return {}; }).then(function (p) {
        throw new Error(p.detail || ('请求失败（HTTP ' + r.status + '）'));
      });
    });
  }

  function loadMeta() {
    return api('/api/km/meta').then(function (data) {
      META = data;
      if (!ST.proj && data.projects && data.projects.length) ST.proj = data.projects[0].code;
      drawBell();
      return data;
    });
  }

  function loadAlerts() {
    return api('/api/alerts').then(function (data) {
      ALERTS = data; drawBell(); return data;
    }).catch(function () { /* 铃铛拿不到不该影响主页面，静默 */ });
  }

  function loadRows(moduleKey, code, force) {
    var key = cacheKey(moduleKey, code);
    if (ROWS[key] && !force) return Promise.resolve(ROWS[key]);
    ST.loading = true; paint();
    return api('/api/km/' + encodeURIComponent(moduleKey) + '?code=' + encodeURIComponent(code))
      .then(function (data) {
        ROWS[key] = data.rows || [];
        return window.__KM_EXTRA__
          ? window.__KM_EXTRA__.load(moduleKey, code, !!force)
          : null;
      }).then(function () {
        ST.loading = false; ST.err = '';
        return ROWS[key];
      })
      .catch(function (e) { ST.loading = false; ST.err = e.message; return []; });
  }

  /* ---------- 页面渲染 ---------- */

  function ensureRows() {
    /* 从导航进页面时也要把当前专项的行取回来——只画不取的话台账永远是空的。
     * 缓存命中就不重复发请求，这是按需拉取的另一半。 */
    var m = mod(ST.mod);
    if (!META || !m || !m.enabled || !ST.proj) return;
    if (ROWS[cacheKey(m.key, ST.proj)]) return;
    loadRows(m.key, ST.proj).then(paint);
  }

  function paint() {
    if (!window.S || window.S.page !== PAGE) return;
    var wrap = $('#wrap');
    if (wrap) wrap.innerHTML = pageHtml();
    bindPage();
  }

  function pageHtml() {
    if (!META) return '<div class="empty">正在加载关键指标…</div>';
    if (!META.projects.length) {
      return '<div class="empty">当前可见范围内没有项目。<br>' +
             '<span class="sm">关键指标台账按项目归集，看不到项目就看不到台账。</span></div>';
    }
    return projPicker() + kpiRow() + matrixSec() + ledgerSec();
  }

  function projLabel(p) {
    var label = p.code + (p.name ? ' · ' + p.name : '');
    /* 拆分项目（CR287 / CA288）标出它在项目主数据里的归属，免得以为是新项目。 */
    if (p.parent) label += '（主数据 ' + p.parent + '）';
    return label;
  }

  function projPicker() {
    /* 不用 <select>：76 个项目只能滚动找，记不住代码就得一行行看。
       换成输入框 + 过滤列表，代码和名称都能搜。 */
    var cur = META.projects.filter(function (p) { return p.code === ST.proj; })[0];
    return '<div class="kmpick"><span class="ctl">项目 ' +
      '<span class="kmsearch"><input id="kmProjInput" autocomplete="off" spellcheck="false"' +
      ' placeholder="输入项目代码或名称搜索" value="' + esc(cur ? projLabel(cur) : '') + '">' +
      '<div id="kmProjList" class="kmopts" hidden></div></span></span>' +
      '<span class="sm muted">共 ' + META.projects.length + ' 个可见项目' +
      (META.scope === 'all' ? '' : '（已按可见范围过滤）') + '</span></div>';
  }

  function projMatches(keyword) {
    var q = String(keyword || '').trim().toLowerCase();
    if (!q) return META.projects.slice();
    /* 代码和名称都参与匹配：既认得「SU083」，也认得「蔗糖铁」。 */
    return META.projects.filter(function (p) {
      return projLabel(p).toLowerCase().indexOf(q) >= 0;
    });
  }

  function paintProjList(keyword) {
    var box = document.getElementById('kmProjList');
    if (!box) return;
    var hits = projMatches(keyword);
    if (!hits.length) {
      box.innerHTML = '<div class="kmopt none">没有匹配的项目</div>';
    } else {
      box.innerHTML = hits.slice(0, 200).map(function (p, i) {
        return '<div class="kmopt' + (p.code === ST.proj ? ' cur' : '') + (i === 0 ? ' on' : '') +
          '" data-code="' + esc(p.code) + '"><b>' + esc(p.code) + '</b>' +
          (p.name ? ' <span class="sm muted">' + esc(p.name) + '</span>' : '') + '</div>';
      }).join('') +
      (hits.length > 200 ? '<div class="kmopt none">还有 ' + (hits.length - 200) +
        ' 个，继续输入缩小范围</div>' : '');
    }
    box.hidden = false;
  }

  function closeProjList() {
    var box = document.getElementById('kmProjList');
    if (box) box.hidden = true;
  }

  function pickProj(code) {
    if (!code || code === ST.proj) { closeProjList(); return; }
    ST.proj = code;
    closeProjList();
    paint();
    ensureRows();
  }

  function kpiRow() {
    var mine = ALERTS.alerts.filter(function (a) { return a.code === ST.proj; });
    var bad = mine.filter(function (a) { return a.level === 'bad'; }).length;
    var warn = mine.filter(function (a) { return a.level === 'warn'; }).length;
    var gray = mine.filter(function (a) { return a.level === 'gray'; }).length;
    var ready = META.modules.filter(function (m) { return m.enabled; }).length;
    function kpi(cls, lb, vl, unit, sub) {
      return '<div class="kpi ' + cls + '"><div class="lb">' + lb + '</div><div class="vl">' +
             vl + '<small>' + unit + '</small></div><div class="sub">' + sub + '</div></div>';
    }
    return '<div class="kpis">' +
      kpi('', '专项台账', META.modules.length, '个', ready + ' 个已开放填报') +
      kpi(bad ? 'bad' : (warn ? 'warn' : 'ok'), '本项目到期预警', bad + warn, '条',
          bad + ' 条已过期 / ' + warn + ' 条临近') +
      kpi(gray ? 'warn' : '', '缺日期锚点', gray, '条', gray ? '这些行不会自动提醒' : '锚点齐全') +
      kpi('', '当前项目', esc(ST.proj), '', META.scope === 'all' ? '可见全部项目' : '按可见范围过滤') +
      '</div>';
  }

  function matrixSec() {
    var byMod = {};
    ALERTS.alerts.forEach(function (a) {
      if (a.code !== ST.proj) return;
      byMod[a.module] = (byMod[a.module] || 0) + (a.level === 'gray' ? 0 : 1);
    });
    var cards = META.modules.map(function (m) {
      var n = (ROWS[cacheKey(m.key, ST.proj)] || []).length;
      var cls = 'kmc' + (ST.mod === m.key ? ' on' : '') +
                (byMod[m.key] ? ' alert' : (m.draft ? ' draft' : ' ready'));
      return '<button type="button" class="' + cls + '" data-k="' + esc(m.key) + '">' +
        '<div class="nm"><i>' + m.icon + '</i>' + esc(m.title) +
          (byMod[m.key] ? ' <span class="tag km-count">' + byMod[m.key] + '</span>' : '') +
          (m.draft ? ' <span class="tag t-warn">建议稿</span>' : '') + '</div>' +
        '<div class="an"><b>锚点</b> ' + esc(m.anchorLabel) + '</div>' +
      '</button>';
    }).join('');
    return '<div class="sec"><h3>十四个专项 <span class="note">' + esc(ST.proj) +
      '</span><span class="sp"></span><span class="note">点卡片切换下方台账</span></h3>' +
      '<div class="bd"><div class="kmmx" id="kmMatrix">' + cards + '</div></div></div>';
  }

  function ledgerSec() {
    var m = mod(ST.mod);
    if (!m) return '';
    var head = '<div class="sec"><h3>' + m.icon + ' ' + esc(m.title) + ' · 台账 ' +
      '<span class="note">' + esc(ST.proj) + '</span><span class="sp"></span>' +
      (m.draft ? '<span class="tag t-warn">字段为建议稿</span>' : '') +
      (FLAGS.edit
        ? '<button class="btn" id="kmAdd">＋ 新增一行</button>'
        : '<span class="note">没有「编辑/导出」权限，只能查看</span>') +
      '</h3><div class="bd" id="kmLedger">';

    if (ST.err) return head + '<div class="hint">读取失败：' + esc(ST.err) + '</div></div></div>';
    if (ST.loading) return head + '<div class="empty">加载中…</div></div></div>';

    var rows = ROWS[cacheKey(m.key, ST.proj)] || [];
    var body = '';
    if (m.draft) {
      body += '<div class="hint"><b>字段为建议稿</b>，各专业确认前可以试填，但确认时字段可能调整。' +
        '请' + esc(m.title) + '口径负责人确认三件事：填哪些字段、哪个日期字段驱动预警、提前多久报警。' +
        '当前锚点是<b>' + esc(labelOf(m, m.anchorField)) + '</b>。</div>';
    }
    if (m.chain.length) {
      body += '<div class="hint">采购进度十步：' + m.chain.join(' → ') +
        '。' + (FLAGS.edit ? '点击编辑打开详情逐步勾选。' : '点击行查看详情。') + '<b>' + esc(labelOf(m, m.anchorField)) + '</b>驱动预警：' +
        esc(m.anchorLabel) + '</div>';
    }
    var more = window.__KM_EXTRA__ ? window.__KM_EXTRA__.section(m.key, ST.proj, !!FLAGS.edit, rows) : '';
    if (!rows.length) {
      return head + body + '<div class="empty">本项目还没有这个专项的记录。' +
        (FLAGS.edit ? '<br><span class="sm">点右上角「新增一行」开始填报。</span>' : '') +
        '</div>' + more + '</div></div>';
    }
    var cols = m.fields.filter(function (f) { return f.kind !== 'longtext' || f.key === 'desc' || (m.key === 'nc' && f.key === 'note'); });
    body += '<div class="tw"><table><thead><tr>' +
      (FLAGS.edit ? '<th class="kmop">操作</th>' : '') +
      cols.map(function (f) { return '<th>' + esc(f.label) + '</th>'; }).join('') +
      '</tr></thead><tbody>' +
      rows.map(function (r, i) {
        return '<tr class="kmrow" data-i="' + i + '" data-row-key="' + esc(r.rowKey) + '">' +
          (FLAGS.edit ? '<td class="kmop"><button type="button" class="btn gh km-edit" data-i="' +
            i + '">编辑</button></td>' : '') +
          cols.map(function (f) { return '<td>' + cellHtml(m, f, r) + '</td>'; }).join('') +
        '</tr>';
      }).join('') + '</tbody></table></div>' +
      '<div class="sm muted" style="margin-top:8px">' +
      (FLAGS.edit ? '点击每行左侧的「编辑」按钮进入编辑。' : '点击行查看详情。') + '共 ' + rows.length + ' 行。</div>';
    return head + body + more + '</div></div>';
  }

  function labelOf(m, key) {
    for (var i = 0; i < m.fields.length; i++) if (m.fields[i].key === key) return m.fields[i].label;
    return key;
  }

  function cellHtml(m, f, row) {
    var v = row[f.key];
    if (f.kind === 'chain') {
      var chain = normChain(v, m.chain.length);
      var done = chain.filter(function (d) { return d; }).length;
      var total = m.chain.length;
      var pct = total ? Math.round(done / total * 100) : 0;
      /* 最近完成的一步是哪天，一眼看出停没停 */
      var last = chain.filter(function (d) { return d; }).sort().pop() || '';
      return '<span class="bar"><i style="width:' + pct + '%"></i></span> ' +
             '<span class="sm">' + done + '/' + total + '</span>' +
             (last ? '<div class="sm muted">最近 ' + esc(last) + '</div>' : '');
    }
    if (f.kind === 'attach') {
      var n = (v && v.length) || 0;
      return n ? ('<span class="tag t-blue">' + n + ' 张</span>')
               : '<span class="sm muted">P2 提供</span>';
    }
    if (!v) return '<span class="sm muted">—</span>';
    if (f.key === m.anchorField) return '<b>' + esc(v) + '</b>';
    if (f.kind === 'enum') {
      var tone = (v === '已办理' || v === '已解除') ? 't-ok'
               : (v === '待决策' ? 't-warn' : 't-gray');
      return '<span class="tag ' + tone + '">' + esc(v) + '</span>';
    }
    var text = String(v);
    return esc(text.length > 40 ? text.slice(0, 40) + '…' : text);
  }

  /* ---------- 详情弹窗 ---------- */

  function openRow(index) {
    var m = mod(ST.mod);
    var rows = ROWS[cacheKey(m.key, ST.proj)] || [];
    EDIT = { module: m, index: index, row: Object.assign({}, index < 0 ? blankRow(m) : rows[index]) };
    if (window.__KM_EXTRA__) window.__KM_EXTRA__.resetPendingRowFiles();
    drawModal();
  }

  function blankRow(m) {
    var row = {};
    m.fields.forEach(function (f) {
      row[f.key] = f.kind === 'chain' ? normChain(null, m.chain.length)
                 : (f.kind === 'attach' ? [] : '');
    });
    return row;
  }

  function drawModal() {
    var m = EDIT.module, row = EDIT.row, isNew = EDIT.index < 0;
    var h = '';
    m.fields.forEach(function (f) {
      if (f.kind === 'chain' || f.kind === 'attach') return;
      h += '<div class="kmf"><span>' + esc(f.label) +
        (f.required ? ' <b class="req">*</b>' : '') +
        (f.hint ? ' <i class="sm muted">' + esc(f.hint) + '</i>' : '') + '</span>';
      if (f.kind === 'enum') {
        h += '<select data-f="' + f.key + '"><option value="">—</option>' +
          f.options.map(function (o) {
            return '<option' + (row[f.key] === o ? ' selected' : '') + '>' + esc(o) + '</option>';
          }).join('') + '</select>';
      } else if (f.kind === 'longtext') {
        h += '<textarea data-f="' + f.key + '" rows="3">' + esc(row[f.key] || '') + '</textarea>';
      } else if (f.key === m.chainGateField) {
        /* 这个值就是卡点那一步的完成日期，由服务端同步，不让人手填两遍。 */
        h += '<input type="date" data-derived="1"' + (row[f.key] ? '' : ' class="km-date-empty"') +
             ' value="' + esc(row[f.key] || '') +
             '" readonly>';
      } else {
        var type = f.kind === 'date' ? 'date' : (f.kind === 'month' ? 'month' : 'text');
        h += '<input type="' + type + '" data-f="' + f.key + '"' +
             ((type === 'date' || type === 'month') && !row[f.key] ? ' class="km-date-empty"' : '') +
             ' value="' + esc(row[f.key] || '') + '">';
      }
      h += '</div>';
    });

    var body = '<div class="kmform">' + h + '</div>';
    if (m.chain.length) {
      body += '<div class="kmsh">采购进度 · 每一步填完成日期（留空＝未完成）</div>' +
              '<div class="hint">预警靠这些日期算「停滞多久」「有没有跳步」，所以完成一步就把日期补上。点「今天」可快速填入。</div>' +
              '<div class="kmchain" id="kmChain"></div>';
    }
    body += window.__KM_EXTRA__
      ? window.__KM_EXTRA__.rowSection(m.key, ST.proj, row.rowKey || '', !!FLAGS.edit)
      : '';
    body += (FLAGS.edit ? '<div id="kmUploadError" class="hint" hidden></div>' : '') +
      '<div class="kmbar">' +
      (FLAGS.edit ? '<button class="btn" id="kmSave">保存</button>' : '') +
      (FLAGS.edit && !isNew ? '<button class="btn gh" id="kmDel">删除本行</button>' : '') +
      '<span class="sp" style="flex:1"></span>' +
      (FLAGS.edit ? '' : '<span class="sm muted">只读：缺少「编辑/导出」权限</span>') +
      '</div>';

    window.modal((isNew ? '新增 · ' : '') + m.icon + ' ' + m.title + ' · ' + ST.proj, body, true);
    if (m.chain.length) drawChain();
    var save = document.getElementById('kmSave');
    if (save) save.onclick = submitRow;
    var del = document.getElementById('kmDel');
    if (del) del.onclick = deleteRow;
    $$('#modal [data-f]').forEach(function (el) {
      el.oninput = el.onchange = function () {
        EDIT.row[el.dataset.f] = el.value;
        if (el.type === 'date' || el.type === 'month') el.classList.toggle('km-date-empty', !el.value);
      };
    });
    if (window.__KM_EXTRA__) window.__KM_EXTRA__.bindRow(m.key, ST.proj, row.rowKey || '', !!FLAGS.edit);
  }

  function drawChain() {
    var m = EDIT.module, ck = chainKey(m);
    if (!ck) return;
    var chain = normChain(EDIT.row[ck], m.chain.length);
    EDIT.row[ck] = chain;
    var box = document.getElementById('kmChain');
    if (!box) return;
    box.innerHTML = m.chain.map(function (t, i) {
      var day = chain[i];
      return '<div class="kmstp' + (day ? ' done' : '') + (i === m.chainGate ? ' gate' : '') + '">' +
        '<b><span class="mk">' + (day ? '✓' : '') + '</span>' + ('0' + (i + 1)).slice(-2) + '</b>' +
        '<span>' + esc(t) + '</span>' +
        '<input type="date" class="kmdate' + (day ? '' : ' km-date-empty') +
          '" data-s="' + i + '" value="' + esc(day) +
          '"' + (FLAGS.edit ? '' : ' readonly') + '>' +
        (FLAGS.edit
          ? '<button type="button" class="kmnow" data-s="' + i + '">' +
            (day ? '清除' : '今天') + '</button>'
          : '') +
      '</div>';
    }).join('');

    Array.prototype.forEach.call(box.querySelectorAll('.kmdate'), function (input) {
      input.oninput = function () {
        EDIT.row[ck][Number(input.dataset.s)] = input.value.trim();
        input.classList.toggle('km-date-empty', !input.value);
        syncDerived();
      };
      input.onchange = function () { drawChain(); };   // 重画只为刷新对勾与按钮文案
    });
    Array.prototype.forEach.call(box.querySelectorAll('.kmnow'), function (btn) {
      btn.onclick = function () {
        var i = Number(btn.dataset.s);
        EDIT.row[ck][i] = EDIT.row[ck][i] ? '' : today();
        drawChain();
      };
    });
    syncDerived();
  }

  function syncDerived() {
    /* 卡点那一步的完成日期就是「进口批件下发时间」，实时回显，和服务端同一口径。 */
    var m = EDIT.module, ck = chainKey(m);
    if (!m.chainGateField || m.chainGate < 0 || !ck) return;
    var day = (EDIT.row[ck] || [])[m.chainGate] || '';
    EDIT.row[m.chainGateField] = day;
    var input = document.querySelector('#modal [data-derived]');
    if (input) {
      input.value = day;
      input.classList.toggle('km-date-empty', !day);
    }
  }

  function submitRow() {
    var edit = EDIT, m = edit.module, isNew = edit.index < 0, code = ST.proj;
    var save = document.getElementById('kmSave');
    var pendingBox = document.querySelector('#modal .kmx-att-pending');
    var pending = window.__KM_EXTRA__ ? window.__KM_EXTRA__.pendingRowFiles() : [];
    var rowSaved = false;
    save.disabled = true;
    if (pendingBox) pendingBox.style.pointerEvents = 'none';
    var uploadError = document.getElementById('kmUploadError');
    if (uploadError) uploadError.hidden = true;
    var values = {};
    m.fields.forEach(function (f) {
      if (f.kind === 'attach') return;                 // P2 之前不提交附件
      if (f.key === m.chainGateField) return;          // 服务端从进度链算，不接受前端另填
      values[f.key] = f.kind === 'chain'
        ? normChain(edit.row[f.key], m.chain.length)
        : (edit.row[f.key] || '');
    });
    var url = '/api/km/' + encodeURIComponent(m.key) + (isNew ? '' : '/' + encodeURIComponent(edit.row.rowKey));
    api(url, { method: isNew ? 'POST' : 'PATCH', body: JSON.stringify({ code: code, values: values }) })
      .then(function (result) {
        rowSaved = true;
        if (isNew) { edit.row.rowKey = result.rowKey; edit.index = 0; }
        return window.__KM_EXTRA__
          ? window.__KM_EXTRA__.uploadPendingRowFiles(code, m.key, edit.row.rowKey, pending)
          : Promise.resolve();
      })
      .then(function () {
        if (EDIT === edit) {
          if (window.closeModal) window.closeModal(); else $('#mask').classList.remove('on');
        }
        toast(isNew ? '已新增' : '已保存');
        return refreshAfterWrite(m);
      })
      .catch(function (e) {
        if (EDIT === edit) {
          save.disabled = false;
          if (pendingBox) pendingBox.style.pointerEvents = '';
          if (rowSaved && uploadError) {
            uploadError.textContent = '本行已保存，附件上传失败。点击保存重试：' + e.message;
            uploadError.hidden = false;
          }
        }
        toast(rowSaved ? '本行已保存，附件上传失败：' + e.message : e.message);
        if (rowSaved && isNew) refreshAfterWrite(m);
      });
  }

  function deleteRow() {
    if (!window.confirm('删除这一行？删除会留痕，但页面上不再显示。')) return;
    var m = EDIT.module;
    api('/api/km/' + encodeURIComponent(m.key) + '/' + encodeURIComponent(EDIT.row.rowKey),
        { method: 'DELETE' })
      .then(function () {
        if (window.closeModal) window.closeModal(); else $('#mask').classList.remove('on');
        toast('已删除');
        return refreshAfterWrite(m);
      })
      .catch(function (e) { toast(e.message); });
  }

  function refreshAfterWrite(m) {
    /* 写完必须重取：服务端会清洗字段、补默认值，本地那份不一定和库里一致。 */
    return loadRows(m.key, ST.proj, true).then(function () {
      return loadAlerts();
    }).then(paint);
  }

  /* ---------- 预警铃铛（需求 3：主页面右上角） ---------- */

  function installBell() {
    var top = $('#top');
    if (!top || document.getElementById('kmBellWrap')) return;
    var span = document.createElement('span');
    span.id = 'kmBellWrap';
    span.innerHTML =
      '<button id="kmBell" type="button" aria-expanded="false">🔔 到期预警 <span class="cnt" id="kmBellCnt">·</span></button>' +
      '<div id="kmPanel" hidden><div class="ph">到期与超期事项<span style="flex:1"></span>' +
      '<button class="x" type="button" id="kmPanelX" aria-label="关闭">×</button></div>' +
      '<div id="kmAlertFilters" class="kmaf"></div>' +
      '<div class="pb" id="kmPanelBody"></div>' +
      '<div class="pf">日期和进度预警按台账行合并计数，展开可查看全部原因。完成状态及实际日期会消除对应提醒；有效期和质量风险仍保留。</div></div>';
    /* 插在「批示意见」之前，和原有三个按钮排在一起。 */
    var anchor = document.getElementById('btnDv');
    if (anchor) top.insertBefore(span, anchor); else top.appendChild(span);

    document.getElementById('kmBell').onclick = function (e) { e.stopPropagation(); togglePanel(); };
    document.getElementById('kmPanelX').onclick = function () { togglePanel(false); };
    document.getElementById('kmPanel').addEventListener('click', function (e) { e.stopPropagation(); });
    document.getElementById('kmAlertFilters').onclick = function (e) {
      var button = e.target.closest('button[data-scope],button[data-level]');
      if (!button) return;
      if (button.dataset.scope) {
        BELL.scope = button.dataset.scope;
        BELL.search = '';
        BELL.open = Object.create(null);
      } else BELL.level = button.dataset.level;
      ST.showGray = false;
      drawBell();
    };
    document.getElementById('kmAlertFilters').oninput = function (e) {
      if (e.target.id !== 'kmAlertSearch') return;
      BELL.search = e.target.value.trim().toLowerCase();
      BELL.open = Object.create(null);
      drawBellList();
    };
    document.getElementById('kmPanelBody').onclick = function (e) {
      var group = e.target.closest('.kmag');
      if (group) {
        BELL.open[group.dataset.code] = !BELL.open[group.dataset.code];
        drawBellList();
        return;
      }
      if (e.target.closest('#kmGrayToggle')) {
        ST.showGray = !ST.showGray;
        drawBellList();
        return;
      }
      var button = e.target.closest('.kmal[data-a]');
      if (!button) return;
      var a = ALERTS.alerts[Number(button.dataset.a)];
      if (!a) return;
      ST.proj = a.code; ST.mod = a.module;
      togglePanel(false);
      window.S.page = PAGE;
      loadRows(a.module, a.code, true).then(function () {
        window.render();
        var target = $$('#kmLedger .kmrow').filter(function (row) {
          return row.dataset.rowKey === a.rowKey;
        })[0];
        if (target) {
          target.classList.add('km-alert-row');
          target.tabIndex = -1;
          target.scrollIntoView({ block: 'center' });
          target.focus({ preventScroll: true });
        }
      });
      window.scrollTo(0, 0);
      toast('已跳到 ' + a.code + ' 的「' + a.moduleTitle + '」台账');
    };
    document.addEventListener('click', function () { togglePanel(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') togglePanel(false); });
  }

  function togglePanel(force) {
    var p = document.getElementById('kmPanel');
    if (!p) return;
    var open = (force === undefined) ? p.hidden : force;
    if (open && p.hidden) {
      BELL.scope = window.S && window.S.page === PAGE && ST.proj ? 'current' : 'all';
      BELL.level = 'all'; BELL.search = ''; BELL.open = Object.create(null);
      ST.showGray = false;
      drawBell();
    }
    p.hidden = !open;
    document.getElementById('kmBell').setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function drawBell() {
    var cnt = document.getElementById('kmBellCnt');
    if (!cnt) return;
    var badge = (ALERTS.counts && ALERTS.counts.badge) || 0;
    cnt.textContent = badge;
    document.getElementById('kmBell').classList.toggle('quiet', badge === 0);
    var filters = document.getElementById('kmAlertFilters');
    var live = ALERTS.alerts.filter(function (a) { return a.level !== 'gray'; });
    var current = live.filter(function (a) { return a.code === ST.proj; });
    var scope = BELL.scope === 'current' ? current : live;
    var matched = scope.filter(function (a) { return alertProjectMatches(a.code, BELL.search); });
    var bad = matched.filter(function (a) { return a.level === 'bad'; }).length;
    var warn = matched.filter(function (a) { return a.level === 'warn'; }).length;
    filters.innerHTML = '<div class="kmaf-scope">' +
      (window.S && window.S.page === PAGE && ST.proj
        ? '<button type="button" data-scope="current" aria-pressed="' + (BELL.scope === 'current') +
          '">本项目 ' + current.length + '</button>' : '') +
      '<button type="button" data-scope="all" aria-pressed="' + (BELL.scope === 'all') +
      '">全部项目 ' + live.length + '</button></div>' +
      (BELL.scope === 'all' ? '<input id="kmAlertSearch" type="search" autocomplete="off"' +
        ' aria-label="搜索项目" placeholder="搜索项目代码或名称" value="' + esc(BELL.search) + '">' : '') +
      '<div class="kmaf-level">' +
      '<button type="button" data-level="all" aria-pressed="' + (BELL.level === 'all') +
      '">全部 ' + matched.length + '</button>' +
      '<button type="button" data-level="bad" aria-pressed="' + (BELL.level === 'bad') +
      '">已逾期 ' + bad + '</button>' +
      '<button type="button" data-level="warn" aria-pressed="' + (BELL.level === 'warn') +
      '">临期 ' + warn + '</button></div>';
    drawBellList();
  }

  function alertProjectMatches(code, search) {
    if (!search) return true;
    var project = ((META && META.projects) || []).filter(function (p) { return p.code === code; })[0];
    return (project ? projLabel(project) : code).toLowerCase().indexOf(search) >= 0;
  }

  function drawBellList() {
    var body = document.getElementById('kmPanelBody');
    if (!ALERTS.alerts.length) {
      body.innerHTML = '<div class="empty" style="padding:18px">当前可见范围内没有到期事项 🎉</div>';
      return;
    }
    /* 真实数据里「缺日期锚点」的行很多（迁移后一度 54 条），全铺出来会把
     * 真正要处置的红黄条淹掉。默认收起，点一下再展开。 */
    var scoped = ALERTS.alerts.filter(function (a) {
      return (BELL.scope !== 'current' || a.code === ST.proj) &&
        alertProjectMatches(a.code, BELL.search);
    });
    var matched = scoped.filter(function (a) { return a.level !== 'gray'; });
    document.querySelector('#kmAlertFilters [data-level="all"]').textContent = '全部 ' + matched.length;
    document.querySelector('#kmAlertFilters [data-level="bad"]').textContent = '已逾期 ' +
      matched.filter(function (a) { return a.level === 'bad'; }).length;
    document.querySelector('#kmAlertFilters [data-level="warn"]').textContent = '临期 ' +
      matched.filter(function (a) { return a.level === 'warn'; }).length;
    var live = scoped.filter(function (a) {
      return a.level !== 'gray' && (BELL.level === 'all' || a.level === BELL.level);
    });
    var gray = BELL.level === 'all' ? scoped.filter(function (a) { return a.level === 'gray'; }) : [];
    var shown = ST.showGray ? live.concat(gray) : live;
    function card(a, grouped) {
      var i = ALERTS.alerts.indexOf(a);
      var col = a.level === 'bad' ? 'var(--bad)' : (a.level === 'warn' ? 'var(--warn)' : 'var(--gray)');
      var reasons = a.reasons || [];
      var detail = reasons.length > 1 ? '<details class="km-reasons"><summary>查看全部 ' +
        reasons.length + ' 项原因</summary>' + reasons.map(function (reason) {
          var level = reason.level === 'bad' ? '红色预警' : (reason.level === 'warn' ? '黄色预警' : '待补日期');
          return '<div><b>' + level + ' · ' + esc(reason.title) + '</b><br>' + esc(reason.detail) + '</div>';
        }).join('') + '</details>' : '';
      return '<div class="km-alert-item"><button type="button" class="kmal' + (grouped ? ' kmagitem' : '') + '" data-a="' + i + '">' +
        '<span class="dot" style="background:' + col + '"></span>' +
        '<span class="tx"><span class="t1">' + esc(a.title) + '</span>' +
        '<span class="t2">' + esc(a.detail) + '</span>' +
        '<span class="t3">' + a.icon + ' ' + esc(a.moduleTitle) + ' · ' + esc(a.code) + '</span></span></button>' + detail + '</div>';
    }
    var html = '';
    if (BELL.scope === 'current') html = shown.map(card).join('');
    else {
      var groups = [], byCode = Object.create(null);
      shown.forEach(function (a) {
        if (!byCode[a.code]) {
          byCode[a.code] = { code: a.code, alerts: [], bad: 0, warn: 0 };
          groups.push(byCode[a.code]);
        }
        var g = byCode[a.code];
        g.alerts.push(a);
        if (a.level === 'bad') g.bad++;
        if (a.level === 'warn') g.warn++;
      });
      groups.sort(function (a, b) {
        return b.bad - a.bad || b.warn - a.warn || a.code.localeCompare(b.code);
      });
      html = groups.map(function (g) {
        var project = ((META && META.projects) || []).filter(function (p) { return p.code === g.code; })[0];
        var expanded = !!BELL.open[g.code];
        return '<button type="button" class="kmag" data-code="' + esc(g.code) +
          '" aria-expanded="' + expanded + '"><span>' + esc(project ? projLabel(project) : g.code) +
          '</span><small>已逾期 ' + g.bad + ' · 临期 ' + g.warn +
          '</small><span aria-hidden="true">' + (expanded ? '⌃' : '⌄') + '</span></button>' +
          (expanded ? g.alerts.map(function (a) { return card(a, true); }).join('') : '');
      }).join('');
    }
    body.innerHTML = (html || '<div class="empty" style="padding:18px">当前筛选下没有到期事项</div>') +
      (gray.length
        ? '<button type="button" class="kmal kmgray" id="kmGrayToggle">' +
          '<span class="dot" style="background:var(--gray)"></span>' +
          '<span class="tx"><span class="t1">另有 ' + gray.length + ' 行缺日期锚点</span>' +
          '<span class="t2">这些行不会自动提醒，补上日期后才会纳入预警' +
          (ST.showGray ? '（点此收起）' : '（点此展开）') + '</span></span></button>'
        : '');

  }

  /* ---------- 事件绑定 ---------- */

  function bindPage() {
    var input = document.getElementById('kmProjInput');
    var list = document.getElementById('kmProjList');
    if (input && list) {
      var typed = false;
      input.onfocus = function () {
        /* 聚焦先全选，直接打字就是重新搜索，不用先手动清空。 */
        input.select();
        typed = false;
        paintProjList('');
      };
      input.oninput = function () { typed = true; paintProjList(input.value); };
      input.onkeydown = function (e) {
        if (e.key === 'Escape') { closeProjList(); input.blur(); return; }
        var opts = [].slice.call(list.querySelectorAll('.kmopt[data-code]'));
        if (!opts.length) return;
        var at = opts.findIndex(function (o) { return o.classList.contains('on'); });
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault();
          if (list.hidden) { paintProjList(typed ? input.value : ''); return; }
          var next = (at + (e.key === 'ArrowDown' ? 1 : -1) + opts.length) % opts.length;
          if (at >= 0) opts[at].classList.remove('on');
          opts[next].classList.add('on');
          opts[next].scrollIntoView({ block: 'nearest' });
        } else if (e.key === 'Enter') {
          e.preventDefault();
          if (at >= 0) pickProj(opts[at].dataset.code);
        }
      };
      /* 用 mousedown 不用 click：click 会晚于 blur，那时列表已经关了。 */
      list.onmousedown = function (e) {
        var opt = e.target.closest ? e.target.closest('.kmopt[data-code]') : null;
        if (!opt) return;
        e.preventDefault();
        pickProj(opt.dataset.code);
      };
      input.onblur = function () {
        /* 没选中就走开：把输入框恢复成当前项目，不留半截搜索词。 */
        setTimeout(function () {
          closeProjList();
          var cur = META.projects.filter(function (p) { return p.code === ST.proj; })[0];
          if (cur && document.getElementById('kmProjInput') === input) {
            input.value = projLabel(cur);
          }
        }, 120);
      };
    }
    var mx = document.getElementById('kmMatrix');
    if (mx) mx.onclick = function (e) {
      var b = e.target.closest('.kmc'); if (!b) return;
      ST.mod = b.dataset.k;
      var m = mod(ST.mod);
      if (m && m.enabled) loadRows(ST.mod, ST.proj).then(paint); else paint();
    };
    var led = document.getElementById('kmLedger');
    if (led) led.onclick = function (e) {
      var edit = e.target.closest('.km-edit');
      if (edit && FLAGS.edit) {
        e.preventDefault();
        openRow(Number(edit.dataset.i));
        return;
      }
      var tr = e.target.closest('tr.kmrow');
      if (tr) { openRow(Number(tr.dataset.i)); return; }
    };
    var add = document.getElementById('kmAdd');
    if (add) add.onclick = function () { openRow(-1); };
    if (window.__KM_EXTRA__) window.__KM_EXTRA__.bind({
      module: ST.mod, code: ST.proj, canEdit: !!FLAGS.edit,
      rows: ROWS[cacheKey(ST.mod, ST.proj)] || [],
      refresh: function () { return loadRows(ST.mod, ST.proj, true).then(loadAlerts).then(paint); },
      paint: paint
    });
  }

  /* ---------- 安装 ---------- */

  function installNav() {
    if (!window.NAV || !window.S) return;
    for (var i = 0; i < window.NAV.length; i++) if (window.NAV[i].k === PAGE) return;
    /* 放在「风险预警」之后、「数据中心」之前——关键指标是业务页，数据中心是工具页。 */
    var at = window.NAV.length;
    for (var j = 0; j < window.NAV.length; j++) if (window.NAV[j].k === 'data') { at = j; break; }
    window.NAV.splice(at, 0, { k: PAGE, t: '关键指标', i: '◈' });

    var nav = $('#nav');
    nav.innerHTML = window.NAV.map(function (n) {
      return '<div class="nv" data-k="' + n.k + '"><i>' + n.i + '</i>' + n.t + '</div>';
    }).join('');
    $$('#nav .nv').forEach(function (el) {
      el.onclick = function () {
        window.S.page = el.dataset.k;
        window.render();
        window.scrollTo(0, 0);
      };
    });
  }

  function installRender() {
    var native = window.render;
    if (!native || native.__km) return;
    function patched() {
      if (!window.S || window.S.page !== PAGE) return native.apply(this, arguments);
      /* 接管本页：看板 render() 里的页面映射是硬编码的，走它必抛 TypeError。 */
      $('#pgTitle').textContent = '关键指标';
      $$('#nav .nv').forEach(function (e) { e.classList.toggle('on', e.dataset.k === PAGE); });
      $('#wrap').innerHTML = pageHtml();
      bindPage();
      ensureRows();
      if (window.save) window.save();       // 记住页签，下次进来还在关键指标
    }
    patched.__km = true;
    window.render = patched;
  }

  function installStyles() {
    if (document.getElementById('kmCss')) return;
    var css = document.createElement('style');
    css.id = 'kmCss';
    css.textContent = [
      '.kmpick{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:12px}',
      '.kmsearch{position:relative;display:inline-block}',
      '.kmsearch input{width:min(420px,60vw);font:12.5px inherit;padding:5px 9px;',
      '  border:1px solid var(--line);border-radius:5px;background:#fff}',
      '.kmsearch input:focus{border-color:var(--blue3);outline:none}',
      '.kmopts{position:absolute;left:0;top:calc(100% + 3px);z-index:40;background:#fff;',
      '  border:1px solid var(--line);border-radius:6px;min-width:100%;max-height:320px;',
      '  overflow:auto;box-shadow:0 6px 20px rgba(31,92,153,.16)}',
      '.kmopt{padding:6px 10px;cursor:pointer;font-size:12.5px;white-space:nowrap}',
      '.kmopt b{color:var(--blue);font-weight:700}',
      '.kmopt.on,.kmopt:hover{background:var(--xlblue)}',
      '.kmopt.cur{font-weight:700}',
      '.kmopt.none{color:var(--mut);cursor:default;background:none}',
      /* 专项矩阵 */
      '.kmmx{display:grid;grid-template-columns:repeat(auto-fill,minmax(212px,1fr));gap:10px}',
      '.kmc{background:#fff;border:1px solid var(--line);border-radius:8px;padding:11px 12px 12px;',
      'cursor:pointer;display:flex;flex-direction:column;gap:6px;text-align:left;font:inherit;',
      'color:inherit;transition:.12s;border-top:3px solid var(--gray)}',
      '.kmc:hover{border-color:var(--blue3);box-shadow:var(--sh)}',
      '.kmc.on{border-color:var(--blue2);background:var(--xlblue);box-shadow:0 0 0 1px var(--blue2) inset}',
      '.kmc.ready{border-top-color:var(--blue2)}.kmc.alert{border-top-color:var(--bad)}',
      '.kmc.draft{border-top-color:var(--warn)}',
      '.kmc .nm{font-size:12.5px;font-weight:700;display:flex;align-items:center;gap:6px;line-height:1.45;flex-wrap:wrap}',
      '.kmc .nm i{font-style:normal;font-size:14px}',
      '.kmc .km-count{background:var(--xlblue);color:var(--blue)}',
      '.kmc .an{font-size:10.5px;color:var(--mut);margin-top:auto;padding-top:6px;',
      'border-top:1px dashed var(--line);line-height:1.55}',
      '.kmc .an b{color:var(--txt);font-weight:600}',
      /* 进度链 */
      '.kmchain{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:6px}',
      '.kmstp{border:1px solid var(--line);border-radius:6px;padding:7px 8px 8px;background:#fff;',
      'cursor:pointer;display:flex;flex-direction:column;gap:2px;text-align:left;font:inherit;color:inherit}',
      '.kmstp:hover{border-color:var(--blue3)}.kmstp[disabled]{cursor:default;opacity:.7}',
      '.kmstp b{font-size:10px;color:var(--mut);font-weight:700;display:flex;align-items:center;gap:4px}',
      '.kmstp span{font-size:11.5px;line-height:1.4}',
      '.kmstp.done{background:#e8f6ef;border-color:#a9dcc4}.kmstp.done b{color:var(--ok)}',
      '.kmstp.gate{border-color:#e8c99a;background:#fffaf0}',
      '.kmstp.gate.done{background:#e8f6ef;border-color:#a9dcc4}',
      '.kmstp .mk{width:13px;height:13px;border-radius:3px;border:1px solid var(--gray);',
      'display:inline-block;font-size:10px;line-height:11px;text-align:center;color:#fff;background:#fff}',
      '.kmstp.done .mk{background:var(--ok);border-color:var(--ok)}',
      '.kmstp{cursor:default}',
      '.kmdate{font:11px inherit;padding:3px 5px;margin-top:4px;border:1px solid var(--line);',
      'border-radius:4px;width:100%;min-width:0;box-sizing:border-box;outline:none;color:var(--txt);background:#fff}',
      '.kmdate:focus{border-color:var(--blue3)}',
      '.km-date-empty::-webkit-datetime-edit{opacity:0}',
      '.kmnow{margin-top:3px;font:10.5px inherit;padding:2px 6px;border:1px solid var(--line);',
      'border-radius:4px;background:#fff;color:var(--blue2);cursor:pointer}',
      '.kmnow:hover{background:var(--xlblue)}',
      '.kmf input[readonly]{background:#f4f8fc;color:var(--mut)}',
      '#kmLedger .kmop{position:sticky;left:0;z-index:1;background:#fff;white-space:nowrap;width:64px}',
      '#kmLedger th.kmop{z-index:2;background:var(--xlblue)}',
      '#kmLedger .km-edit{padding:3px 10px}',
      /* 详情表单 */
      '.kmform{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:11px}',
      '.kmf{display:flex;flex-direction:column;gap:3px}',
      '.kmf>span{font-size:11px;color:var(--mut)}.kmf .req{color:var(--bad)}',
      '.kmf input,.kmf select,.kmf textarea{font:12px inherit;padding:5px 8px;border:1px solid var(--line);',
      'border-radius:5px;background:#fff;color:var(--txt);outline:none;width:100%}',
      '.kmf input:focus,.kmf select:focus,.kmf textarea:focus{border-color:var(--blue3)}',
      '.kmsh{font-size:12px;font-weight:700;color:var(--blue);margin:16px 0 7px;',
      'padding-bottom:5px;border-bottom:1px solid var(--line)}',
      '.kmbar{display:flex;align-items:center;gap:8px;margin-top:16px;padding-top:12px;border-top:1px solid var(--line)}',
      /* 铃铛 */
      '#kmBellWrap{position:relative}',
      '#kmBell{padding:5px 10px;border:1px solid var(--bad);background:#fff;color:var(--bad);',
      'border-radius:5px;cursor:pointer;font:12px inherit;font-weight:700;display:flex;align-items:center;gap:5px}',
      '#kmBell:hover{background:#fbe6e5}',
      '#kmBell.quiet{border-color:var(--line);color:var(--mut)}',
      '#kmBell.quiet:hover{background:var(--xlblue)}',
      '#kmBell .cnt{background:var(--bad);color:#fff;border-radius:9px;padding:0 6px;',
      'font-size:10.5px;line-height:16px;min-width:17px;text-align:center}',
      '#kmBell.quiet .cnt{background:var(--gray)}',
      '#kmPanel{position:absolute;right:0;top:calc(100% + 8px);width:min(430px,86vw);background:#fff;',
      'border:1px solid var(--line);border-radius:8px;box-shadow:0 10px 32px rgba(20,50,80,.2);',
      'z-index:40;overflow:hidden}',
      '#kmPanel[hidden]{display:none}',
      '#kmPanel .ph{padding:9px 13px;border-bottom:1px solid var(--line);font-size:12.5px;',
      'font-weight:700;color:var(--blue);display:flex;align-items:center;gap:8px}',
      '#kmPanel .ph .x{cursor:pointer;color:var(--mut);font-size:17px;line-height:1;background:none;border:0}',
      '.kmaf{padding:9px 12px;border-bottom:1px solid var(--line);display:grid;gap:7px}',
      '.kmaf-scope,.kmaf-level{display:flex;gap:6px;flex-wrap:wrap}',
      '.kmaf button{padding:4px 9px;border:1px solid var(--line);border-radius:5px;',
      'background:#fff;color:var(--mut);font:11.5px inherit;cursor:pointer}',
      '.kmaf button[aria-pressed="true"]{background:var(--xlblue);border-color:var(--blue3);',
      'color:var(--blue);font-weight:700}',
      '#kmAlertSearch{width:100%;box-sizing:border-box;border:1px solid var(--line);',
      'border-radius:5px;padding:6px 9px;font:12px inherit;color:var(--txt)}',
      '#kmAlertSearch:focus{outline:1px solid var(--blue3)}',
      '#kmPanel .pb{max-height:min(420px,60vh);overflow:auto}',
      '#kmPanel .pf{padding:8px 13px;background:#fafcfe;border-top:1px solid var(--line);',
      'font-size:11px;color:var(--mut)}',
      '.kmal{display:flex;gap:9px;padding:9px 13px;border:0;border-bottom:1px solid #eef4fa;',
      'cursor:pointer;text-align:left;width:100%;background:none;font:inherit;color:inherit}',
      '.kmal:hover{background:var(--xlblue)}',
      '.km-alert-item{border-bottom:1px solid #eef4fa}.km-alert-item .kmal{border-bottom:0}',
      '.km-reasons{padding:0 13px 9px 30px;font-size:11.5px;color:var(--mut)}',
      '.km-reasons summary{cursor:pointer;color:var(--blue)}',
      '.km-reasons div{margin-top:7px;line-height:1.6;overflow-wrap:anywhere}',
      '.km-alert-row{outline:2px solid var(--blue);outline-offset:-2px;background:var(--xlblue)}',
      '.kmag{display:flex;align-items:center;gap:7px;width:100%;padding:10px 12px;',
      'border:0;border-bottom:1px solid var(--line);background:#fff;text-align:left;',
      'font:12px inherit;color:var(--txt);cursor:pointer}',
      '.kmag:hover{background:var(--xlblue)}',
      '.kmag>span:first-child{flex:1;min-width:0;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.kmag small{color:var(--mut);white-space:nowrap}',
      '.kmag[aria-expanded="true"]{background:#f4f8fc}',
      '.kmal.kmagitem{padding-left:24px}',
      '.kmgray{background:#fafcfe}.kmgray .t1{color:var(--mut);font-weight:600}',
      '.kmal .dot{width:8px;height:8px;border-radius:50%;margin-top:6px;flex:0 0 auto}',
      '.kmal .tx{flex:1;min-width:0}',
      '.kmal .t1{font-size:12.5px;font-weight:700;line-height:1.5;display:block}',
      '.kmal .t2{font-size:11.5px;color:var(--mut);line-height:1.6;display:block}',
      '.kmal .t3{font-size:10.5px;color:var(--gray);margin-top:2px;display:block}'
    ].join('');
    document.head.appendChild(css);
  }

  function install() {
    if (Array.isArray((B.bootstrap || {}).allowedPages) &&
        (B.bootstrap || {}).allowedPages.indexOf(PAGE) < 0) return;
    if (!window.NAV || !window.render) return;   // 看板没起来就什么都不做
    /* 整段包起来：关键指标是加在看板上的模块，它自己出任何问题都不该
     * 波及项目总览/进度/成本那几页。宁可这个页签不可用，也不能白屏。 */
    try {
      installStyles();
      installNav();
      installRender();
      installBell();
    } catch (e) {
      if (window.console) console.error('[km] 安装失败，关键指标页签不可用：', e);
      return;
    }
    /* board.html 的 boot() 是同步执行的，跑在所有 DOMContentLoaded 监听器之前，
       而它的页面映射硬编码了六页 + data。上次停在本页的人，刷新时那次 render()
       会抛 TypeError：页头标题停在「项目总览」，#wrap 一直空着等 loadMeta 回来。
       这里立刻补画一次——走的是上面刚装好的补丁，标题、导航高亮、占位文案一起到位。 */
    if (window.S && window.S.page === PAGE) {
      try { window.render(); } catch (e) { /* 补画失败就等 loadMeta 那次 */ }
    }

    loadMeta().then(function () {
      if (window.S && window.S.page === PAGE) { paint(); ensureRows(); }
    }).catch(function (e) {
      ST.err = e.message;
      if (window.S && window.S.page === PAGE) paint();
    });
    loadAlerts();
  }

  /* bridge.js 的 DOMContentLoaded 先注册先执行，所以这里跑在权限覆盖之后。 */
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', install);
  } else {
    install();
  }
})();
