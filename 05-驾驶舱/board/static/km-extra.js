/* 关键指标专项扩展：附件、标准清单与独立章节。 */
(function () {
  'use strict';
  var CACHE = {};
  var PENDING_ROW_FILES = [];
  var FORM_FIELDS = ['拟定处方组成', '参比处方组成', '专利申请与规避', '工艺路线示图', '拟考察项目', '批准批量'];
  var STEP_FIELDS = [
    ['equation', '化学反应方程式'], ['mechanism', '反应机理'], ['process', '工艺描述'],
    ['control_method', '中控方法'], ['risk', '风险评估']
  ];
  var FDA_TYPES = ['PAI 批准前检查', 'GMP 常规检查', 'For-Cause 有因检查', '远程文件审查(RRA)', '预约会议/其他'];
  var FDA_STATES = ['未收到通知', '已收到通知', '准备中', '检查进行中', '已完成待结论', '已收到 483', '已关闭'];
  var FDA_FIELDS = [
    ['notify_date', '收到通知日'], ['insp_date', '预计检查日'], ['actual_date', '实际检查日'],
    ['inspector', '检查官/团队'], ['contact', '我方联络人'], ['scope', '受检品种/场地'],
    ['note', '检查范围与备注（FDA 来函要点、语言与陪同安排）']
  ];
  var LIMIT_FIELDS = [
    ['metric', '关键质量指标'], ['unit', '单位'], ['warning_lower', '警戒线下限'],
    ['warning_upper', '警戒线上限'], ['shelf_lower', '货架期限度下限'],
    ['shelf_upper', '货架期限度上限'], ['basis', '限度依据']
  ];
  var POINT_FIELDS = [
    ['batch', '批号'], ['metric', '指标'], ['unit', '单位'], ['month', '时间点(月)'],
    ['value', '数值'], ['standard_lower', '标准下限'], ['standard_upper', '标准上限']
  ];

  function key(module, code) { return module + '|' + code; }
  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return {'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c];
    });
  }
  function request(path, options) {
    return fetch(path, Object.assign({credentials:'same-origin', headers:{'Content-Type':'application/json'}}, options || {}))
      .then(function (response) {
        if (response.ok) return response.json();
        return response.json().catch(function () { return {}; }).then(function (body) {
          throw new Error(body.detail || ('请求失败（HTTP ' + response.status + '）'));
        });
      });
  }
  function notify(message) { if (window.toast) window.toast(message); }
  function params(values) {
    return Object.keys(values).map(function (name) {
      return encodeURIComponent(name) + '=' + encodeURIComponent(values[name] || '');
    }).join('&');
  }
  function data(module, code) {
    var k = key(module, code);
    if (!CACHE[k]) CACHE[k] = {market:'中国', files:[], batches:[], curveIndex:0};
    return CACHE[k];
  }
  function load(module, code, force) {
    var d = data(module, code);
    if (d.loaded && !force) return Promise.resolve(d);
    var jobs = [request('/api/km-attachments?' + params({code:code,module:module}))
      .then(function (result) { d.files = result.files || []; })];
    if (module === 'frm') jobs.push(request('/api/km-extra/formula?' + params({code:code}))
      .then(function (result) { d.formula = result; }));
    if (module === 'stb') jobs.push(request('/api/km-extra/stability?' + params({code:code}))
      .then(function (result) { d.stability = result; }));
    if (module === 'fda') jobs.push(request('/api/km-extra/fda?' + params({code:code}))
      .then(function (result) { d.fda = result; }));
    if (['frm','dos','dev','fda'].indexOf(module) >= 0) {
      jobs.push(request('/api/km/templates/batches?' + params({code:code,module:module,market:module === 'dos' ? d.market : ''}))
        .then(function (result) { d.batches = result.batches || []; }));
    }
    return Promise.all(jobs.map(function (job) { return job.catch(function (error) { d.error = error.message; }); }))
      .then(function () { d.loaded = true; return d; });
  }

  function fileList(files, canEdit) {
    if (!files || !files.length) return '<span class="sm muted">暂无附件</span>';
    return files.map(function (file) {
      var path = '/api/km-attachments/' + file.id + '/download';
      var image = file.mime.indexOf('image/') === 0;
      return '<div class="kmx-file"><span>📎 ' + esc(file.filename) + '</span> ' +
        '<span class="sm muted">' + esc(file.uploadedBy) + ' · ' + esc(file.uploadedAt) +
        ' · ' + Math.ceil(file.size / 1024) + ' KB</span> ' +
        (image ? '<a href="' + path + '?preview=true" target="_blank" rel="noopener">预览</a> · ' : '') +
        '<a href="' + path + '">下载</a>' +
        (canEdit ? ' · <button type="button" class="kmx-link" data-att-delete="' + file.id + '">删除</button>' : '') +
        '</div>';
    }).join('');
  }
  function fileBox(code, module, rowKey, sectionKey, files, canEdit) {
    return '<div class="kmx-att" data-code="' + esc(code) + '" data-module="' + esc(module) +
      '" data-row-key="' + esc(rowKey || '') + '" data-section-key="' + esc(sectionKey || '') + '">' +
      '<div class="kmx-file-list">' + fileList(files, canEdit) + '</div>' +
      (canEdit ? '<label class="kmx-upload">上传图片/文件<input type="file" hidden></label>' : '') + '</div>';
  }
  function bindFiles(root, canEdit) {
    Array.prototype.forEach.call(root.querySelectorAll('.kmx-att'), function (box) {
      if (box.dataset.bound) return;
      box.dataset.bound = '1';
      var scope = {code:box.dataset.code, module:box.dataset.module,
        rowKey:box.dataset.rowKey, sectionKey:box.dataset.sectionKey};
      function refresh() {
        request('/api/km-attachments?' + params(scope)).then(function (result) {
          box.querySelector('.kmx-file-list').innerHTML = fileList(result.files, canEdit);
          if (!scope.rowKey && !scope.sectionKey) data(scope.module,scope.code).files = result.files;
        }).catch(function (error) { notify(error.message); });
      }
      var input = box.querySelector('input[type=file]');
      if (input) input.onchange = function () {
        var file = input.files && input.files[0];
        if (!file) return;
        if (file.size > 20 * 1024 * 1024) { notify('单个文件不能超过 20 MB'); input.value = ''; return; }
        var reader = new FileReader();
        reader.onload = function () {
          request('/api/km-attachments', {method:'POST',body:JSON.stringify(Object.assign({},scope,{
            filename:file.name, mime:file.type, content:String(reader.result).split(',')[1]
          }))}).then(function () { notify('附件已上传'); refresh(); })
            .catch(function (error) { notify(error.message); });
          input.value = '';
        };
        reader.readAsDataURL(file);
      };
      box.onclick = function (event) {
        var button = event.target.closest('[data-att-delete]');
        if (!button) return;
        if (!window.confirm('删除这个附件？')) return;
        request('/api/km-attachments/' + button.dataset.attDelete, {method:'DELETE'})
          .then(function () { notify('附件已删除'); refresh(); })
          .catch(function (error) { notify(error.message); });
      };
      if (!box.querySelector('.kmx-file')) refresh();
    });
  }
  function rowSection(module, code, rowKey, canEdit) {
    return '<div class="kmsh">本行附件</div>' +
      (rowKey ? fileBox(code,module,rowKey,'',[],canEdit) :
        '<div class="kmx-att-pending"><div id="kmxPendingFiles" class="kmx-file-list">暂无附件</div>' +
        (canEdit ? '<label class="kmx-upload">上传图片/文件<input type="file" multiple hidden></label>' : '') +
        '</div>');
  }
  function showPendingRowFiles() {
    var list = document.getElementById('kmxPendingFiles');
    if (!list) return;
    list.innerHTML = PENDING_ROW_FILES.length ? PENDING_ROW_FILES.map(function (file, index) {
      return '<div class="kmx-file">📎 ' + esc(file.name) + ' <span class="sm muted">' +
        Math.ceil(file.size / 1024) + ' KB</span> <button type="button" class="kmx-link"' +
        ' data-pending-remove="' + index + '">移除</button></div>';
    }).join('') : '<span class="sm muted">暂无附件</span>';
  }
  function resetPendingRowFiles() { PENDING_ROW_FILES = []; }
  function pendingRowFiles() { return PENDING_ROW_FILES; }
  function uploadPendingRowFiles(code, module, rowKey, pending) {
    function next() {
      var file = pending[0];
      if (!file) return Promise.resolve();
      return new Promise(function (resolve, reject) {
        var reader = new FileReader();
        reader.onerror = function () { reject(new Error('无法读取附件：' + file.name)); };
        reader.onload = function () {
          request('/api/km-attachments', {method:'POST',body:JSON.stringify({
            code:code, module:module, rowKey:rowKey, sectionKey:'',
            filename:file.name, mime:file.type, content:String(reader.result).split(',')[1]
          })}).then(resolve).catch(reject);
        };
        reader.readAsDataURL(file);
      }).catch(function (error) { throw new Error(file.name + '：' + error.message); })
      .then(function () {
        pending.shift();
        if (pending === PENDING_ROW_FILES) showPendingRowFiles();
        return next();
      });
    }
    return next();
  }
  function bindRow(module, code, rowKey, canEdit) {
    if (rowKey) { bindFiles(document.getElementById('modal') || document, canEdit); return; }
    if (!canEdit) return;
    var box = document.querySelector('#modal .kmx-att-pending');
    if (!box) return;
    var input = box.querySelector('input[type=file]');
    input.onchange = function () {
      var files = Array.prototype.slice.call(input.files || []);
      if (files.some(function (file) { return file.size > 20 * 1024 * 1024; })) {
        notify('单个文件不能超过 20 MB'); input.value = ''; return;
      }
      PENDING_ROW_FILES = files;
      input.value = '';
      showPendingRowFiles();
    };
    box.onclick = function (event) {
      var button = event.target.closest('[data-pending-remove]');
      if (!button) return;
      PENDING_ROW_FILES.splice(Number(button.dataset.pendingRemove), 1);
      showPendingRowFiles();
    };
  }

  function input(field, label, value, attr, long, type) {
    return '<label class="kmx-field"><span>' + esc(label) + '</span>' +
      (long ? '<textarea ' + attr + ' rows="2">' + esc(value) + '</textarea>' :
        '<input type="' + (type || 'text') + '" ' + attr +
        (type === 'date' && !value ? ' class="km-date-empty"' : '') +
        ' value="' + esc(value) + '">') + '</label>';
  }
  function select(options, value, attr) {
    return '<select ' + attr + '><option value="">请选择</option>' + options.map(function (option) {
      return '<option value="' + esc(option) + '"' + (value === option ? ' selected' : '') +
        '>' + esc(option) + '</option>';
    }).join('') + '</select>';
  }
  function templateBox(module, code, canEdit) {
    var d = data(module,code);
    var titles = {frm:'处方研究项目',dos:'申报资料标准清单',dev:'标准 DHF 清单',fda:'标准迎检风险清单'};
    var batches = (d.batches || []).map(function (item) {
      return '<div class="sm muted">批次 ' + item.batchId + ' · ' + esc(item.createdAt) +
        ' · 旧 ' + item.existing + ' → 新 ' + item.new + ' · ' + esc(item.actor) +
        (item.restored ? ' · 已恢复' : (canEdit ? ' · <button type="button" class="kmx-link" data-restore="' + item.batchId + '">恢复旧清单</button>' : '')) +
        '</div>';
    }).join('');
    return '<div class="kmx-panel"><h4>' + titles[module] + '</h4>' +
      (module === 'dos' ? '<label>申报市场 ' + select(['中国','美国','欧洲'],d.market,'id="kmxMarket"') + '</label> ' : '') +
      (canEdit ? '<button type="button" class="btn" id="kmxGenerate">按原系统模板替换现有记录</button>' : '') +
      '<div class="sm muted">点击后先预览旧/新条数，再确认替换。部署和打开页面不会自动生成。</div>' +
      '<div id="kmxBatches">' + batches + '</div></div>';
  }
  function formulaSection(code, canEdit) {
    var d = data('frm',code), p = d.formula || {form_type:'',synthesis_route:'',formulation:{},issues:[],steps:[]};
    var route = input('synthesis_route','合成路线总览',p.synthesis_route,'data-formula="synthesis_route"',true) +
      '<div class="sm muted">合成路线附件</div>' + fileBox(code,'frm','','route',[],canEdit);
    var steps = (p.steps || []).map(function (step,index) {
      return '<div class="kmx-step"><b>反应步骤 ' + (index+1) + '</b>' +
        (canEdit ? ' <button type="button" class="kmx-link" data-step-remove="' + index + '">移除</button>' : '') +
        '<div class="kmx-grid">' + STEP_FIELDS.map(function (pair) {
          return input(pair[0],pair[1],step[pair[0]],'data-step="' + index + '" data-step-field="' + pair[0] + '"',true);
        }).join('') + '</div>' +
        (step.rowKey ? '<div class="sm muted">本步骤附件</div>' + fileBox(code,'frm','','step:'+step.rowKey,[],canEdit) :
          '<div class="sm muted">保存档案后可上传本步骤附件。</div>') + '</div>';
    }).join('');
    var formulation = FORM_FIELDS.map(function (name) {
      return input(name,name,(p.formulation || {})[name],'data-formulation="' + esc(name) + '"',true);
    }).join('');
    return '<div class="kmx-panel"><h4>原料药合成路线与反应步骤</h4>' + route +
      '<div id="kmxSteps">' + (steps || '<div class="sm muted">尚无反应步骤</div>') + '</div>' +
      (canEdit ? '<button type="button" class="btn gh" id="kmxAddStep">＋ 增加反应步骤</button>' : '') +
      '<h4>制剂处方与工艺</h4><div class="kmx-grid">' + formulation + '</div>' +
      '<div class="sm muted">制剂章节附件</div>' + fileBox(code,'frm','','formulation',[],canEdit) +
      '<label class="kmx-field"><span>制剂类型</span>' +
      select(['简单制剂','复杂制剂'],p.form_type,'id="kmxFormType"') + '</label>' +
      input('issues','研发过程中的问题（每行一项）',(p.issues || []).join('\n'),'id="kmxIssues"',true) +
      (canEdit ? '<button type="button" class="btn" id="kmxSaveFormula">保存处方档案</button>' : '') +
      '</div>';
  }
  function fdaSection(code, canEdit) {
    var p = data('fda',code).fda || {};
    return '<div class="kmx-panel"><h4>FDA 检查基本信息</h4><div class="kmx-grid">' +
      '<label class="kmx-field"><span>检查类型</span>' + select(FDA_TYPES,p.inspection_type,'data-fda="inspection_type"') + '</label>' +
      '<label class="kmx-field"><span>当前状态</span>' + select(FDA_STATES,p.status,'data-fda="status"') + '</label>' +
      FDA_FIELDS.map(function (pair) {
        return input(pair[0],pair[1],p[pair[0]],'data-fda="' + pair[0] + '"',
          pair[0] === 'note', /_date$/.test(pair[0]) ? 'date' : 'text');
      }).join('') + '</div>' +
      '<div class="sm muted">FDA 来函与陪同材料附件</div>' + fileBox(code,'fda','','info',[],canEdit) +
      (canEdit ? '<button type="button" class="btn" id="kmxSaveFda">保存检查信息</button>' : '') +
      '</div>';
  }
  function levelText(level) { return level === 'shelf' ? '超限 P1' : (level === 'warn' ? '警戒 P2' : '—'); }
  function chart(curve) {
    if (!curve || !curve.points.length) return '<div class="sm muted">暂无可绘制数据</div>';
    var points = curve.points, xs = points.map(function (p) { return Number(p.month); });
    var ys = points.map(function (p) { return Number(p.value); });
    var lim = curve.limit || {};
    ['warning_lower','warning_upper','shelf_lower','shelf_upper'].forEach(function (name) {
      if (lim[name] !== '' && lim[name] != null) ys.push(Number(lim[name]));
    });
    var x0 = Math.min.apply(null,xs), x1 = Math.max.apply(null,xs), y0 = Math.min.apply(null,ys), y1 = Math.max.apply(null,ys);
    if (x0 === x1) x1 = x0 + 1;
    if (y0 === y1) { y0 -= 1; y1 += 1; }
    function x(v) { return 45 + (Number(v)-x0)/(x1-x0)*550; }
    function y(v) { return 175 - (Number(v)-y0)/(y1-y0)*140; }
    var lines = [['warning_lower','#d9a300'],['warning_upper','#d9a300'],['shelf_lower','#d34b45'],['shelf_upper','#d34b45']]
      .filter(function (pair) { return lim[pair[0]] !== '' && lim[pair[0]] != null; })
      .map(function (pair) { return '<line x1="45" x2="595" y1="'+y(lim[pair[0]])+'" y2="'+y(lim[pair[0]])+'" stroke="'+pair[1]+'" stroke-dasharray="5 4"/>'; }).join('');
    return '<svg class="kmx-chart" viewBox="0 0 640 210" role="img" aria-label="'+esc(curve.metric)+'稳定性趋势">' +
      '<line x1="45" y1="175" x2="595" y2="175" stroke="#8c939c"/>' +
      '<line x1="45" y1="35" x2="45" y2="175" stroke="#8c939c"/>' + lines +
      '<polyline fill="none" stroke="#316b9c" stroke-width="2" points="' + points.map(function (p) { return x(p.month)+','+y(p.value); }).join(' ') + '"/>' +
      points.map(function (p) { return '<circle cx="'+x(p.month)+'" cy="'+y(p.value)+'" r="4" fill="'+(p.level==='shelf'?'#d34b45':(p.level==='warn'?'#d9a300':'#316b9c'))+'"><title>'+esc(p.month)+' 月 · '+esc(p.value)+' '+esc(p.unit)+'</title></circle>'; }).join('') +
      '<text x="45" y="197" font-size="12">'+x0+' 月</text><text x="550" y="197" font-size="12">'+Math.max.apply(null,xs)+' 月</text>' +
      '<text x="2" y="37" font-size="12">'+esc(y1)+'</text><text x="2" y="175" font-size="12">'+esc(y0)+'</text></svg>';
  }
  function stabilitySection(code, canEdit, rows) {
    var d = data('stb',code), s = d.stability || {limits:[],curves:[],points:[]};
    var limits = (s.limits || []).map(function (item,index) {
      return '<tr><td>'+esc(item.metric)+'</td><td>'+esc(item.unit)+'</td><td>'+esc(item.warning_lower || '—')+' ~ '+esc(item.warning_upper || '—')+'</td>'+
        '<td>'+esc(item.shelf_lower || '—')+' ~ '+esc(item.shelf_upper || '—')+'</td><td>'+esc(item.basis)+'</td>'+
        '<td>'+(canEdit?'<button type="button" class="kmx-link" data-edit-limit="'+index+'">编辑</button>':'')+'</td></tr>';
    }).join('');
    var curves = s.curves || [];
    if (d.curveIndex >= curves.length) d.curveIndex = 0;
    var selected = curves[d.curveIndex];
    var options = curves.map(function (curve,i) {
      return '<option value="'+i+'"'+(i===d.curveIndex?' selected':'')+'>'+esc(curve.condition_key)+' · '+esc(curve.batch)+' · '+esc(curve.metric)+' · '+levelText(curve.level)+'</option>';
    }).join('');
    var points = (s.points || []).map(function (p) {
      var curve = curves.filter(function (c) { return c.condition_key===p.condition_key && c.batch===p.batch && c.metric===p.metric; })[0];
      var found = curve && curve.points.filter(function (x) { return x.month===p.month; })[0];
      return '<tr><td>'+esc(p.condition_key)+'</td><td>'+esc(p.batch)+'</td><td>'+esc(p.metric)+'</td><td>'+esc(p.month)+'</td>'+
        '<td>'+esc(p.value)+'</td><td>'+esc(p.unit)+'</td><td>'+esc(p.standard_lower)+'</td><td>'+esc(p.standard_upper)+'</td>'+
        '<td>'+levelText(found && found.level)+'</td></tr>';
    }).join('');
    var analysis = selected && selected.analysis;
    return '<div class="kmx-panel"><h4>关键质量指标与限度</h4>'+
      '<div class="tw"><table><thead><tr><th>指标</th><th>单位</th><th>警戒线 下~上</th><th>货架期限度 下~上</th><th>依据</th><th></th></tr></thead><tbody>'+(limits||'<tr><td colspan="6">暂无指标</td></tr>')+'</tbody></table></div>'+
      (canEdit?'<button type="button" class="btn gh" id="kmxAddLimit">＋ 维护指标</button>':'')+
      '<h4>稳定性检测数据与趋势</h4>'+
      (canEdit?'<button type="button" class="btn gh" id="kmxAddPoint">＋ 录入检测点</button> '+
        '<label class="kmx-upload">导入原系统八列 Excel<input id="kmxImport" type="file" accept=".xlsx" hidden></label>':'')+
      (curves.length?'<label>条件 / 批号 / 指标 <select id="kmxCurve">'+options+'</select></label>'+chart(selected)+
        '<div class="sm">判定：'+levelText(selected.level)+'；警戒线含等号，货架期限度超出才算超限。</div>'+
        '<div class="sm">异常：'+esc(analysis && analysis.anomaly || '未记录')+'；原因：'+esc(analysis && analysis.cause || '未记录')+
        '；处置：'+esc(analysis && analysis.action || '未记录')+
        (analysis?'；记录人：'+esc(analysis.updated_by)+'；更新时间：'+esc(analysis.updated_at):'')+'</div>'+
        (canEdit?'<button type="button" class="btn gh" id="kmxAnalysis">记录异常、原因与处置</button>':''):
        '<div class="sm muted">尚无检测数据。无需审批即可录入。</div>')+
      '<div class="tw"><table><thead><tr><th>条件</th><th>批号</th><th>指标</th><th>月</th><th>数值</th><th>单位</th><th>标准下限</th><th>标准上限</th><th>判定</th></tr></thead><tbody>'+
      (points||'<tr><td colspan="9">暂无数据</td></tr>')+'</tbody></table></div></div>';
  }
  function section(module, code, canEdit, rows) {
    var d = data(module,code);
    var html = '<div class="kmx-panel"><h4>专项公共附件</h4>' + fileBox(code,module,'','',d.files,canEdit) + '</div>';
    if (d.error) html += '<div class="hint">专项扩展读取失败：'+esc(d.error)+'</div>';
    if (module==='frm') html += formulaSection(code,canEdit);
    if (module==='stb') html += stabilitySection(code,canEdit,rows);
    if (module==='fda') html += fdaSection(code,canEdit);
    if (['frm','dos','dev','fda'].indexOf(module)>=0) html += templateBox(module,code,canEdit);
    return html;
  }

  function bindTemplate(ctx) {
    var d = data(ctx.module,ctx.code);
    var market = document.getElementById('kmxMarket');
    if (market) market.onchange = function () {
      d.market = market.value;
      request('/api/km/templates/batches?' + params({code:ctx.code,module:'dos',market:d.market}))
        .then(function (result) { d.batches=result.batches; ctx.paint(); })
        .catch(function (error) { notify(error.message); });
    };
    var generate = document.getElementById('kmxGenerate');
    if (generate) generate.onclick = function () {
      var form = ctx.module==='frm' ? (d.formula && d.formula.form_type || '') : '';
      if (ctx.module==='frm' && !form) { notify('请先选择并保存制剂类型'); return; }
      var args = {module:ctx.module,code:ctx.code,market:ctx.module==='dos'?d.market:'',form:form};
      request('/api/km/templates/preview?' + params(args)).then(function (preview) {
        if (!window.confirm('将按原系统模板替换当前范围的 '+preview.existing+' 条记录，生成 '+preview.new+' 条。继续？')) return null;
        return request('/api/km/templates/generate',{method:'POST',body:JSON.stringify(Object.assign({},args,{etag:preview.etag}))});
      }).then(function (result) {
        if (!result) return;
        notify('已生成 '+result.new+' 条标准清单，批次 '+result.batchId);
        return ctx.refresh();
      }).catch(function (error) { notify(error.message); });
    };
    Array.prototype.forEach.call(document.querySelectorAll('[data-restore]'),function (button) {
      button.onclick = function () {
        if (!window.confirm('恢复批次 '+button.dataset.restore+' 替换前的旧清单？')) return;
        request('/api/km/templates/restore/'+button.dataset.restore,{method:'POST',body:JSON.stringify({code:ctx.code})})
          .then(function () { notify('旧清单已恢复'); return ctx.refresh(); })
          .catch(function (error) { notify(error.message); });
      };
    });
  }
  function bindFormula(ctx) {
    var p = data('frm',ctx.code).formula;
    if (!p) return;
    Array.prototype.forEach.call(document.querySelectorAll('[data-formula]'),function (el) {
      el.oninput = function () { p[el.dataset.formula]=el.value; };
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-formulation]'),function (el) {
      el.oninput = function () { p.formulation[el.dataset.formulation]=el.value; };
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-step]'),function (el) {
      el.oninput = function () { p.steps[Number(el.dataset.step)][el.dataset.stepField]=el.value; };
    });
    var form=document.getElementById('kmxFormType');
    if (form) form.onchange=function () { p.form_type=form.value; };
    var issues=document.getElementById('kmxIssues');
    if (issues) issues.oninput=function () { p.issues=issues.value.split('\n').map(function (x) { return x.trim(); }).filter(Boolean); };
    var add=document.getElementById('kmxAddStep');
    if (add) add.onclick=function () { p.steps.push({equation:'',mechanism:'',process:'',control_method:'',risk:''}); ctx.paint(); };
    Array.prototype.forEach.call(document.querySelectorAll('[data-step-remove]'),function (button) {
      button.onclick=function () { p.steps.splice(Number(button.dataset.stepRemove),1); ctx.paint(); };
    });
    var save=document.getElementById('kmxSaveFormula');
    if (save) save.onclick=function () {
      request('/api/km-extra/formula',{method:'PUT',body:JSON.stringify({code:ctx.code,values:p})})
        .then(function () { notify('处方档案已保存'); return ctx.refresh(); })
        .catch(function (error) { notify(error.message); });
    };
  }
  function bindFda(ctx) {
    var p=data('fda',ctx.code).fda;
    if (!p) return;
    Array.prototype.forEach.call(document.querySelectorAll('[data-fda]'),function (el) {
      el.oninput=el.onchange=function () {
        p[el.dataset.fda]=el.value;
        if (el.type==='date') el.classList.toggle('km-date-empty',!el.value);
      };
    });
    var save=document.getElementById('kmxSaveFda');
    if (save) save.onclick=function () {
      request('/api/km-extra/fda',{method:'PUT',body:JSON.stringify({code:ctx.code,values:p})})
        .then(function () { notify('检查信息已保存'); return ctx.refresh(); })
        .catch(function (error) { notify(error.message); });
    };
  }
  function modalForm(title, body, save) {
    window.modal(title,body+'<div class="kmbar"><button class="btn" id="kmxModalSave">保存</button></div>',true);
    document.getElementById('kmxModalSave').onclick=save;
  }
  function closeModal() {
    if (window.closeModal) window.closeModal();
    else { var mask=document.getElementById('mask'); if (mask) mask.classList.remove('on'); }
  }
  function bindStability(ctx) {
    var d=data('stb',ctx.code), s=d.stability;
    if (!s) return;
    function limitModal(item) {
      var h='<div class="kmx-grid">'+LIMIT_FIELDS.map(function (pair) {
        return input(pair[0],pair[1],item[pair[0]] || '','data-limit="'+pair[0]+'"',pair[0]==='basis');
      }).join('')+'</div>';
      modalForm('关键质量指标',h,function () {
        var values={};
        Array.prototype.forEach.call(document.querySelectorAll('#modal [data-limit]'),function (el) { values[el.dataset.limit]=el.value; });
        request('/api/km-extra/stability/limit',{method:'PUT',body:JSON.stringify({code:ctx.code,values:values})})
          .then(function () { closeModal(); notify('指标限度已保存'); return ctx.refresh(); })
          .catch(function (error) { notify(error.message); });
      });
    }
    var addLimit=document.getElementById('kmxAddLimit');
    if (addLimit) addLimit.onclick=function () { limitModal({}); };
    Array.prototype.forEach.call(document.querySelectorAll('[data-edit-limit]'),function (button) {
      button.onclick=function () { limitModal(s.limits[Number(button.dataset.editLimit)]); };
    });
    var addPoint=document.getElementById('kmxAddPoint');
    if (addPoint) addPoint.onclick=function () {
      var rows=ctx.rows || [];
      var condition='<label class="kmx-field"><span>试验条件</span><select id="kmxCondition">'+rows.map(function (r) {
        return '<option value="'+esc(r.rowKey)+'">'+esc(r.type)+' / '+esc(r.spec)+'</option>';
      }).join('')+'</select></label>';
      var fields=POINT_FIELDS.map(function (pair) {
        return input(pair[0],pair[1],'','data-point="'+pair[0]+'"');
      }).join('');
      modalForm('稳定性检测点','<div class="kmx-grid">'+condition+fields+'</div>',function () {
        var values={condition_key:document.getElementById('kmxCondition').value};
        Array.prototype.forEach.call(document.querySelectorAll('#modal [data-point]'),function (el) { values[el.dataset.point]=el.value; });
        request('/api/km-extra/stability/points',{method:'POST',body:JSON.stringify({code:ctx.code,items:[values]})})
          .then(function () { closeModal(); notify('检测点已保存'); return ctx.refresh(); })
          .catch(function (error) { notify(error.message); });
      });
    };
    var curve=document.getElementById('kmxCurve');
    if (curve) curve.onchange=function () { d.curveIndex=Number(curve.value); ctx.paint(); };
    var analysis=document.getElementById('kmxAnalysis');
    if (analysis) analysis.onclick=function () {
      var selected=s.curves[d.curveIndex], prev=selected.analysis || {};
      var h='<div class="kmx-grid">'+[['anomaly','异常现象'],['cause','可能原因'],['action','已做或拟做处置']]
        .map(function (pair) { return input(pair[0],pair[1],prev[pair[0]],'data-analysis="'+pair[0]+'"',true); }).join('')+'</div>';
      modalForm('趋势异常与原因分析',h,function () {
        var values={condition_key:selected.condition_key,batch:selected.batch,metric:selected.metric};
        Array.prototype.forEach.call(document.querySelectorAll('#modal [data-analysis]'),function (el) { values[el.dataset.analysis]=el.value; });
        request('/api/km-extra/stability/analysis',{method:'PUT',body:JSON.stringify({code:ctx.code,values:values})})
          .then(function () { closeModal(); notify('趋势分析已保存'); return ctx.refresh(); })
          .catch(function (error) { notify(error.message); });
      });
    };
    var importInput=document.getElementById('kmxImport');
    if (importInput) importInput.onchange=function () {
      var file=importInput.files && importInput.files[0];
      if (!file) return;
      var reader=new FileReader();
      reader.onload=function () {
        var body={code:ctx.code,content:String(reader.result).split(',')[1]};
        request('/api/km-extra/stability/import-preview',{method:'POST',body:JSON.stringify(body)})
          .then(function (result) {
            if (!window.confirm('预检通过：新增 '+result.created+' 点，更新 '+result.updated+' 点。确认导入？')) return null;
            return request('/api/km-extra/stability/import',{method:'POST',body:JSON.stringify(body)});
          }).then(function (result) { if (result) { notify('稳定性数据已导入'); return ctx.refresh(); } })
          .catch(function (error) { notify(error.message); });
        importInput.value='';
      };
      reader.readAsDataURL(file);
    };
  }
  function bind(ctx) {
    var root=document.getElementById('kmLedger');
    if (root) bindFiles(root,ctx.canEdit);
    if (['frm','dos','dev','fda'].indexOf(ctx.module)>=0) bindTemplate(ctx);
    if (ctx.module==='frm') bindFormula(ctx);
    if (ctx.module==='fda') bindFda(ctx);
    if (ctx.module==='stb') bindStability(ctx);
  }

  var style=document.createElement('style');
  style.textContent='.kmx-panel{border-top:1px solid #dce3e8;padding:16px 0;margin-top:14px}.kmx-panel h4{margin:8px 0 12px;font-size:15px}.kmx-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px}.kmx-field{display:flex;flex-direction:column;gap:4px;margin:7px 0;font-size:13px}.kmx-field input,.kmx-field textarea,.kmx-field select{padding:7px;border:1px solid #cbd5df;border-radius:4px;max-width:100%;font:inherit}.kmx-att,.kmx-att-pending{padding:8px;border:1px dashed #cbd5df;border-radius:5px;margin:8px 0}.kmx-file{padding:4px 0;overflow-wrap:anywhere}.kmx-upload{display:inline-block;padding:5px 9px;border:1px solid #91a8bb;border-radius:4px;cursor:pointer;margin:6px 0}.kmx-link{border:0;background:none;color:#296d9e;text-decoration:underline;cursor:pointer;padding:0;font:inherit}.kmx-step{border:1px solid #dce3e8;border-radius:5px;padding:10px;margin:10px 0}.kmx-chart{display:block;width:100%;max-width:650px;margin:12px 0}';
  document.head.appendChild(style);
  window.__KM_EXTRA__={load:load,section:section,bind:bind,rowSection:rowSection,bindRow:bindRow,
    resetPendingRowFiles:resetPendingRowFiles,pendingRowFiles:pendingRowFiles,
    uploadPendingRowFiles:uploadPendingRowFiles};
})();
