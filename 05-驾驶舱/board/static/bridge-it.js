/* IT工程：底单网格的业务入口，数据与版本仍由服务端统一提供。 */
(function (PMB) {
  'use strict';
  if (!PMB) return;
  var boot = PMB.BOOT || {};
  var allowed = (PMB.B || {}).allowedDatasets || [];
  var enabled = ['IT部', 'Admin'].indexOf(boot.configuredRole) >= 0 && (boot.allowedPages || []).indexOf('it') >= 0;
  var mapping = {
    '序号': 'sourceNo', '所属基地': 'site', '需求部门': 'requestDept', '在建项目': 'projectName',
    '综合优先级': 'priority', '完成标准': 'completionCriteria', '完成时间': 'dueText',
    'IT负责人': 'itOwner', '业务部门负责人': 'businessOwner', '当前阶段': 'currentStage', '项目状态': 'projectStatus',
    '整体进度(%)': 'progressPct', '当月完成': 'currentDone', '次月计划': 'nextPlan',
    '备注': 'remarks', '汇报月份': 'reportYm', '记录标识': 'id'
  };
  function esc(value) { return window.esc(String(value == null ? '' : value)); }
  PMB.itNextMonth = function (month) {
    if (!/^\d{4}-\d{2}$/.test(month || '')) return '';
    var year = Number(month.slice(0, 4)), next = Number(month.slice(5)) + 1;
    if (next === 13) { year += 1; next = 1; }
    return year + '-' + (next < 10 ? '0' : '') + next;
  };

  function historyRow(row) {
    if (!row) return '<p class="sm muted">无记录</p>';
    return '<table class="it-history">' + Object.keys(mapping).filter(function (label) {
      return mapping[label] !== 'id';
    }).map(function (label) {
      return '<tr><th>' + esc(label) + '</th><td>' + esc(mapping[label] === 'projectStatus' ? (row.projectStatus || '正常') : row[mapping[label]]) + '</td></tr>';
    }).join('') + '</table>';
  }

  PMB.showITHistory = function (key, page) {
    if (!enabled) return;
    window.modal('IT工程 · 修改历史', '<p>正在读取…</p>', true);
    fetch('/api/it-projects/' + encodeURIComponent(key) + '/history?page=' + page,
      { credentials: 'same-origin' }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) throw new Error(data.detail || '历史读取失败');
        return data;
      });
    }).then(function (data) {
      var html = data.items.map(function (item) {
        return '<details class="it-history-entry"><summary>' + esc(item.createdAt) + ' · ' + esc(item.actor) + '</summary>' +
          '<h4>修改前</h4>' + historyRow(item.before) + '<h4>修改后</h4>' + historyRow(item.after) + '</details>';
      }).join('') || '<p>暂无修改历史。</p>';
      html += '<div class="actions"><span>共 ' + data.total + ' 条，第 ' + page + ' 页</span> ';
      if (page > 1) html += '<button class="btn gh" onclick="fire(\'' +
        window.reg(function () { PMB.showITHistory(key, page - 1); }) + '\')">上一页</button> ';
      if (page * data.pageSize < data.total) html += '<button class="btn gh" onclick="fire(\'' +
        window.reg(function () { PMB.showITHistory(key, page + 1); }) + '\')">下一页</button>';
      window.modal('IT工程 · 修改历史', html + '</div>', true);
    }).catch(function (error) {
      window.modal('修改历史读取失败', '<p>' + esc(error.message) + '。请关闭后重试。</p>');
    });
  };

  var expanded = null, overviewSite = '';
  function itView() {
    window.S.f = window.S.f || {};
    var view = window.S.f.itView === 'overview' ? 'overview' : 'engineering';
    window.S.f.itView = view;
    return view;
  }
  function decorateNav() {
    var nav = document.getElementById('nav');
    if (!nav) return;
    var group = document.getElementById('itNavGroup');
    if (!group) {
      var item = document.querySelector('#nav > .nv[data-k="it"]');
      if (!item) return;
      group = document.createElement('div');
      group.id = 'itNavGroup';
      group.innerHTML = '<button type="button" class="it-nav-parent" aria-label="IT项目" aria-controls="itNavChildren"><i>▦</i>IT项目<span class="it-nav-arrow"></span></button>' +
        '<div id="itNavChildren" class="it-nav-children"><button type="button" class="nv" data-k="it" data-it-view="overview">IT项目总览</button>' +
        '<button type="button" class="nv" data-k="it" data-it-view="engineering">IT工程</button></div>';
      item.parentNode.replaceChild(group, item);
      group.querySelector('.it-nav-parent').onclick = function () { expanded = !expanded; decorateNav(); };
      Array.prototype.forEach.call(group.querySelectorAll('[data-it-view]'), function (button) {
        button.onclick = function () {
          // 网格的捕获阶段已处理离页确认，取消时不会执行此处。
          window.S.f = window.S.f || {};
          window.S.f.itView = button.dataset.itView;
          window.S.page = 'it';
          window.render();
          window.scrollTo(0, 0);
        };
      });
    }
    if (expanded === null) expanded = window.S.page === 'it';
    var parent = group.querySelector('.it-nav-parent');
    parent.setAttribute('aria-expanded', String(expanded));
    group.querySelector('.it-nav-arrow').textContent = expanded ? '▼' : '▶';
    group.querySelector('.it-nav-children').hidden = !expanded;
    Array.prototype.forEach.call(group.querySelectorAll('[data-it-view]'), function (button) {
      var active = window.S.page === 'it' && button.dataset.itView === itView();
      button.classList.toggle('on', active);
      button.setAttribute('aria-current', active ? 'page' : 'false');
    });
  }

  function initIT() {
    if (enabled) window.IMPMAP['IT工程底单'] = { key: 'it_projects', m: mapping };
    var style = document.createElement('style');
    style.textContent = '#gridBox.it-grid .gtbl{table-layout:fixed;width:2336px}' +
      '#gridBox.it-grid .gtbl th,#gridBox.it-grid .gtbl td{box-sizing:border-box}' +
      '#gridBox.it-grid .gtbl th:nth-child(1),#gridBox.it-grid .gtbl td:nth-child(1)' +
        '{width:36px;min-width:36px;max-width:36px}' +
      '#gridBox.it-grid .gtbl th:nth-child(2),#gridBox.it-grid .gtbl td:nth-child(2)' +
        '{width:88px;min-width:88px;max-width:88px;left:36px}' +
      '#gridBox.it-grid .gtbl th:nth-child(3){width:104px}' +
      '#gridBox.it-grid .gtbl th:nth-child(4){width:192px}' +
      '#gridBox.it-grid .gtbl th:nth-child(5){width:80px}' +
      '#gridBox.it-grid .gtbl th:nth-child(6),#gridBox.it-grid .gtbl th:nth-child(13),' +
        '#gridBox.it-grid .gtbl th:nth-child(14),#gridBox.it-grid .gtbl th:nth-child(15){width:240px}' +
      '#gridBox.it-grid .gtbl th:nth-child(7){width:116px}' +
      '#gridBox.it-grid .gtbl th:nth-child(8){width:80px}' +
      '#gridBox.it-grid .gtbl th:nth-child(9){width:104px}' +
      '#gridBox.it-grid .gtbl th:nth-child(10){width:140px}' +
      '#gridBox.it-grid .gtbl th:nth-child(11){width:88px}' +
      '#gridBox.it-grid .gtbl th:nth-child(12){width:96px}' +
      '#gridBox.it-grid .gtbl th:nth-child(16){width:112px}' +
      '#gridBox.it-grid .gtbl th:nth-child(17){width:140px}' +
      '#gridBox.it-grid .gtbl th:nth-child(5),#gridBox.it-grid .gtbl th:nth-child(8),#gridBox.it-grid .gtbl th:nth-child(9),' +
      '#gridBox.it-grid .gtbl th:nth-child(11),#gridBox.it-grid .gtbl th:nth-child(12){padding:6px 4px}' +
      '#gridBox.it-grid .gtbl th:nth-child(5) .gsort span,#gridBox.it-grid .gtbl th:nth-child(8) .gsort span,#gridBox.it-grid .gtbl th:nth-child(9) .gsort span,' +
      '#gridBox.it-grid .gtbl th:nth-child(11) .gsort span,#gridBox.it-grid .gtbl th:nth-child(12) .gsort span{margin-left:3px}' +
      '#gridBox.it-grid .gtbl td.ged input,#gridBox.it-grid .gtbl td.ged select,' +
        '#gridBox.it-grid .gtbl td.ged textarea{min-width:0}' +
      '#gridBox.it-grid .gtbl td.ged textarea{height:38px;overflow:auto}' +
      '#gridBox.it-grid .gtbl td.ged textarea:focus{height:90px}' +
      '.it-history{width:100%;border-collapse:collapse;margin-bottom:16px}' +
      '.it-history th,.it-history td{border:1px solid #dce6f0;padding:7px;text-align:left;vertical-align:top}' +
      '.it-history th{width:130px}.it-history td{white-space:pre-wrap;overflow-wrap:anywhere}' +
      '.it-history-entry summary{cursor:pointer;padding:10px 0}';
    document.head.appendChild(style);
    if (boot.configuredRole === 'IT部') {
      var nativeData = window.pgData;
      window.pgData = function () {
        if (PMB.grid.active()) return nativeData.apply(this, arguments);
        var rows = [{ n: '问题闭环底单', c: (window.D.issues || []).length }].filter(function () {
          return allowed.indexOf('issues') >= 0;
        });
        return window.sec('底单载入情况', window.tbl('ds', [
          { k: 'n', t: '底单' }, { k: 'c', t: '行数', cls: 'num' }
        ], rows, {})); // IT工程行由网格的底单注册入口统一补充。
      };
    }
    if (!enabled) return;
    PMB.itOverview.installStyles();
    document.addEventListener('change', function (event) {
      if (!event.target || event.target.id !== 'itOverviewSite') return;
      overviewSite = event.target.value;
      window.render();
      var select = document.getElementById('itOverviewSite');
      if (select) select.focus({ preventScroll: true });
    });
    var nativeTemplate = window.csvTemplate;
    window.csvTemplate = function (type, mode) {
      if (type !== 'IT工程底单') return nativeTemplate.apply(this, arguments);
      var rows = mode === 'blank' ? [] : (window.D.it_projects || []);
      PMB.post('/api/files', { category: 'dataset', dataset: 'it_projects',
        filename: (mode === 'blank' ? '空白模板_' : '底单全量_') + type + '_' + PMB.exportDate() + '.csv',
        content: window.csvForType(type, rows) }).then(function (result) {
        window.location.href = '/api/files/' + result.fileId + '?fmt=csv';
      });
    };
    var at = window.NAV.findIndex(function (item) { return item.k === 'data'; });
    window.NAV.splice(at < 0 ? window.NAV.length : at, 0, { k: 'it', t: 'IT工程', i: '▦' });
    var nativeRender = window.render;
    window.render = function () {
      if (!window.S || window.S.page !== 'it') {
        var result = nativeRender.apply(this, arguments);
        decorateNav();
        return result;
      }
      var view = itView();
      document.getElementById('pgTitle').textContent = view === 'overview' ? 'IT项目总览' : 'IT工程';
      Array.prototype.forEach.call(document.querySelectorAll('#nav .nv'), function (node) {
        node.classList.toggle('on', node.dataset.k === 'it');
      });
      document.getElementById('wrap').innerHTML = view === 'overview'
        ? PMB.itOverview.html(PMB.itOverview.calculate(window.D.it_projects || [], PMB.exportDate(), overviewSite))
        : '<div class="it-engineering">' +
        '<p class="hint">按每行的汇报月份维护当月完成与次月计划；跨月前的内容可从“修改历史”查看。</p>' +
        PMB.grid.html('it_projects') + '</div>';
      window.save();
      decorateNav();
    };
    setTimeout(decorateNav, 0); // 等日志、KM与权限导航安装完成，再装饰分组。
  }
  PMB.init.initIT = initIT;
})(window.__PMB__);
