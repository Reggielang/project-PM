/* 驾驶舱桥接层 · 系统日志页。
 *
 * 原来这张表挂在「数据中心」页的最底下，和导入导出混在一起——它不是工具，是审计记录，
 * 而且里面有全所每个人的登录时间、来源 IP 和改动明细。拆成独立页签，并且只给
 * 管理员和 PMO（服务端 grant.can_view_log，下发为 flags.viewLog）。
 *
 * 权限是服务端收口的：看不到这一页的人，B.log 直接是空数组。这里藏页签只是为了不碍眼，
 * 不是防线——只藏前端的话，打开开发者工具看 __BRIDGE__ 就能把别人的 IP 全读出来。
 *
 * 共享状态与工具都在 bridge-core.js 的 window.__PMB__ 上；本文件把启动函数挂回
 * PMB.init，由 core 按固定顺序调用。
 */
(function (PMB) {
  'use strict';

  var FLAGS = PMB.FLAGS;
  var PAGE = 'log';
  var TITLE = '系统日志';

  function esc(text) { return window.esc ? window.esc(text) : String(text == null ? '' : text); }

  /* 数据中心那页原来自带一张日志表和一张日志 KPI 卡，现在都搬走了。
     这两段在看板里是拼死的字符串，没有 id 也没有类名，只能按标题从出口摘。 */
  var LOG_SECTION = /<div class="sec"><h3>系统操作日志(?:(?!<\/h3>)[\s\S])*?<\/h3><div class="bd">[\s\S]*?<\/div><\/div>/;
  var LOG_KPI = /<div class="kpi"[^>]*>(?:(?!<\/div><\/div>)[\s\S])*?系统操作日志[\s\S]*?<\/div><\/div>/;

  function stripFromDataPage() {
    var native = window.pgData;
    if (!native) return;
    window.pgData = function () {
      var html = native.apply(this, arguments);
      if (typeof html !== 'string') return html;
      return html.replace(LOG_SECTION, '').replace(LOG_KPI, '');
    };
  }

  var draft = { start_date: '', end_date: '', actor: '' };
  var applied = { start_date: '', end_date: '', actor: '' };
  var currentPage = 1, sort = 'id', direction = 'desc';
  var result = null, started = false, loading = false, error = '', requestNo = 0;
  var INPUTS = { start_date: 'logStartDate', end_date: 'logEndDate', actor: 'logActor' };
  var COLS = [
    { k: 't', t: '时间', cls: 'ctr' }, { k: 'who', t: '操作人' },
    { k: 'ip', t: '来源 IP', cls: 'ctr' }, { k: 'pg', t: '页面', cls: 'ctr' },
    { k: 'act', t: '操作' }, { k: 'det', t: '详情' }
  ];

  function filtersHtml() {
    return '<form id="logFilters" class="flt" aria-label="系统日志搜索">' +
      '<label>开始日期<input id="logStartDate" type="date" data-empty="' + (!draft.start_date) + '" value="' + esc(draft.start_date) + '"></label>' +
      '<label>结束日期<input id="logEndDate" type="date" data-empty="' + (!draft.end_date) + '" value="' + esc(draft.end_date) + '"></label>' +
      '<label class="log-actor">操作人<input id="logActor" type="search" placeholder="输入姓名或部分姓名" value="' +
      esc(draft.actor) + '"></label><button class="btn" type="submit">查询</button>' +
      '<button id="logReset" class="btn gh" type="button">重置</button></form>';
  }

  function tableHtml() {
    if (!result.items.length) return '<div class="empty" role="status">无符合条件的日志。</div>';
    return '<div class="tw"><table><thead><tr>' + COLS.map(function (c) {
      var on = sort === c.k;
      return '<th class="' + (c.cls || '') + '" aria-sort="' +
        (on ? (direction === 'asc' ? 'ascending' : 'descending') : 'none') + '">' +
        '<button type="button" class="btn gh" data-log-sort="' + c.k + '" aria-label="按' + c.t + '排序">' +
        c.t + (on ? (direction === 'asc' ? ' ▲' : ' ▼') : ' ↕') + '</button></th>';
    }).join('') + '</tr></thead><tbody>' + result.items.map(function (r) {
      return '<tr>' + COLS.map(function (c) {
        var value = r[c.k] == null ? '' : r[c.k];
        return '<td class="' + (c.cls || '') + '">' +
          ((c.k === 'ip' || c.k === 'pg') && !value ? '<span class="muted">—</span>' : esc(value)) + '</td>';
      }).join('') + '</tr>';
    }).join('') + '</tbody></table></div>';
  }

  function pagerHtml() {
    var pages = Math.max(1, Math.ceil(result.total / result.pageSize));
    function b(label, to) {
      return '<button type="button" class="btn gh" data-log-page="' + to + '"' +
        (to < 1 || to > pages || to === currentPage ? ' disabled' : '') + '>' + label + '</button>';
    }
    return '<div class="log-pager sm muted">' + b('« 首页', 1) + b('‹ 上一页', currentPage - 1) +
      '<span>第 <b>' + currentPage + '</b> / ' + pages + ' 页　共 ' + result.total + ' 条</span>' +
      b('下一页 ›', currentPage + 1) + b('末页 »', pages) + '</div>';
  }

  function readDraft() {
    Object.keys(INPUTS).forEach(function (key) {
      var el = document.getElementById(INPUTS[key]);
      if (el) {
        draft[key] = el.value;
        if (key !== 'actor') el.dataset.empty = String(!el.value);
      }
    });
  }

  function query() {
    readDraft();
    if (draft.start_date && draft.end_date && draft.start_date > draft.end_date) {
      requestNo += 1;
      loading = false;
      result = null;
      error = '开始日期不能晚于结束日期。';
      paint();
      return;
    }
    applied = { start_date: draft.start_date, end_date: draft.end_date, actor: draft.actor.trim() };
    draft.actor = applied.actor;
    currentPage = 1;
    request();
  }

  function paint() {
    if (!window.S || window.S.page !== PAGE) return;
    var wrap = document.getElementById('wrap');
    if (!wrap) return;
    var body = filtersHtml();
    if (loading) body += '<div class="empty" role="status" aria-live="polite">日志加载中…</div>';
    else if (error) body += '<div class="empty" role="alert">' + esc(error) + ' 请点击查询重试。</div>';
    else if (result) body += tableHtml() + pagerHtml();
    body += '<div style="margin-top:8px"><button class="btn gh" onclick="expLog()">导出已加载日志</button>' +
      '<span class="sm muted"> 仅导出已加载日志，最多 800 条。</span></div>';
    wrap.innerHTML = window.sec(TITLE + (result ? '（' + result.total + ' 条）' : ''), body,
      '按日期和操作人查询全部可见历史，仅管理员与 PMO 可见');
    Object.keys(INPUTS).forEach(function (key) {
      var el = document.getElementById(INPUTS[key]);
      if (el) {
        el.value = draft[key];
        el.oninput = readDraft;
      }
    });
    var form = document.getElementById('logFilters');
    if (form) form.onsubmit = function (event) { event.preventDefault(); query(); };
    var reset = document.getElementById('logReset');
    if (reset) reset.onclick = function () {
      draft = { start_date: '', end_date: '', actor: '' };
      applied = { start_date: '', end_date: '', actor: '' };
      currentPage = 1;
      request();
    };
    wrap.onclick = function (event) {
      var el = event.target.closest ? event.target.closest('[data-log-sort], [data-log-page]') : null;
      if (!el || loading) return;
      readDraft();
      if (el.dataset.logSort) {
        direction = sort === el.dataset.logSort && direction === 'desc' ? 'asc' : 'desc';
        sort = el.dataset.logSort;
        currentPage = 1;
      } else currentPage = Number(el.dataset.logPage);
      request();
    };
  }

  function request() {
    var seq = ++requestNo;
    started = true;
    loading = true;
    result = null;
    error = '';
    paint();
    var params = ['page=' + currentPage, 'sort=' + sort, 'direction=' + direction];
    Object.keys(applied).forEach(function (key) {
      if (applied[key]) params.push(key + '=' + encodeURIComponent(applied[key]));
    });
    fetch('/api/action-log?' + params.join('&'), { credentials: 'same-origin' }).then(function (response) {
      if (!response.ok) return response.json().catch(function () { return {}; }).then(function (payload) {
        throw new Error(typeof payload.detail === 'string' ? payload.detail : '查询失败（HTTP ' + response.status + '）');
      });
      return response.json();
    }).then(function (data) {
      if (seq !== requestNo) return;
      result = data;
      currentPage = data.page;
      loading = false;
      paint();
    }).catch(function (err) {
      if (seq !== requestNo) return;
      loading = false;
      error = err.message || '系统日志查询失败。';
      paint();
    });
  }

  function installNav() {
    if (!window.NAV || !window.S) return;
    for (var i = 0; i < window.NAV.length; i++) if (window.NAV[i].k === PAGE) return;
    window.NAV.push({ k: PAGE, t: TITLE, i: '☰' });   // 放最后：审计页，不是日常业务页

    var nav = document.getElementById('nav');
    if (!nav) return;
    nav.innerHTML = window.NAV.map(function (n) {
      return '<div class="nv" data-k="' + n.k + '"><i>' + n.i + '</i>' + n.t + '</div>';
    }).join('');
    Array.prototype.forEach.call(nav.querySelectorAll('.nv'), function (el) {
      el.onclick = function () {
        window.S.page = el.dataset.k;
        window.render();
        window.scrollTo(0, 0);
      };
    });
  }

  function installRender() {
    var native = window.render;
    if (!native || native.__log) return;
    function patched() {
      /* 看板 render() 里的页面映射是硬编码的，新页签的 key 不在里面会直接抛 TypeError，
         所以本页必须自己接管，不能落到 native。 */
      if (!window.S || window.S.page !== PAGE) return native.apply(this, arguments);
      var title = document.getElementById('pgTitle');
      if (title) title.textContent = TITLE;
      Array.prototype.forEach.call(document.querySelectorAll('#nav .nv'), function (e) {
        e.classList.toggle('on', e.dataset.k === PAGE);
      });
      if (!started) request();
      else paint();
      if (window.save) window.save();
    }
    patched.__log = true;
    window.render = patched;
  }

  function addLogPage() {
    stripFromDataPage();                    // 不管有没有权限，数据中心那张表都搬走
    if (!FLAGS.viewLog) {
      /* 上次会话停在这一页、这次权限没了（改了角色、或换了人登录），
         不兜住的话页面会卡在一张空白的系统日志上，连页签都点不到。 */
      if (window.S && window.S.page === PAGE) window.S.page = 'overview';
      return;
    }
    var style = document.createElement('style');
    style.textContent = '#logFilters input{font:inherit;padding:4px 8px;border:1px solid var(--line);' +
      'border-radius:5px;background:#fff;min-width:0;max-width:100%}' +
      '#logFilters input[type=date][data-empty=true]:not(:focus)::-webkit-datetime-edit{opacity:0}' +
      '#logFilters label{white-space:nowrap}#logFilters .log-actor{flex:0 1 220px;min-width:0}#logActor{width:180px}' +
      '.log-pager{display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:8px 2px}';
    document.head.appendChild(style);
    installNav();
    installRender();
  }

  PMB.init.addLogPage = addLogPage;
})(window.__PMB__);
