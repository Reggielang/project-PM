/* 工程部：独立授权的工作清单入口，复用现有网格与版本。 */
(function (PMB) {
  'use strict';
  if (!PMB) return;
  var boot = PMB.BOOT || {};
  var enabled = ['工程部', 'Admin'].indexOf(boot.configuredRole) >= 0 && (boot.allowedPages || []).indexOf('engineering') >= 0;
  var mapping = {
    '序号': 'sourceNo', '区域': 'area', '项目名称': 'projectName', '重要等级': 'importance',
    '项目': 'workItem', '负责部门': 'responsibleDept', '负责人': 'owner', '预计完成时间': 'dueText',
    '完成比例(%)': 'progressPct', '进度说明': 'progressNote', '记录标识': 'id'
  };
  function esc(value) { return window.esc(String(value == null ? '' : value)); }

  function historyRow(row) {
    if (!row) return '<p class="sm muted">无记录</p>';
    return '<table class="engineering-history">' + Object.keys(mapping).filter(function (label) {
      return mapping[label] !== 'id';
    }).map(function (label) {
      return '<tr><th>' + esc(label) + '</th><td>' + esc(row[mapping[label]]) + '</td></tr>';
    }).join('') + '</table>';
  }

  PMB.showEngineeringHistory = function (key, page) {
    if (!enabled) return;
    window.modal('工程部工作清单 · 修改历史', '<p>正在读取…</p>', true);
    fetch('/api/engineering-worklist/' + encodeURIComponent(key) + '/history?page=' + page,
      { credentials: 'same-origin' }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) throw new Error(data.detail || '历史读取失败');
        return data;
      });
    }).then(function (data) {
      var html = data.items.map(function (item) {
        return '<details class="engineering-history-entry"><summary>' + esc(item.createdAt) + ' · ' + esc(item.actor) + '</summary>' +
          '<h4>修改前</h4>' + historyRow(item.before) + '<h4>修改后</h4>' + historyRow(item.after) + '</details>';
      }).join('') || '<p>暂无修改历史。</p>';
      html += '<div class="actions"><span>共 ' + data.total + ' 条，第 ' + page + ' 页</span> ';
      if (page > 1) html += '<button class="btn gh" onclick="fire(\'' +
        window.reg(function () { PMB.showEngineeringHistory(key, page - 1); }) + '\')">上一页</button> ';
      if (page * data.pageSize < data.total) html += '<button class="btn gh" onclick="fire(\'' +
        window.reg(function () { PMB.showEngineeringHistory(key, page + 1); }) + '\')">下一页</button>';
      window.modal('工程部工作清单 · 修改历史', html + '</div>', true);
    }).catch(function (error) {
      window.modal('修改历史读取失败', '<p>' + esc(error.message) + '。请关闭后重试。</p>');
    });
  };


  function initEngineering() {
    if (!enabled) return;
    window.IMPMAP['工程部工作清单'] = {key: 'engineering_worklist', m: mapping};
    var style = document.createElement('style');
    style.textContent = '#gridBox.engineering-grid .gtbl{table-layout:fixed;width:1844px}' +
      '#gridBox.engineering-grid .gtbl th,#gridBox.engineering-grid .gtbl td{box-sizing:border-box}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(1),#gridBox.engineering-grid .gtbl td:nth-child(1){width:36px;min-width:36px;max-width:36px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(2),#gridBox.engineering-grid .gtbl td:nth-child(2){width:88px;min-width:88px;max-width:88px;left:36px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(3){width:160px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(4){width:80px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(5){width:320px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(6){width:190px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(7){width:130px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(8){width:150px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(9){width:100px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(10){width:360px}' +
      '#gridBox.engineering-grid .gtbl th:nth-child(11){width:130px}' +
      '#gridBox.engineering-grid .gtbl td.ged input,#gridBox.engineering-grid .gtbl td.ged textarea{min-width:0}' +
      '#gridBox.engineering-grid .gtbl td.ged textarea{height:38px;overflow:auto}' +
      '#gridBox.engineering-grid .gtbl td.ged textarea:focus{height:90px}' +
      '.engineering-history{width:100%;border-collapse:collapse;margin-bottom:16px}' +
      '.engineering-history th,.engineering-history td{border:1px solid #dce6f0;padding:7px;text-align:left;vertical-align:top}' +
      '.engineering-history th{width:130px}.engineering-history td{white-space:pre-wrap;overflow-wrap:anywhere}';
    document.head.appendChild(style);
    if (boot.configuredRole === '工程部') {
      var nativeData = window.pgData;
      window.pgData = function () {
        if (PMB.grid.active()) return nativeData.apply(this, arguments);
        return window.sec('底单载入情况', window.tbl('ds', [{k: 'n', t: '底单'}, {k: 'c', t: '行数', cls: 'num'}], [], {}));
      };
    }
    var nativeTemplate = window.csvTemplate;
    window.csvTemplate = function (type, mode) {
      if (type !== '工程部工作清单') return nativeTemplate.apply(this, arguments);
      var rows = mode === 'blank' ? [] : (window.D.engineering_worklist || []);
      PMB.post('/api/files', {category: 'dataset', dataset: 'engineering_worklist',
        filename: (mode === 'blank' ? '空白模板_' : '底单全量_') + type + '_' + PMB.exportDate() + '.csv',
        content: window.csvForType(type, rows)}).then(function (result) {
        window.location.href = '/api/files/' + result.fileId + '?fmt=csv';
      });
    };
    var at = window.NAV.findIndex(function (item) { return item.k === 'data'; });
    window.NAV.splice(at < 0 ? window.NAV.length : at, 0, {k: 'engineering', t: '工程部', i: '▦'});
    var nativeRender = window.render;
    window.render = function () {
      if (!window.S || window.S.page !== 'engineering') return nativeRender.apply(this, arguments);
      document.getElementById('pgTitle').textContent = '工程部';
      Array.prototype.forEach.call(document.querySelectorAll('#nav .nv'), function (node) {
        node.classList.toggle('on', node.dataset.k === 'engineering');
      });
      document.getElementById('wrap').innerHTML = PMB.grid.html('engineering_worklist');
      window.save();
    };
  }
  PMB.init.initEngineering = initEngineering;
})(window.__PMB__);
