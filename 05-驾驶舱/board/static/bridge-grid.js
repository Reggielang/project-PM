/* 驾驶舱桥接层 · 底单详情页（类 Excel 网格）
 *
 * 数据中心那张「底单载入情况」表，每一行的底单名点进去就是这张底单的全量网格：
 * 可写的格子直接改，改完点「保存」一次性写库。
 *
 * 五条边界，都是故意的：
 * 1. **改了不自动存**。逐格自动提交等于没有「我还没想好」这个状态——删掉一个字
 *    就立刻落库，也没有反悔的地方。改动先攒着，标黄，点保存才写。
 * 2. **哪些列能改由服务端说了算**（__BRIDGE__.editableFields，就是后端的 EDITABLE_FIELDS）。
 * 3. **值的格式也由服务端说了算**（__BRIDGE__.fieldRules，就是后端的 FIELD_RULES）。
 *    前端照着同一份表当场标错，不另写一套——两套规则迟早对不上，那时候页面说
 *    「可以」、保存说「不行」，人只能一个个格子试。
 * 4. **行的身份靠 __rk，不靠下标**。sortDepts 会原地 sort D.depts，多选筛选会换掉
 *    行集合，按下标去 ROW_KEYS 里取，改的就是另一行了。
 * 5. **保存后整份数据重新拉一遍**。改一笔月度投入会连带项目年度支出、成本页 KPI、
 *    年度目标达成汇总；只更新改过的那一格，别的页面就停在改动之前。
 */
(function (PMB) {
  'use strict';
  if (!PMB) return;

  var B = PMB.B || {};
  var BOOT = PMB.BOOT || {};
  var FLAGS = PMB.FLAGS || {};
  var ROW_KEYS = PMB.ROW_KEYS || {};
  var ROW_VERSIONS = PMB.ROW_VERSIONS || {};
  var EDITABLE = B.editableFields || {};
  var DELETABLE = B.deletableDatasets || [];
  var CASCADE_DELETE = B.cascadeDeleteDatasets || [];
  /* 哪些底单有「按角色锁掉的列」，以及给人看的原因。能改的人拿到的是空对象。
     判断留在服务端（ROLE_LOCKED_FIELDS），这里只负责把话显示出来。 */
  var LOCK_NOTE = B.roleLockedNote || {};
  var CREATE_FIELDS = B.createFields || {};
  var REQUIRED_FIELDS = B.requiredFields || {};
  var RULES = B.fieldRules || {};

  var PAGE_SIZE = 50;
  var G = { sheet: '', page: 1, q: '', sort: '', desc: false, site: '', progress: '' };

  /* 攒着还没保存的改动：'dataset\u0000rowKey' → { dataset, rowKey, patch, before, cols } */
  var pending = {};
  /* 填得不对的格子：'dataset\u0000rowKey\u0000field' → 理由 */
  var errors = {};
  /* 上一次保存被服务端拒掉的行，画红边 */
  var badRows = {};
  var saving = false;

  function esc(v) { return window.esc ? window.esc(v) : String(v == null ? '' : v); }
  function qid(dataset, rowKey) { return dataset + '\u0000' + rowKey; }
  function cid(dataset, rowKey, field) { return dataset + '\u0000' + rowKey + '\u0000' + field; }
  function count(obj) { return Object.keys(obj).length; }
  function hasStableId(dataset) { return dataset === 'it_projects' || dataset === 'engineering_worklist'; }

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

  function rowOf(dataset, rowKey) {
    var rows = (window.D || {})[dataset] || [];
    for (var i = 0; i < rows.length; i++) {
      if (rows[i] && rows[i].__rk === rowKey) return rows[i];
    }
    return null;
  }

  /* ---------- 2. 值的校验：与服务端 datasets.field_error 同构 ---------- */

  var DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
  var MONTH_RE = /^\d{4}-\d{2}$/;
  var MULTI_SEP = '、';

  /* '数据集.字段' 优先，再退回 '字段'——同名字段在不同底单里值域不一样：
     status 在年度目标是「已完成/滞后…」，在问题闭环是「进行中/已闭环」。 */
  function ruleFor(dataset, field) {
    return RULES[dataset + '.' + field] || RULES[field] || { kind: 'text', max: 500 };
  }

  function realDate(text, withDay) {
    var y = +text.slice(0, 4), m = +text.slice(5, 7), d = withDay ? +text.slice(8, 10) : 1;
    if (m < 1 || m > 12 || d < 1) return false;
    var probe = new Date(y, m - 1, d);
    return probe.getFullYear() === y && probe.getMonth() === m - 1 && probe.getDate() === d;
  }

  function valueError(dataset, field, value) {
    var rule = ruleFor(dataset, field);
    var kind = rule.kind;
    // 空值一律放行：清空一个格子是正常操作（撤销完成日、删掉备注）。
    if (value == null || value === '') return '';

    if (kind === 'enum') {
      if (typeof value !== 'string') return '要从给定的选项里选';
      var allowed = rule.values || [];
      var parts = rule.multi ? value.split(MULTI_SEP) : [value];
      var outside = [];
      for (var p = 0; p < parts.length; p++) {
        var one = parts[p].replace(/^\s+|\s+$/g, '');
        if (one && allowed.indexOf(one) < 0) outside.push(one);
      }
      return outside.length
        ? '「' + outside.join(MULTI_SEP) + '」不在可选范围内（' + allowed.join(MULTI_SEP) + '）'
        : '';
    }

    if (kind === 'num' || kind === 'int') {
      if (typeof value !== 'number' || isNaN(value)) return '要填数字';
      if (kind === 'int' && Math.floor(value) !== value) return '要填整数';
      if ('min' in rule && value < rule.min) return '不能小于 ' + rule.min;
      if ('max' in rule && value > rule.max) return '不能大于 ' + rule.max;
      return '';
    }
    if (kind === 'date' || kind === 'month') {
      if (typeof value !== 'string') return '日期要填文本';
      var withDay = kind === 'date';
      if (!(withDay ? DATE_RE : MONTH_RE).test(value)) {
        return '格式要写成 ' + (withDay ? 'YYYY-MM-DD' : 'YYYY-MM');
      }
      // 格式对不代表日子存在：2026-13-45 匹配得上正则。
      return realDate(value, withDay) ? '' : '不是一个真实存在的日期';
    }
    if (kind === 'list') {
      if (!Array.isArray(value)) return '要填一组人名';
      var total = 0;
      for (var i = 0; i < value.length; i++) {
        if (typeof value[i] !== 'string') return '人名要是文本';
        total += value[i].length;
      }
      return total > 500 ? '整体不能超过 500 字' : '';
    }
    if (typeof value !== 'string') return '要填文本';
    var max = rule.max || 500;
    return value.length > max ? '不能超过 ' + max + ' 字' : '';
  }

  /* ---------- 3. 列定义 ---------- */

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

  /* 引用类字段的下拉：选项是活的（项目号、科室、人名随底单变），
     由看板的 optsFor() 现算。值域固定的那些不在这儿——它们走 ENUM_RULES。 */
  var SPEC = {
    'engineering_worklist.owner': {},
    code: { o: ['CODE'] },
    dept: { o: ['DEPT'] }, respDept: { o: ['DEPT'] },
    owner: { o: ['OWNER'] }, resp: { o: ['OWNER'] }, director: { o: ['OWNER'] }
  };

  /* 选项由**同一行里另一格**决定的列。列定义是整张表一份，按行收窄放不进去，
     所以这里存的是函数：网格里渲染每一格时现算，新增表单里依赖格一变就重算。

     为什么不走 ENUM_RULES：那是服务端写死的静态值域，而年度目标类型是一张活底单，
     写进去就等于每加一个目标类型要改一次代码、发一次版。
     为什么不从本表数据采样：采样只给得出「已经有人填过的」，新登记的目标类型
     永远选不到，而填错一个字这条目标就静默挂不上达成明细。

     依赖格还没填时给全集，填了就收窄——先填项目代码再填大类是自然顺序，
     但反过来填也不该卡住人。 */
  function uniqSorted(list) {
    var seen = {}, out = [];
    list.forEach(function (v) {
      var s = String(v == null ? '' : v).trim();
      if (s && !seen[s]) { seen[s] = 1; out.push(s); }
    });
    return [''].concat(window.zhSort ? window.zhSort(out) : out.sort());
  }

  function achieveOpts(field, big) {
    return uniqSorted(((window.D || {}).achieve || []).filter(function (a) {
      return !big || a.big === big;
    }).map(function (a) { return a[field]; }));
  }

  /* 项目主数据上的那一个值。挂不到项目（新增时还没选代码）就给全集。 */
  function projOpts(code, field, fallback) {
    var p = (typeof window.projOf === 'function' && code) ? window.projOf(code) : null;
    var v = p ? String(p[field] == null ? '' : p[field]).trim() : '';
    return v ? ['', v] : uniqSorted(fallback());
  }

  function subtypeAll() {
    var meta = ((window.D || {}).meta || {}).subtypes || {};
    return (meta['制剂'] || []).concat(meta['原料药'] || []);
  }

  /* 可输入 + 带选项的列：选项只是提示，**仍可手输新值**。

     achieve.goal 必须留这条口子：年度目标底单那一列的选项来自达成汇总，
     达成汇总这一列的选项又来自年度目标底单——两边都做成纯下拉，新的目标类型
     就再也诞生不了。2026-09-24 想加「启动中试」时发现没地方建，就是这个问题。 */
  var SUGGEST = {
    'achieve.goal': function () {
      var D = window.D || {};
      return uniqSorted((D.goals || []).map(function (g) { return g.goal; })
        .concat((D.achieve || []).map(function (a) { return a.goal; }))).filter(Boolean);
    },
    /* KPI分组同理。它原来走 SAMPLED 采样，只给得出「已经有人用过的」三个分组——
       新建一个目标类型时想给它一个新分组，根本打不进去。 */
    'achieve.group': function () {
      return uniqSorted(((window.D || {}).achieve || [])
        .map(function (a) { return a.group; })).filter(Boolean);
    }
  };

  /* 多值列：一格里装多个值、以分隔符拼接存放。实测问题闭环 76 行里，责任人 42 行含顿号
     （最多一行 6 个人）、责任部门 32 行含顿号。

     改成多选之前这两列渲染成单选下拉：存量的组合值靠「选项里没有就补进去」勉强显示得出来，
     但只要动一下就只能选中一个人，多人组合当场被打平。

     选项取「参照来源 ∪ 本列在本底单里已经出现过的值」。只取参照来源不够——责任人出现过的
     31 个名字里有 21 个不在人员名册（项目管理部、立项管理部、内江基地、北美事业部的人），
     只给名册的话这些人选不回来。 */
  var MULTI = {
    'projects.owner': { sep: '、', from: 'OWNER' },
    'issues.resp': { sep: '、', from: 'OWNER' },
    'issues.respDept': { sep: '、', from: 'DEPT' }
  };

  function projectOwners(value) {
    var names = String(value == null ? '' : value).split(/[、,，;；]/);
    return names.map(function (v) { return v.trim(); }).filter(function (v, i, all) {
      return v && all.indexOf(v) === i;
    });
  }

  function ownerInput(id, value) {
    var picked = projectOwners(value);
    var options = multiOptions('projects', 'owner', MULTI['projects.owner']);
    picked.forEach(function (name) { if (options.indexOf(name) < 0) options.push(name); });
    var toggle = window.reg(function () {
      var host = document.getElementById(id).parentNode;
      host.classList.toggle('open');
      host.querySelector('.msbtn').setAttribute('aria-expanded', String(host.classList.contains('open')));
    });
    return '<span class="msel project-owner" style="width:100%"><input type="hidden" id="' + esc(id) +
      '" value="' + esc(picked.join('、')) + '">' +
      '<button type="button" class="msbtn" aria-label="选择项目负责人" aria-expanded="false" onclick="fire(\'' +
      toggle + '\')"><span class="owner-label">' + esc(picked.join('、') || '请选择') +
      '</span><i class="msar"></i></button><span class="mpop" style="max-height:220px">' +
      options.map(function (name) {
        var pick = window.reg(function () {
          var input = document.getElementById(id), host = input.parentNode;
          var current = projectOwners(input.value), at = current.indexOf(name);
          if (at >= 0) current.splice(at, 1); else current.push(name);
          input.value = current.join('、');
          host.querySelector('.owner-label').textContent = input.value || '请选择';
        });
        return '<label class="mrow"><input type="checkbox"' + (picked.indexOf(name) >= 0 ? ' checked' : '') +
          ' onchange="fire(\'' + pick + '\')"><span>' + esc(name) + '</span></label>';
      }).join('') + '</span></span>';
  }

  function initProjectOwners() {
    ((window.D || {}).projects || []).forEach(function (p) { p.owner = projectOwners(p.owner).join('、'); });
    var nativeField = window.fieldInput;
    if (nativeField) window.fieldInput = function (id, field, value) {
      if (id === 'ep_owner' || (id === 'gn_owner' && field.multi)) return ownerInput(id, value);
      return nativeField.apply(this, arguments);
    };
    var nativeVisible = window.visProjects;
    if (nativeVisible) window.visProjects = function () {
      var state = window.S || {};
      if (state.role !== '项目负责人' || window.isAll()) return nativeVisible.apply(this, arguments);
      return ((window.D || {}).projects || []).filter(function (p) {
        return state.person && (projectOwners(p.owner).indexOf(state.person) >= 0 ||
          (p.team || []).indexOf(state.person) >= 0);
      });
    };
    // 原弹窗保存时先更新内存再render；在它渲染前按各位负责人重建团队。
    var nativeSave = window.saveProject;
    if (nativeSave) window.saveProject = function (code) {
      var render = window.render;
      function syncTeam() {
        var p = window.projOf(code);
        if (!p) return;
        var names = projectOwners(p.owner);
        ['tech', 'qa', 'pharm'].forEach(function (field) {
          projectOwners(p[field]).forEach(function (name) { if (names.indexOf(name) < 0) names.push(name); });
        });
        p.team = names; p.teamN = names.length;
      }
      window.render = function () { syncTeam(); return render && render.apply(this, arguments); };
      try { return nativeSave.apply(this, arguments); }
      finally { syncTeam(); window.render = render; }
    };
    document.addEventListener('click', function (event) {
      var target = event && event.target;
      if (target && target.closest && target.closest('.project-owner')) return;
      document.querySelectorAll('.project-owner.open').forEach(function (host) {
        host.classList.remove('open');
        host.querySelector('.msbtn').setAttribute('aria-expanded', 'false');
      });
    });
  }

  /* 哪一格的勾选面板开着。记的是「底单 + 行主键 + 字段」三件套，不是渲染时生成的 id——
     每次 repaint() 都会重画，按 id 记的话面板一改就关。 */
  var GM_OPEN = null;

  function gmSame(a, dataset, rowKey, field) {
    return !!a && a.d === dataset && a.r === rowKey && a.f === field;
  }

  function splitMulti(value, sep) {
    return String(value == null ? '' : value).split(sep)
      .map(function (x) { return x.trim(); }).filter(Boolean);
  }

  function multiOptions(dataset, field, cfg) {
    var used = [];
    ((window.D || {})[dataset] || []).forEach(function (r) {
      used = used.concat(splitMulti(r[field], cfg.sep));
    });
    var ref = (window.optsFor && window.optsFor(cfg.from)) || [];
    return uniqSorted(Array.prototype.slice.call(ref).concat(used)).filter(Boolean);
  }

  var DEPENDENT = {
    'goals.goal': { dep: 'big', opts: function (r) { return achieveOpts('goal', r.big); } },
    'goals.group': { dep: '', opts: function () { return achieveOpts('group', ''); } },
    'goals.big': { dep: 'code', opts: function (r) {
      return projOpts(r.code, 'big', function () { return ['制剂', '原料药']; }); } },
    'goals.sub': { dep: 'code', opts: function (r) {
      return projOpts(r.code, 'sub', subtypeAll); } }
  };

  /* 还没锁值域的低基数字段：选项从数据里采。锁了的走值域，见 colsOf。 */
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
    return out.length ? [''].concat(window.zhSort ? window.zhSort(out) : out.sort()) : null;
  }

  function monthOpts(dataset, field) {
    /* 月份不是随手写的文本：格式错一个字符，这笔钱就挂不到任何月份上，
       成本页和月报都看不见它。给下拉——数据里已有的月份，加上本年度 12 个月
       （新一年的第一笔投入总得有地方填）。 */
    var rows = (window.D || {})[dataset] || [];
    var seen = {};
    rows.forEach(function (row) {
      var v = String((row && row[field]) || '').trim();
      if (MONTH_RE.test(v)) seen[v] = 1;
    });
    var year = String((window.S && window.S.asOf) || '').slice(0, 4) ||
      String(new Date().getFullYear());
    for (var m = 1; m <= 12; m++) seen[year + '-' + (m < 10 ? '0' : '') + m] = 1;
    return [''].concat(Object.keys(seen).sort());
  }

  function colsOf(dataset) {
    var cfg = (window.IMPMAP || {})[typeOf(dataset)];
    if (!cfg) return [];
    var writable = EDITABLE[dataset] || [];
    return Object.keys(cfg.m).filter(function (label) {
      return !hasStableId(dataset) || cfg.m[label] !== 'id';
    }).map(function (label) {
      var k = cfg.m[label];
      var spec = SPEC[dataset + '.' + k] || SPEC[k] || {};
      var rule = ruleFor(dataset, k);
      var col = { k: k, t: label, ro: writable.indexOf(k) < 0, kind: rule.kind, rule: rule };
      var mul = MULTI[dataset + '.' + k];
      if (mul) { col.multi = mul; return col; }
      var suggest = SUGGEST[dataset + '.' + k];
      if (suggest) { col.dl = suggest; return col; }
      var dep = DEPENDENT[dataset + '.' + k];
      if (dep) {
        /* col.o 给的是「依赖格还没填」时的那一份，fieldInput 靠它决定渲染成 select；
           真正的选项在 optionsFor / refreshDeps 里按行现算。 */
        col.dep = dep.dep;
        col.opts = dep.opts;
        col.o = dep.opts({});
        return col;
      }
      if (spec.o) col.o = spec.o;
      if (rule.kind === 'enum') {
        /* 值域锁住了，就照值域给下拉，不再从数据里采样——采样只能给出「已经有人填过的」，
           新值域项（比如风险等级三个值库里全是空的）永远选不到。
           多选的那几列（项目阶段、申报市场、项目来源）存的是顿号分隔的组合，
           下拉给不了任意组合，留文本框，靠校验拆开逐项挡。 */
        if (!rule.multi) col.o = dataset === 'it_projects' && k === 'projectStatus' ? (rule.values || []).slice() : [''].concat(rule.values || []);
      } else if (rule.kind === 'list') col.li = 1;
      else if (rule.kind === 'date') col.ty = 'date';
      else if (dataset === 'it_projects' && rule.kind === 'month') col.ty = 'month';
      else if (rule.kind === 'month' && !col.o) col.o = monthOpts(dataset, k);
      else if (rule.kind === 'num' || rule.kind === 'int') col.ty = 'number';
      if (!col.o && !col.ty && !col.li && rule.kind !== 'enum' && SAMPLED[k] && dataset !== 'engineering_worklist') {
        var opts = sampleOpts(dataset, k);
        if (opts) col.o = opts;
      }
      return col;
    });
  }

  function colOf(dataset, field) {
    var list = colsOf(dataset);
    for (var i = 0; i < list.length; i++) {
      if (list[i].k === field) return list[i];
    }
    return null;
  }

  /* ---------- 4. 单元格 ---------- */

  function show(v, col) {
    if (col.li) return (v || []).join('、');
    return v == null ? '' : String(v);
  }

  function optionsFor(col, val, row) {
    var opts = col.opts ? col.opts(row || {})
      : ((col.o.length === 1 && window.optsFor && window.optsFor(col.o[0]))
        ? window.optsFor(col.o[0]) : col.o.slice());
    var text = String(val == null ? '' : val);
    // 现有值不在选项里也得留着，否则一打开网格就把它改没了。
    if (text && opts.indexOf(text) < 0) opts.push(text);
    return opts.map(function (o) {
      var legacy = col.k === 'currentStage' && (col.rule.values || []).indexOf(o) < 0 && o;
      var label = legacy ? (PMB.itOverview.stageOf(o) + '（历史值：' + o + '）') : o;
      return '<option' + (legacy ? ' value="' + esc(o) + '"' : '') + (text === String(o) ? ' selected' : '') + '>' + esc(label) + '</option>';
    }).join('');
  }

  function canWrite() {
    return !!(window.canEdit && window.canEdit());
  }

  function cellHtml(dataset, row, col) {
    var rk = row.__rk;
    var held = rk ? pending[qid(dataset, rk)] : null;
    // 攒着的改动要画出来：重画（翻页、搜索、改完再回来）之后还得看得见自己改了什么。
    var v = (held && Object.prototype.hasOwnProperty.call(held.patch, col.k))
      ? held.patch[col.k] : row[col.k];
    if (dataset === 'it_projects' && col.k === 'projectStatus') v = v || '正常';

    var sourced = dataset === 'projects' && (col.k === 'yrS' || col.k === 'totS') &&
      B.spendSources && Object.prototype.hasOwnProperty.call(B.spendSources, rk);
    if (sourced) return '<td class="gro" title="由已确认支出及后续月度投入计算">' + esc(show(v, col)) + '</td>';
    if (col.ro || !rk || !canWrite()) {
      return '<td class="gro" title="' + esc(col.ro ? '这一列不可改' : '这一行不可改') + '">' +
        esc(show(v, col)) + '</td>';
    }
    var wrong = errors[cid(dataset, rk, col.k)];
    var dirty = held && Object.prototype.hasOwnProperty.call(held.patch, col.k);
    var cls = wrong ? ' gbad' : (dirty ? ' gdirty' : '');
    var text = show(v, col);
    // 列窄、值长的时候，光标移过去先看得见全文，不用非得点进去。
    var tip = wrong || (text.length > 8 ? text : '');
    var at = ' data-gd="' + esc(dataset) + '" data-grk="' + esc(rk) + '" data-gk="' + esc(col.k) + '"' +
      ' class="' + (wrong ? 'gbad' : (dirty ? 'gdirty' : '')) + '"' +
      (tip ? ' title="' + esc(tip) + '"' : '');
    var body;
    if (col.multi) {
      body = multiCell(dataset, rk, col, v, at);
    } else if (col.o) {
      body = '<select' + at + '>' + optionsFor(col, v, row) + '</select>';
    } else if (isLong(col)) {
      /* 这三类值在一行输入框里根本看不全：多选的组合值（「发补阶段、已获批」）、
         顿号分隔的人员名单、以及 2000 字上限的描述类。换成 textarea——平时一行高，
         点进去撑开三行并换行显示，全文一眼看到底。 */
      body = '<textarea rows="1"' + at + '>' + esc(text) + '</textarea>';
    } else {
      body = '<input' + at + (col.ty ? ' type="' + col.ty + '"' : '') +
        ' value="' + esc(text) + '">';
    }
    if (dataset === 'it_projects' && col.k === 'nextPlan' && PMB.itNextMonth) {
      body += '<small class="muted">次月 ' + esc(PMB.itNextMonth(row.reportYm)) + '</small>';
    }
    return '<td class="ged' + cls + '">' + body +
      (wrong ? '<span class="gwhy">' + esc(wrong) + '</span>' : '') + '</td>';
  }

  /* 勾选面板。选中项按分隔符拼回一个带 data-gk 的隐藏输入，再走 onCellChange——
     网格的改动收集只认这三个 data 属性，不另开一条提交路径。
     复用筛选条那套 .msel/.msbtn/.mpop 样式：同一个界面里两种多选长得不一样，人会以为是两回事。 */
  function multiCell(dataset, rowKey, col, value, at) {
    var sep = col.multi.sep;
    var picked = splitMulti(value, sep);
    var open = gmSame(GM_OPEN, dataset, rowKey, col.k);
    var rows = open ? multiOptions(dataset, col.k, col.multi).map(function (o) {
      var pick = window.reg(function () { gmPick(dataset, rowKey, col, o); });
      return '<label class="mrow"><input type="checkbox"' +
        (picked.indexOf(o) >= 0 ? ' checked' : '') +
        ' onchange="fire(\'' + pick + '\')"><span>' + esc(o) + '</span></label>';
    }).join('') : '';
    var toggle = window.reg(function () {
      GM_OPEN = gmSame(GM_OPEN, dataset, rowKey, col.k) ? null : { d: dataset, r: rowKey, f: col.k };
      repaint();
    });
    return '<span class="msel' + (open ? ' open' : '') + '">' +
      '<input type="hidden"' + at + ' value="' + esc(picked.join(sep)) + '">' +
      '<button type="button" class="msbtn" onclick="fire(\'' + toggle + '\')">' +
      esc(picked.length ? picked.join(sep) : '—') + '<i class="msar"></i></button>' +
      (open ? '<div class="mpop">' + rows + '</div>' : '') + '</span>';
  }

  /* 勾一项 / 取消一项。去重靠 indexOf：同一个名字勾两次也只存一次。 */
  function gmPick(dataset, rowKey, col, option) {
    var row = rowOf(dataset, rowKey) || {};
    var held = pending[qid(dataset, rowKey)];
    var cur = (held && Object.prototype.hasOwnProperty.call(held.patch, col.k))
      ? held.patch[col.k] : row[col.k];
    var picked = splitMulti(cur, col.multi.sep);
    var at = picked.indexOf(option);
    if (at >= 0) picked.splice(at, 1); else picked.push(option);
    onCellChange({
      dataset: { gd: dataset, grk: rowKey, gk: col.k },
      value: picked.join(col.multi.sep),
      classList: { add: function () {}, remove: function () {}, toggle: function () {} }
    });
    repaint();
  }

  /* 固定到视口，避免被 .gwrap 的 overflow 裁掉；重绘后仍锚定原来的格子。 */
  function positionMultiPanel() {
    var host = document.querySelector('#gridBox .msel.open');
    if (!host) return;
    var button = host.querySelector('.msbtn'), panel = host.querySelector('.mpop');
    var rect = button.getBoundingClientRect();
    var width = Math.min(360, Math.max(240, rect.width), window.innerWidth - 16);
    var below = window.innerHeight - rect.bottom - 8, above = rect.top - 8;
    var down = below >= Math.min(300, panel.scrollHeight) || below >= above;
    panel.style.width = width + 'px';
    panel.style.maxHeight = Math.min(300, Math.max(0, down ? below : above)) + 'px';
    panel.style.left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8)) + 'px';
    var height = panel.getBoundingClientRect().height;
    panel.style.top = Math.max(8, down ? rect.bottom + 4 : rect.top - height - 4) + 'px';
    panel.scrollTop = GM_OPEN.scroll || 0;
  }

  function isLong(col) {
    if (col.li) return true;                                   // 人员名单
    if (col.kind === 'enum' && (col.rule || {}).multi) return true;   // 多选组合值
    return col.kind === 'text' && ((col.rule || {}).max || 0) >= 1000;
  }

  /* ---------- 5. 收改动（只攒，不提交） ---------- */

  function coerce(col, raw) {
    if (col.li) {
      // textarea 里敲回车是很自然的动作，换行也当成分隔符，别让「张三\n李四」变成一个人。
      return String(raw || '').split(/[、,，;；\r\n]/).map(function (x) { return x.trim(); })
        .filter(Boolean);
    }
    if (col.ty === 'number') {
      var text = String(raw == null ? '' : raw).trim();
      if (text === '') return null;
      var n = Number(text);
      // 不能退回 null：那样「填了字母」会被当成「清空」静默存下去。
      return isNaN(n) ? text : n;
    }
    var out = String(raw == null ? '' : raw).trim();
    /* 多选的组合值是顿号分隔的一行，textarea 里敲进去的换行要收掉，
       不然「发补阶段、\n已获批」拆出来第二项带个换行，值域怎么都对不上。
       描述类的长文本相反，换行是内容的一部分，留着。 */
    if (col.kind === 'enum') out = out.replace(/[\r\n]+/g, '');
    return out;
  }

  function onCellChange(el) {
    var dataset = el.dataset.gd, rowKey = el.dataset.grk, field = el.dataset.gk;
    var col = colOf(dataset, field);
    var row = rowOf(dataset, rowKey);
    if (!col || !row) return;

    var next = coerce(col, el.value);
    if (dataset === 'it_projects' && field === 'currentStage' && el.value === row[field]) next = row[field];
    var id = qid(dataset, rowKey);
    var errId = cid(dataset, rowKey, field);
    var held = pending[id];
    var origin = (held && Object.prototype.hasOwnProperty.call(held.before, field))
      ? held.before[field] : row[field];
    if (dataset === 'it_projects' && field === 'projectStatus') origin = origin || '正常';

    var same = window.logRaw
      ? window.logRaw(origin, col.li) === window.logRaw(next, col.li)
      : String(origin) === String(next);

    if (same) {
      // 改回原样等于没改：把这一格从待保存里撤下来，别留一条「甲 → 甲」。
      delete errors[errId];
      if (held) {
        delete held.patch[field];
        delete held.before[field];
        delete held.cols[field];
        if (!count(held.patch)) delete pending[id];
      }
      paintCell(el, '');
      refreshBar();
      return;
    }

    var wrong = valueError(dataset, field, next);
    if (wrong) errors[errId] = wrong; else delete errors[errId];

    held = pending[id] || (pending[id] = { dataset: dataset, rowKey: rowKey,
                                           patch: {}, before: {}, cols: {} });
    if (!Object.prototype.hasOwnProperty.call(held.before, field)) held.before[field] = origin;
    held.patch[field] = next;
    held.cols[field] = col;

    paintCell(el, wrong);
    refreshBar();
  }

  function paintCell(el, wrong) {
    if (!el.classList) return;
    el.classList.remove('gok');
    el.classList.toggle('gbad', !!wrong);
    el.classList.toggle('gdirty', !wrong);
    if (el.title !== undefined) el.title = wrong || '';
  }

  function commitFocused() {
    /* 光标还停在格子里的那一下改动，change 事件还没来。保存或重画之前先收掉，
       不然它随着 DOM 一起没了，用户以为改了。 */
    var el = document.activeElement;
    if (el && el.dataset && el.dataset.gk) onCellChange(el);
  }

  function dirtyRows() { return count(pending); }
  function dirtyCells() {
    return Object.keys(pending).reduce(function (sum, id) {
      return sum + count(pending[id].patch);
    }, 0);
  }

  function refreshBar() {
    /* 只换按钮条，不重画整张表——重画会让正在编辑的那一格失去焦点。 */
    var bar = document.getElementById('gsave');
    if (bar) bar.outerHTML = saveBarHtml();
  }

  /* ---------- 6. 保存 / 放弃 ---------- */

  function saveAll() {
    commitFocused();
    if (saving) return;
    if (count(errors)) {
      note('还有 ' + count(errors) + ' 处填得不对（红框），改好才能保存。', true);
      repaint();
      return;
    }
    var ids = Object.keys(pending);
    if (!ids.length) { note('没有要保存的改动。'); return; }

    var changes = ids.map(function (id) {
      var item = pending[id];
      return { dataset: item.dataset, rowKey: item.rowKey, patch: item.patch,
               version: versionOf(item.dataset, item.rowKey) };
    });
    var sent = pending;
    saving = true;
    refreshBar();

    PMB.post('/api/edits', { changes: changes, withPayload: true }).then(function (result) {
      ids.forEach(function (id) { logChange(sent[id]); });
      pending = {};
      errors = {};
      badRows = {};
      saving = false;
      var cells = changes.reduce(function (sum, c) { return sum + count(c.patch); }, 0);
      /* 整份数据重新拉一遍再画：改一笔月度投入会连带项目年度支出、成本页 KPI、
         年度目标达成汇总。只把改过的格子写回内存的话，别的页面停在改动之前。 */
      if (result && result.payload) applyPayload(result.payload);
      else if (window.render) window.render();
      note('已保存 ' + cells + ' 处改动，' + changes.length + ' 行已写入数据库。');
    }).catch(function (error) {
      /* 整批是一个事务，一行出错等于一行都没写。改动原样留在待保存里，
         人可以改完再存一次——清掉的话他刚填的一屏就没了。 */
      saving = false;
      ids.forEach(function (id) { badRows[id] = String((error && error.message) || '保存失败'); });
      note(String((error && error.message) || '保存失败') + ' 改动还留着，可以改完再存。', true);
      repaint();
    });
  }

  function discardAll() {
    commitFocused();
    if (!dirtyRows()) { note('没有未保存的改动。'); return; }
    if (!window.confirm('放弃这 ' + dirtyCells() + ' 处未保存的改动？')) return;
    pending = {};
    errors = {};
    badRows = {};
    repaint();
    note('已放弃未保存的改动。');
  }

  function applyPayload(payload) {
    /* 原地换内容，不换对象本身：window.D、PMB.ROW_KEYS 这些引用散在
       bridge-core / bridge-projects / km.js 里，换掉对象它们就还指着旧的那份。 */
    var D = window.D || {};
    var data = payload.data || {};
    Object.keys(data).forEach(function (name) {
      if (Array.isArray(D[name]) && Array.isArray(data[name])) {
        D[name].length = 0;
        Array.prototype.push.apply(D[name], data[name]);
      } else {
        D[name] = data[name];
      }
    });
    replaceInPlace(ROW_KEYS, payload.rowKeys);
    replaceInPlace(ROW_VERSIONS, payload.rowVersions);
    if (payload.datasetTokens) replaceInPlace(B.datasetTokens || (B.datasetTokens = {}), payload.datasetTokens);
    if (payload.spendSources) B.spendSources = payload.spendSources;
    if (payload.financeAsOf !== undefined) B.financeAsOf = payload.financeAsOf;
    tagRowKeys();
    /* 载入时做过的那几道归一化得重做一遍：新数据是库里的原样，
       负责人还没从项目主数据同步过来，问题分类还没归一，科室还没排序。 */
    ['liveBudgetRate', 'normalizeIssueData', 'syncFromProjects', 'sortDepts'].forEach(function (name) {
      var fn = PMB.init[name];
      if (fn) { try { fn(); } catch (e) { if (window.console) console.warn('[grid] ' + name, e); } }
    });
    if (window.render) window.render();
  }

  function replaceInPlace(target, source) {
    Object.keys(target).forEach(function (k) { delete target[k]; });
    Object.keys(source || {}).forEach(function (k) { target[k] = source[k]; });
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

  function note(message, isError) {
    if (window.toast) window.toast(message);
    if (isError && window.console) console.warn('[grid] ' + message);
  }

  /* ---------- 7. 网格页 ---------- */

  function visibleRows(dataset) {
    var rows = (window.D || {})[dataset] || [];
    if (dataset === 'it_projects') {
      rows = rows.filter(function (row) {
        if (G.site && String(row.site || '').trim() !== G.site) return false;
        if (!G.progress) return true;
        var progress = row.progressPct;
        return typeof progress === 'number' && isFinite(progress) && progress >= 0 && progress <= 100 &&
          (G.progress === '100' ? progress === 100 : progress < 100);
      });
    }
    var q = G.q.trim().toLowerCase();
    if (q) {
      var cols = colsOf(dataset);
      rows = rows.filter(function (row) {
        return cols.some(function (c) {
          return show(row[c.k], c).toLowerCase().indexOf(q) >= 0;
        });
      });
    }
    if (!hasStableId(dataset) || !G.sort) return rows;
    var field = G.sort, rule = ruleFor(dataset, field);
    function value(row) {
      var held = pending[qid(dataset, row.__rk)];
      return held && Object.prototype.hasOwnProperty.call(held.patch, field)
        ? held.patch[field] : row[field];
    }
    // 只排显示副本；原数据、行键和版本始终保持服务端顺序。
    return rows.slice().sort(function (a, b) {
      var left = value(a), right = value(b);
      var emptyLeft = left == null || left === '', emptyRight = right == null || right === '';
      if (emptyLeft || emptyRight) return emptyLeft === emptyRight ? 0 : (emptyLeft ? 1 : -1);
      var result;
      if (rule.kind === 'num' || rule.kind === 'int') result = Number(left) - Number(right);
      else if (field === 'priority') result = rule.values.indexOf(left) - rule.values.indexOf(right);
      else result = String(left).localeCompare(String(right), 'zh-CN', { numeric: true });
      return G.desc ? -result : result;
    });
  }

  function saveBarHtml() {
    var cells = dirtyCells(), rows = dirtyRows(), wrong = count(errors);
    var h = '<div id="gsave" class="gsave' + (cells ? ' on' : '') + '">';
    if (saving) {
      h += '<span class="gstat">正在保存…</span>';
    } else if (wrong) {
      h += '<span class="gstat gerr">✗ ' + wrong + ' 处填得不对，改好才能保存</span>';
    } else if (cells) {
      h += '<span class="gstat">● ' + cells + ' 处改动未保存（' + rows + ' 行）</span>';
    } else {
      h += '<span class="gstat gmuted">改动会先攒着，点保存才写入数据库</span>';
    }
    h += '<span class="gsp"></span>';
    h += '<button class="btn gh"' + (cells && !saving ? ' onclick="fire(\'' +
      window.reg(discardAll) + '\')"' : ' disabled') + '>放弃修改</button> ';
    h += '<button class="btn"' + (cells && !saving && !wrong ? ' onclick="fire(\'' +
      window.reg(saveAll) + '\')"' : ' disabled') + '>保存' + (cells ? '（' + cells + '）' : '') + '</button>';
    return h + '</div>';
  }

  function countText(dataset) {
    var all = ((window.D || {})[dataset] || []).length;
    var shown = visibleRows(dataset).length;
    return '共 ' + shown + ' 行' + (G.q || (dataset === 'it_projects' && (G.site || G.progress)) ? '（筛选自 ' + all + ' 行）' : '') +
      (hasStableId(dataset) ? '' : '　可改 ' + (EDITABLE[dataset] || []).length + ' 列');
  }

  function gridHtml(dataset) {
    var cols = colsOf(dataset).filter(function (c) { return !hasStableId(dataset) || c.k !== 'sourceNo'; });
    if (!cols.length) return '<div class="empty">这张底单还没有列定义，无法在页面上编辑。</div>';

    var h = '<div id="gridBox"' + (dataset === 'it_projects' ? ' class="it-grid"' : dataset === 'engineering_worklist' ? ' class="engineering-grid"' : '') + '>';
    h += '<div class="gbar">' +
      '<button class="btn gh" onclick="fire(\'' + window.reg(closeSheet) + '\')">← 底单列表</button>' +
      '<input id="gq" placeholder="搜索本表…" value="' + esc(G.q) + '">' +
      (dataset === 'it_projects'
        ? '<label class="gfilter">所属基地 <select id="gsite" aria-label="所属基地筛选">' +
          ['', '成都', '内江'].map(function (site) {
            return '<option value="' + site + '"' + (G.site === site ? ' selected' : '') + '>' + (site || '全部') + '</option>';
          }).join('') + '</select></label><label class="gfilter">整体进度 <select id="gprogress" aria-label="整体进度筛选">' +
          [['', '全部'], ['lt100', '&lt;100%'], ['100', '100%']].map(function (option) {
            return '<option value="' + option[0] + '"' + (G.progress === option[0] ? ' selected' : '') + '>' + option[1] + '</option>';
          }).join('') + '</select></label>'
        : '') +
      '<span class="sm muted" id="gcount">' + countText(dataset) + '</span>' +
      '<span class="gsp"></span>' +
      (canCreate(dataset)
        ? '<button class="btn gh" onclick="fire(\'' + window.reg(function () { addRow(dataset); }) +
          '\')">+ 新增' + (dataset === 'projects' ? '项目' : '一行') + '</button> '
        : '') +
      (canImport(dataset)
        ? '<button class="btn gh" onclick="fire(\'' + window.reg(function () { importSheet(dataset); }) +
          '\')">⬆ 导入 CSV</button> '
        : '') +
      (FLAGS.edit
        ? '<button class="btn gh" onclick="fire(\'' + window.reg(function () { exportSheet(dataset); }) +
          '\')">⬇ 导出 Excel</button>'
        : '') +
      '</div>';

    if (canWrite()) h += saveBarHtml();
    else h += '<div class="hint">当前角色只读。编辑需要「填报任务 / 问题」权限。</div>';

    /* 表格单独包一层：搜索、翻页只换这里面的内容，上面那条工具栏（搜索框自己就在
       里面）原地不动。整块重建的话，中文输入法打到一半的拼音会跟着旧的 input 一起
       消失——候选还没上屏，DOM 就没了，表现是「这个框打不了中文」。 */
    h += '<div id="gridBody">' + bodyHtml(dataset) + '</div>';
    if (dataset === 'engineering_worklist') {
      h += '<div class="hint">改动需保存后生效。旧内容可从每行的“修改历史”查看。</div>';
      return h + '</div>';
    }
    if (dataset === 'it_projects') {
      h += '<div class="hint">改动需保存后生效。旧月份和旧内容可从每行的“修改历史”查看。</div>';
      return h + '</div>';
    }
    h += '<div class="hint">灰底列不可改：主键、系统算出来的（使用率、团队人数、完成度），' +
      '以及由别的底单顶掉的（项目支出来自月度投入）。' +
      /* 不说一句的话，这几列在别人眼里就是莫名其妙变灰了，会去问「是不是坏了」。 */
      (LOCK_NOTE[dataset] ? esc(LOCK_NOTE[dataset]) : '') +
      '保存会写入数据库，并把用到这份数据的其它页面一起刷新。</div>';
    return h + '</div>';
  }

  function bodyHtml(dataset) {
    var cols = colsOf(dataset).filter(function (c) { return !hasStableId(dataset) || c.k !== 'sourceNo'; });
    var rows = visibleRows(dataset);
    var pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    if (G.page > pages) G.page = pages;
    var shown = rows.slice((G.page - 1) * PAGE_SIZE, G.page * PAGE_SIZE);

    var h = '<div class="gwrap"><table class="gtbl"><thead><tr><th class="gidx">#</th>' +
      cols.map(function (c) {
        var label = esc(c.t), order = '';
        if (hasStableId(dataset)) {
          order = G.sort === c.k ? (G.desc ? 'descending' : 'ascending') : 'none';
          var sort = window.reg(function () {
            commitFocused();
            G.desc = G.sort === c.k ? !G.desc : false;
            G.sort = c.k;
            G.page = 1;
            var wrap = document.querySelector('#gridBox .gwrap');
            var left = wrap ? wrap.scrollLeft : 0;
            repaintBody();
            wrap = document.querySelector('#gridBox .gwrap');
            if (wrap) wrap.scrollLeft = left;
            var button = document.querySelector('#gridBody [data-gsort="' + c.k + '"]');
            if (button) button.focus({ preventScroll: true });
          });
          label = '<button type="button" class="gsort" data-gsort="' + esc(c.k) +
            '" onclick="fire(\'' + sort + '\')">' + label + '<span aria-hidden="true">' +
            (order === 'none' ? '↕' : (G.desc ? '▼' : '▲')) + '</span></button>';
        }
        return '<th class="' + (c.ro ? 'gro' : '') + '"' + (order ? ' aria-sort="' + order + '"' : '') +
          ' title="' + esc(c.ro ? '只读列' : hintOf(c)) + '">' + label + '</th>';
      }).join('') +
      (canDelete(dataset) || (dataset === 'projects' && canCreate(dataset)) || hasStableId(dataset) ? '<th class="gidx">操作</th>' : '') +
      '</tr></thead><tbody>';

    if (!shown.length) {
      h += '<tr><td class="gempty" colspan="' + (cols.length + 2) + '">没有匹配的行</td></tr>';
    }
    shown.forEach(function (row, i) {
      var id = qid(dataset, row.__rk);
      var bad = badRows[id];
      var cls = bad ? ' class="gbadrow"' : (pending[id] ? ' class="gdirtyrow"' : '');
      h += '<tr' + cls + (bad ? ' title="' + esc(bad) + '"' : '') + '>' +
        '<td class="gidx">' + ((G.page - 1) * PAGE_SIZE + i + 1) + '</td>' +
        cols.map(function (c) { return cellHtml(dataset, row, c); }).join('') +
        (canDelete(dataset) || (dataset === 'projects' && canCreate(dataset)) || hasStableId(dataset)
          ? '<td class="gidx">' + (row.__rk
            ? (dataset === 'projects' && canCreate(dataset) ? '<button class="btn gh" onclick="fire(\'' +
                window.reg(function () { editProjectRow(row.__rk); }) + '\')">编辑</button> ' : '') +
              (canDelete(dataset) ? '<button class="btn gdel" onclick="fire(\'' +
              window.reg(function () { removeRow(dataset, row.__rk); }) + '\')">删除</button>' : '') +
              (hasStableId(dataset) ? ' <button class="btn gh" onclick="fire(\'' +
                window.reg(function () { if (dataset === 'engineering_worklist') PMB.showEngineeringHistory(row.__rk, 1); else PMB.showITHistory(row.__rk, 1); }) + '\')">修改历史</button>' : '')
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
    return h;
  }

  function hintOf(col) {
    var rule = col.rule || {};
    if (col.kind === 'enum') {
      return (rule.multi ? '多选，顿号分隔。可选：' : '可选：') + (rule.values || []).join(MULTI_SEP);
    }
    if (col.kind === 'date') return '填 YYYY-MM-DD';
    if (col.kind === 'month') return '选月份（YYYY-MM）';
    if (col.kind === 'num' || col.kind === 'int') {
      var range = ('min' in rule ? rule.min : '') + '~' + ('max' in rule ? rule.max : '');
      return '填数字 ' + (range === '~' ? '' : range);
    }
    if (col.kind === 'list') return '多个人名用顿号分隔';
    return '可编辑';
  }

  function pageBtn(label, to, pages) {
    var on = to >= 1 && to <= pages && to !== G.page;
    return '<button class="btn gh"' + (on
      ? ' onclick="fire(\'' + window.reg(function () { G.page = to; repaintBody(); }) + '\')"'
      : ' disabled') + '>' + label + '</button>';
  }

  function canDelete(dataset) {
    /* 两条路：普通底单走 /api/rows（软删一行），projects 走 /api/projects（级联软删，
       连带它名下的进度、目标、节点、问题、风险一起）。后者只给管理员和 PMO——
       「编辑/导出」这一位 41 个人都有，其中 28 个是项目负责人，级联删不能挂在上面。 */
    if (!canWrite() || (B.writableDatasets && B.writableDatasets.indexOf(dataset) < 0)) return false;
    if (CASCADE_DELETE.indexOf(dataset) >= 0) return !!FLAGS.projectAdmin;
    return DELETABLE.indexOf(dataset) >= 0;
  }

  function canCreate(dataset) {
    if (!canWrite()) return false;
    if (B.writableDatasets && B.writableDatasets.indexOf(dataset) < 0) return false;
    if (dataset === 'projects') return !!FLAGS.edit;
    /* 建行时一个字段都不收的底单（成本、批示——它们的数由别的底单算出来）别给新增入口：
       给了只能弹出一张空表单，而服务端那一关报的是「不支持行编辑」，对不上号。 */
    var only = CREATE_FIELDS[dataset];
    return !only || only.length > 0;
  }

  function createCols(dataset) {
    /* 新增表单出哪几列：服务端按注册表算出「建行时接受的列」下发（可写 ∪ 主键 ∪
       建行专用），这里照网格列序过滤——下发的是一个集合，顺序该由底单自己的列序定。
       没下发的底单用网格自己的列。

       不这么做的后果实测过：表单把整张表的列都摆出来，而服务端只收其中一部分，
       填了大半的格子提交时 422，人看不出是哪几格惹的祸。 */
    var only = CREATE_FIELDS[dataset];
    var cols = colsOf(dataset);
    if (!only) return cols;
    var out = cols.filter(function (c) { return only.indexOf(c.k) >= 0; });
    /* 白名单里有、网格列里没有的（projects 的部分字段不在导入映射里）补在后面。 */
    only.forEach(function (k) {
      for (var i = 0; i < out.length; i++) { if (out[i].k === k) return; }
      out.push({ k: k, t: k, kind: 'text', rule: {} });
    });
    return out;
  }

  function repaint() {
    /* 只重画网格，不走全局 render()：整页重建会丢掉滚动位置和搜索框焦点。 */
    commitFocused();
    var box = document.getElementById('gridBox');
    if (!box) { if (window.render) window.render(); return; }
    var wrap = box.querySelector('.gwrap');
    var top = wrap.scrollTop, left = wrap.scrollLeft;
    var panel = box.querySelector('.msel.open .mpop');
    if (GM_OPEN && panel) GM_OPEN.scroll = panel.scrollTop;
    box.outerHTML = gridHtml(G.sheet);
    wrap = document.querySelector('#gridBox .gwrap');
    wrap.scrollTop = top;
    wrap.scrollLeft = left;
    positionMultiPanel();
  }

  function repaintBody() {
    /* 搜索和翻页只换表格，工具栏不动——搜索框必须原地留着，不然中文输入法打到
       一半的拼音会跟着旧 input 一起没掉，表现就是「这个框输不了中文」。 */
    var box = document.getElementById('gridBody');
    if (!box) { repaint(); return; }
    box.innerHTML = bodyHtml(G.sheet);
    var counter = document.getElementById('gcount');
    if (counter) counter.textContent = countText(G.sheet);
  }

  /* ---------- 8. 增删与导出 ---------- */

  function guardDirty(what) {
    commitFocused();
    if (!dirtyRows()) return true;
    return window.confirm('还有 ' + dirtyCells() + ' 处改动没保存，' + what + '会丢掉它们。继续？');
  }

  function guardProjectDraft() {
    commitFocused();
    if (!dirtyRows()) return true;
    note('请先保存或主动放弃网格中未保存的改动，再新增、编辑或删除项目。');
    return false;
  }

  function editProjectRow(code) {
    if (!canCreate('projects') || !guardProjectDraft() || !window.editProject) return;
    var before = Object.assign({}, rowOf('projects', code));
    var version = versionOf('projects', code);
    var nativeModal = window.modal;
    // 复用原表单和支出锁定包装，仅替换底单入口的提交按钮：等待服务端成功再关闭。
    window.modal = function (title, html, wide) {
      var footer = '<button class="btn" id="gEditGo" onclick="fire(\'' +
        window.reg(function () { saveProjectRow(code, version, before); }) + '\')">保存</button> ' +
        '<button class="btn gh" onclick="fire(\'' + window.reg(function () {
          if (window.closeModal) window.closeModal();
        }) + '\')">取消</button>';
      return nativeModal(title, html.replace(/<button[^>]*>保存<\/button>[\s\S]*$/, footer), wide);
    };
    try { window.editProject(code); } finally { window.modal = nativeModal; }
  }

  function saveProjectRow(code, version, before) {
    var button = document.getElementById('gEditGo');
    if (button && button.disabled) return;
    var item = { dataset: 'projects', rowKey: code, patch: {}, before: {}, cols: {} };
    var wrong = [];
    (window.PROJ_FIELDS || []).forEach(function (field) {
      if ((EDITABLE.projects || []).indexOf(field.k) < 0) return;
      var el = document.getElementById('ep_' + field.k);
      if (!el || el.readOnly || el.disabled) return;
      var col = Object.assign({}, colOf('projects', field.k) || {}, field);
      var value = coerce(col, el.value);
      if (window.logRaw(before[field.k], field.li) === window.logRaw(value, field.li)) return;
      var why = valueError('projects', field.k, value);
      if (why) wrong.push(field.t + ' ' + why);
      item.patch[field.k] = value; item.before[field.k] = before[field.k]; item.cols[field.k] = col;
    });
    if (wrong.length) { note('填得不对：' + wrong.join('；'), true); return; }
    if (!Object.keys(item.patch).length) { note('没有修改。'); return; }
    if (button) { button.disabled = true; button.textContent = '保存中…'; }
    PMB.post('/api/edits', { changes: [{ dataset: 'projects', rowKey: code,
      version: version, patch: item.patch }], with_payload: true }).then(function (result) {
      if (result.payload) applyPayload(result.payload);
      logChange(item);
      if (window.closeModal) window.closeModal();
      note('已保存项目 ' + code + '。');
    }).catch(function (error) {
      if (button) { button.disabled = false; button.textContent = '保存'; }
      note('保存失败，填写内容已保留：' + error.message, true);
    });
  }

  /* 从项目详情弹窗里新增时的上下文：见 addInProject()。放在模块作用域而不是往
     submitRow 的参数里塞——提交按钮是 onclick 里注册好的闭包，改签名要连着改三处。 */
  var NEW_CTX = null;

  function addRow(dataset, opts) {
    if (dataset === 'projects' && !guardProjectDraft()) return;
    NEW_CTX = opts || null;
    /* lock：预填并锁死（从项目详情页进来时的项目代码——这一行只能挂在这个项目上）。
       fill：预填但可改（关键节点的序号给个 max+1，填重了服务端会按唯一主键顶回来）。 */
    var lock = (opts && opts.lock) || {};
    var fill = (opts && opts.fill) || {};
    var cols = createCols(dataset);
    /* 联动列的初始选项按已知的上下文算（从项目详情进来时项目代码是锁死的），
       这样弹开的第一眼就是收窄后的，而不是先给全集、选完代码再跳一下。

       只剩一个真选项时把它填回 seed：项目代码 → 大类 → 年度目标 是一条链，
       不往前传的话，第二环收窄得了、第三环还是全集。 */
    var seed = Object.assign({}, lock, fill);
    cols.forEach(function (c) {
      if (!c.opts) return;
      c.o = c.opts(seed);
      if (c.o.length === 2 && seed[c.k] == null) seed[c.k] = c.o[1];
    });
    var required = REQUIRED_FIELDS[dataset] || [];
    var writable = EDITABLE[dataset] || [];
    // 建行时主键可写（服务端 _check_fields 的 creating 分支），之后就锁死了。
    var keys = cols.filter(function (c) { return c.ro && writable.indexOf(c.k) < 0; });
    var lockedDept = (dataset === 'projects' && BOOT.scope === 'dept') ? (BOOT.dept || '') : '';

    var body = '';
    if (dataset === 'projects') {
      body += '<div class="sumbar">新建的项目会立刻出现在所有人的看板上。' +
        '<br><span class="sm">代码一旦建好就不能改——它是这个项目在所有底单里的主键。</span></div>';
    }
    body += '<div class="efm">' + cols.map(function (c) {
      var need = required.indexOf(c.k) >= 0 ? ' <span class="todo">必填</span>' : '';
      /* 科室主任只能建本科室的项目（服务端也这么判），锁死比让他填错再被拒要好。 */
      if (lockedDept && c.k === 'dept') {
        return '<label class="f">' + esc(c.t) + need +
          '<input id="gn_dept" value="' + esc(lockedDept) + '" readonly ' +
          'style="background:#eef2f6;color:#6b7c8f" title="你的权限只能建本科室的项目"></label>';
      }
      if (Object.prototype.hasOwnProperty.call(lock, c.k)) {
        return '<label class="f">' + esc(c.t) + need +
          '<input id="gn_' + c.k + '" value="' + esc(lock[c.k]) + '" readonly ' +
          'style="background:#eef2f6;color:#6b7c8f" title="' +
          esc((opts && opts.lockWhy) || '这一项由上下文决定，不能改') + '"></label>';
      }
      var pre = Object.prototype.hasOwnProperty.call(fill, c.k) ? fill[c.k]
        : (c.opts && seed[c.k] != null ? seed[c.k] : null);
      if (dataset === 'projects' && c.k === 'code') {
        return '<label class="f">' + esc(c.t) + need + '<input id="gn_code" value=""></label>';
      }
      if (c.dl) {
        /* 有选项、但不锁死：下拉给的是提示，打一个全新的名字同样提交得了。 */
        return '<label class="f">' + esc(c.t) + need +
          '<input id="gn_' + c.k + '" list="dl_' + c.k + '" value="' + esc(pre == null ? '' : pre) + '">' +
          '<datalist id="dl_' + c.k + '">' + c.dl().map(function (o) {
            return '<option value="' + esc(o) + '">';
          }).join('') + '</datalist></label>';
      }
      return '<label class="f"' + (c.li ? ' style="grid-column:span 2"' : '') + '>' + esc(c.t) + need +
        (window.fieldInput ? window.fieldInput('gn_' + c.k, c, pre) : '') + '</label>';
    }).join('') + '</div>';
    body += '<div class="hint">' + (dataset === 'projects'
      ? '先填这 6 项即可。预算、人员、规格等其余列，建好之后在这张网格里直接补。'
      /* 不写死「主键列」：这里面既有主键（建成就是另一条记录了），也有建行专用列
         （归属、分类、口径，建成之后不该再改）。一律叫主键列会把后者说错。 */
      : '这几列（' + (keys.map(function (c) { return c.t; }).join('、') || '无') +
        '）只有新增这一次能填，建好之后不可改。') +
      '新增会立即写入数据库。</div>' +
      '<button class="btn" id="gNewGo" onclick="fire(\'' +
      window.reg(function () { submitRow(dataset); }) + '\')">新增</button>' +
      /* 弹窗只有一个 #modal，新增框把项目详情整个盖掉了。填完点新增会自动回去，
         但中途改主意关掉就回不去——得重新找到那个项目再点开。给一条明路。
         数据中心网格里的新增没有 done，也就没有要返回的地方。 */
      ((opts && opts.done) ? ' <button class="btn gh" onclick="fire(\'' +
        window.reg(function () {
          var ctx = NEW_CTX;
          NEW_CTX = null;
          if (ctx && ctx.done) ctx.done(null);
        }) + '\')">← 返回项目详情</button>' : '');
    window.modal((opts && opts.title) || ('新增 · ' + typeOf(dataset)), body, true);
    bindCreateDeps(cols);
  }

  /* 新增表单里的联动：项目代码一选，大类子类跟着收窄；大类一定，年度目标跟着收窄。
     列定义是整张表一份，算不进去，所以挂在表单上按当前填的值现算。 */
  function bindCreateDeps(cols) {
    var dependent = cols.filter(function (c) { return c.opts; });
    if (!dependent.length) return;

    function currentRow() {
      var row = {};
      cols.forEach(function (c) {
        var el = document.getElementById('gn_' + c.k);
        if (el) row[c.k] = el.value;
      });
      return row;
    }

    function refresh() {
      dependent.forEach(function (c) {
        /* 每一列现取一次：同一轮里前面的列刚被填上，后面依赖它的列要看得见
           （项目代码 → 大类 → 年度目标）。 */
        var row = currentRow();
        var el = document.getElementById('gn_' + c.k);
        if (!el || el.tagName !== 'SELECT') return;
        var keep = el.value;
        var list = c.opts(row);
        /* 依赖变了之后旧值可能不在新选项里。只剩一个真选项的（大类子类按项目收窄
           就是这种）直接替人选上；其余清空让人自己挑——留着一个和依赖对不上的值，
           比空着更难发现。 */
        var next = list.indexOf(keep) >= 0 ? keep : (list.length === 2 ? list[1] : '');
        el.innerHTML = list.map(function (o) {
          return '<option' + (String(next) === String(o) ? ' selected' : '') + '>' + esc(o) + '</option>';
        }).join('');
        el.value = next;
      });
    }

    var deps = {};
    dependent.forEach(function (c) { if (c.dep) deps[c.dep] = 1; });
    Object.keys(deps).forEach(function (k) {
      var el = document.getElementById('gn_' + k);
      if (el) el.addEventListener('change', refresh);
    });
    refresh();
  }

  function submitRow(dataset) {
    var ctx = NEW_CTX;
    var payload = {};
    var wrong = [];
    createCols(dataset).forEach(function (c) {
      var el = document.getElementById('gn_' + c.k);
      if (!el) return;
      var v = coerce(c, el.value);
      if (c.li ? !v.length : (v === '' || v == null)) return;
      var why = valueError(dataset, c.k, v);
      if (why) wrong.push(c.t + ' ' + why); else payload[c.k] = v;
    });
    if (wrong.length) { note('填得不对：' + wrong.join('；'), true); return; }
    var missing = (REQUIRED_FIELDS[dataset] || []).filter(function (k) {
      return payload[k] === undefined;
    });
    if (missing.length) {
      var cols = createCols(dataset);
      note('还差：' + missing.map(function (k) {
        for (var i = 0; i < cols.length; i++) { if (cols[i].k === k) return cols[i].t; }
        return k;
      }).join('、'), true);
      return;
    }
    if (!Object.keys(payload).length) { note('一个字段都没填。'); return; }

    if (dataset === 'projects') { submitNewProject(payload); return; }

    PMB.post('/api/rows', { dataset: dataset, payload: payload }).then(function (result) {
      var rowKey = result && result.rowKey;
      if (!rowKey) return;
      if (hasStableId(dataset)) payload.id = rowKey;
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
      /* 从项目详情弹窗进来的：回到那个弹窗，让人当场看见新加的这一行。
         不能走 repaint()——弹窗里没有 #gridBox，它会退回全局 render() 把整页重画，
         连刚才那个项目详情一起关掉，人得从头再点一遍才能确认加成功没有。 */
      if (ctx && ctx.done) { NEW_CTX = null; ctx.done(rowKey); return; }
      repaint();
    });
  }

  /* ---------- 8b. 项目详情弹窗里的新增 ---------- */

  var IN_PROJECT = { nodes: '关键节点', goals: '年度目标', issues: '问题', deviation: '纠偏记录' };

  function nextSeq(code) {
    /* 关键节点的序号是主键的一半，填重了会被唯一索引顶回来（服务端报的是「新增失败」，
       看不出是重号）。给个 max+1 当默认值，让人不用自己去数。 */
    var max = 0;
    ((window.D || {}).nodes || []).forEach(function (row) {
      if (row && row.code === code && +row.seq > max) max = +row.seq;
    });
    return max + 1;
  }

  function addInProject(dataset, code) {
    var opts = {
      lock: { code: code },
      lockWhy: '在项目 ' + code + ' 的详情里新增，只能挂在这个项目上',
      title: '新增' + IN_PROJECT[dataset] + ' · ' + code,
      done: function () { if (window.projModal) window.projModal(code); }
    };
    if (dataset === 'nodes') opts.fill = { seq: nextSeq(code) };
    addRow(dataset, opts);
  }

  function installAddHere() {
    /* 看板自己的 addHere() 是个返回空串的钩子（单机版没有服务端）。这里换成真按钮。
       用钩子而不是去改 projModal 生成的 HTML：那些区块标题里带括号和数字，
       字符串替换会误伤，项目一换内容就变。 */
    window.addHere = function (dataset, code) {
      if (!IN_PROJECT[dataset] || !code || !canCreate(dataset)) return '';
      return ' <a class="glink" style="font-size:12px;font-weight:400" onclick="fire(\'' +
        window.reg(function () { addInProject(dataset, code); }) + '\')">+ 新增' +
        IN_PROJECT[dataset] + '</a>';
    };
  }

  function submitNewProject(payload) {
    /* 项目走专用接口：它会校验代码格式、判重（409）、确认新项目落在自己的可见范围内，
       还会把月度底单里原本挂不上的孤儿行接上去并重算支出。通用的 /api/rows 这些都不做。 */
    var button = document.getElementById('gNewGo');
    if (button) {
      if (button.disabled) return;
      button.disabled = true;
      button.textContent = '新增中…';
    }
    PMB.post('/api/projects', { payload: payload }).then(function (result) {
      if (window.closeModal) window.closeModal();
      if (window.log) window.log('新增项目', result.code + '：' + (payload.name || ''));
      note('已新增项目 ' + result.code + '，正在刷新…');
      // 新项目会牵动支出归集与全所汇总，整页重载最省事也最不容易漏。
      setTimeout(function () { window.location.reload(); }, 700);
    }).catch(function () {
      var again = document.getElementById('gNewGo');
      if (again) { again.disabled = false; again.textContent = '新增'; }
    });
  }

  function removeRow(dataset, rowKey) {
    if (CASCADE_DELETE.indexOf(dataset) >= 0) { removeProject(rowKey); return; }
    /* 删除不可逆，光问一句「确定吗」没用——人点的是第 23 行的按钮，脑子里想的是
       第 22 行那条。把这一行的内容原样摆出来，让他看着删的是什么再按。 */
    var row = rowOf(dataset, rowKey);
    if (!row) { note('这一行已经不在了，刷新一下页面。', true); return; }
    var filled = colsOf(dataset).filter(function (c) {
      return show(row[c.k], c) !== '';
    });
    var h = '<div class="sumbar">将从「' + esc(typeOf(dataset)) + '」删除这一行</div>';
    h += '<div class="gdelbox">' + (filled.length
      ? filled.map(function (c) {
        return '<div class="gdelrow"><span>' + esc(c.t) + '</span><b>' +
          esc(show(row[c.k], c)) + '</b></div>';
      }).join('')
      : '<div class="gdelrow"><span>这一行没有填任何内容</span></div>') + '</div>';
    h += '<div class="hint" style="border-left:3px solid #d9534f;margin-top:10px">' +
      '删除后它不再出现在任何页面和导出里，<b>页面上恢复不了</b>。</div>';
    h += '<div style="margin-top:12px">' +
      '<button class="btn" id="gDelGo" style="background:#d9534f;border-color:#d9534f" onclick="fire(\'' +
      window.reg(function () { doRemoveRow(dataset, rowKey); }) + '\')">确认删除</button> ' +
      '<button class="btn gh" onclick="fire(\'' +
      window.reg(function () { if (window.closeModal) window.closeModal(); }) + '\')">取消</button>' +
      '</div>';
    window.modal('删除确认 · ' + typeOf(dataset), h, true);
  }

  function removeProject(code) {
    if (!guardProjectDraft()) return;
    /* 项目删除是级联的：连带它名下的进度、目标、节点、问题、风险与关键指标台账。
       确认框里得先摊开这些数字——没有具体数字的确认框等于没有确认框。那套流程
       在 bridge-projects.js 里，这里只借过来用，不再抄一份。 */
    if (!PMB.deleteProjectFlow) {
      note('项目删除没加载出来，刷新一下页面再试。', true);
      return;
    }
    var row = rowOf('projects', code);
    PMB.deleteProjectFlow(code, row && row.name);
  }

  function doRemoveRow(dataset, rowKey) {
    /* 按下就禁掉：请求回来之前按钮还在页面上，手快点第二下就是第二个 DELETE。
       软删幂等，不会多删东西，但第二个多半撞 404，弹一个「删除失败」出来——
       明明删成功了却报错，最没必要。 */
    var button = document.getElementById('gDelGo');
    if (button) {
      if (button.disabled) return;
      button.disabled = true;
      button.textContent = '删除中…';
    }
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
      delete pending[qid(dataset, rowKey)];
      if (window.log) window.log('底单删除行', typeOf(dataset) + ' · ' + rowKey);
      if (window.closeModal) window.closeModal();
      note('已删除。');
      repaint();
    }).catch(function () {
      // 没删成得让人能再按一次，不然弹窗就卡在「删除中…」上。
      var again = document.getElementById('gDelGo');
      if (again) { again.disabled = false; again.textContent = '确认删除'; }
    });
  }

  /* 留着导入入口的两张，语义完全不同，文案必须跟着分开——说错一句，
     人按下去的是「把别人今天填的全抹掉」还是「往里加几行」就分不清了。

     monthly：一个月来一次、几百行，财务系统导出的，手敲不现实。**整表覆盖**。
     issues：月例会决议一次十几条，全是新行。按 项目代码+类别+问题描述 **合并**，
       库里原有的行原样保留（合并逻辑在 bridge-import.js 的 mergeImported）。
     其余各张都能在网格里逐行改，不留整表覆盖的入口——那是「这张表从现在起以这份
     为准」，点错一次就把别人当天的填报全抹了。 */
  var IMPORTABLE = {
    engineering_worklist: {mode: 'merge', tip: '按记录标识合并，文件未提到的 {n} 行原样保留；空值不覆盖已有内容。'},
    it_projects: { mode: 'merge', tip: '按记录标识合并，文件未提到的 {n} 行原样保留。' },
    monthly: { mode: 'merge', tip: '按「项目代码 + 月份」合并；未提到的月份原样保留，同一项目同月重导会更新金额。' },
    issues: { mode: 'merge', tip: '按「项目代码 + 问题类别 + 问题描述」<b>合并</b>：' +
      '对得上的更新，对不上的新增，库里现有的 {n} 行里没被这份文件提到的<b>原样保留</b>。' },
  };

  function canImport(dataset) {
    return !!(IMPORTABLE[dataset] && FLAGS.edit && canWrite() &&
      (!B.writableDatasets || B.writableDatasets.indexOf(dataset) >= 0));
  }

  function importSheet(dataset) {
    var type = typeOf(dataset);
    var current = ((window.D || {})[dataset] || []).length;
    /* 复用看板自己的 doImport()：表头匹配、加密文件识别、老格式（累计数当月投入）
       拦截都在那条路上，另写一份等于把那些教训再踩一遍。它认 #impType / #impText /
       #impFile 三个元素，这里把它们摆进弹窗即可。 */
    var spec = IMPORTABLE[dataset] || {};
    var replacing = spec.mode === 'replace';

    var h = '<div class="sumbar">' + (replacing ? '整表导入「' : '导入「') + esc(type) + '」' +
      '<br><span class="sm">' + String(spec.tip || '').replace('{n}', current) +
      '覆盖前系统自动留一份快照，可回退。</span></div>';
    h += '<div class="hint" style="border-left:3px solid #d9534f">' +
      '别的人这会儿可能正在这张表上改。你打开页面之后如果有人动过它，这次导入会被拒绝，' +
      '刷新看过最新内容再导一次。</div>';
    if (dataset === 'monthly' && B.financeAsOf) {
      h += '<div class="hint">已确认截至 ' + esc(B.financeAsOf) + ' 的支出；请从 ' +
        esc(new Date(Number(B.financeAsOf.slice(0, 4)), Number(B.financeAsOf.slice(5, 7)), 1).toLocaleDateString('sv-SE').slice(0, 7)) + ' 起导入各月的本月投入，同一项目同月重导会更新金额。</div>';
    }
    h += '<input type="hidden" id="impType" value="' + esc(type) + '">';
    h += '<div style="margin:10px 0"><button class="btn gh" onclick="fire(\'' +
      window.reg(function () { window.csvTemplate(type); }) +
      '\')">⬇ 先下载当前全量 CSV</button> ' +
      '<span class="sm muted">用 Excel 改好再选回来</span></div>';
    /* .xlsx 直接收：以前只认 CSV，人得先「另存为 CSV(UTF-8)」，而 Excel 默认另存的是
       本地编码，中文一导就是乱码——这一步是实际发生过的失败点。 */
    h += '<input type="file" id="impFile" accept=".xlsx,.csv,text/csv" style="font-size:12px;margin-bottom:8px">';
    h += '<textarea id="impText" rows="4" placeholder="或直接粘贴 CSV 内容（首行为表头）"></textarea>';
    h += '<div style="margin-top:12px">' +
      '<button class="btn"' + (replacing ? ' style="background:#d9534f;border-color:#d9534f"' : '') +
      ' onclick="fire(\'' + window.reg(function () { runImport(); }) + '\')">' +
      (replacing ? '覆盖导入' : '合并导入') + '</button> ' +
      '<button class="btn gh" onclick="fire(\'' +
      window.reg(function () { if (window.closeModal) window.closeModal(); }) + '\')">取消</button>' +
      '</div>';
    window.modal('导入 · ' + type, h, true);
  }

  function readAsBase64(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onerror = function () { reject(new Error('文件读不出来')); };
      reader.onload = function () {
        var bytes = new Uint8Array(reader.result);
        var text = '';
        /* 分块拼：一次 apply 几十万个参数会爆栈。 */
        for (var i = 0; i < bytes.length; i += 8192) {
          text += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
        }
        resolve(window.btoa(text));
      };
      reader.readAsArrayBuffer(file);
    });
  }

  function runImport() {
    var box = document.getElementById('impText');
    var file = document.getElementById('impFile');
    if (box && !String(box.value || '').trim() && file && file.files && file.files[0]) {
      var picked = file.files[0];
      /* xlsx 是个 zip，浏览器解不了，送去服务端转成 CSV 再走原来那条管线。 */
      if (/\.xlsx$/i.test(picked.name)) {
        readAsBase64(picked)
          .then(function (b64) {
            return PMB.post('/api/import/xlsx', { filename: picked.name, contentB64: b64 });
          })
          .then(function (result) {
            if (!result || !result.csv) { note('这个 Excel 里没读到内容。', true); return; }
            box.value = result.csv;
            note('已读取「' + result.sheet + '」' + result.rows + ' 行，正在核对表头…');
            runImport();
          })
          .catch(function (error) {
            note(error.message || '这个 Excel 读不出来。', true);
          });
        return;
      }
      var reader = new FileReader();
      reader.onload = function () { box.value = reader.result; runImport(); };
      reader.readAsText(picked, 'utf-8');
      return;
    }
    if (!window.doImport) { note('导入功能没加载出来，刷新一下页面。', true); return; }
    window.doImport();
    /* doImport 失败时会用「表头不匹配」之类的弹窗替换掉当前这个——那种情况下
       #impText 已经不在 DOM 里了，不能关，否则把刚弹出来的原因也一起关掉。 */
    setTimeout(function () {
      if (document.getElementById('impText') && window.closeModal) window.closeModal();
    }, 0);
  }

  function exportSheet(dataset) {
    if (!FLAGS.edit) {
      note('导出底单需要「编辑/导出」权限，请找管理员在权限表里勾上。');
      return;
    }
    if (dirtyRows()) {
      note('有 ' + dirtyCells() + ' 处改动还没保存，导出的是保存前的数据。', true);
    }
    var type = typeOf(dataset);
    var rows = visibleRows(dataset);          // 搜索过就导筛选后的，所见即所得
    var csv = window.csvForType(type, rows);
    var stamp = PMB.exportDate();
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

  /* ---------- 9. 接进数据中心 ---------- */

  function openSheet(dataset) {
    if (!guardDirty('切换底单')) return;
    G.sheet = dataset;
    G.page = 1;
    G.q = '';
    G.site = '';
    G.progress = '';
    pending = {};
    errors = {};
    badRows = {};
    if (window.render) window.render();
    window.scrollTo(0, 0);
  }

  function closeSheet() {
    if (!guardDirty('返回列表')) return;
    pending = {};
    errors = {};
    badRows = {};
    G.sheet = '';
    G.site = '';
    G.progress = '';
    if ((window.S.page === 'it' || window.S.page === 'engineering') && (BOOT.allowedPages || []).indexOf('data') >= 0) window.S.page = 'data';
    if (window.render) window.render();
  }

  function patchDataCenter() {
    /* 底单名变成可点的链接。改 tbl 的列定义而不是事后替换 HTML 字符串：
       底单名里带括号、斜杠的话，字符串替换会误伤。 */
    var nativeTbl = window.tbl;
    if (nativeTbl) {
      window.tbl = function (id, cols, rows, options) {
        if (id === 'ds') {
          if (BOOT.configuredRole === '工程部') rows = [];
          if (BOOT.configuredRole === 'IT部') {
            rows = rows.filter(function (row) {
              return ['issues', 'it_projects'].indexOf(datasetOf(row.n)) >= 0;
            });
          }
          if (B.allowedDatasets && B.allowedDatasets.indexOf('it_projects') >= 0) {
            rows = rows.concat([{ n: 'IT工程底单', c: ((window.D || {}).it_projects || []).length }]);
          }
          if (B.allowedDatasets && B.allowedDatasets.indexOf('engineering_worklist') >= 0) {
            rows = rows.concat([{n: '工程部工作清单', c: ((window.D || {}).engineering_worklist || []).length}]);
          }
          /* 「下载模板」整列去掉：模板是给整表导入用的，而导入已经收进各底单的
             详情页了。留着它只会把人往「下载 → 改 → 回导」那条老路上引。 */
          cols = cols.filter(function (col) { return col.k !== 'a'; }).map(function (col) {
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
        return trimDataCenter(html);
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

  function dropSection(html, title) {
    var range = sectionRange(html, title);
    return range ? html.slice(0, range[0]) + html.slice(range[1]) : html;
  }

  function trimDataCenter(html) {
    /* 「数据导入」整块撤掉：九张底单里八张已经能在详情页逐行改，剩下月度累计支出
       那一张的整表导入搬进了它自己的详情页——那里才看得见要覆盖的是哪张表、多少行。
       留着这个通用入口的风险是选错底单类型：2026-09-17 出过一次，月度文件导进了
       项目主数据。服务端的 PUT /api/datasets 照旧在，脚本和回退流程不受影响。

       「数据导出」也撤掉，它那三样东西都有更好的去处：
       - 八个底单按钮走的是 toCSV()，表头是 code / name 这种内部字段名，**导出来回导不了**；
         网格页的导出用中文表头加真 xlsx，还能带搜索筛选，严格更好。
       - 「导出当前视图」在数据中心页导的就是项目主数据的可见行，和网格页重合。
       - 「月度工作报告」和页头右上角那个按钮是**同一个函数** previewReport()，纯重复。 */
    var out = dropSection(html, '数据导入');
    out = dropSection(out, '数据导出');
    // 两个都没了，装它们的两栏容器只剩个空壳，跟着收掉。
    return out.replace(/<div class="grid2">\s*<\/div>/g, '');
  }

  function markMonthlyReport() {
    /* 页头这个按钮点开的就是原来「数据导出」那一节里的「📄 月度工作报告
       （预览 / 导出Word）」——同一个 previewReport()。那一节撤了，名字、图标和
       下面那句说明都挪到这里：「导出月报」看不出点下去是先弹预览再决定导不导。 */
    var button = document.getElementById('btnExp');
    if (!button) return;
    button.textContent = '📄 月度工作报告';
    if (!button.title) {
      button.title = '预览 / 导出 Word：含上月应完成与实际完成、本月完成、' +
        '遗留未完成、下月计划、问题、风险、批示落实';
    }
  }

  function installStyles() {
    var css =
      '.gbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px}' +
      '.gbar .gsp,.gsave .gsp{flex:1}' +
      '.gfilter{display:inline-flex;align-items:center;gap:6px;font-size:12px}.gfilter select{font:inherit;padding:4px 8px;border:1px solid #cfe2f5;border-radius:4px;background:#fff;color:inherit}' +
      '.gbar #gq{padding:4px 8px;font-size:12px;border:1px solid #cfe2f5;border-radius:4px;min-width:180px}' +
      '.gsave{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;' +
      'padding:7px 10px;border:1px solid #eef4fa;border-radius:4px;background:#fbfcfd}' +
      '.gsave.on{border-color:#e8a33d;background:#fffaf0}' +
      '.gsave .gstat{font-size:12px;color:#8a5a00;font-weight:600}' +
      '.gsave .gstat.gmuted{color:#8a99a8;font-weight:400}' +
      '.gsave .gstat.gerr{color:#d9534f}' +
      '.gwrap{overflow:auto;max-height:66vh;border:1px solid #e3eef8;border-radius:4px}' +
      '.gtbl{border-collapse:separate;border-spacing:0;font-size:12px;width:100%}' +
      '.gtbl th{position:sticky;top:0;z-index:2;background:#eaf3fb;color:#1f5c99;font-weight:600;' +
      'padding:6px 8px;text-align:left;white-space:nowrap;border-bottom:1px solid #cfe2f5}' +
      '.gtbl th.gro{color:#8a99a8;background:#f3f6f9}' +
      '.gtbl .gsort{border:0;padding:0;background:none;color:inherit;font:inherit;cursor:pointer;text-align:left}' +
      '.gtbl .gsort span{margin-left:6px;opacity:.65}' +
      '.gtbl .gsort:focus-visible{outline:2px solid #4f91c9;outline-offset:2px}' +
      /* 前两列冻结：行号 + 第一个数据列（项目主数据/进度/年度目标/月度支出都是项目代码）。
         横着拉到第 20 列的时候，不冻住就完全不知道这一行是谁的——截图里就是这样。
         宽度必须写死，sticky 的 left 偏移得算得出来。 */
      '.gtbl th:nth-child(1),.gtbl td:nth-child(1){position:sticky;left:0;z-index:3;' +
      'width:48px;min-width:48px;max-width:48px}' +
      '.gtbl th:nth-child(2),.gtbl td:nth-child(2){position:sticky;left:48px;z-index:3;' +
      'width:132px;min-width:132px;max-width:132px;box-shadow:1px 0 0 #dbe7f3}' +
      '.gtbl th:nth-child(1),.gtbl th:nth-child(2){z-index:5}' +   /* 表头同时横竖都钉住 */
      /* sticky 是透明的，不给底色就能看见别的列从它底下穿过去。
         底色要跟着看板自己的斑马纹和悬停色走，否则冻结的两列会跟其余部分脱节。 */
      '.gtbl tbody td:nth-child(1),.gtbl tbody td:nth-child(2){background:#fff}' +
      '.gtbl tbody tr:nth-child(even) td:nth-child(1),' +
      '.gtbl tbody tr:nth-child(even) td:nth-child(2){background:#fafcfe}' +
      '.gtbl tbody td:nth-child(1).gro,.gtbl tbody td:nth-child(2).gro{background:#fbfcfd}' +
      '.gtbl tbody tr:hover td:nth-child(1),.gtbl tbody tr:hover td:nth-child(2)' +
      '{background:var(--xlblue,#eaf3fb)}' +
      '.gtbl tbody tr.gdirtyrow td:nth-child(1),.gtbl tbody tr.gdirtyrow td:nth-child(2)' +
      '{background:#fffaf0}' +
      '.gtbl tbody tr.gbadrow td:nth-child(1),.gtbl tbody tr.gbadrow td:nth-child(2)' +
      '{background:#fdf3f3}' +
      '.gtbl td{padding:2px 4px;border-bottom:1px solid #f0f5fa;vertical-align:middle}' +
      '.gtbl td.gro{padding:6px 8px;color:#5b6b7a;background:#fbfcfd;white-space:nowrap;' +
      'max-width:280px;overflow:hidden;text-overflow:ellipsis}' +
      '.gtbl td.gidx{padding:6px 8px;color:#9aa8b5;text-align:center;white-space:nowrap}' +
      '.gtbl td.gempty{padding:20px;text-align:center;color:#8a99a8}' +
      '.gtbl td.ged:not(:nth-child(2)){position:relative}' +
      '.gtbl .msel .mpop{position:fixed;min-width:0;max-width:calc(100vw - 16px);box-sizing:border-box}' +
      '.gtbl .msel .mrow{white-space:normal;align-items:flex-start}' +
      '.gtbl .msel .mrow span{overflow-wrap:anywhere}' +
      '.gtbl td.ged input:not([type=checkbox]):not([type=hidden]),.gtbl td.ged select,.gtbl td.ged textarea{width:100%;min-width:90px;' +
      'box-sizing:border-box;border:1px solid transparent;background:transparent;' +
      'padding:4px 6px;font-size:12px;font-family:inherit;border-radius:3px}' +
      '.gtbl td.ged input:not([type=checkbox]):not([type=hidden]):hover,.gtbl td.ged select:hover,.gtbl td.ged textarea:hover' +
      '{border-color:#cfe2f5;background:#fff}' +
      '.gtbl td.ged input:not([type=checkbox]):not([type=hidden]):focus,.gtbl td.ged select:focus,.gtbl td.ged textarea:focus' +
      '{outline:0;border-color:#4f91c9;background:#fff;box-shadow:0 0 0 2px rgba(79,145,201,.15)}' +
      /* 长值的格子：平时压成一行（跟 input 一样高），点进去撑开三行并换行显示全文。
         只变高不变宽——变宽会把右边的列挤走，整张表跟着抖。 */
      '.gtbl td.ged textarea{resize:none;overflow:hidden;line-height:17px;height:26px;' +
      'white-space:pre-wrap;word-break:break-all;display:block}' +
      '.gtbl td.ged textarea:focus{height:76px;overflow:auto;position:relative;z-index:4}' +
      '.gtbl input.gdirty,.gtbl select.gdirty{border-color:#e8a33d!important;background:#fffaf0!important}' +
      '.gtbl input.gbad,.gtbl select.gbad{border-color:#d9534f!important;background:#fdf3f3!important}' +
      '.gtbl td.gbad .gwhy{display:block;font-size:10px;color:#d9534f;padding:1px 6px 2px}' +
      '.gtbl tr.gdirtyrow td.gidx{color:#e8a33d;font-weight:700}' +
      '.gtbl tr.gbadrow td{background:#fdf3f3}' +
      '.gtbl .gdel{padding:2px 10px;font-size:11px;background:#d9534f;border-color:#d9534f;color:#fff}' +
      '.gtbl .gdel:hover{background:#c9302c;border-color:#c9302c}' +
      '.gdelbox{border:1px solid #eef4fa;border-radius:4px;overflow:hidden;margin-top:10px}' +
      '.gdelrow{display:flex;gap:10px;padding:5px 10px;font-size:12px;border-bottom:1px solid #f4f8fc}' +
      '.gdelrow:last-child{border-bottom:0}' +
      '.gdelrow span{flex:0 0 130px;color:#8a99a8}' +
      '.gdelrow b{flex:1;color:#333;font-weight:600;word-break:break-all}' +
      '.gpage{display:flex;gap:6px;align-items:center;padding:8px 2px;font-size:12px;color:#666}' +
      '.glink{color:#1f5c99;cursor:pointer;text-decoration:underline}' +
      '.glink:hover{color:#d9534f}';
    var tag = document.createElement('style');
    tag.textContent = css;
    document.head.appendChild(tag);
  }

  function installEvents() {
    /* 外部点击只收起面板，不重画网格，保留选择与新点击的输入框焦点。 */
    document.addEventListener('click', function (e) {
      if (!GM_OPEN) return;
      var target = e && e.target;
      if (target && target.closest && target.closest('#gridBox .msel')) return;
      GM_OPEN = null;
      var open = document.querySelector('#gridBox .msel.open');
      if (open) open.classList.remove('open');
    }, true);
    window.addEventListener('resize', positionMultiPanel);
    document.addEventListener('scroll', function (e) {
      if (e.target.classList && e.target.classList.contains('mpop')) return;
      positionMultiPanel();
    }, true);
    document.addEventListener('change', function (e) {
      var el = e && e.target;
      if (el && G.sheet === 'it_projects' && (el.id === 'gsite' || el.id === 'gprogress')) {
        commitFocused();
        if (el.id === 'gsite') G.site = el.value;
        else G.progress = el.value;
        G.page = 1;
        repaintBody();
        refreshBar();
        return;
      }
      if (el && el.dataset && el.dataset.gk) onCellChange(el);
    });
    /* 中文输入法在候选阶段也会一路抛 input 事件（e.isComposing = true）。
       那时候去过滤没有意义——用户还没选词，框里是拼音字母；真正要紧的是别在这中间
       动 DOM。搜索框现在不在重绘范围里了，这里再挡一道，同时给 180ms 防抖：
       148 行的表格每敲一下都重排，手感是顿的。 */
    var searchTimer = null;
    document.addEventListener('input', function (e) {
      var el = e && e.target;
      if (!el || el.id !== 'gq') return;
      if (e.isComposing) return;
      var text = el.value;
      if (searchTimer) clearTimeout(searchTimer);
      searchTimer = setTimeout(function () {
        searchTimer = null;
        G.q = text;
        G.page = 1;
        repaintBody();
      }, 180);
    });
    /* 选完词上屏那一下，Chrome 的 compositionend 晚于 input，上面那次被 isComposing
       挡掉了，这里补上——不然打完中文要再敲一个键才会筛选。 */
    document.addEventListener('compositionend', function (e) {
      var el = e && e.target;
      if (!el || el.id !== 'gq') return;
      if (searchTimer) clearTimeout(searchTimer);
      G.q = el.value;
      G.page = 1;
      repaintBody();
    });
    /* 左侧导航点「数据中心」该回到底单列表，而不是停在上次那张网格。
       捕获阶段：boot() 给 .nv 绑的是 onclick，晚于这里。 */
    document.addEventListener('click', function (e) {
      var target = e && e.target;
      var nav = target && target.closest ? target.closest('#nav .nv') : null;
      if (!nav) return;
      commitFocused();
      if (dirtyRows() && !guardDirty('离开这一页')) {
        if (e.stopPropagation) e.stopPropagation();
        if (e.preventDefault) e.preventDefault();
        return;
      }
      pending = {};
      errors = {};
      G.sheet = '';
    }, true);
    /* 关页面 / 刷新前拦一下。显式保存之后这个更要紧：改了一屏没点保存就关掉，
       不拦就是白改。 */
    window.addEventListener('beforeunload', function (e) {
      commitFocused();
      if (!dirtyRows()) return;
      e.preventDefault();
      e.returnValue = '';
    });
  }

  function initGrid() {
    installStyles();
    installEvents();
    patchDataCenter();
    markMonthlyReport();
    installAddHere();
  }

  PMB.projectOwners = projectOwners;
  PMB.init.initProjectOwners = initProjectOwners;
  PMB.init.tagRowKeys = tagRowKeys;
  PMB.init.initGrid = initGrid;
  PMB.applyPayload = applyPayload;
  PMB.grid = {
    html: function (dataset) {
      if (G.sheet !== dataset) { G.site = ''; G.progress = ''; }
      G.sheet = dataset;
      return gridHtml(dataset);
    },
    open: openSheet,
    active: function () { return G.sheet; }
  };
})(window.__PMB__);
