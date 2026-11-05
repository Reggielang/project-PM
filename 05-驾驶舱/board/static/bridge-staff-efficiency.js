/* 人员效率 > 人效比：固定底稿双表、稳定行编辑与定位。 */
(function (PMB) {
  'use strict';
  var DEPTS = 'staff_efficiency_depts', PROJECTS = 'staff_efficiency_projects';
  var stages = ['在研', '申报', '发补', '变更/工艺优化/协助调查', '评估调研'];
  var counts = ['researchN', 'declarationN', 'supplementN', 'changeN', 'evaluationN'];
  var fields = [
    ['stageFactor', '阶段系数'], ['difficultyFactor', '项目难度系数'], ['workloadFactor', '项目工作量系数'],
    ['formulationPeople', '项目人员（制剂/合成/纯化）'], ['qualityPeople', '项目人员（质量）'],
    ['projectTotal', '项目总人数'], ['remark', '备注']
  ];
  var ratio = PMB.staffEfficiency = { filter: { dept: '', stage: '' } };
  function esc(v) { return window.esc(String(v == null ? '' : v)); }
  function display(v, digits) { return v == null || v === '' ? '—' : digits == null ? esc(v) : Number(v).toFixed(digits); }
  function label(row) { return row.dept === '__all__' ? (PMB.BOOT.scope === 'all' ? '合计' : '当前范围合计') : row.dept; }
  function button(text, fn, cls) {
    return '<button type="button" class="btn ' + (cls || 'gh') + '" onclick="fire(\'' + window.reg(fn) + '\')">' + esc(text) + '</button>';
  }
  function canWrite(dataset) { return (PMB.B.writableDatasets || []).indexOf(dataset) >= 0; }
  function writableFields(dataset) { return (PMB.B.editableFields || {})[dataset] || []; }
  function rows(dataset) {
    return ((window.D || {})[dataset] || []).map(function (row, i) {
      return Object.assign({}, row, { _staffKey: (PMB.ROW_KEYS[dataset] || [])[i],
        _staffVersion: (PMB.ROW_VERSIONS[dataset] || [])[i] });
    });
  }
  ratio.rows = function () {
    return rows(PROJECTS).filter(function (row) {
      return (!ratio.filter.dept || row.dept === ratio.filter.dept) &&
        (!ratio.filter.stage || row.stageCategory === ratio.filter.stage);
    });
  };
  ratio.locate = function (dept, stage) {
    ratio.filter.dept = dept || ''; ratio.filter.stage = stage || '';
    window.render();
    var target = document.getElementById('staff-ratio-detail');
    if (target && target.scrollIntoView) target.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };
  ratio.open = function () {
    window.S.page = 'staff'; window.S.f = window.S.f || {}; window.S.f.staffView = 'ratio';
    window.render(); window.scrollTo(0, 0);
  };
  function original() { window.S.f.staffView = ''; window.render(); window.scrollTo(0, 0); }
  function drillCell(row, value, stage) {
    if (row.dept === '__all__') return '<span class="staff-ratio-total">' + value + '</span>';
    return button(value, function () { ratio.locate(row.dept, stage); }, 'gh staff-ratio-link');
  }
  ratio.edit = function (dataset, row) {
    if (!canWrite(dataset) || !row._staffKey || !row._staffVersion) return;
    var definitions = dataset === DEPTS ? [['capacityNote', '目前可承接新项目情况']] : fields;
    definitions = definitions.filter(function (field) { return writableFields(dataset).indexOf(field[0]) >= 0; });
    if (!definitions.length) return;
    var html = '<div class="hint">' + esc(label(row)) + (row.sourceCode ? ' · ' + esc(row.sourceCode) + ' · ' + esc(row.projectName) : '') + '</div><div class="form">';
    definitions.forEach(function (field) {
      var key = field[0], text = key === 'remark' || key === 'capacityNote';
      html += '<label class="f' + (text ? ' full' : '') + '">' + esc(field[1]) +
        (text ? '<textarea maxlength="2000" id="sr_' + key + '">' + esc(row[key]) + '</textarea>' :
          '<input id="sr_' + key + '" type="number" min="0" step="any"' + (key === 'stageFactor' ? ' max="1"' : '') + ' value="' + esc(row[key]) + '">') + '</label>';
    });
    if (dataset === PROJECTS) html += '<div class="f full muted sm">项目总人数独立维护，修改两个人员分列不会自动覆盖；阶段系数和难度系数仅作参考。</div>';
    html += '</div><div id="sr_error" role="alert" class="hint" hidden></div><div class="acts"><button type="button" class="btn gh" onclick="closeModal()">取消</button><button type="button" class="btn" id="sr_save">保存</button></div>';
    window.modal('编辑人效比 · ' + (row.sourceCode || label(row)), html, true);
    var save = document.getElementById('sr_save');
    save.onclick = function () {
      var patch = {}, valid = true;
      definitions.forEach(function (field) {
        var key = field[0], input = document.getElementById('sr_' + key), value = input.value;
        var numeric = key !== 'remark' && key !== 'capacityNote';
        if (numeric) {
          if (!input.reportValidity()) { valid = false; return; }
          value = value === '' ? null : Number(value);
          if (value !== null && !isFinite(value)) { valid = false; return; }
        }
        if (value !== (row[key] == null ? (numeric ? null : '') : row[key])) patch[key] = value;
      });
      if (!valid) return;
      if (!Object.keys(patch).length) { window.closeModal(); return; }
      save.disabled = true; save.textContent = '保存中…';
      PMB.post('/api/edits', { changes: [{ dataset: dataset, rowKey: row._staffKey,
        version: row._staffVersion, patch: patch }], withPayload: true }).then(function (result) {
        window.closeModal();
        PMB.applyPayload(result.payload);
        PMB.notify('人效比已保存，两表已更新。');
      }).catch(function (error) {
        var message = document.getElementById('sr_error');
        if (message) { message.hidden = false; message.textContent = error.message + '；填写内容已保留，请刷新核对后重试。'; }
        save.disabled = false; save.textContent = '保存';
      });
    };
  };
  ratio.view = function () {
    var summary = ((window.D || {}).staff_efficiency_summary || []).map(function (row) {
      var source = rows(DEPTS).filter(function (item) { return item.dept === row.dept; })[0] || {};
      return Object.assign({}, row, { _staffKey: source._staffKey, _staffVersion: source._staffVersion });
    });
    var cols = [
      {k:'dept',t:'科室',r:function (r) { return drillCell(r, esc(label(r))); }},
      {k:'headcount',t:'总编制人数',cls:'num'}, {k:'actualHeadcount',t:'现有总人数',cls:'num'}
    ];
    stages.forEach(function (stage, i) {
      cols.push({k:counts[i],t:i < 3 ? stage + '项目数' : stage,cls:'num',r:function (r) { return drillCell(r, display(r[counts[i]]), stage); }});
    });
    cols.push({k:'totalN',t:'总跟进项目数',cls:'num'},
      {k:'weightedProjects',t:'综合项目数（各室项目工作量系数之和）',cls:'num staff-ratio-weighted',r:function(r){return display(r.weightedProjects,1);}},
      {k:'ratio',t:'人效比（人数/综合项目数）',cls:'num staff-ratio-value',r:function(r){return drillCell(r,display(r.ratio,2));}},
      {k:'capacityNote',t:'目前可承接新项目情况',r:function(r){return '<span class="staff-ratio-note">' + display(r.capacityNote) + '</span>';}});
    if (canWrite(DEPTS)) cols.push({k:'_edit',t:'操作',r:function(r){return r._staffKey ? button('编辑承接情况',function(){ratio.edit(DEPTS,r);}) : '—';}});
    var detailCols = [{k:'dept',t:'科室'},{k:'stageCategory',t:'阶段归类'},{k:'sourceCode',t:'项目代码'},
      {k:'projectName',t:'项目名称'},{k:'sourceStage',t:'项目阶段'}];
    fields.forEach(function(field){detailCols.push({k:field[0],t:field[1],cls:(field[0]==='remark'?'':'num') + (field[0]==='workloadFactor'?' staff-ratio-workload':'')});});
    if (canWrite(PROJECTS)) detailCols.push({k:'_edit',t:'操作',r:function(r){return button('编辑',function(){ratio.edit(PROJECTS,r);});}});
    var scope = PMB.BOOT.scope === 'own' ? '本人项目范围：科室人数取自9月底稿，分母只含本人可见项目，计算值不代表完整科室人效比。' :
      PMB.BOOT.scope === 'dept' ? '本科室范围，按9月底稿统计。' : '全部科室，按9月底稿统计。';
    var missing = summary.filter(function(r){return r.dept !== '__all__' && r.missingWorkload;});
    var html = '<div id="staff-ratio"><div class="staff-ratio-toolbar">' + button('返回人员效率', original) + '<span class="muted">' + esc(scope) + '</span></div>' +
      '<div id="staff-ratio-summary">' + window.sec('各室项目综合工作量人效比', window.tbl('staffRatioSummary',cols,summary,{}),
        '人效比＝现有总人数÷综合项目数；综合项目数仅累加工作量系数。') + '</div>';
    if (missing.length) html += '<div class="hint" role="status">' + esc(missing.map(function(r){return r.dept + '有' + r.missingWorkload + '条工作量缺失';}).join('，')) + '，对应综合项目数和人效比暂不可计算。</div>';
    var location = ratio.filter.dept ? '当前定位：' + ratio.filter.dept + (ratio.filter.stage ? ' · ' + ratio.filter.stage : '') : '全部可见项目';
    html += '<div id="staff-ratio-detail"><div class="staff-ratio-toolbar"><b>' + esc(location) + '</b>' +
      button('清除定位',function(){ratio.locate('','');}) + button('返回总表',function(){document.getElementById('staff-ratio-summary').scrollIntoView({block:'start',behavior:'smooth'});}) + '</div>' +
      window.sec('各室项目工作量明细',window.tbl('staffRatioDetail',detailCols,ratio.rows(),{}),
        '0工作量项目计入项目数；项目人数允许小数，空值表示待补。') + '</div></div>';
    return html;
  };
  var expanded = null;
  function decorateNav() {
    var nav = document.getElementById('nav');
    if (!nav) return;
    var group = document.getElementById('staffNavGroup');
    if (!group) {
      var item = document.querySelector('#nav > .nv[data-k="staff"]');
      if (!item) return;
      group = document.createElement('div');
      group.id = 'staffNavGroup';
      group.innerHTML = '<button type="button" class="staff-nav-parent" aria-label="人员" aria-controls="staffNavChildren"><i>☗</i>人员<span class="staff-nav-arrow"></span></button>' +
        '<div id="staffNavChildren" class="staff-nav-children"><button type="button" class="nv" data-k="staff" data-staff-view="efficiency">人员效率</button>' +
        '<button type="button" class="nv" data-k="staff" data-staff-view="ratio">人效比</button></div>';
      item.parentNode.replaceChild(group, item);
      group.querySelector('.staff-nav-parent').onclick = function () { expanded = !expanded; decorateNav(); };
      Array.prototype.forEach.call(group.querySelectorAll('[data-staff-view]'), function (button) {
        button.onclick = function () {
          window.S.f = window.S.f || {};
          window.S.f.staffView = button.dataset.staffView === 'ratio' ? 'ratio' : '';
          window.S.page = 'staff';
          window.render();
          window.scrollTo(0, 0);
        };
      });
    }
    if (expanded === null) expanded = window.S.page === 'staff';
    group.querySelector('.staff-nav-parent').setAttribute('aria-expanded', String(expanded));
    group.querySelector('.staff-nav-arrow').textContent = expanded ? '▼' : '▶';
    group.querySelector('.staff-nav-children').hidden = !expanded;
    Array.prototype.forEach.call(group.querySelectorAll('[data-staff-view]'), function (button) {
      var active = window.S.page === 'staff' &&
        (button.dataset.staffView === 'ratio') === (window.S.f.staffView === 'ratio');
      button.classList.toggle('on', active);
      button.setAttribute('aria-current', active ? 'page' : 'false');
    });
  }
  function initStaffEfficiency() {
    var allowed = PMB.B.allowedDatasets || [];
    if (allowed.indexOf(DEPTS) < 0 || allowed.indexOf(PROJECTS) < 0) return;
    var style = document.createElement('style');
    style.textContent = '.staff-nav-parent{border:0;background:transparent;color:inherit;display:flex;align-items:center;gap:10px;width:100%;padding:12px 16px;text-align:left;font:inherit;cursor:pointer}.staff-nav-parent .staff-nav-arrow{margin-left:auto;font-size:10px}.staff-nav-children .nv{border:0;background:transparent;color:inherit;font:inherit;width:100%;text-align:left;padding-left:42px;cursor:pointer}.staff-nav-children .nv.on{background:#e9f2fc;color:#1762a8}.staff-nav-parent:focus-visible,.staff-nav-children button:focus-visible{outline:2px solid #237bd0;outline-offset:-2px}.staff-ratio-toolbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0}#staff-ratio .tw{overflow:auto}#staff-ratio table{min-width:1660px}#staff-ratio-summary table{min-width:1320px;table-layout:fixed}#staff-ratio-summary th{width:70px;min-width:0}#staff-ratio-summary th:first-child{width:56px}#staff-ratio-summary th:nth-child(10){width:130px}#staff-ratio-summary th:nth-child(11){width:100px}#staff-ratio-summary th:nth-child(12){width:240px}#staff-ratio-summary th:nth-child(13){width:112px}#staff-ratio th{white-space:normal;min-width:78px}#staff-ratio td{vertical-align:top}#staff-ratio .staff-ratio-note{display:block;min-width:240px;white-space:pre-wrap;overflow-wrap:anywhere}#staff-ratio-detail td:nth-child(4),#staff-ratio-detail td:nth-child(5),#staff-ratio-detail td:nth-child(12){min-width:160px;white-space:pre-wrap;overflow-wrap:anywhere}#staff-ratio .staff-ratio-link{border:0;background:transparent;min-height:24px;padding:0 2px;color:#1f5c99;text-decoration:underline}#sr_error{color:#a32929}';
    style.textContent +=
      '#staff-ratio .sec{border-color:#b5c8d9}' +
      '#staff-ratio .sec>h3{border-bottom:1px solid #afc3d7;background:#e4edf6;color:#183e63;border-left:4px solid #245c8c}' +
      '#staff-ratio .sec>h3 .note{color:#42566c}#staff-ratio-detail .sec>h3{background:#e3efee;border-left-color:#2c6b70;color:#204f54}' +
      '#staff-ratio thead th{background:#214f78;color:#fff;border-bottom:2px solid #173c5c;border-right:1px solid #6686a1;font-weight:700}' +
      '#staff-ratio-detail thead th{background:#285f68;border-bottom-color:#19464d;border-right-color:#6f9298}' +
      '#staff-ratio thead th .ar{color:#dbe9f5;opacity:1}' +
      '#staff-ratio tbody td{color:#23364b;border-bottom:1px solid #c8d6e2;background:#fff}' +
      '#staff-ratio tbody tr:nth-child(even) td{background:#edf3f8}' +
      '#staff-ratio tbody tr td:first-child{background:#e1ebf5;font-weight:700;border-right:1px solid #b1c6d9}' +
      '#staff-ratio-summary tbody tr td.staff-ratio-weighted{background:#e4edf8;color:#1d456f;font-weight:700}' +
      '#staff-ratio-summary tbody tr td.staff-ratio-value{background:#deefed;color:#174e54;font-size:15px;font-weight:700;border-left:1px solid #accdca;border-right:1px solid #accdca}' +
      '#staff-ratio-detail tbody tr td.staff-ratio-workload{background:#e1efea;color:#245443;font-weight:700}' +
      '#staff-ratio-summary tbody tr:has(.staff-ratio-total) td{background:#cddfed;color:#183e63;font-weight:700;border-top:2px solid #6084a4;border-bottom:1px solid #9db8ce}' +
      '#staff-ratio tbody tr:hover td{background:#dce9f6}' +
      '#staff-ratio .staff-ratio-link{color:#174f85;font-weight:600;text-underline-offset:3px}' +
      '#staff-ratio .staff-ratio-value .staff-ratio-link{color:#174e54;font-size:15px;font-weight:700}' +
      '#staff-ratio .staff-ratio-link:hover{background:#c9dced;color:#103b63;border-radius:3px}' +
      '#staff-ratio .staff-ratio-link:focus-visible{outline:2px solid #174f85;outline-offset:2px}';
    document.head.appendChild(style);
    var nativeStaff = window.pgStaff, nativeRender = window.render;
    window.pgStaff = function () { return window.S.f.staffView === 'ratio' ? ratio.view() : nativeStaff.apply(this,arguments); };
    window.render = function () {
      var result = nativeRender.apply(this,arguments); decorateNav();
      if (window.S.page === 'staff' && window.S.f.staffView === 'ratio') document.getElementById('pgTitle').textContent = '人员效率 · 人效比';
      return result;
    };
    setTimeout(decorateNav, 0);
  }
  PMB.init.initStaffEfficiency = initStaffEfficiency;
})(window.__PMB__);
