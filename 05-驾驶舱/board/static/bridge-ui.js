/* 驾驶舱桥接层 · 看板的显示层修补。
 *
 * 过期文案、问题描述列换行、支出两列置灰、筛选多选、科室排序、截止月、
 * 年度目标的完成判定、问题闭环的月份归一。
 *
 * 这些改动彼此独立，也几乎不碰桥接层的共享状态——真要再拆，从这里拆最省事。
 *
 * 共享状态与工具都在 bridge-core.js 的 window.__PMB__ 上；本文件只把自己的
 * 启动函数挂回 PMB.init，由 core 按固定顺序调用——顺序是承重的。
 */
(function (PMB) {
  'use strict';

  var B = PMB.B;
  var BOOT = PMB.BOOT;
  var FLAGS = PMB.FLAGS;
  var num = PMB.num;

  /* ---------- 6. 问题台账：描述列换行展示 ---------- */

  var STALE_HINTS = [
    {
      /* V6 是单机版，编辑只落 localStorage，所以原文写「只保存在本机浏览器」。
         现在编辑经桥接层落 board_row_edits，这句话会让人以为白改了——用户就是这么问的。 */
      from: '修改只保存在本机浏览器（覆盖层），不改动底单原文件；导出与日志会体现。',
      to: '修改即时保存到服务器，所有人可见；原始底单保留，误改可再填一次改回来。'
    },
    {
      /* 口径改了：底单存当月投入，年度/累计由服务端加和。 */
      from: '<b>月度累计支出</b>用「月度累计支出底单」，按 项目代码 + 月份 导入，切到对应月份即生效。',
      to: '<b>月度支出</b>每月导一次「本月投入」（项目代码 ｜ 月份 ｜ 本月投入），' +
        '年度支出与项目累计支出由服务端把各月加起来算，导完即生效。'
    },
    {
      from: '导入只影响本机浏览器，不改动原始底单文件。',
      to: '导入会整表覆盖服务器上的底单，所有人可见；覆盖前系统自动留一份快照可回退。'
    },
    {
      /* 编辑年度目标那个「状态」下拉是只写不读的：全站的表格与统计都用
         `实际完成日 + 计划完成日` 推「达成情况」，g.status 在看板脚本里只被这个下拉
         自己读一次（回显选中项），此外只进底单导出。不写明白的话，选了「滞后完成」
         保存、表格里的「达成情况」却纹丝不动，看上去就像没存上——用户就是这么问的。 */
      from: '清空实际完成日即视为未完成。',
      to: '清空实际完成日即视为未完成。表格里的「达成情况」由 计划完成日 + 实际完成日 推出；'
        + '这里的「状态」只写进底单导出，不影响表格与统计。'
    }
  ];

  /* 按钮文字 → 从哪个出口的 html 里摘掉。看板这些按钮既没 id 也没类名，
     onclick 又是 fire('rNNN') 这种每次都变的动态 id，只能按文字摘。 */
  var DROP_BUTTONS = [
    /* 「撤销本项目修改」：它紧挨着「保存」，字面像是撤销刚才那一次改动，实际是
       `delete EDITS.projects[code]` —— 把这个项目**历史上所有**编辑一次清光再整页重载，
       而且没有二次确认。用户认为没必要，摘掉。 */
    '撤销本项目修改',
    /* 「撤销本条修改」：同上，作用域是一条年度目标。在表单系统里「把我对这条记录的
       修改全部退回去」本来就不是一个动作——记录只有当前值，要改回去就再填一次。 */
    '撤销本条修改',
    /* 「恢复内置数据」：单机版用来清空浏览器里的数据重来。服务端版数据在库里、所有人共用，
       这个动作做不到也不该做，按钮早就是空操作了——留着只是个看着吓人的清库开关。
       整颗摘掉。window.resetImport 仍替换成说明框，防止别的入口（控制台、以后新版看板）
       调到看板原版那个真会清数据的实现。 */
    '恢复内置数据'
  ];

  /* 按角色名写死的提示。看板是单机版时 canEdit() 就是「PMO 或项目负责人」的同义词，
     现在判据换成了宜搭权限位——科室主任只要有「填报任务 / 问题」就能编辑，Admin 也能下达批示。
     再按角色名说话就是在误导人去要一个他并不需要的角色。 */
  var TEXT_FIXES = [
    /* 这一条同时覆盖「需 PMO 或项目负责人角色才能编辑」与「双击编辑需 PMO 或项目负责人角色」。 */
    { from: '需 PMO 或项目负责人角色', to: '需「填报任务 / 问题」权限' },
    { from: '只有董事长 / 所长可下达批示。', to: '需「下达批示」权限才能下达批示。' },
    /* 模型早就搬到服务端了，不是「本地 AI」。 */
    { from: '正在调用本地 AI…', to: '正在调用 AI，稍候…' },
    /* 编辑现在落服务器；localStorage 只是个镜像，跟用户说「本地存储已满」毫无意义。 */
    { from: '保存失败：本地存储已满', to: '保存失败，请刷新页面确认这次修改是否已生效' }
  ];

  function fixWording(text) {
    if (typeof text !== 'string') return text;
    TEXT_FIXES.forEach(function (fix) { text = text.split(fix.from).join(fix.to); });
    return text;
  }

  function fixScopeDeadEnd() {
    /* 科室/负责人解析不出来时，看板会让人「在右上角选择科室」——可右上角那个下拉
       已经被换成只读徽章了，照着做根本做不到。只有真的解析不出来时才装这个补丁。 */
    var stuck = (BOOT.scope === 'dept' && !BOOT.dept) || (BOOT.scope === 'own' && !BOOT.person);
    if (!stuck) return;
    var nativeRender = window.render;
    if (!nativeRender) return;
    var need = BOOT.scope === 'dept' ? '所属科室' : '本人身份';
    window.render = function () {
      var result = nativeRender.apply(this, arguments);
      var wrap = document.getElementById('wrap');
      if (wrap && wrap.innerHTML.indexOf('请在右上角选择') >= 0) {
        wrap.innerHTML = '<div class="hint">未能识别你的' + need +
          '，因此没有可见的项目。请联系管理员在宜搭「FZ-权限配置表维护」中确认你的授权，' +
          '科室则取自钉钉通讯录。</div>';
      }
      return result;
    };
  }

  function fixStaleHints() {
    /* 这些文案和按钮在看板里都是拼死的字符串，没有 id 也没有类名可以单独抓，
       所以在页面出口上统一处理：人员、问题、数据中心三页各带一行「截止」小字，
       导入面板在数据中心页，编辑弹窗走 modal()。 */
    ['pgStaff', 'pgIssues', 'pgData'].forEach(function (name) {
      var native = window[name];
      if (!native) return;
      window[name] = function () { return cleanHTML(native.apply(this, arguments)); };
    });
    var nativeModal = window.modal;
    if (nativeModal) {
      window.modal = function (title, html, wide) {
        return nativeModal.call(this, title, cleanHTML(html), wide);
      };
    }
  }

  /* KPI 小卡底下那行小字「截止 2026-08」在人员、问题、数据中心三页各有一处，数据中心那处
     还写成「截止 X（成本）/ 2026-08（进度）」——V6 交付时成本只到 6 月，所以两个口径分开报。
     月份现在只有一个值，左下角已经写了，卡片上再报一遍是噪音，整块删掉。
     甘特图上那句「截止 X」不动：那是红虚线的标注，属于图上的标尺，不是重复报日期。 */
  var ASOF_SUB = /<div class="sub">截止 [0-9]{4}-[0-9]{2}(（成本）[/] ?[0-9]{4}-[0-9]{2}（进度）)?<[/]div>/g;

  /* 成本底单下架：导入下拉是 Object.keys(IMPMAP) 生成的，删掉键就没了；
     但数据中心的底单清单和导出按钮是写死的字符串，只能在出口摘。 */
  var COST_ROW = /<tr[^>]*>(?:(?!<[/]tr>)[\s\S])*?成本底单(?:(?!<[/]tr>)[\s\S])*?<[/]tr>/g;
  var COST_EXPORT = /<button[^>]*expCsv\('cost'\)[^>]*>[^<]*<[/]button>\s*/g;

  function cleanHTML(html) {
    if (typeof html !== 'string') return html;
    html = html.replace(ASOF_SUB, '').replace(COST_ROW, '').replace(COST_EXPORT, '');
    html = fixWording(html);
    STALE_HINTS.forEach(function (hint) { html = html.split(hint.from).join(hint.to); });
    DROP_BUTTONS.forEach(function (label) {
      html = html.replace(new RegExp('<button[^>]*>' + label + '</button>\\s*', 'g'), '');
    });
    return html;
  }

  /* ---------- 7. 支出两列置灰：值由服务端加和得出 ---------- */

  /* 服务端来源标志同时覆盖已确认基数和月度投入，明确0基数也锁定支出。 */
  var SPEND_FIELDS = [
    { id: 'ep_yrS', label: '年度支出' },
    { id: 'ep_totS', label: '项目累计支出' }
  ];

  /* 项目主数据把两个立项合成一个代码，月度底单按财务的成本代码分开记。
     旧页面未下发来源标志时的兼容判断；新页面以服务端标志为准。 */
  var MERGED_CODES = {
    'CR287/CA288': ['CR287', 'CA288'],
    'MT002-2/3': ['MT002-2']
  };

  function hasMonthlyRow(code) {
    if (B.spendSources) return Object.prototype.hasOwnProperty.call(B.spendSources, code);
    var known = ((window.D || {}).projects || []).map(function (p) { return p.code; });
    var codes = [code].concat((MERGED_CODES[code] || []).filter(function (raw) { return known.indexOf(raw) < 0; }));
    var rows = (window.D || {}).monthly || [];
    for (var i = 0; i < rows.length; i++) {
      if (codes.indexOf(rows[i].code) >= 0) return true;
    }
    return false;
  }

  function lockMonthlyFields() {
    var native = window.editProject;
    if (!native) return;
    window.editProject = function (code) {
      var result = native.apply(this, arguments);
      if (!hasMonthlyRow(code)) return result;
      SPEND_FIELDS.forEach(function (field) {
        var input = document.getElementById(field.id);
        if (!input) return;
        input.readOnly = true;
        input.style.cssText += ';background:#eef2f6;color:#6b7c8f;cursor:not-allowed';
        var cutoff = B.spendSources && B.spendSources[code];
        input.title = cutoff ? '已确认截至 ' + cutoff + ' 的支出，加后续月度投入计算' : '由服务端按月度支出底单的各月投入加和得出，在这里改了下次导入会被重算顶掉';
        var label = input.parentNode;
        if (label && label.insertBefore) {
          var note = document.createElement('span');
          note.className = 'sm muted';
          note.style.marginLeft = '6px';
          note.textContent = cutoff ? '已确认截至 ' + cutoff + '，后续按月度投入累计' : '按月度投入加和';
          label.insertBefore(note, input);
        }
      });
      return result;
    };
  }

  function widenIssueDesc() {
    /* 看板给问题描述套了 .el2（定宽 + 省略号），60 多条问题里大半看不全，
       列一多还挤出横向滚动条。改成定宽表格 + 描述列换行。

       整段文字的列（desc / detail）必须给换行规则：漏一个，那一列的 min-content
       就能顶到它的 max-width，把别的列挤没。进度详情列套过一次 .el2（nowrap +
       max-width:560px），问题描述当场被压成一个字宽。 */
    var nativeCols = window.issCols;
    if (!nativeCols) return;
    window.issCols = function (cur) {
      return nativeCols.call(this, cur).map(function (col) {
        if (col.k === 'desc') {
          return Object.assign({}, col, {
            cls: 'iw-desc',
            r: function (r) { return window.esc(r.desc == null ? '' : r.desc); }
          });
        }
        if (col.k === 'respDept' || col.k === 'resp') {
          /* 这两列原本也是 nowrap 省略号，责任人常常是「胡和平、吴明蓉、管静」这种多人串。 */
          return Object.assign({}, col, {
            cls: 'iw-' + col.k,
            r: function (r) { return '<span class="sm">' + window.esc(r[col.k] == null ? '' : r[col.k]) + '</span>'; }
          });
        }
        return Object.assign({}, col, { cls: (col.cls || '') + ' iw-' + col.k });
      });
    };

    var style = document.createElement('style');
    style.textContent = [
      /* 选 tbl() 自己吐的 data-tbl，不另外打标记：这条以前是在包装 tbl() 时用
         html.replace('<div class="tw">', …) 挂类名，后来 tbl() 给 div 加了 data-tbl
         属性，替换就再也匹配不上——不报错、测试也绿，定宽静默失效了两天。 */
      /* min-width 是钉钉那边的解药。固定布局下 desc 吃的是「容器宽 - 其余列合计」，
         钉钉内置浏览器左边多一条侧栏，容器窄一百多像素，desc 当场被压成一个字宽，
         表头文字都挤没了。给表一个下限，窄屏就走 .tw 已有的横向滚动条，
         而不是把某一列压死；宽屏时固定布局会把富余按比例分给各列，desc 照样跟着长。
         下限 1440 = 各列合计（其余 1024 + 描述 416）。 */
      '.tw[data-tbl="iss"] table{table-layout:fixed;min-width:1440px}',
      /* 只给 td 换行。以前把 th 也算进来，表头「问题描述」跟着断成「问题描 / 述」，
         和别的列表头一比就是两个样子——弹窗里列更窄，断得更难看。 */
      'td.iw-desc,td.iw-detail{white-space:normal;word-break:break-word;line-height:1.55}',
      'td.iw-respDept,td.iw-resp{white-space:normal;word-break:break-word}',
      /* 其余列一律收紧，省出来的都给问题描述和进度详情。 */
      'th.iw-prio{width:56px} th.iw-cat{width:72px} th.iw-code{width:72px}',
      'th.iw-respDept{width:116px} th.iw-resp{width:100px}',
      'th.iw-raiseYm{width:72px} th.iw-targetYm{width:76px}',
      'th.iw-prog{width:88px} th.iw-status{width:68px}',
      /* 详情列给个首选宽度，剩下的才留给问题描述那一列。 */
      'th.iw-detail{width:220px}',
      /* 描述列也要显式宽度。只有台账那张是固定布局，下钻弹窗里的表走的是自动布局——
         不给宽度，它的 min-content 被 word-break 拆成一个字，整列当场塌成一竖条。 */
      'th.iw-desc{width:416px;min-width:320px}',
      /* 不给它宽度的话，它会和「问题描述」一起去分剩余空间，把描述挤成一列窄条。
         固定布局下没有显式宽度的列不管排第几都参与瓜分，挪到最后也不解决。 */
      'th.iw-inPerf{width:84px}'
    ].join('\n');
    document.head.appendChild(style);
  }

  /* ---------- 11. 年度目标的「完成」判定 ---------- */

  /* 看板原来判「完成」要求 实际完成日 ≤ 截止月最后一天：

         done(g) = g.fin && new Date(g.fin) <= asOfEnd()

     截止月自第 10 节起钉死在月度累计支出底单的最新月份，而投入底单永远比进度晚报一个月。
     于是本月填的完成日，在上个月的截止口径下一律判成「未完成」——页面上的症状就是
     「保存时提示已保存，再进来还是未完成、日期也不显示」。2026-09-18 实测：HY-2003-A
     （实际完成 09-13）、MI283（09-30）、FD242-A（09-10）三条都这样，且这三条的完成
     不计入 KPI 卡的「已完成 / 按期完成」与年度目标达成明细。

     实际完成日是既成事实，不该被财务截止月遮住：填了就算完成（2026-09-18 定）。
     成本数字仍按财务截止月走；月报窗口由报告月份单独决定。 */

  /* dueBy() 继续按截止月判，但要修掉它的时区错位：`new Date('2026-08-31')` 按 ISO
     date-only 规则解析成 UTC 零点（+08:00 下是当天 08:00），而 asOfEnd() 走的是
     `new Date(y, m, 0)`，本地零点。两者一比，「计划完成日正好是截止月最后一天」就成了
     「还没到期」，未完成也只显示「进行中」而不是「滞后」（实测 AB300、OZ278）。
     96 条年度目标里 85 条的计划完成日落在月末，每个月都会踩到几条。 */
  function localDate(text) {
    var parts = String(text == null ? '' : text).slice(0, 10).split('-');
    if (parts.length !== 3) return null;
    var date = new Date(+parts[0], +parts[1] - 1, +parts[2]);
    return isNaN(date.getTime()) ? null : date;
  }

  function fixGoalCompletion() {
    if (!window.done || !window.asOfEnd) return;
    window.done = function (g) { return !!(g && g.fin); };
    window.dueBy = function (g) {
      var plan = localDate(g && (g.planLast || g.planFirst));
      return plan ? plan <= window.asOfEnd() : false;
    };
  }


  /* 月报月份只存在于本次报告中，财务截止月仍由服务端决定。 */
  var REPORT_MONTH = '';

  function reportCurrentMonth() {
    var parts = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit'
    }).formatToParts(new Date());
    var year, month;
    parts.forEach(function (p) {
      if (p.type === 'year') year = p.value;
      if (p.type === 'month') month = p.value;
    });
    return year + '-' + month;
  }

  function reportDueBy(g, month) {
    var plan = localDate(g && (g.planLast || g.planFirst));
    var parts = month.split('-');
    return plan ? plan <= new Date(+parts[0], +parts[1], 0) : false;
  }

  function showMonthlyReport() {
    var m = monthlyData(REPORT_MONTH), r = monthlyReportHtml(m);
    modal(r.title, '<div class="sumbar">报告月份 <input id="reportMonth" type="month" value="' +
      esc(REPORT_MONTH) + '" max="' + reportCurrentMonth() +
      '" onchange="reportMonthPick(this.value)" aria-label="报告月份">' +
      '　范围：' + esc(r.scope) + ' ｜ 生成时间 ' +
      new Date().toLocaleString('zh-CN', { hour12: false }) + '</div>' +
      r.body + '<div style="margin-top:16px;border-top:1px solid #dbe7f3;padding-top:12px">' +
      '<button class="btn" onclick="exportReportDoc()">导出 Word（.doc）</button> ' +
      '<button class="btn gh" onclick="exportMonthlyCsv()">导出数据明细（.csv）</button></div>', true);
  }

  function initMonthlyReport() {
    if (!window.previewReport) return;
    window.previewReport = function () {
      REPORT_MONTH = reportCurrentMonth();
      showMonthlyReport();
    };
    window.reportMonthPick = function (value) {
      if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(value) || value.slice(0, 4) === '0000' ||
          value > reportCurrentMonth()) {
        PMB.notify('请选择有效的历史月份或当前月份。');
        return;
      }
      REPORT_MONTH = value;
      showMonthlyReport();
    };
    window.reportHTML = monthlyReportHtml;
    window.exportReportDoc = exportReportDoc;
    window.exportMonthlyCsv = exportMonthlyCsv;
    var button = document.getElementById('btnExp');
    if (button) button.onclick = window.previewReport;
  }

  function monthlyReportHtml(m) {
    var scope = S.role + (S.person ? ' · ' + S.person : S.dept ? ' · ' + S.dept : '');
    function gl(list) {
      if (!list.length) return '<p class="muted">无</p>';
      return '<ol>' + list.map(function (g) {
        var st = done(g) ? (g.ontime === '逾期' ? '滞后完成（' + g.fin + '）' : '按期完成（' + g.fin + '）')
          : (reportDueBy(g, m.mo) ? '滞后（计划 ' + (g.planLast || '—') + '，已过期）' : '进行中（计划 ' + (g.planLast || '—') + '）');
        return '<li><b>' + esc(g.code) + '</b> ' + esc(g.name) + ' — ' + esc(g.goal) +
          '<br><span style="color:#555">责任人：' + esc(g.owner || '—') + '　科室：' + esc(g.dept || '—') + '　情况：' + esc(st) + '</span></li>';
      }).join('') + '</ol>';
    }
    var h = '<div class="rpt"><p class="muted">按当前记录生成，非历史快照</p>';
    h += '<h5>一、上月（' + m.prev + '）应完成事项及实际完成情况</h5>';
    h += '<p>上月计划完成 <b>' + m.duePrev.length + '</b> 项，其中已完成 <b>' + m.duePrev.filter(done).length + '</b> 项，未完成 <b>' + m.duePrev.filter(function (g) { return !done(g); }).length + '</b> 项。</p>' + gl(m.duePrev);
    h += '<h5>二、本月（' + m.mo + '）完成情况</h5>';
    h += '<p>本月实际完成 <b>' + m.finThis.length + '</b> 项；本月计划完成 <b>' + m.dueThis.length + '</b> 项，已完成 <b>' + m.dueThis.filter(done).length + '</b> 项。</p>' + gl(m.finThis);
    h += '<h5>三、历史遗留未完成（计划日已过）</h5>';
    h += '<p>共 <b>' + m.carry.length + '</b> 项，需说明卡点与补救计划。</p>' + gl(m.carry);
    h += '<h5>四、下月（' + m.next + '）工作计划</h5>';
    h += '<p>下月计划完成 <b>' + m.dueNext.length + '</b> 项。</p>' + gl(m.dueNext);
    h += '<h5>五、需协调解决的问题（未闭环 ' + m.iss.length + ' 条，列前 15 条）</h5>';
    h += m.iss.length ? '<ol>' + m.iss.slice(0, 15).map(function (r) {
      return '<li>[' + esc(r.prio) + '·' + esc(r.cat) + '] ' + esc(r.code || '全所') + '　' + esc(r.desc.slice(0, 120)) +
        '<br><span style="color:#555">责任部门：' + esc(r.respDept || '—') + '　责任人：' + esc(r.resp || '—') +
        '　目标闭环：' + esc(r.targetYm || '—') + '　进度：' + (r.prog == null ? '—' : r.prog + '%') + '</span>' +
        (r.detail ? '<br><span style="color:#1f7a50">最新反馈：' + esc(r.detail.slice(0, 200)) + '</span>' : '') + '</li>';
    }).join('') + '</ol>' : '<p class="muted">无</p>';
    h += '<h5>六、风险提示（' + m.rsk.length + ' 条，列前 10 条）</h5>';
    h += m.rsk.length ? '<ol>' + m.rsk.slice(0, 10).map(function (r) {
      return '<li>[' + esc(r.type) + '] ' + esc(r.code || '—') + '　' + esc(r.desc.slice(0, 120)) +
        '　<span style="color:#555">责任人：' + esc(r.owner || '—') + '　等级：' + esc(r.level || '待评估') + '</span></li>';
    }).join('') + '</ol>' : '<p class="muted">无</p>';
    h += '<h5>七、批示落实情况（' + m.dvs.length + ' 条）</h5>';
    h += m.dvs.length ? '<ol>' + m.dvs.map(function (d) {
      return '<li>' + esc(d.date) + '　' + esc(d.by) + ' 批示（' + esc(d.code) + '）：' + esc(d.txt) +
        '<br><span style="color:#555">指派：' + esc(d.to || '—') + '　状态：' + esc(d.st) + '</span>' +
        (d.fb ? '<br><span style="color:#1f7a50">落实反馈（' + esc(d.fbBy) + '）：' + esc(d.fb) + '</span>' : '') + '</li>';
    }).join('') + '</ol>' : '<p class="muted">无</p>';
    var f = portfolio();
    h += '<h5>八、年度KPI与成本概况</h5><p class="muted">财务数据截止：' + esc(B.defaultMonth || '未知') + '</p>';
    /* 「累计完成 N 项，其中按期 N 项」两个数相等时读着像同义反复，把滞后完成也报出来。 */
    h += '<p>年度目标 ' + f.planN + ' 项，累计完成 ' + f.finN + ' 项（' + pc(f.planN ? f.finN / f.planN * 100 : 0) + '），' +
      '其中按期 ' + f.onN + ' 项、滞后完成 ' + (f.finN - f.onN) + ' 项；' +
      '绩效得分 ' + fmt(f.sc, 2) + ' / ' + fmt(f.pw, 2) + ' 分。' +
      (isAll() ? '年度预算 ' + fmt(D.meta.yearBudget) + ' 万元，已使用 ' + fmt(D.meta.spendAll) + ' 万元（' + pc(D.meta.spendAll / D.meta.yearBudget * 100) + '，全口径）。' : '') + '</p>';
    h += '</div>';
    return { title: '研发项目月度工作报告（' + m.mo + '）', scope: scope, body: h };
  }

  function exportReportDoc() {
    if (!FLAGS.exportMonthly) { PMB.notify('没有「导出月度报告」权限。'); return; }
    var m = monthlyData(REPORT_MONTH || reportCurrentMonth()), r = monthlyReportHtml(m);
    var css = 'body{font-family:"Microsoft YaHei",sans-serif;font-size:11pt;line-height:1.7;color:#222}' +
      'h1{font-size:18pt;color:#1f5c99;text-align:center;margin:0 0 4pt}' +
      '.sub{text-align:center;color:#666;font-size:9.5pt;margin-bottom:16pt}' +
      'h5{font-size:12pt;color:#1f5c99;border-bottom:1px solid #cfe2f5;padding-bottom:3pt;margin:16pt 0 6pt}' +
      'ol{margin:4pt 0;padding-left:18pt}li{margin:4pt 0}p{margin:4pt 0}.muted{color:#888}';
    var html = '<html><head><meta charset="utf-8"><title>' + r.title + '</title><style>' + css + '</style></head><body>' +
      '<h1>' + r.title + '</h1><div class="sub">汇宇制药 · 药物研究院　｜　范围：' + esc(r.scope) +
      '　｜　生成时间：' + new Date().toLocaleString('zh-CN', { hour12: false }) + '</div>' + r.body + '</body></html>';
    dl('月度工作报告_' + m.mo + '.doc', html, 'application/msword');
    log('导出月度工作报告', m.mo); toast('月度工作报告已导出（Word 可直接打开）');
  }

  function exportMonthlyCsv() {
    if (!FLAGS.exportMonthly) { PMB.notify('没有「导出月度报告」权限。'); return; }
    var m = monthlyData(REPORT_MONTH || reportCurrentMonth()), f = portfolio(), ach = achieveNow(), M = D.meta, L = [];
    function sect(t) { L.push(''); L.push(t); }
    L.push('研发项目月度报告 · 数据明细');
    L.push('按当前记录生成，非历史快照');
    L.push('报告月份,' + m.mo + ',范围,' + S.role + (S.person ? '/' + S.person : S.dept ? '/' + S.dept : '') + ',生成,' + new Date().toLocaleString('zh-CN', { hour12: false }));
    sect('一、年度目标达成（对标年度KPI）');
    L.push(toCSV(ach.map(function (a) { return { 年度目标: a.goal, 项目大类: a.big, 年度计划数: a.planN, 实际完成: a.finN, 其中按期: a.onN, 其中滞后完成: a.lateN, 未完成: a.unfinN, '完成率%': a.rate == null ? '' : a.rate.toFixed(1), '按期完成率%': a.onRate == null ? '' : a.onRate.toFixed(1) }; })));
    function gRows(list) { return list.map(function (g) { return { 项目代码: g.code, 项目名称: g.name, 牵头科室: g.dept, 责任人: g.owner, 年度目标: g.goal, 计划完成: g.planLast || '', 实际完成: done(g) ? g.fin : '', 情况: done(g) ? (g.ontime === '逾期' ? '滞后完成' : '按期') : (reportDueBy(g, m.mo) ? '滞后' : '进行中') }; }); }
    sect('二、上月(' + m.prev + ')应完成 ' + m.duePrev.length + ' 项'); L.push(toCSV(gRows(m.duePrev)));
    sect('三、本月(' + m.mo + ')实际完成 ' + m.finThis.length + ' 项'); L.push(toCSV(gRows(m.finThis)));
    sect('四、历史遗留未完成 ' + m.carry.length + ' 项'); L.push(toCSV(gRows(m.carry)));
    sect('五、下月(' + m.next + ')计划 ' + m.dueNext.length + ' 项'); L.push(toCSV(gRows(m.dueNext)));
    sect('六、未闭环问题 ' + m.iss.length + ' 条');
    L.push(toCSV(m.iss.map(function (r) { return { 优先级: r.prio, 类别: r.cat, 项目: r.code, 问题描述: r.desc, 责任部门: r.respDept, 责任人: r.resp, 目标闭环月: r.targetYm, '进度%': r.prog, 状态: r.status, 进度详情: r.detail }; })));
    sect('七、项目绩效得分');
    L.push(toCSV(f.P.filter(function (p) { return p.pw != null; }).map(function (p) {
      var st = projStat(p.code);
      return { 项目代码: p.code, 项目名称: p.name, 牵头科室: p.dept, 负责人: p.owner, 绩效满分: p.pw, 年度目标数: st.total, 已完成: st.done, '完成度%': st.cr == null ? '' : st.cr.toFixed(1), 绩效得分: projScore(p) == null ? '' : projScore(p).toFixed(3) };
    })));
    sect('八、成本（财务数据截止：' + (B.defaultMonth || '未知') + '）');
    L.push('年度总预算(万元),' + M.yearBudget + ',已明确到项目,' + M.namedBudget + ',其他预算(机动),' + M.otherBudget);
    L.push('年度累计支出-全口径(万元),' + M.spendAll + ',年度预算使用率,' + (M.spendAll / M.yearBudget * 100).toFixed(2) + '%');
    L.push(toCSV(f.P.map(function (p) { return { 项目代码: p.code, 项目名称: p.name, 立项总预算: p.totB, 累计支出: p.totS, '立项使用率%': p.totR == null ? '' : p.totR.toFixed(1), 年度预算: p.yrB == null ? '(机动)' : p.yrB, 年度支出: p.yrS, '年度使用率%': (p.yrB && p.yrS != null) ? (p.yrS / p.yrB * 100).toFixed(1) : '' }; })));
    dl('月度报告数据明细_' + m.mo + '.csv', L.join('\n'));
    log('导出月度数据明细', m.mo); toast('数据明细已导出');
  }

  function pinLatestMonth() {
    /* 页头那个「截止」下拉整块拿掉：月份跟着导入的数据走——B.defaultMonth 是月度累计支出
       底单里最大的 ym，预载时已经写进 S.asOf，看板永远停在最新一个月。留着下拉只会有人
       切到旧月份忘了切回来，对着过期数据下判断。 */
    var select = document.getElementById('selMonth');
    if (select && select.parentNode) {
      var wrap = select.parentNode;
      var host = wrap.className === 'ctl' ? wrap : select;   // 连「截止」两个字一起摘掉
      if (host.parentNode) host.parentNode.removeChild(host);
    }

    /* 左下角原本写的是 `meta.asOf + ' / 2026-08'`——前者是成本截止、后者是写死的进度截止。
       月度支出导进来之后是同一个月，全站只在这一处报截止月。 */
    var month = B.defaultMonth || '';
    var foot = document.getElementById('sfAsOf');
    if (foot && month) foot.textContent = month;

    /* 这个月份来自月度累计支出底单，是财务口径；进度类的数据并不按它截止。
       写「数据截止」会被读成「整个看板的数据只到这个月」。 */
    var box = document.getElementById('sidefoot');
    var label = box && box.firstChild;
    if (label && label.nodeType === 3) label.nodeValue = '财务数据截止 ';
  }

  function lockRoleSelector() {
    var select = document.getElementById('selRole');
    if (select) {
      var label = document.createElement('span');
      label.id = 'selRole';
      label.className = 'role-static';
      label.textContent = BOOT.configuredRole || BOOT.role || '未授权';
      label.title = '角色由驾驶舱权限管理配置';
      label.style.cssText = 'display:inline-block;padding:3px 10px;border:1px solid #cddcec;' +
        'border-radius:6px;background:#f2f7fd;color:#28476f;font-weight:600';
      select.parentNode.replaceChild(label, select);

      /* 紧跟其后的徽章已经写明角色了，标签再写「角色」是重复的，换成登录人姓名。 */
      var ctl = label.parentNode;
      for (var i = 0; i < ctl.childNodes.length; i++) {
        var node = ctl.childNodes[i];
        if (node.nodeType === 3 && node.nodeValue.indexOf('角色') >= 0) {
          node.nodeValue = node.nodeValue.replace('角色', BOOT.displayName || '未授权');
        }
      }
    }
    window.buildScope = function () {
      var wrap = document.getElementById('scopeWrap');
      if (!wrap) return;
      if (FLAGS.viewAll) wrap.innerHTML = '<span class="tag t-blue">可见全部项目</span>';
      else if (BOOT.scope === 'dept') {
        wrap.innerHTML = BOOT.dept
          ? '<span class="tag t-blue">本科室：' + BOOT.dept + '</span>'
          : '<span class="tag t-warn">未能识别所属科室，请联系管理员</span>';
      } else if (BOOT.scope === 'own') {
        wrap.innerHTML = '<span class="tag t-blue">本人项目：' + (BOOT.person || '—') + '</span>';
      } else wrap.innerHTML = '<span class="tag t-gray">无可见范围</span>';
    };
    window.buildScope();
  }

  /* 页头一直没有注销入口。/auth/logout 接口早就在，「退出登录」也写了——但只写在
     无权限页上，有权限的人进来直接落在看板，反而没地方退。

     卡住的不只是「退不出去」：换个人用同一台电脑扫码也做不到。带着有效 cookie 访问 /，
     服务端直接渲染看板，根本走不到登录页，只能手工清 cookie。

     不用顺手清 localStorage：preload() 每次加载都拿服务端数据重建 state / edits / log /
     directives，还会清掉 pmc_ai 和全部 pmc_ov_*，上一个人的残留自然就没了。 */
  function addLogout() {
    var scope = document.getElementById('scopeWrap');
    if (!scope || !scope.parentNode) return;

    var link = document.createElement('a');
    link.id = 'btnLogout';
    link.href = '#';
    link.textContent = '退出登录';
    link.title = '退出后回到登录页，可换其他钉钉账号进入';
    /* 做成淡色文字链，不做成按钮：它挨着「导出月报」，做成按钮容易误点。 */
    link.style.cssText = 'margin-left:10px;color:#6680a3;font-size:12px;text-decoration:none';
    link.onmouseover = function () { link.style.color = '#1768c8'; };
    link.onmouseout = function () { link.style.color = '#6680a3'; };
    link.onclick = function (event) {
      event.preventDefault();
      link.textContent = '退出中…';
      /* 退不干净也要走：cookie 清没清成，回登录页都比停在这儿强。 */
      var leave = function () { window.location.href = '/'; };
      window.fetch('/auth/logout', { method: 'POST', credentials: 'same-origin' })
        .then(leave, leave);
    };
    scope.parentNode.insertBefore(link, scope.nextSibling);
  }

  /* ---------- 12. 筛选下拉多选 + 科室排序 ---------- */

  /* 项目进度 / 成本分析 / 人员效率三页的筛选下拉，V6 是单选 <select>：想看一室和二室
     合起来的情况只能来回切。换成多选：按钮点开一列勾选项，勾几个按几个过滤；
     年度目标 / 大类 / 子类 / 项目阶段同理。问题闭环那页没在要求里，保持单选。
     S.f 里这几个键从字符串变成数组；'' 仍是「不过滤」，老状态里的单值按一项兼容。
     页面函数是整函数替换——过滤条件、KPI 小字、清除筛选都写在函数体里，包一层改不动。 */
  var MS_OPEN = null;   // 当前展开着哪个下拉；render() 重建页面后靠它把面板撑回去

  function msVal(v) { return Array.isArray(v) ? v : (v ? [v] : []); }
  /* 科室沿用 V6 的子串匹配语义，目标/大类/子类/阶段沿用精确匹配。 */
  function msSub(sel, v) {
    return !sel.length || sel.some(function (x) { return (v || '').indexOf(x) >= 0; });
  }
  function msEq(sel, v) { return !sel.length || sel.indexOf(v) >= 0; }
  function msLabel(sel, unit) {
    if (!sel.length) return '';
    return sel.length === 1 ? sel[0] : sel[0] + ' 等' + sel.length + unit;
  }

  function msel(k, allText, opts) {
    var sel = msVal(S.f[k]);
    var label = msLabel(sel, '项') || allText;
    var rows = opts.map(function (o) {
      return '<label class="mrow"><input type="checkbox" class="mopt" value="' + esc(o) + '"' +
        (sel.indexOf(o) >= 0 ? ' checked' : '') + ' onchange="mselPick(event,\'' + k + '\')"><span>' + esc(o) + '</span></label>';
    }).join('');
    return '<span class="msel' + (MS_OPEN === k ? ' open' : '') + '">' +
      /* 箭头用 CSS 三角形而不是「▾」：雅黑没有这个字形，从回退字体取的话
         大小和基线跟中文对不齐，看着就是飘在字旁边。 */
      '<button type="button" class="msbtn" onclick="mselToggle(event,\'' + k + '\')">' + esc(label) + '<i class="msar"></i></button>' +
      '<div class="mpop"><label class="mrow mclr-row"><input type="checkbox" class="mclr"' +
      (!sel.length ? ' checked' : '') + ' onchange="mselAll(event,\'' + k + '\')"><span>' + allText + '</span></label>' +
      rows + '</div></span>';
  }

  function injectMselCss() {
    var css = '.msel{position:relative;display:inline-block}' +
      '.msbtn{font:12px inherit;padding:4px 8px;border:1px solid var(--line);border-radius:5px;background:#fff;cursor:pointer;white-space:nowrap;color:inherit;' +
        'display:inline-flex;align-items:center;gap:6px}' +
      '.msbtn:hover{border-color:var(--blue3)}' +
      '.msar{width:0;height:0;border-left:4px solid transparent;border-right:4px solid transparent;' +
        'border-top:5px solid var(--mut);flex:none;transition:transform .15s}' +
      '.msel.open .msar{transform:rotate(180deg)}' +
      '.msel .mpop{display:none;position:absolute;z-index:90;top:calc(100% + 4px);left:0;min-width:100%;max-height:300px;overflow:auto;background:#fff;border:1px solid var(--line);border-radius:6px;box-shadow:0 8px 22px rgba(31,45,61,.16);padding:4px 0}' +
      '.msel.open .mpop{display:block}' +
      /* 写成 .msel .mrow 提高优先级：不然会被 .flt label（灰色、gap:5px）压回去。 */
      '.msel .mrow{display:flex;align-items:center;gap:7px;padding:4px 14px;font-size:12px;color:#2c3e50;cursor:pointer;white-space:nowrap;margin:0}' +
      '.msel .mrow:hover{background:#eef2f6}' +
      '.msel .mrow input{margin:0;flex:none}' +
      '.msel .mclr-row{border-bottom:1px solid var(--line);padding-bottom:6px;margin-bottom:2px;color:var(--mut)}';
    var el = document.createElement('style');
    el.textContent = css;
    if (document.head && document.head.appendChild) document.head.appendChild(el);
  }

  function sortDepts() {
    /* D.depts 的顺序来自装载时的行序（库里是 三室/一室/二室/四室/药理室）。科室下拉、
       人员效率的科室表、编辑表单都该按 一室→二室→三室→四室→药理室 排，
       兜底行（未分配·所级）排最后。只动展示顺序，不碰库。 */
    var CN = { '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9, '十': 10 };
    function rank(name) {
      var m = /^化学研究([一二三四五六七八九十]+)室$/.exec(name || '');
      if (m) return CN[m[1]] || 50;
      if (name === '药理室') return 90;
      return 99;
    }
    var depts = (window.D || {}).depts;
    if (Array.isArray(depts)) {
      depts.sort(function (a, b) { return rank(a && a.dept) - rank(b && b.dept); });
    }
  }

  /* ---- 项目进度（V6 pgProgress，科室/年度目标改多选） ---- */
  function multiProgress() {
    var fd = msVal(S.f.pdept), fg = msVal(S.f.pgoal), gran = S.f.gran || 'month';
    var gcat = msVal(S.f.gcat), gmkt = msVal(S.f.gmkt);
    var gbig = msVal(S.f.gbig), gsub = msVal(S.f.gsub);
    var allG = visGoals().filter(function (g) { return g.inKpi === '是'; });
    /* 优先度、申报市场、大类子类都按它挂靠的**项目主数据**现取。
       年度目标行上自带 big / sub，但那是装载时抄过去的快照——项目的子类改了
       它不跟着变，拿它筛会和成本分析那页给出不一样的结果。 */
    var G = allG.filter(function (g) {
      var pj = projOf(g.code) || {};
      return msSub(fd, g.dept) && msEq(fg, g.goal) && prioHit(projOf(g.code), gcat, gmkt) &&
        msEq(gbig, pj.big) && msEq(gsub, pj.sub);
    });
    var ach = achieveNow(fd.length ? visGoals().filter(function (g) { return msSub(fd, g.dept); }) : null)
      .filter(function (a) { return msEq(fg, a.goal); });
    var fin = G.filter(done), on = fin.filter(function (g) { return g.ontime !== '逾期'; });
    var planN = sum(ach, function (a) { return a.planN; });
    var rate = planN ? fin.length / planN * 100 : 0, onRate = fin.length ? on.length / fin.length * 100 : 0;
    var lag = G.filter(function (g) { return (!done(g) && dueBy(g)) || g.ontime === '逾期'; });
    var lagRate = G.length ? lag.length / G.length * 100 : 0;

    var goalNames = uniq(D.achieve.map(function (a) { return a.goal; }));
    var h = '<div class="flt">' +
      '<label>科室 ' + msel('pdept', '全部科室', deptList()) + '</label>' +
      /* 大类 / 子类的选项和顺序跟成本分析那页保持一致：同一个筛选在两页里长得不一样，
         人会以为是两套口径。 */
      '<label>项目大类 ' + msel('gbig', '全部大类', ['制剂', '原料药']) + '</label>' +
      '<label>项目子类 ' + msel('gsub', '全部子类', D.meta.subtypes['制剂'].concat(D.meta.subtypes['原料药'])) + '</label>' +
      '<label>年度目标 ' + msel('pgoal', '全部目标', goalNames) + '</label>' +
      '<label>排序类别 ' + msel('gcat', '全部类别', PRIO_CATS) + '</label>' +
      '<label>申报市场 ' + msel('gmkt', '全部市场', MKTS) + '</label>' +
      '<span class="rs muted">当前筛选出 <b>' + G.length + '</b> 项年度目标' +
      ((fd.length || fg.length || gcat.length || gmkt.length || gbig.length || gsub.length)
        ? ' <a href="javascript:;" onclick="mselClear(\'pdept\',\'pgoal\',\'gcat\',\'gmkt\',\'gbig\',\'gsub\')">清除筛选</a>' : '') + '</span></div>';

    h += '<div class="kpis">' +
      kpi('年度计划目标', fmt(planN, 0), (msLabel(fd, '个科室') || '全所') + (fg.length ? ' · ' + msLabel(fg, '项目') : ''), '', '项') +
      kpi('已完成', fmt(fin.length, 0), '完成率 ' + pc(rate), rate >= 70 ? 'ok' : rate >= 45 ? 'warn' : 'bad', '项',
        function () { drillGoals('已完成的年度目标', fin); }) +
      kpi('按期完成', fmt(on.length, 0), '按期完成率 ' + pc(onRate), onRate >= 80 ? 'ok' : 'warn', '项',
        function () { drillGoals('按期完成的年度目标', on); }) +
      kpi('滞后', fmt(lag.length, 0), '滞后率 ' + pc(lagRate), lagRate >= 40 ? 'bad' : lagRate >= 20 ? 'warn' : 'ok', '项',
        function () { drillGoals('滞后的年度目标（滞后完成 + 滞后）', lag); }) +
      '</div>';

    h += sec('年度目标达成明细', tbl('ach', [
      { k: 'goal', t: '年度目标' }, { k: 'big', t: '大类', cls: 'ctr' },
      { k: 'planN', t: '计划', cls: 'num' }, { k: 'finN', t: '实际完成', cls: 'num' },
      /* 叫「滞后完成」，不叫「逾期」：同一件事全站得是一个名字。stTag、下钻弹窗的
         「达成情况」列、月报 CSV 都写「滞后完成」，只有这里写「逾期」，看的人会以为
         是两回事。（g.ontime 那个字段里存的值确实是「逾期」，但那是底单口径，不该漏到页面上。） */
      { k: 'onN', t: '其中按期', cls: 'num' }, { k: 'lateN', t: '其中滞后完成', cls: 'num' },
      { k: 'unfinN', t: '未完成', cls: 'num' },
      { k: 'rate', t: '完成率', cls: 'num', r: function (r) { return bar(r.rate) + ' ' + pc(r.rate); } },
      { k: 'onRate', t: '按期率', cls: 'num', r: function (r) { return pc(r.onRate); } },
      { k: 'group', t: 'KPI分组', cls: 'ctr' }
    ], ach, { sort: 'rate', desc: false, onRow: function (r) { drillGoals(r.goal + (fd.length ? ' · ' + msLabel(fd, '个科室') : ''), r.rows, 'KPI分组：' + r.group); } }),
      (fd.length || fg.length ? '已按筛选条件过滤' : '完成率 = 实际完成 ÷ 年度计划数'));

    /* 甘特截断在 80 项。按日期排时，优先度第 1 的项目可能根本画不出来——
       筛了优先度却看不到它，是这一页最容易误导人的地方。 */
    var gsort = S.f.gsort === 'prio' ? 'prio' : 'date';
    var gRows = G.slice().sort(gantSort(gsort)).slice(0, 80)
      .map(function (g) {
        return { label: (gsort === 'prio' && prioOfCode(g.code) != null ? '#' + prioOfCode(g.code) + ' ' : '') +
                   g.code + ' ' + g.goal, plan: g.planLast, fin: done(g) ? g.fin : null,
                 ontime: g.ontime, overdue: !done(g) && dueBy(g), onClick: function () { projModal(g.code); } };
      });
    h += '<div class="sec"><h3>项目进度甘特<span class="sp"></span>' +
      ['date', 'prio'].map(function (x) {
        return '<span class="chip' + (gsort === x ? ' on' : '') + '" onclick="setF(\'gsort\',\'' + x + '\')">' + ({ date: '按计划完成日', prio: '按优先度' })[x] + '</span>';
      }).join('') + '<span style="display:inline-block;width:10px"></span>' +
      ['month', 'quarter', 'year'].map(function (x) {
        return '<span class="chip' + (gran === x ? ' on' : '') + '" onclick="setF(\'gran\',\'' + x + '\')">' + ({ month: '月度', quarter: '季度', year: '年度' })[x] + '</span>';
      }).join('') + '</h3><div class="bd">' + chGantt(gRows, gran) +
      '<div class="sm muted" style="margin-top:6px">跟随上方筛选，' +
      (gsort === 'prio' ? '按立项管理部的优先度排序（没有名次的排最后）' : '按计划完成日排序') +
      '，最多 80 项' + (G.length > 80 ? '（当前筛选出 ' + G.length + ' 项，未画出的在下方清单里）' : '') +
      '</div></div></div>';

    var lagRows = lag.map(function (g) {
      var days = null;
      if (g.planLast) { var end = done(g) ? new Date(g.fin) : asOfEnd(); days = Math.round((end - new Date(g.planLast)) / 864e5); }
      return withCtx({ code: g.code, name: g.name, goal: g.goal, dept: g.dept, owner: g.owner, planLast: g.planLast,
               fin: done(g) ? g.fin : '', st: done(g) ? '滞后完成' : '滞后', days: days, _g: g }, g.code);
    });
    h += sec('滞后清单（' + lagRows.length + ' 项）', tbl('lag', [
      PRIO_COL,
      { k: 'code', t: '项目代码' }, { k: 'name', t: '项目名称', r: function (r) { return '<span class="el">' + esc(r.name) + '</span>'; } },
      { k: 'goal', t: '年度目标' }, { k: 'dept', t: '科室' }, { k: 'owner', t: '负责人' },
      { k: 'planLast', t: '计划完成', cls: 'ctr' },
      { k: 'fin', t: '实际完成', cls: 'ctr', r: function (r) { return r.fin || '<span class="muted">未完成</span>'; } },
      { k: 'st', t: '状态', cls: 'ctr', r: function (r) { return stTag(r.st); } },
      { k: 'days', t: '滞后天数', cls: 'num', r: function (r) { return r.days == null ? '—' : '<b style="color:' + (r.days > 60 ? '#d9534f' : r.days > 30 ? '#e8a33d' : '#6b7c8f') + '">' + r.days + '</b>'; } }
    ].concat(DEV_COLS), lagRows, { sort: 'prio', desc: false, onRow: function (r) { projModal(r.code); }, onEdit: function (r) { editGoal(r._g); } }));

    h += PMB.aiBox('progress', function () { return aiProgress({ G: G, finN: fin.length, onN: on.length, planN: planN }, ach, lagRows, rate, onRate, lagRate); });
    return h;
  }

  /* ---- 成本分析（V6 pgCost，科室/大类/子类改多选） ---- */
  function multiCost() {
    var M = D.meta, P = visProjects();
    var big = msVal(S.f.big), sub = msVal(S.f.sub), cdept = msVal(S.f.cdept);
    var pcat = msVal(S.f.pcat), pmkt = msVal(S.f.pmkt);
    var rows = P.filter(function (p) {
      return msEq(big, p.big) && msEq(sub, p.sub) && msSub(cdept, p.dept) && prioHit(p, pcat, pmkt);
    });
    var totB = sum(rows, function (p) { return p.totB; }), totS = sum(rows, function (p) { return p.totS; });
    var yUse = M.yearBudget ? M.spendAll / M.yearBudget * 100 : 0;
    var over = rows.filter(function (p) { return p.totR != null && p.totR > 100; });
    var high = rows.filter(function (p) { return p.totR != null && p.totR >= 80 && p.totR <= 100; });
    function yr(p) { return (p.yrB && p.yrS != null) ? p.yrS / p.yrB * 100 : null; }
    var yOver = rows.filter(function (p) { return yr(p) != null && yr(p) > 100; });

    var h = '<div class="flt">' +
      '<label>科室 ' + msel('cdept', '全部科室', deptList()) + '</label>' +
      '<label>项目大类 ' + msel('big', '全部大类', ['制剂', '原料药']) + '</label>' +
      '<label>项目子类 ' + msel('sub', '全部子类', D.meta.subtypes['制剂'].concat(D.meta.subtypes['原料药'])) + '</label>' +
      '<label>排序类别 ' + msel('pcat', '全部类别', PRIO_CATS) + '</label>' +
      '<label>申报市场 ' + msel('pmkt', '全部市场', MKTS) + '</label>' +
      '<span class="rs muted">筛选出 <b>' + rows.length + '</b> 个项目' +
      ((big.length || sub.length || cdept.length || pcat.length || pmkt.length)
        ? ' <a href="javascript:;" onclick="mselClear(\'big\',\'sub\',\'cdept\',\'pcat\',\'pmkt\')">清除筛选</a>' : '') + '</span></div>';

    h += '<div class="kpis">' +
      (isAll() ? kpi('年度总预算', fmt(M.yearBudget), '其中机动 ' + fmt(M.otherBudget) + ' 万元', '', '万元') : '') +
      (isAll() ? kpi('年度已使用', fmt(M.spendAll), '使用率 ' + pc(yUse) + '（全口径）', yUse >= 90 ? 'bad' : yUse >= 70 ? 'warn' : 'ok', '万元') : '') +
      kpi('立项总预算', fmt(totB), rows.length + ' 个项目', '', '万元') +
      kpi('立项累计支出', fmt(totS), '使用率 ' + pc(totB ? totS / totB * 100 : null), '', '万元') +
      kpi('立项超支项目', fmt(over.length, 0), '另有 ' + high.length + ' 个≥80%', over.length ? 'bad' : 'ok', '个',
        function () { costDrill('立项预算超支项目', over); }) +
      kpi('年度预算超支', fmt(yOver.length, 0), '年度使用率>100%', yOver.length ? 'bad' : 'ok', '个',
        function () { costDrill('年度预算超支项目', yOver); }) +
      '</div>';

    if (isAll()) {
      h += '<div class="grid2">' +
        sec('年度预算结构（万元）', chDonut([{ label: '已明确到项目', value: M.namedBudget, color: '#2e75b6' },
          { label: '其他预算(机动)', value: M.otherBudget, color: '#a5cbe9' }],
          { sz: 185, center: fmt(M.yearBudget, 0), sub: '年度总预算' })) +
        sec('立项预算使用率 TOP15', chHBar(rows.filter(function (p) { return p.totR != null; }).sort(by('totR', true)).slice(0, 15).map(function (p) {
          return { label: p.code, value: p.totR, color: p.totR > 100 ? '#d9534f' : p.totR >= 80 ? '#e8a33d' : '#4f91c9',
                   onClick: function () { projModal(p.code); } };
        }), { suf: '%', dec: 1, lw: 110, rowh: 21 }), '点条看项目详情') + '</div>';
    }

    h += sec('项目成本明细（' + rows.length + ' 个项目）', tbl('cost', [
      PRIO_COL,
      { k: 'code', t: '项目代码' }, { k: 'name', t: '项目名称', r: function (r) { return '<span class="el">' + esc(r.name) + '</span>'; } },
      { k: 'dept', t: '牵头科室' }, { k: 'big', t: '大类', cls: 'ctr' },
      { k: 'sub', t: '子类', cls: 'ctr', r: function (r) { return r.sub || todoSpan(r.code, '待定'); } },
      { k: 'totB', t: '立项总预算', cls: 'num', r: function (r) { return fmt(r.totB); } },
      { k: 'totS', t: '累计支出', cls: 'num', r: function (r) { return fmt(r.totS); } },
      { k: 'totR', t: '立项使用率', cls: 'num', r: function (r) { return r.totR == null ? '<span class="muted">无预算</span>' : bar(r.totR) + ' ' + pc(r.totR); } },
      { k: 'yrB', t: '年度预算', cls: 'num', r: function (r) { return r.yrB == null ? '<span class="tag t-gray">机动</span>' : fmt(r.yrB); } },
      { k: 'yrS', t: '年度支出', cls: 'num', r: function (r) { return fmt(r.yrS); } },
      { k: 'yrR', t: '年度预算使用率', cls: 'num', sv: function (r) { return yr(r); },
        r: function (r) { var v = yr(r); return v == null ? '<span class="muted">—</span>' : bar(v) + ' ' + pc(v); } }
    ], rows, { sort: 'prio', desc: false, onRow: function (r) { projModal(r.code); }, onEdit: function (r) { editProject(r.code); } }),
      '金额单位：万元 ｜ 单击行看项目详情，双击可编辑预算等信息');

    h += PMB.aiBox('cost', function () { return aiCost(rows, over, high, yUse, yOver); });
    return h;
  }

  /* ---- 人员效率（V6 pgStaff，科室/项目阶段改多选） ---- */
  function multiStaff() {
    var sdept = msVal(S.f.sdept), sstage = msVal(S.f.sstage);
    var allP = visProjects(), deps = D.depts.filter(function (d) { return d.inEff; });
    if (S.role === '科室主任' && S.dept) deps = deps.filter(function (d) { return d.dept === S.dept; });
    if (sdept.length) deps = deps.filter(function (d) { return msSub(sdept, d.dept); });
    var P = allP.filter(function (p) {
      return msSub(sdept, p.dept) && msEq(sstage, p.stage || '');
    });
    var effN = sum(deps, function (d) { return d.n; });
    var stagesAll = stageList();

    var fh = '<div class="flt">' +
      '<label>科室 ' + msel('sdept', '全部科室', deptList()) + '</label>' +
      '<label>项目阶段 ' + msel('sstage', '全部阶段', stagesAll) + '</label>' +
      '<span class="rs muted">筛选出 <b>' + P.length + '</b> 个项目 / <b>' + deps.length + '</b> 个科室' +
      ((sdept.length || sstage.length) ? ' <a href="javascript:;" onclick="mselClear(\'sdept\',\'sstage\')">清除筛选</a>' : '') + '</span></div>';

    var perPerson = {};
    P.forEach(function (p) { (p.team || []).forEach(function (nm) { (perPerson[nm] = perPerson[nm] || { name: nm, projs: [], goals: 0, done: 0 }).projs.push(p.code); }); });
    visGoals().forEach(function (g) { PMB.projectOwners(g.owner).forEach(function (name) {
      var r = perPerson[name]; if (r) { r.goals++; if (done(g)) r.done++; }
    }); });
    var people = Object.keys(perPerson).map(function (nm) {
      var r = perPerson[nm], pe = D.people.filter(function (x) { return x.name === nm; })[0] || {};
      r.n = r.projs.length; r.dept = pe.dept || ''; r.pos = pe.pos || ''; r.no = pe.no || '';
      r.rate = r.goals ? r.done / r.goals * 100 : null; return r;
    });

    var deptRows = deps.map(function (d) {
      var ps = P.filter(function (p) { return (p.dept || '').indexOf(d.dept) >= 0; });
      var gs = visGoals().filter(function (g) { return (g.dept || '').indexOf(d.dept) >= 0; });
      var dn = gs.filter(done).length;
      return { dept: d.dept, director: d.director, n: d.n, projN: ps.length, _ps: ps,
        eff: d.n ? ps.length / d.n : null, goals: gs.length, done: dn,
        gEff: d.n ? dn / d.n : null, rate: gs.length ? dn / gs.length * 100 : null,
        score: sum(ps, function (p) { return projScore(p); }) };
    });
    var avgEff = deptRows.length ? sum(deptRows, function (d) { return d.gEff; }) / deptRows.length : 0;
    var best = deptRows.slice().sort(by('gEff', true))[0], worst = deptRows.slice().sort(by('gEff'))[0];
    var topP = people.slice().sort(by('done', true))[0];

    var h = fh + '<div class="kpis">' +
      kpi('研发人员', fmt(effN, 0), deps.length + ' 个科室（所级 3 人不计入分母）', '', '人') +
      kpi('人均在研项目', effN ? (P.length / effN).toFixed(2) : '—', P.length + ' 个项目 ÷ ' + effN + ' 人', '', '项/人') +
      kpi('人均完成目标', effN ? (visGoals().filter(done).length / effN).toFixed(2) : '—', '截止 ' + S.asOf, '', '项/人') +
      (best ? kpi('人效最高科室', esc(best.dept.replace('化学研究', '')), '每人完成 ' + (best.gEff || 0).toFixed(2) + ' 项目标', 'ok') : '') +
      (topP ? kpi('个人产出第一', esc(topP.name), '完成 ' + topP.done + ' 项 ｜ 参与 ' + topP.n + ' 个项目', 'ok', '',
        function () { personDrill(topP); }) : '') +
      '</div>';

    /* ---- 科室 × 阶段 投入分析 ---- */
    var stages = sstage.length ? sstage : stagesAll;
    var cross = deptRows.map(function (d) {
      var o = { dept: d.dept, director: d.director, n: d.n, _cells: {} };
      stages.forEach(function (st) {
        var ps = d._ps.filter(function (p) { return (p.stage || '') === st; });
        var ppl = {}; ps.forEach(function (p) { (p.team || []).forEach(function (x) { ppl[x] = 1; }); });
        o._cells[st] = { projs: ps, n: ps.length, people: Object.keys(ppl) };
      });
      return o;
    });
    var crossCols = [{ k: 'dept', t: '科室' }, { k: 'n', t: '编制', cls: 'num' }];
    stages.forEach(function (st) {
      crossCols.push({
        k: 'st_' + st, t: st, cls: 'ctr',
        sv: function (r) { return r._cells[st].n; },
        r: function (r) {
          var c = r._cells[st];
          if (!c.n) return '<span class="muted">—</span>';
          return '<a href="javascript:;" onclick="fire(\'' + reg(function () {
            drill(r.dept + ' · ' + st + '（' + c.n + ' 个项目 / ' + c.people.length + ' 人）', [
              { k: 'code', t: '项目代码' }, { k: 'name', t: '项目名称', r: function (x) { return '<span class="el">' + esc(x.name) + '</span>'; } },
              { k: 'owner', t: '负责人', cls: 'ctr' }, { k: 'teamN', t: '团队人数', cls: 'num' },
              { k: 'tech', t: '工艺人员', r: function (x) { return '<span class="el2 sm">' + esc((x.tech || []).join('、')) + '</span>'; } },
              { k: 'qa', t: '质量人员', r: function (x) { return '<span class="el2 sm">' + esc((x.qa || []).join('、')) + '</span>'; } }
            ], c.projs, { head: '<div class="sumbar">投入人员共 <b>' + c.people.length + '</b> 人：' + esc(c.people.join('、')) + '</div>',
                          onRow: function (x) { projModal(x.code); } });
          }) + '\')"><b>' + c.n + '</b> 个<br><span class="sm muted">' + c.people.length + ' 人</span></a>';
        }
      });
    });
    h += sec('各科室 × 项目阶段 人员投入', tbl('cross', crossCols, cross, {}),
      '每格为「项目数 / 投入人数」，点击看具体项目与人员（同一人参与多项目只计一次）');

    h += '<div class="grid2">' +
      sec('各科室人数与在研项目数', chBar(deptRows.map(function (d) {
        return { label: d.dept.replace('化学研究', '') + '\n' + d.n + '人', value: d.projN,
          onClick: function () { drill(d.dept + ' 的在研项目', [
            { k: 'code', t: '项目代码' }, { k: 'name', t: '项目名称', r: function (x) { return '<span class="el">' + esc(x.name) + '</span>'; } },
            { k: 'stage', t: '阶段', cls: 'ctr' }, { k: 'owner', t: '负责人', cls: 'ctr' }, { k: 'teamN', t: '团队人数', cls: 'num' }
          ], d._ps, { onRow: function (x) { projModal(x.code); } }); } };
      }), { h: 205, dec: 0 }), '柱高=在研项目数，点击看清单') +
      sec('科室人效比（每人完成目标数）', chHBar(deptRows.slice().sort(by('gEff', true)).map(function (d) {
        return { label: d.dept, value: d.gEff, color: d.gEff >= avgEff ? '#2e9e6b' : '#e8a33d' };
      }), { dec: 2, lw: 130, rowh: 25 })) + '</div>';

    h += sec('科室效率明细', tbl('dept', [
      { k: 'dept', t: '科室' }, { k: 'director', t: '主任', cls: 'ctr' },
      { k: 'n', t: '总人数', cls: 'num' }, { k: 'projN', t: '在研项目', cls: 'num' },
      { k: 'eff', t: '人均项目', cls: 'num', r: function (r) { return r.eff == null ? '—' : r.eff.toFixed(2); } },
      { k: 'goals', t: '年度目标', cls: 'num' }, { k: 'done', t: '已完成', cls: 'num' },
      { k: 'rate', t: '完成率', cls: 'num', r: function (r) { return bar(r.rate) + ' ' + pc(r.rate); } },
      { k: 'gEff', t: '人效比', cls: 'num', r: function (r) { return r.gEff == null ? '—' : '<b>' + r.gEff.toFixed(2) + '</b>'; } },
      { k: 'score', t: '绩效得分', cls: 'num', r: function (r) { return fmt(r.score, 2); } }
    ], deptRows, { sort: 'gEff', onEdit: function (r) { editDept(D.depts.filter(function (d) { return d.dept === r.dept; })[0]); } }),
      '人效比 = 已完成年度目标数 ÷ 科室人数 ｜ 双击行可改主任 / 编制人数');

    h += sec('个人负荷与产出（' + people.length + ' 人参与项目）', tbl('ppl', [
      { k: 'name', t: '姓名' }, { k: 'no', t: '工号', cls: 'ctr' }, { k: 'dept', t: '科室' },
      { k: 'pos', t: '岗位', r: function (r) { return '<span class="el">' + esc(r.pos) + '</span>'; } },
      { k: 'n', t: '参与项目数', cls: 'num' }, { k: 'goals', t: '负责年度目标', cls: 'num' },
      { k: 'done', t: '已完成', cls: 'num' },
      { k: 'rate', t: '完成率', cls: 'num', r: function (r) { return r.rate == null ? '—' : bar(r.rate) + ' ' + pc(r.rate); } },
      { k: 'projs', t: '项目', r: function (r) { return '<span class="el sm muted">' + esc(r.projs.join('、')) + '</span>'; } }
    ], people, { sort: 'n', onRow: function (r) { personDrill(r); },
        onEdit: function (r) { editPerson(D.people.filter(function (x) { return x.name === r.name; })[0] || r); } }));

    h += PMB.aiBox('staff', function () { return aiStaff(deptRows, people, best, worst, avgEff); });
    return h;
  }

  /* ---- 问题闭环（V6 pgIssues，类别 / 状态 / 责任部门改多选） ---- */
  function multiIssues() {
    var I = visIssues();
    var fcat = msVal(S.f.cat), fst = msVal(S.f.ist), fdept = msVal(S.f.idept);
    var fyear = msVal(S.f.iyear), fmonth = msVal(S.f.imonth), fperf = msVal(S.f.iperf);
    var rows = I.filter(function (r) {
      return msEq(fcat, r.cat || '') && msEq(fst, r.status || '') && msSub(fdept, r.respDept || '') &&
        msEq(fyear, yearOf(r.raiseYm)) && msEq(fmonth, monthOf(r.raiseYm)) &&
        msEq(fperf, r.inPerf || '');
    });
    var closed = I.filter(function (r) { return r.status === '已闭环'; });
    var cur = ym(S.asOf);
    var overdue = I.filter(function (r) { return r.status !== '已闭环' && r.targetYm && r.targetYm < cur; });
    var hi = I.filter(function (r) { return r.prio === '高' && r.status !== '已闭环'; });
    var cats = {}; I.forEach(function (r) { (cats[r.cat] = cats[r.cat] || []).push(r); });

    var h = '<div class="kpis">' +
      kpi('问题总数', fmt(I.length, 0), '截止 ' + S.asOf, '', '条', function () { issDrill('全部问题', I); }) +
      kpi('已闭环', fmt(closed.length, 0), '闭环率 ' + pc(I.length ? closed.length / I.length * 100 : 0),
          closed.length / (I.length || 1) >= .5 ? 'ok' : 'warn', '条', function () { issDrill('已闭环问题', closed); }) +
      kpi('高优先未闭环', fmt(hi.length, 0), '需重点督办', hi.length > 10 ? 'bad' : hi.length ? 'warn' : 'ok', '条',
          function () { issDrill('高优先级未闭环问题', hi); }) +
      kpi('滞后', fmt(overdue.length, 0), '目标闭环月已过', overdue.length ? 'bad' : 'ok', '条',
          function () { issDrill('滞后问题', overdue); }) +
      '</div>';

    var respDepts = zhSort(uniq(I.map(function (r) { return (r.respDept || '').split('、')[0]; }).filter(Boolean)));
    /* 状态取值照底单里实际写着的取。看板原来写死 ['进行中','已闭环']，底单里还有
       「持续跟进」这种自造的值，写死的话它们在这一页筛都筛不出来。 */
    var statuses = uniq(I.map(function (r) { return r.status; }).filter(Boolean));
    h += '<div class="flt">' +
      '<label>类别 ' + msel('cat', '全部类别', D.meta.issueCats) + '</label>' +
      '<label>状态 ' + msel('ist', '全部状态', statuses) + '</label>' +
      '<label>责任部门 ' + msel('idept', '全部部门', respDepts) + '</label>' +
      /* 按提出月筛。年和月各自独立：只勾 9月 就是看历年的 9 月。 */
      '<label>提出年 ' + msel('iyear', '全部年份', issueYears(I)) + '</label>' +
      '<label>提出月 ' + msel('imonth', '全部月份', ISSUE_MONTHS) + '</label>' +
      /* 选项只给「是 / 否」，不从数据里采：存量 50 条这一列全是空的，采样会得到一个空下拉。
         想找还没定的就清掉这个筛选看全量——空不是一个可选值，它是「这条还没人定」。 */
      '<label>纳入绩效考核 ' + msel('iperf', '全部', ['是', '否']) + '</label>' +
      (canEdit() ? '<button class="btn" onclick="newIssue()">+ 新增问题</button>' : '') +
      '<span class="rs muted">筛选出 <b>' + rows.length + '</b> 条' +
      ((fcat.length || fst.length || fdept.length || fyear.length || fmonth.length || fperf.length)
        ? ' <a href="javascript:;" onclick="mselClear(\'cat\',\'ist\',\'idept\',\'iyear\',\'imonth\',\'iperf\')">清除筛选</a>' : '') +
      '</span></div>';

    h += '<div class="grid2">' +
      sec('问题类别分布', chHBar(Object.keys(cats).map(function (c) {
        return { label: c, value: cats[c].length, onClick: function () { issDrill('类别：' + c, cats[c]); } };
      }).sort(by('value', true)), { dec: 0, lw: 120, rowh: 22 }), '点条看清单') +
      sec('闭环进度分布', chBar([
        { label: '已闭环', value: closed.length, color: '#2e9e6b', onClick: function () { issDrill('已闭环问题', closed); } },
        { label: '进行中', value: I.length - closed.length - overdue.length, color: '#4f91c9', onClick: function () { issDrill('进行中问题', I.filter(function (r) { return r.status !== '已闭环' && !(r.targetYm && r.targetYm < cur); })); } },
        { label: '滞后', value: overdue.length, color: '#d9534f', onClick: function () { issDrill('滞后问题', overdue); } }
      ], { h: 200, dec: 0 })) + '</div>';

    h += sec('问题台账（' + rows.length + ' 条）', tbl('iss', issCols(cur), rows,
      { sort: 'prio', onRow: function (r) { issDetail(r); }, onEdit: function (r) { editIssue(r); } }),
      '默认按优先级 高→低 ｜ 单击看详情，双击可编辑反馈进度');

    h += PMB.aiBox('issues', function () { return aiIssues(I, hi, overdue, closed, cats); });
    return h;
  }

  /* ---- 当前视图导出也要按多选过滤（V6 viewRows） ---- */
  function multiViewRows(type) {
    if (type === '项目主数据底单') {
      var big = msVal(S.f.big), sub = msVal(S.f.sub), cdept = msVal(S.f.cdept);
      var rows = visProjects();
      if (S.page === 'cost') rows = rows.filter(function (p) {
        return msEq(big, p.big) && msEq(sub, p.sub) && msSub(cdept, p.dept); });
      return rows;
    }
    if (type === '年度目标明细底单') {
      var fd = msVal(S.f.pdept), fg = msVal(S.f.pgoal);
      return visGoals().filter(function (g) {
        return msSub(fd, g.dept) && msEq(fg, g.goal); });
    }
    if (type === '问题闭环底单') {
      var cat = msVal(S.f.cat), st = msVal(S.f.ist), idept = msVal(S.f.idept);
      return visIssues().filter(function (r) {
        return msEq(cat, r.cat || '') && msEq(st, r.status || '') && msSub(idept, r.respDept || ''); });
    }
    if (type === '风险预警底单') return visRisks();
    if (type === '人员名册底单') {
      var sdept = msVal(S.f.sdept);
      return D.people.filter(function (p) { return msSub(sdept, p.dept); });
    }
    return D[IMPMAP[type].key] || [];
  }

  function multiSelectFilters() {
    /* 面板里勾一项就存一项、重画一次；MS_OPEN 让重画后面板还开着。
       点到面板外面直接收起，不走 render()，免得踩到正开着的弹窗。 */
    if (!window.pgProgress || !window.pgCost || !window.pgStaff || !window.pgIssues || !window.viewRows) return;
    injectMselCss();
    window.mselToggle = function (ev, k) {
      if (ev && ev.stopPropagation) ev.stopPropagation();
      MS_OPEN = MS_OPEN === k ? null : k;
      if (window.render) window.render();
    };
    window.mselPick = function (ev, k) {
      if (ev && ev.stopPropagation) ev.stopPropagation();
      var vals = [];
      var box = ev && ev.target && ev.target.closest ? ev.target.closest('.msel') : null;
      if (box && box.querySelectorAll) {
        [].forEach.call(box.querySelectorAll('input.mopt:checked'), function (cb) { vals.push(cb.value); });
      }
      S.f[k] = vals;
      save(); render();
    };
    window.mselAll = function (ev, k) {
      if (ev && ev.stopPropagation) ev.stopPropagation();
      S.f[k] = '';
      save(); render();
    };
    window.mselClear = function () {
      for (var i = 0; i < arguments.length; i++) S.f[arguments[i]] = '';
      save(); render();
    };
    document.addEventListener('click', function (ev) {
      if (!MS_OPEN) return;
      if (ev && ev.target && ev.target.closest && ev.target.closest('.msel')) return;
      MS_OPEN = null;
      if (document.querySelector) {
        var open = document.querySelector('.msel.open');
        if (open) open.className = open.className.replace(/\s*open\b/, '');
      }
    });
    window.pgProgress = function () { return cleanHTML(multiProgress()); };
    window.pgCost = function () { return cleanHTML(multiCost()); };
    window.pgStaff = function () { return cleanHTML(multiStaff()); };
    window.pgIssues = function () { return cleanHTML(multiIssues()); };
    window.viewRows = multiViewRows;
  }

  /* ---------- 13. 问题闭环：月份归一 + 进度与状态对齐 ---------- */

  /* 底单里的月份是从 Excel 另存 CSV 出来的：Excel 把「2026-08」当日期解析，导出时按自己
     的区域格式写回文本，同一列里就混进了 26-Aug / 26-9月 / 25-Oct 好几种写法。看板判逾期
     是 `targetYm < cur` 的字符串比较，'26-9月' < '2026-08' 为假 —— 那一行的逾期判定直接
     失效，界面上看不出任何异常。实测库里 50 行的提出月全是这种写法。

     归一：认得出的写法写成 YYYY-MM，认不出的原样留着 —— 宁可显示得怪，也不猜一个月份
     写进底单。载入时归一一次（显示用），导入落库前再归一一次：源文件就是这么写的，
     不在入口拦下来，下次导入又把它写回库。 */
  var MONTH_EN = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 };

  function ymText(year, month) {
    return (year >= 1900 && year <= 2999 && month >= 1 && month <= 12)
      ? year + '-' + (month < 10 ? '0' : '') + month : '';
  }

  function normYm(text) {
    var s = String(text == null ? '' : text).trim();
    if (!s) return '';
    var m = /^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*月?/.exec(s);      // 2026-08 / 2026年8月 / 2026-08-15
    if (m) return ymText(+m[1], +m[2]) || s;
    m = /^(\d{2})\s*[-/.]\s*(\d{1,2})\s*月?$/.exec(s);           // 26-8 / 26-9月
    if (m) return ymText(2000 + +m[1], +m[2]) || s;
    m = /^(\d{2})\s*[-/.]?\s*([A-Za-z]{3})/.exec(s);             // 26-Aug / 26Aug
    if (m) return ymText(2000 + +m[1], MONTH_EN[m[2].toLowerCase()]) || s;
    m = /^([A-Za-z]{3})[a-z]*\s*[-/.]?\s*(\d{2,4})$/.exec(s);    // Aug-26 / Aug 2026
    if (m) return ymText(+m[2] < 100 ? 2000 + +m[2] : +m[2], MONTH_EN[m[1].toLowerCase()]) || s;
    return s;
  }

  /* 进度 100% 就是干完了（2026-09-18 定）。只往「已闭环」一个方向改：拿「已闭环」反推
     100% 不成立 —— 带百分号的进度在导入时会被 num() 判成 null，那不是「没进度」。
     「已完成」和「已闭环」是同一件事的两种写法，底单里两种都有，一并归到「已闭环」：
     看板的闭环率只认后者，留着「已完成」它就是永远漏网的那一条。 */
  function normIssue(row) {
    if (!row) return row;
    var raise = normYm(row.raiseYm), target = normYm(row.targetYm);
    if (raise) row.raiseYm = raise;
    if (target) row.targetYm = target;
    var prog = window.num ? window.num(row.prog) : null;
    if (row.status !== '已闭环' && ((prog != null && prog >= 100) || row.status === '已完成')) {
      row.status = '已闭环';
    }
    return row;
  }

  function normalizeIssueData() {
    var rows = (window.D || {}).issues;
    if (Array.isArray(rows)) rows.forEach(normIssue);
  }

  /* ---------- 14. 负责人以项目主数据为准 ---------- */

  /* 年度目标 / 进度计划 / 风险这三张底单各自存了一份 owner，导入时是从项目主数据抄过来的。
     但改项目负责人只写 projects 一张表，这三张表还留着旧名字——2026-09-20 实测：PA280-A
     的负责人改成刘慕华之后，项目详情弹窗显示刘慕华，滞后清单里还是刘劲菲。
     受影响的不只是看着别扭：人员效率页是按 goals.owner 归属的（board.html 的
     `perPerson[g.owner]`），旧名字意味着这些目标一直算在前一个负责人头上。

     在载入时按 code 统一从 projects 取，而不是在编辑时级联写库：级联要求每一条写路径
     都记得这回事，漏一条就又不一致了；载入时归一只有这一处，而且对已经写歪的行立刻生效。
     D.projects 是当前可见范围内的那些，查不到项目的行保持原样。

     管的不只是负责人：项目名、大类、子类同样是派生列。2026-09-22 实测库里漂了 26 处——
     AV319 在年度目标里叫「AV319-AVACINCAPTAD PEGOL SODIUM玻璃体内注射液」、在项目详情里
     叫「VACINCAPTAD…」；另有 24 行的大类/子类是项目建好之后才补的，派生表还停在空值上，
     按子类筛选时这些项目一个都筛不出来。

     **哪几张表的哪几个字段跟着走，由服务端下发**（__BRIDGE__.derivedFromProject，
     就是 data/projects.py 的 DERIVED_FROM_PROJECT）。前端不再自己抄一份清单——抄了就会
     出现「后端加了字段、前端还是旧的那几个」，而且页面上看不出来。
     两个刻意的例外（nodes.owner 是节点负责人、dept 可以跨科室）写在那张表旁边。 */
  var DERIVED = B.derivedFromProject || {};

  function syncFromProjects() {
    var D = window.D || {};
    if (!Array.isArray(D.projects)) return;
    var master = {};
    D.projects.forEach(function (p) { if (p && p.code) master[p.code] = p; });
    Object.keys(DERIVED).forEach(function (name) {
      var rows = D[name];
      if (!Array.isArray(rows)) return;
      var fields = DERIVED[name] || [];
      rows.forEach(function (row) {
        var p = row && row.code ? master[row.code] : null;
        if (!p) return;                       // 查不到项目的行原样留着
        fields.forEach(function (f) {
          /* 主数据自己是空的就不覆盖：拿空值去盖派生表里已有的内容是净损失。
             AV319 那种「两边都有值但不一样」的，以主数据为准——它才是唯一真源。 */
          if (p[f] !== '' && p[f] != null && row[f] !== p[f]) row[f] = p[f];
        });
      });
    });
  }

  PMB.fixWording = fixWording;
  PMB.normIssue = normIssue;

  PMB.init.fixGoalCompletion = fixGoalCompletion;
  PMB.init.initMonthlyReport = initMonthlyReport;

  PMB.init.normalizeIssueData = normalizeIssueData;
  PMB.init.fixStaleHints = fixStaleHints;
  PMB.init.fixScopeDeadEnd = fixScopeDeadEnd;
  PMB.init.lockMonthlyFields = lockMonthlyFields;
  PMB.init.pinLatestMonth = pinLatestMonth;
  PMB.init.multiSelectFilters = multiSelectFilters;
  PMB.init.sortDepts = sortDepts;
  PMB.init.widenIssueDesc = widenIssueDesc;
  PMB.init.lockRoleSelector = lockRoleSelector;
  PMB.init.addLogout = addLogout;
  PMB.init.syncFromProjects = syncFromProjects;
})(window.__PMB__);
