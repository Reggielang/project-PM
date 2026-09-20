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

  function rows() {
    var list = window.getLog ? window.getLog() : [];
    return list.slice().reverse();          // 新的在前：查问题都是从最近一条往回看
  }

  function pageHtml() {
    var list = rows();
    if (!list.length) {
      return window.sec(TITLE, '<div class="empty">暂无记录。登录、导入数据、编辑进度、' +
        '下达批示、回填反馈都会在此留痕。</div>');
    }
    var table = window.tbl('log', [
      { k: 't', t: '时间', cls: 'ctr' },
      { k: 'who', t: '操作人' },
      /* 只有登录那几条有 IP：别的操作是在已登录的会话里做的，再记一遍来源没有新信息。 */
      { k: 'ip', t: '来源 IP', cls: 'ctr',
        sv: function (r) { return r.ip || ''; },
        r: function (r) { return r.ip ? esc(r.ip) : '<span class="muted">—</span>'; } },
      /* 早于这次改动记下的条目没有 pg，显示「—」，别硬猜。 */
      { k: 'pg', t: '页面', cls: 'ctr',
        sv: function (r) { return r.pg || ''; },
        r: function (r) { return r.pg ? esc(r.pg) : '<span class="muted">—</span>'; } },
      { k: 'act', t: '操作' },
      /* 详情是「字段 旧值 → 新值」，一行放不下。别套 .el2（nowrap + 560px 定宽），
         那会把前面几列挤没；这是最后一列，让它自己换行就行。 */
      { k: 'det', t: '详情', r: function (r) { return esc(r.det); } }
    ], list, { pageSize: 20 });

    return window.sec(TITLE + '（' + list.length + ' 条）',
      table + '<div style="margin-top:8px"><button class="btn gh" onclick="expLog()">导出日志</button></div>',
      '记录全所人员的登录与填报操作，仅管理员与 PMO 可见');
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
      var wrap = document.getElementById('wrap');
      if (wrap) wrap.innerHTML = pageHtml();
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
    installNav();
    installRender();
  }

  PMB.init.addLogPage = addLogPage;
})(window.__PMB__);
