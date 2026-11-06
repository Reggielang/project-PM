/* 人员效率内的人效比：固定底稿双表、稳定行编辑与定位。 */
(function (PMB) {
  'use strict';
  var DEPTS = 'staff_efficiency_depts', PROJECTS = 'staff_efficiency_projects';
  var stages = ['在研', '申报', '发补', '变更/工艺优化/协助调查', '评估调研'];
  var counts = ['researchN', 'declarationN', 'supplementN', 'changeN', 'evaluationN'];
  var fields = [
    ['sourceStage', '项目阶段'],
    ['stageFactor', '阶段系数'], ['difficultyFactor', '项目难度系数'], ['workloadFactor', '项目工作量系数'],
    ['formulationPeople', '项目人员（制剂/合成/纯化）'], ['qualityPeople', '项目人员（质量）'],
    ['projectTotal', '项目总人数'], ['remark', '备注']
  ];
  var ratio = PMB.staffEfficiency = { filter: { dept: '', stage: '', owner: '' } };
  function esc(v) { return window.esc(String(v == null ? '' : v)); }
  function display(v, digits) { return v == null || v === '' ? '—' : digits == null ? esc(v) : Number(v).toFixed(digits); }
  function label(row) { return row.dept === '__all__' ? (ratio.filter.owner ? '筛选范围合计' : PMB.BOOT.scope === 'all' ? '合计' : '当前范围合计') : row.dept; }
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
  function ownerView() {
    return ((window.D || {}).staff_efficiency_owner_views || []).filter(function (view) {
      return view.owner === ratio.filter.owner;
    })[0];
  }
  ratio.summary = function () {
    var view = ownerView();
    return ratio.filter.owner ? (view ? view.summary : []) : ((window.D || {}).staff_efficiency_summary || []);
  };
  ratio.selectOwner = function (owner) {
    ratio.filter.owner = owner;
    ratio.filter.dept = ''; ratio.filter.stage = '';
    window.render();
  };
  ratio.rows = function () {
    var view = ownerView();
    return rows(PROJECTS).filter(function (row) {
      return (!ratio.filter.owner || (view && view.rowKeys.indexOf(row._staffKey) >= 0)) &&
        (!ratio.filter.dept || row.dept === ratio.filter.dept) &&
        (!ratio.filter.stage || row.stageCategory === ratio.filter.stage);
    });
  };
  ratio.locate = function (dept, stage) {
    ratio.filter.dept = dept || ''; ratio.filter.stage = stage || '';
    window.render();
    var target = document.getElementById('staff-ratio-detail');
    if (target && target.scrollIntoView) target.scrollIntoView({ block: 'start', behavior: 'smooth' });
  };
  function drillCell(row, value, stage) {
    if (row.dept === '__all__') return '<span class="staff-ratio-total">' + value + '</span>';
    return button(value, function () { ratio.locate(row.dept, stage); }, 'gh staff-ratio-link');
  }
  function capacityText(row) { return row.capacityAuto ? row.capacityPrediction : row.capacityNote; }
  ratio.edit = function (dataset, row) {
    if (!canWrite(dataset) || !row._staffKey || !row._staffVersion) return;
    if (dataset === DEPTS) row = Object.assign({}, row, {capacityNote:capacityText(row)});
    var definitions = dataset === DEPTS ? [['capacityNote', '目前可承接新项目情况']] : fields;
    definitions = definitions.filter(function (field) { return writableFields(dataset).indexOf(field[0]) >= 0; });
    if (!definitions.length) return;
    var html = '<div class="hint">' + esc(label(row)) + (row.sourceCode ? ' · ' + esc(row.sourceCode) + ' · ' + esc(row.projectName) : '') + '</div><div class="form">';
    definitions.forEach(function (field) {
      var key = field[0], text = key === 'sourceStage' || key === 'remark' || key === 'capacityNote';
      html += '<label class="f' + (text ? ' full' : '') + '">' + esc(field[1]) +
        (text ? '<textarea maxlength="2000" id="sr_' + key + '">' + esc(row[key]) + '</textarea>' :
          '<input id="sr_' + key + '" type="number" min="0" step="any"' + (key === 'stageFactor' ? ' max="1"' : '') + ' value="' + esc(row[key]) + '">') + '</label>';
    });
    if (dataset === PROJECTS) html += '<div class="f full muted sm">项目阶段是文字说明，统计仍按阶段归类。项目总人数独立维护，修改两个人员分列不会自动覆盖；阶段系数和难度系数仅作参考。</div>';
    if (dataset === DEPTS) html += '<div class="f full muted sm">默认承接提示按当年年度目标计算；人工填写后优先显示人工内容，留空恢复AI预测。</div>';
    html += '</div><div id="sr_error" role="alert" class="hint" hidden></div><div class="acts"><button type="button" class="btn gh" onclick="closeModal()">取消</button><button type="button" class="btn" id="sr_save">保存</button></div>';
    window.modal('编辑人效比 · ' + (row.sourceCode || label(row)), html, true);
    var save = document.getElementById('sr_save');
    save.onclick = function () {
      var patch = {}, valid = true;
      definitions.forEach(function (field) {
        var key = field[0], input = document.getElementById('sr_' + key), value = input.value;
        var numeric = key !== 'sourceStage' && key !== 'remark' && key !== 'capacityNote';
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
    var summary = ratio.summary().map(function (row) {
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
    cols.push({k:'totalN',t:'总跟进项目数',cls:'num',r:function(r){
        return button(display(r.totalN),function(){ratio.locate(r.dept==='__all__'?'':r.dept,'');},'gh staff-ratio-link');
      }},
      {k:'weightedProjects',t:'综合项目数（各室项目工作量系数之和）',cls:'num',r:function(r){return display(r.weightedProjects,1);}},
      {k:'ratio',t:'人效比（人数/综合项目数）',cls:'num',r:function(r){return drillCell(r,display(r.ratio,2));}},
      {k:'capacityNote',t:'目前可承接新项目情况',r:function(r){return '<span class="staff-ratio-note">' + display(capacityText(r)) + (r.capacityAuto ? '<span class="muted sm">（AI预测）</span>' : '') + '</span>';}});
    if (canWrite(DEPTS)) cols.push({k:'_edit',t:'操作',r:function(r){return r._staffKey ? button('编辑承接情况',function(){ratio.edit(DEPTS,r);}) : '—';}});
    var detailCols = [{k:'dept',t:'科室'},{k:'stageCategory',t:'阶段归类'},{k:'sourceCode',t:'项目代码'},
      {k:'projectName',t:'项目名称'}];
    fields.forEach(function(field){detailCols.push({k:field[0],t:field[1],cls:field[0]==='remark'||field[0]==='sourceStage'?'':'num'});});
    if (canWrite(PROJECTS)) detailCols.push({k:'_edit',t:'操作',r:function(r){return button('编辑',function(){ratio.edit(PROJECTS,r);});}});
    var scope = PMB.BOOT.scope === 'own' ? '本人项目范围：科室人数取自9月底稿，分母只含本人可见项目，计算值不代表完整科室人效比。' :
      PMB.BOOT.scope === 'dept' ? '本科室范围，按9月底稿统计。' : '全部科室，按9月底稿统计。';
    var missing = summary.filter(function(r){return r.dept !== '__all__' && r.missingWorkload;});
    var view = ownerView(), ownerOptions = '<option value="">全部负责人</option>';
    ((window.D || {}).staff_efficiency_owner_views || []).forEach(function (item) {
      ownerOptions += '<option value="' + esc(item.owner) + '"' + (item.owner === ratio.filter.owner ? ' selected' : '') + '>' + esc(item.owner) + '</option>';
    });
    var filterHtml = '<div class="flt"><label>项目负责人 <select id="staff-ratio-owner" aria-label="项目负责人" onchange="fire(\'' + window.reg(function () {
      ratio.selectOwner(document.getElementById('staff-ratio-owner').value);
    }) + '\')">' + ownerOptions + '</select></label><span class="rs muted">筛选出 <b>' +
      (ratio.filter.owner ? (view ? view.rowKeys.length : 0) : ((window.D || {})[PROJECTS] || []).length) + '</b> 个项目</span></div>';
    if (ratio.filter.owner) scope += ' 当前按负责人筛选：科室人数仍取底稿，项目数与工作量仅统计所选负责人的可见项目，计算值不代表完整科室人效比。';
    var html = '<div id="staff-ratio">' + filterHtml + '<div class="staff-ratio-toolbar"><span class="muted">' + esc(scope) + ' 双表及下方两幅图使用此负责人筛选，不受上方主项目筛选影响。</span></div>' +
      '<div id="staff-ratio-summary">' + window.sec('各室项目综合工作量人效比', window.tbl('staffRatioSummary',cols,summary,{}),
        '人效比＝现有总人数÷综合项目数；承接提示按当前可见主项目和当年年度目标测算，未完成项目≤2可承接。') + '</div>';
    html += '<div class="muted sm">承接预测：当年年度目标全部完成的项目不计入未完成项目数；无当年目标的项目计未完成。目标年度按首次计划完成日归属，缺少时取最新计划完成日。</div>';
    if (missing.length) html += '<div class="hint" role="status">' + esc(missing.map(function(r){return r.dept + '有' + r.missingWorkload + '条工作量缺失';}).join('，')) + '，对应综合项目数和人效比暂不可计算。</div>';
    var location = ratio.filter.dept ? '当前定位：' + ratio.filter.dept + (ratio.filter.stage ? ' · ' + ratio.filter.stage : '') : '全部可见项目';
    html += '<div id="staff-ratio-detail"><div class="staff-ratio-toolbar"><b>' + esc(location) + '</b>' +
      button('清除定位',function(){ratio.locate('','');}) + button('返回总表',function(){document.getElementById('staff-ratio-summary').scrollIntoView({block:'start',behavior:'smooth'});}) + '</div>' +
      window.sec('各室项目工作量明细',window.tbl('staffRatioDetail',detailCols,ratio.rows(),{}),
        '0工作量项目计入项目数；项目人数允许小数，空值表示待补。') + '</div></div>';
    return html;
  };
  function initStaffEfficiency() {
    var allowed = PMB.B.allowedDatasets || [];
    if (allowed.indexOf(DEPTS) < 0 || allowed.indexOf(PROJECTS) < 0) return;
    var style = document.createElement('style');
    style.textContent = '.staff-ratio-toolbar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:12px 0}#staff-ratio .tw{overflow:auto}#staff-ratio table{min-width:1660px}#staff-ratio-summary table{min-width:1320px;table-layout:fixed}#staff-ratio-summary th{width:70px;min-width:0}#staff-ratio-summary th:first-child{width:56px}#staff-ratio-summary th:nth-child(10){width:130px}#staff-ratio-summary th:nth-child(11){width:100px}#staff-ratio-summary th:nth-child(12){width:240px}#staff-ratio-summary th:nth-child(13){width:112px}#staff-ratio th{white-space:normal;min-width:78px}#staff-ratio td{vertical-align:top}#staff-ratio .staff-ratio-note{display:block;min-width:240px;white-space:pre-wrap;overflow-wrap:anywhere}#staff-ratio-detail td:nth-child(4),#staff-ratio-detail td:nth-child(5),#staff-ratio-detail td:nth-child(12){min-width:160px;white-space:pre-wrap;overflow-wrap:anywhere}#staff-ratio .staff-ratio-link{border:0;background:transparent;min-height:24px;padding:0 2px;color:#1f5c99;text-decoration:underline}#sr_error{color:#a32929}';
    style.textContent += '#staff-ratio-summary tbody tr:has(.staff-ratio-total){font-weight:700}';
    document.head.appendChild(style);
    delete window.S.f.staffView;
  }
  PMB.init.initStaffEfficiency = initStaffEfficiency;
})(window.__PMB__);
