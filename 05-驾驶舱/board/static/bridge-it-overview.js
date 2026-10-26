/* IT项目总览：只从已获准的当前底表派生，不修改原记录。 */
(function (PMB) {
  'use strict';
  var STAGES = ['需求与方案', '开发与实施', '测试与验证', '上线试运行', '验收'];
  var STATES = [
    {key: 'completed', name: '已完成', color: '#129a50'},
    {key: 'running', name: '进行中', color: '#1677ef'},
    {key: 'notStarted', name: '未启动', color: '#758094'},
    {key: 'late', name: '已滞后', color: '#b92127'}
  ];
  function day(value) {
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
    var time = Date.parse(value + 'T00:00:00Z');
    return isFinite(time) && new Date(time).toISOString().slice(0, 10) === value ? time / 86400000 : null;
  }
  function stageOf(value) {
    var text = String(value || '').trim();
    if (STAGES.indexOf(text) >= 0) return text;
    if (/验收/.test(text)) return '验收';
    if (/上线|试运行|测试运行/.test(text)) return '上线试运行';
    if (/测试|验证|OQ/i.test(text) || text === '外部结算模块数据验证') return '测试与验证';
    if (/开发|实施|施工|进场/.test(text)) return '开发与实施';
    if (/需求|调研|方案/.test(text)) return '需求与方案';
    return '阶段待确认';
  }
  var REASONS = [
    {name: '需求与方案', words: ['需求变更', '需求未确认', '方案未定', '需求调整']},
    {name: '供应商与资源', words: ['等待供应商', '供应商延期', '人员不足', '资源不足', '设备未到', '采购延期']},
    {name: '开发与集成', words: ['开发未完成', '接口未打通', '接口问题', '集成受阻', '功能缺陷']},
    {name: '测试与验证', words: ['测试未通过', '验证未通过', '测试失败', '验证失败', '测试受阻', '验证受阻']},
    {name: '验收与业务配合', words: ['验收延期', '等待验收', '业务未确认', '业务部门未确认', '验收未通过']}
  ];
  var SOURCES = [{key: 'currentDone', name: '当月完成'}, {key: 'nextPlan', name: '次月计划'}, {key: 'remarks', name: '备注'}];
  function reasonOf(row) {
    var matches = [];
    REASONS.forEach(function (category) {
      SOURCES.forEach(function (source) {
        var text = String(row[source.key] || '');
        category.words.forEach(function (word) {
          if (text.indexOf(word) >= 0) matches.push({category: category.name, field: source.name, word: word, text: text});
        });
      });
    });
    return {category: matches.length ? matches[0].category : '未填写原因', matches: matches};
  }
  function risksOf(item, base) {
    var risks = [], row = item.row;
    function add(level, title, evidence) { risks.push({level: level, title: title, evidence: evidence}); }
    if (item.projectStatus === '正常' && item.isLate) {
      add(0, '计划已滞后', row.dueText + ' · 进度 ' + item.progress + '% · 滞后 ' + item.lateDays + ' 天');
    }
    if (item.projectStatus === '正常' && row.priority === '高' && item.progress !== null &&
        item.progress < 100 && item.dueDay !== null && item.dueDay >= base && item.dueDay <= base + 7) {
      add(0, '高优先级项目7天内到期', row.dueText + ' · 进度 ' + item.progress + '%');
    }
    if (item.progress === null) add(1, '进度待补齐', '整体进度：' + (row.progressPct == null ? '未填' : row.progressPct));
    if (item.dueDay === null) add(1, '日期待补齐', '完成时间：' + (row.dueText || '未填'));
    if (item.stage === '阶段待确认') add(1, '阶段待确认', '当前阶段：' + (row.currentStage || '未填'));
    if (item.department === '未填需求部门') add(1, '需求部门未填', '需求部门：未填');
    if (item.isLate && item.reason.category === '未填写原因') add(2, '滞后原因待确认', '三列原文没有命中具体归因词组');
    return risks;
  }
  function counts() { return {completed: 0, running: 0, notStarted: 0, late: 0, missing: 0}; }
  function priority(row) { var at = ['高', '中', '低'].indexOf(row.priority); return at < 0 ? 3 : at; }
  function calculate(rows, baseDate, site) {
    site = site || '';
    rows = rows.filter(function (row) { return !site || String(row.site || '').trim() === site; });
    var base = day(baseDate), statuses = counts(), departments = new Map();
    var stages = STAGES.map(function (name) { return {name: name, count: 0}; });
    stages.push({name: '阶段待确认', count: 0});
    var model = {baseDate: baseDate, site: site, scopedTotal: rows.length, total: 0, paused: [], terminated: [], completed: 0, lateCount: 0,
      validProgress: 0, averageProgress: null, highPriority: 0, highLate: 0,
      averageLate: 0, maxLate: 0, dateMissing: 0, statuses: statuses, stages: stages};
    model.reasons = REASONS.map(function (r) { return {name: r.name, count: 0}; });
    model.reasons.push({name: '未填写原因', count: 0});
    var progressSum = 0, lateSum = 0;
    model.allRows = rows.map(function (row, index) {
      var progress = typeof row.progressPct === 'number' && isFinite(row.progressPct) &&
        row.progressPct >= 0 && row.progressPct <= 100 ? row.progressPct : null;
      var due = day(row.dueText), valid = progress !== null;
      var projectStatus = row.projectStatus || '正常', normal = projectStatus === '正常';
      var late = normal && valid && progress < 100 && due !== null && due < base;
      var status = !valid ? 'missing' : progress === 100 ? 'completed' : late ? 'late' : progress > 0 ? 'running' : 'notStarted';
      var item = {row: row, id: String(row.id || row.__rk || index), name: row.projectName || '未填项目名',
        department: String(row.requestDept || '').trim() || '未填需求部门', stage: stageOf(row.currentStage),
        projectStatus: projectStatus, progress: progress, dueDay: due, status: normal ? status : null,
        isLate: late, lateDays: late ? base - due : 0};
      item.reason = late ? reasonOf(row) : null;
      if (late) model.reasons.filter(function (r) { return r.name === item.reason.category; })[0].count++;
      item.risks = normal ? risksOf(item, base) : [];
      item.riskLevel = item.risks.reduce(function (level, risk) { return Math.min(level, risk.level); }, 3);
      if (!normal) {
        (projectStatus === '项目暂停' ? model.paused : model.terminated).push(item);
        return item;
      }
      statuses[status]++;
      if (valid) { model.validProgress++; progressSum += progress; }
      if (due === null) model.dateMissing++;
      if (row.priority === '高') { model.highPriority++; if (late) model.highLate++; }
      if (late) { model.lateCount++; lateSum += item.lateDays; model.maxLate = Math.max(model.maxLate, item.lateDays); }
      stages.filter(function (s) { return s.name === item.stage; })[0].count++;
      if (!departments.has(item.department)) departments.set(item.department,
        {name: item.department, total: 0, late: 0, counts: counts()});
      var department = departments.get(item.department);
      department.total++; department.counts[status]++; if (late) department.late++;
      return item;
    });
    model.rows = model.allRows.filter(function (item) { return item.projectStatus === '正常'; });
    model.total = model.rows.length;
    model.completed = statuses.completed;
    if (model.validProgress) model.averageProgress = progressSum / model.validProgress;
    if (model.lateCount) model.averageLate = lateSum / model.lateCount;
    model.departments = Array.from(departments.values()).sort(function (a, b) {
      return b.late - a.late || b.total - a.total || a.name.localeCompare(b.name, 'zh-CN');
    });
    model.rows.sort(function (a, b) {
      return Number(b.isLate) - Number(a.isLate) || b.lateDays - a.lateDays ||
        priority(a.row) - priority(b.row) || a.id.localeCompare(b.id);
    });
    [model.paused, model.terminated].forEach(function (items) {
      items.sort(function (a, b) { return priority(a.row) - priority(b.row) || a.id.localeCompare(b.id); });
    });
    model.allRows = model.rows.concat(model.paused, model.terminated);
    model.risks = model.rows.filter(function (item) { return item.risks.length; }).slice().sort(function (a, b) {
      return a.riskLevel - b.riskLevel || b.lateDays - a.lateDays || a.id.localeCompare(b.id);
    });
    return model;
  }
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c];
    });
  }
  function percent(n, total) { return total ? (n / total * 100).toFixed(1) : '0.0'; }
  function countTitle(name, count, total) { return name + '：' + count + ' (' + percent(count, total) + '%)'; }
  function panel(title, subtitle, body) {
    return '<section class="ito-panel"><h2>' + title + '</h2><p class="ito-help">' + subtitle + '</p>' + body + '</section>';
  }
  function cards(m) {
    var values = [
      ['total', '正常状态项目', m.total, '当前区域的正常状态记录'],
      ['completed', '已完成（进度 100%）', m.completed, '占 ' + percent(m.completed, m.total) + '%'],
      ['averageProgress', '平均整体进度', m.averageProgress === null ? '—' : m.averageProgress.toFixed(1) + '%', '按 ' + m.validProgress + ' 个有效项目计算'],
      ['highPriority', '高优先级项目', m.highPriority, '其中 ' + m.highLate + ' 个已滞后'],
      ['lateCount', '已滞后项目', m.lateCount, '滞后率 ' + percent(m.lateCount, m.total) + '%'],
      ['averageLate', '平均滞后', m.averageLate.toFixed(1), '天 · 最长 ' + m.maxLate + ' 天']
    ];
    return '<div class="ito-kpis">' + values.map(function (v) {
      return '<div class="ito-kpi ito-' + v[0] + '"><div class="ito-label">' + v[1] + '</div><strong data-it-metric="' + v[0] + '">' + v[2] +
        '</strong><div class="ito-help">' + v[3] + '</div></div>';
    }).join('') + '</div>';
  }
  function legend(m) {
    return '<div class="ito-legend">' + STATES.map(function (state) {
      return '<span title="' + esc(countTitle(state.name, m.statuses[state.key], m.total)) + '"><i style="background:' + state.color + '"></i>' + state.name + ' ' + m.statuses[state.key] + ' · ' + percent(m.statuses[state.key], m.total) + '%</span>';
    }).join('') + '</div>';
  }
  function statusChart(m) {
    var offset = 0;
    var circles = STATES.map(function (state) {
      if (!m.statuses[state.key]) return '';
      var part = m.total ? m.statuses[state.key] / m.total * 100 : 0;
      var out = '<circle cx="100" cy="100" r="76" pathLength="100" fill="none" stroke="' + state.color +
        '" stroke-width="26" stroke-dasharray="' + part + ' ' + (100 - part) + '" stroke-dashoffset="' + (-offset) + '"><title>' +
        esc(countTitle(state.name, m.statuses[state.key], m.total)) + '</title></circle>';
      offset += part; return out;
    }).join('');
    var body = '<svg class="ito-donut" viewBox="0 0 200 200" role="img" aria-label="项目进度状态构成，具体数量见下方图例">' +
      '<circle cx="100" cy="100" r="76" fill="none" stroke="#e5ebf3" stroke-width="26"><title>' +
      (m.total ? countTitle('进度待补齐', m.statuses.missing, m.total) : '暂无项目') + '</title></circle>' +
      '<g transform="rotate(-90 100 100)">' + circles + '</g><text x="100" y="101" text-anchor="middle" class="ito-donut-n">' + m.total +
      '</text><text x="100" y="120" text-anchor="middle" class="ito-donut-label">正常状态项目</text></svg>' + legend(m);
    body += '<p class="ito-help">进度待补齐 ' + m.statuses.missing + '；日期待补齐 ' + m.dateMissing + '。进行中、未启动不代表已确认未到期。</p>';
    return panel('项目状态构成', '四种进度状态互斥；未完成项目中滞后优先判定。进度未填单独说明。', body);
  }
  function departmentChart(m) {
    var max = Math.max.apply(null, m.departments.map(function (d) { return d.total; }).concat([1]));
    var body = m.departments.map(function (d) {
      var parts = STATES.map(function (state) {
        var n = d.counts[state.key];
        return n ? '<span style="width:' + (n / d.total * 100) + '%;background:' + state.color + '" title="' +
          esc(d.name + ' · ' + countTitle(state.name, n, d.total)) + '">' + n + '</span>' : '';
      }).join('');
      if (d.counts.missing) parts += '<span class="ito-missing" style="width:' + (d.counts.missing / d.total * 100) + '%" title="' +
        esc(d.name + ' · ' + countTitle('进度待补齐', d.counts.missing, d.total)) + '">' + d.counts.missing + '</span>';
      return '<div class="ito-dept" title="' + esc(d.name + '：' + d.total + ' 个项目，已滞后 ' + d.late + ' 个') + '"><span class="ito-dept-name">' + esc(d.name) + '</span><div class="ito-track"><div class="ito-stack" style="width:' + (d.total / max * 100) +
        '%">' + parts + '</div></div><b>' + d.total + '</b></div>';
    }).join('') || '<p class="ito-empty">暂无项目</p>';
    return panel('各需求部门项目分布', '按滞后项数降序，右侧为部门项目总数；浅灰为进度待补齐。', body + legend(m));
  }
  var BLUES = ['#b9d7f5', '#88b9e8', '#5597d6', '#2878b8', '#16548c'];
  function distribution(items, denominator, stage) {
    return items.map(function (item, index) {
      if (stage && index === 5 && !item.count) return '';
      return '<div class="ito-distribution" title="' + esc(countTitle(item.name, item.count, denominator)) + '"><span>' + esc(item.name) + '</span><div class="ito-track"><div style="width:' + percent(item.count, denominator) +
        '%;background:' + (stage ? BLUES[index] || '#758094' : '#778fae') + '"></div></div><b>' + item.count + '</b></div>';
    }).join('');
  }
  function monthlyLabels(row) {
    var month = row.reportYm || '', next = '月份待确认';
    if (/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) {
      var year = Number(month.slice(0, 4)), number = Number(month.slice(5)) + 1;
      if (number === 13) { year++; number = 1; }
      next = year + '-' + (number < 10 ? '0' : '') + number;
    } else month = month ? '月份无效：' + month : '月份未填';
    return {month: month, done: '本月完成（' + month + '）', plan: '次月计划（' + next + '）'};
  }
  function progressRows(items, independent) {
    return items.map(function (item) {
      var state = STATES.filter(function (s) { return s.key === item.status; })[0];
      var progress = item.progress === null ? '未填' : item.progress + '%', labels = monthlyLabels(item.row);
      var days = independent ? '不纳入滞后统计' : item.isLate ? '滞后 ' + item.lateDays + ' 天' : item.dueDay === null ? '日期待补齐' : '—';
      var title = item.name + ' · ' + item.stage + ' · ' + item.projectStatus + ' · ' + progress + ' · ' + days +
        '\n汇报月份：' + labels.month + '\n' + labels.done + '：' + (item.row.currentDone || '未填') +
        '\n' + labels.plan + '：' + (item.row.nextPlan || '未填');
      return '<div class="ito-project' + (independent ? ' ito-independent' : '') + '" data-it-project="' + esc(item.id) + '"><div class="ito-project-name">' + esc(item.name) +
        '<small>' + esc(item.department) + ' · ' + esc(item.projectStatus) +
        (independent ? ' · 完成时间：' + esc(item.row.dueText || '未填') : '') + '</small></div><div class="ito-progress" title="' + esc(title) + '">' +
        '<div class="ito-track"><div style="width:' + (item.progress === null ? 0 : item.progress) + '%;background:' +
        (independent ? '#778fae' : state ? state.color : '#d2dae6') + '"></div></div>' +
        '<b>' + esc(progress) + '</b></div><span class="ito-days">' + days + '</span></div>';
    }).join('') || '<p class="ito-empty">暂无项目</p>';
  }
  function panorama(m) {
    return panel('项目进度全景', '仅正常状态项目；滞后项目排在最前。条长为整体进度原值，百分比直接标注。', progressRows(m.rows, false)) +
      panel('暂停项目（' + m.paused.length + '）', '不纳入主统计、滞后原因和交付风险；保留原始进度与计划日，请在例会确认恢复安排。', progressRows(m.paused, true)) +
      panel('终止项目（' + m.terminated.length + '）', '不纳入主统计、滞后原因和交付风险；保留原始进度与计划日，请在例会确认收尾安排。', progressRows(m.terminated, true));
  }
  function evidence(item) {
    var body = item.reason ? '<b>' + esc(item.reason.category) + '（辅助判断）</b>' : '未纳入滞后原因分析';
    if (item.reason) body += item.reason.matches.map(function (hit) {
      return '<div class="ito-hit">' + esc(hit.field) + ' · 命中“' + esc(hit.word) + '”</div>';
    }).join('');
    var labels = monthlyLabels(item.row);
    return '<details><summary>查看原文与依据</summary><p>汇报月份：' + esc(labels.month) + '</p>' + body + SOURCES.map(function (source) {
      var label = source.key === 'currentDone' ? labels.done : source.key === 'nextPlan' ? labels.plan : source.name;
      return '<div class="ito-source"><b>' + esc(label) + '</b><pre>' + esc(item.row[source.key] || '未填') + '</pre></div>';
    }).join('') + '</details>';
  }
  function detailTable(m) {
    var headings = ['在建项目', '所属基地', '需求部门', '当前阶段', '项目状态', '整体进度', '计划完成时间原文', '进度状态', '滞后天数', '汇报月份', '原因与三列原文'];
    var rows = m.allRows.map(function (item) {
      var state = STATES.filter(function (s) { return s.key === item.status; })[0], normal = item.projectStatus === '正常';
      return '<tr><td>' + esc(item.name) + '</td><td>' + esc(item.row.site || '未填') + '</td><td>' + esc(item.department) + '</td><td>' + esc(item.stage) +
        '<details><summary>阶段原文</summary><pre>' + esc(item.row.currentStage || '未填') + '</pre></details></td><td>' + esc(item.projectStatus) +
        '</td><td>' + (item.progress === null ? '未填' : item.progress + '%') + '</td><td>' + esc(item.row.dueText || '未填') +
        '</td><td>' + esc(normal ? (state ? state.name : '进度待补齐') : item.projectStatus) + (normal && item.dueDay === null && item.progress !== 100 ? '<small>滞后情况待确认</small>' : '') +
        '</td><td>' + (normal ? (item.isLate ? item.lateDays + ' 天' : '—') : '不纳入滞后统计') + '</td><td>' + esc(item.row.reportYm || '未填') + '</td><td>' + evidence(item) + '</td></tr>';
    }).join('');
    return panel('项目明细', '可核对计划时间、独立项目状态、阶段原文和归因依据。未完整填写日期的项目不计算滞后天数。',
      '<div class="ito-table-wrap" tabindex="0" aria-label="项目明细，可横向滚动"><table class="ito-table"><thead><tr>' + headings.map(function (h) {
        return '<th scope="col">' + h + '</th>';
      }).join('') + '</tr></thead><tbody>' + (rows || '<tr><td colspan="' + headings.length + '">暂无项目</td></tr>') + '</tbody></table></div>');
  }
  function riskPanel(m) {
    var levels = ['严重', '警示', '关注'];
    var body = '<div class="ito-risk-count">共 ' + m.risks.length + ' 个项目触发提示，按项目去重。</div>' + m.risks.map(function (item) {
      return '<details class="ito-risk"><summary><span class="ito-level ito-level-' + item.riskLevel + '">' + levels[item.riskLevel] + '</span> ' + esc(item.name) +
        ' <small>' + item.risks.length + ' 项依据</small></summary><ul>' + item.risks.map(function (risk) {
        return '<li><b>' + levels[risk.level] + ' · ' + esc(risk.title) + '</b><p>' + esc(risk.evidence) + '</p></li>';
      }).join('') + '</ul></details>';
    }).join('');
    if (!m.risks.length) body += '<p class="ito-empty">当前未触发提示</p>';
    body += '<details class="ito-rules"><summary>查看风险触发规则</summary><p>严重：正常项目已滞后；或正常、高优先级、有效进度不足100%，计划在基准日起 7 个自然日内到期（含当天）。</p>' +
      '<p>警示：进度待补齐、日期不完整、阶段待确认或需求部门未填。</p><p>关注：正常状态项目滞后但未填写原因。</p>' +
      '<p>暂停、终止不纳入主统计、原因分析和任何风险提示，另列核对。一个项目以最高等级排列，并保留全部触发依据。</p></details>';
    return panel('风险提示', '由固定规则按当前数据实时触发，非人工填写。按严重、警示、关注排列。', body);
  }
  function html(m) {
    return '<div class="it-overview"><header class="ito-heading"><h1>IT 进度 · 在建项目总览</h1><p class="ito-help">数据源：IT工程底表（IT 信息技术室在建项目进度汇总清单）。以项目为单位，所有数字由当前保存记录现场聚合。</p>' +
      '<div class="ito-baseline">统计基准日 <b>' + esc(m.baseDate) + '</b> · Asia/Shanghai</div>' +
      '<label class="ito-site">区域 <select id="itOverviewSite" aria-label="总览区域">' +
      ['', '内江', '成都'].map(function (site) { return '<option value="' + site + '"' + (m.site === site ? ' selected' : '') + '>' + (site || '全部') + '</option>'; }).join('') +
      '</select></label><p class="ito-help ito-scope">当前区域全部 ' + m.scopedTotal + ' 个项目：正常 ' + m.total + '、暂停 ' + m.paused.length +
      '、终止 ' + m.terminated.length + '。主指标与图表仅统计正常状态项目。</p></header>' + cards(m) +
      (m.scopedTotal ? '' : '<p class="ito-empty">当前区域暂无项目</p>') + '<div class="ito-grid">' + statusChart(m) + departmentChart(m) + '</div><div class="ito-grid">' +
      panel('生命周期阶段分布', '按当前阶段归并：需求与方案 → 开发与实施 → 测试与验证 → 上线试运行 → 验收。颜色深浅表示先后，不代表好坏。', distribution(m.stages, m.total, true)) +
      panel('滞后原因分析', '原表没有滞后原因字段；从当月完成、次月计划、备注中按关键词辅助判断，无可归因文字单列未填写原因。', distribution(m.reasons, m.lateCount, false)) +
      '</div>' + panorama(m) + riskPanel(m) + detailTable(m) + '<p class="ito-help">主统计仅含当前区域正常状态项目，暂停、终止另列；未填进度不按0计算，月份文本或待定不推算日期。原因分类只作辅助判断。</p></div>';
  }
  function installStyles() {
    if (document.getElementById('itOverviewStyle')) return;
    var style = document.createElement('style');
    style.id = 'itOverviewStyle';
    style.textContent = '.it-overview{color:#17324e;max-width:1800px;margin:auto;min-width:0}' +
      '.ito-heading{margin-bottom:16px}.ito-heading h1{font-size:22px;line-height:1.4;margin:0 0 8px}' +
      '.ito-help{font-size:12px;line-height:1.7;color:#617894;margin:8px 0;overflow-wrap:anywhere}' +
      '.ito-baseline{font-size:12px;color:#617894}.ito-baseline b{color:#245780}' +
      '.ito-site{display:inline-flex;align-items:center;gap:8px;margin-top:12px;font-size:12px}.ito-site select{font:inherit;padding:4px 8px;border:1px solid #cfe2f5;border-radius:4px;background:#fff;color:inherit}' +
      '.ito-independent .ito-days{color:#617894}' +
      '.ito-kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px;margin:16px 0}' +
      '.ito-kpi,.ito-panel{border:1px solid #dce8f4;border-radius:12px;background:#fff;box-shadow:0 2px 8px #17324e06}' +
      '.ito-kpi{padding:16px;min-width:0}.ito-label{font-size:12px;color:#617894}.ito-kpi strong{display:block;font-size:30px;line-height:1.5;margin:4px 0}' +
      '.ito-kpi .ito-help{margin:0}.ito-completed strong{color:#128344}.ito-averageProgress strong{color:#1677ef}' +
      '.ito-lateCount strong,.ito-averageLate strong{color:#b92127}' +
      '.ito-grid{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:16px}' +
      '.ito-panel{padding:20px;margin-bottom:16px;min-width:0}.ito-panel h2{font-size:15px;line-height:1.5;margin:0;color:#17324e}' +
      '.ito-donut{display:block;max-width:300px;width:100%;margin:12px auto}.ito-donut-n{fill:#17324e;font-size:23px;font-weight:700}' +
      '.ito-donut-label{fill:#617894;font-size:8px}.ito-legend{display:flex;gap:8px 16px;flex-wrap:wrap;font-size:12px;color:#617894;margin:16px 0 0}' +
      '.ito-legend span{display:inline-flex;align-items:center;gap:5px}.ito-legend i{width:10px;height:10px;border-radius:2px}' +
      '.ito-dept{display:grid;grid-template-columns:minmax(95px,145px) minmax(0,1fr) 24px;align-items:center;gap:10px;margin:12px 0;font-size:12px}' +
      '.ito-dept-name{text-align:right;overflow-wrap:anywhere}.ito-dept>b,.ito-distribution>b{text-align:right;font-weight:400;color:#617894}' +
      '.ito-track{background:#f0f4f9;height:22px;border-radius:3px;min-width:0;overflow:hidden}.ito-track>div{height:100%;border-radius:3px}' +
      '.ito-stack{display:flex;align-items:stretch}.ito-stack>span{display:flex;justify-content:center;align-items:center;color:#fff;font-size:12px;border-right:2px solid #fff;box-sizing:border-box;min-width:0}' +
      '.ito-stack .ito-missing{background:#e0e7ef;color:#52657e}.ito-distribution{display:grid;grid-template-columns:126px minmax(0,1fr) 24px;gap:12px;align-items:center;font-size:12px;margin:14px 0}' +
      '.ito-project{display:grid;grid-template-columns:minmax(180px,2fr) minmax(120px,5fr) 110px;gap:16px;align-items:center;padding:10px 0;border-bottom:1px solid #edf2f8;font-size:13px}' +
      '.ito-project-name{overflow-wrap:anywhere}.ito-project small,.ito-table small{display:block;color:#617894;font-size:11px;margin-top:4px}' +
      '.ito-progress{display:grid;grid-template-columns:minmax(0,1fr) 55px;gap:12px;align-items:center}.ito-progress b{font-variant-numeric:tabular-nums;font-size:12px}' +
      '.ito-days{font-size:12px;color:#9b3139;text-align:right}.ito-risk-count{font-size:12px;color:#617894;margin:8px 0 12px}' +
      '.ito-risk{padding:10px 0;border-top:1px solid #edf2f8}.ito-risk summary{cursor:pointer;overflow-wrap:anywhere}.ito-risk small{color:#617894;font-size:12px}' +
      '.ito-risk ul{font-size:12px;line-height:1.6;padding-left:20px}.ito-risk li p{margin:4px 0 10px;color:#617894;overflow-wrap:anywhere}' +
      '.ito-level{font-size:11px;padding:2px 8px;border-radius:4px}.ito-level-0{color:#a71924;background:#fff0f1}.ito-level-1{color:#8a570c;background:#fff6e5}.ito-level-2{color:#245780;background:#edf5ff}' +
      '.ito-rules{font-size:12px;line-height:1.8;padding-top:12px;border-top:1px solid #edf2f8}.ito-rules summary{cursor:pointer;color:#245780}' +
      '.ito-table-wrap{overflow:auto;max-width:100%}.ito-table{border-collapse:collapse;width:100%;min-width:1100px;font-size:12px;text-align:left}' +
      '.ito-table th{background:#edf5fc;color:#245780;font-weight:600;white-space:nowrap}.ito-table td,.ito-table th{border-bottom:1px solid #e4edf6;padding:10px;vertical-align:top}' +
      '.ito-table td{max-width:220px;overflow-wrap:anywhere}.ito-table details{margin-top:4px}.ito-table summary{cursor:pointer;color:#245780}' +
      '.ito-table pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit;max-width:300px;margin:4px 0}.ito-hit{font-size:11px;margin:6px 0;color:#617894}' +
      '.ito-source{margin-top:10px}.ito-empty{color:#617894;text-align:center;padding:24px 8px;font-size:13px}' +
      '.it-nav-parent{border:0;background:transparent;color:inherit;display:flex;align-items:center;gap:10px;width:100%;padding:12px 16px;text-align:left;font:inherit;cursor:pointer}' +
      '.it-nav-parent .it-nav-arrow{margin-left:auto;font-size:10px}.it-nav-children .nv{border:0;background:transparent;color:inherit;font:inherit;width:100%;text-align:left;padding-left:42px;cursor:pointer}' +
      '.it-nav-children .nv.on{background:#e9f2fc;color:#1762a8}.it-nav-parent:focus-visible,.it-nav-children button:focus-visible{outline:2px solid #237bd0;outline-offset:-2px}' +
      '@media(max-width:1200px){.ito-kpis{grid-template-columns:repeat(3,minmax(0,1fr))}.ito-grid{grid-template-columns:1fr 1fr}.ito-panel{padding:16px}}' +
      '@media(max-width:800px){.ito-grid{grid-template-columns:minmax(0,1fr)}.ito-dept{grid-template-columns:105px minmax(0,1fr) 24px}.ito-project{grid-template-columns:minmax(120px,2fr) minmax(100px,3fr);gap:10px}.ito-days{display:none}}' +
      '@media(max-width:480px){.ito-kpis{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.ito-kpi{padding:12px}.ito-kpi strong{font-size:26px}.ito-heading h1{font-size:19px}' +
      '.ito-panel{padding:12px}.ito-dept{grid-template-columns:88px minmax(0,1fr) 20px;gap:6px}.ito-distribution{grid-template-columns:100px minmax(0,1fr) 20px;gap:8px}' +
      '.ito-project{grid-template-columns:minmax(0,1fr)}.ito-project-name small{display:inline;margin-left:8px}.ito-legend{gap:8px;font-size:11px}}';
    document.head.appendChild(style);
  }
  PMB.itOverview = {calculate: calculate, html: html, installStyles: installStyles, stageOf: stageOf, stages: STAGES, states: STATES};
})(window.__PMB__);
