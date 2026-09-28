/* 驾驶舱桥接层 · 项目主数据的页面入口。
 *
 * 问题 / 风险的删除按钮，以及数据中心页的「项目主数据管理」一节
 * （新增项目、带影响面预演的级联删除）。
 *
 * 共享状态与工具都在 bridge-core.js 的 window.__PMB__ 上；本文件只把自己的
 * 启动函数挂回 PMB.init，由 core 按固定顺序调用——顺序是承重的。
 */
(function (PMB) {
  'use strict';

  var BOOT = PMB.BOOT;
  var FLAGS = PMB.FLAGS;
  var ROW_KEYS = PMB.ROW_KEYS;
  var notify = PMB.notify;
  var post = PMB.post;
  var versionOf = PMB.versionOf;

  /* ---------- 8. 删除一行（问题 / 风险） ---------- */

  function addDeleteButton() {
    /* 看板只有「新增」和「编辑」，误建的一条问题原本永远去不掉，只能改描述遮盖。
       项目与年度目标来自整表导入，不给删除入口——要去掉就重导底单，服务端也这么判。 */
    [['editIssue', 'issues', '问题'], ['editRisk', 'risks', '风险']].forEach(function (spec) {
      var native = window[spec[0]];
      if (!native) return;
      window[spec[0]] = function (row) {
        var result = native.apply(this, arguments);
        injectDelete(spec[1], row, spec[2]);
        return result;
      };
    });
  }

  function rowKeyOf(dataset, row) {
    var list = (window.D || {})[dataset] || [];
    var index = list.indexOf(row);
    return index >= 0 ? (ROW_KEYS[dataset] || [])[index] : null;
  }

  function injectDelete(dataset, row, label) {
    if (!FLAGS.edit) return;                       // 没有编辑权限就没有删除权限
    var box = document.querySelector('#modal .bd');
    var rowKey = rowKeyOf(dataset, row);
    if (!box || !rowKey) return;
    var button = document.createElement('button');
    button.className = 'btn gh';
    button.type = 'button';
    button.textContent = '删除这条' + label;
    button.style.cssText = 'margin-left:8px;border-color:#d9534f;color:#d9534f';
    button.onclick = function () {
      /* 删除不可逆（页面上再也看不到），必须问一句——看板其它地方都没有二次确认，
         但那些都是改值，改错了还能再改回来。 */
      if (!window.confirm('确认删除这条' + label + '？删除后页面上不再显示。')) return;
      var index = (ROW_KEYS[dataset] || []).indexOf(rowKey);
      var version = versionOf(dataset, index);
      post('/api/rows/' + encodeURIComponent(dataset) + '/' + encodeURIComponent(rowKey) +
        (version == null ? '' : '?version=' + version), { __method: 'DELETE', data: null })
        .then(function () {
          notify('已删除');
          setTimeout(function () { location.reload(); }, 600);
        });
    };
    box.appendChild(button);
  }

  /* ---------- 8c. 从项目详情点进去的弹窗，给一条回去的路 ---------- */

  /* 弹窗只有一个 #modal。在项目详情里点「编辑」，编辑框把详情整个盖掉了，
     关掉就回不去——得重新找到那个项目再点开。新增那条已经在 bridge-grid 的 addRow 里
     给了按钮（四个入口共用一处）；编辑这几个是 board.html 的函数，拿不到「我从哪儿来」，
     所以在这儿记一笔：项目详情打开时把项目号记下来，编辑框盖上去之前再取出来。 */
  var LAST_PROJECT = '';
  var PROJ_TITLE = /^项目详情 · (.+)$/;

  function trackProjectModal() {
    var nativeModal = window.modal;
    if (!nativeModal) return;
    window.modal = function (title) {
      var hit = PROJ_TITLE.exec(String(title == null ? '' : title));
      LAST_PROJECT = hit ? hit[1] : '';
      return nativeModal.apply(this, arguments);
    };
  }

  function injectBack(code) {
    var box = document.querySelector('#modal .bd');
    if (!box) return;
    var button = document.createElement('button');
    button.className = 'btn gh';
    button.type = 'button';
    button.textContent = '← 返回项目详情';
    button.style.cssText = 'margin-left:8px';
    button.onclick = function () { if (window.projModal) window.projModal(code); };
    box.appendChild(button);
  }

  function addBackToProject() {
    trackProjectModal();
    ['editGoal', 'editIssue', 'editDev', 'editRisk'].forEach(function (name) {
      var native = window[name];
      if (!native) return;
      window[name] = function () {
        /* 先取再调：native 里那次 modal() 会把 LAST_PROJECT 清掉。 */
        var from = LAST_PROJECT;
        var result = native.apply(this, arguments);
        if (from) injectBack(from);
        return result;
      };
    });
  }

  /* ---------- 8b. 项目主数据：新增与删除 ---------- */

  /* 建项目原本只有一条路：下载模板 → 填一行 → 整表导入。导入走的是「按主键增改」，
     文件里出现的新代码会直接 push 成新行——这个能力一直都在，只是没有入口。所以
     新增按同一个权限位（导入 / 导出底单）开一个入口，不放大任何人的能力；服务端
     另外要求新项目必须落在自己的可见范围内，科室主任只能建本科室的。

     删除是新能力：projects 原本不在 DELETABLE_DATASETS 里，误建的项目去不掉。
     服务端做级联软删，前端负责在按下去之前把影响面摊开——没有具体数字的确认框
     等于没有确认框。 */

  var PM_LABELS = {
    tasks: '进度计划', goals: '年度目标', nodes: '关键节点',
    issues: '问题', risks: '风险', monthly: '月度累计支出', cost: '成本底单'
  };

  function pmPhrases(map) {
    return Object.keys(map || {}).filter(function (k) { return map[k]; })
      .map(function (k) { return (PM_LABELS[k] || k) + ' ' + map[k] + ' 条'; });
  }

  function pmSum(map) {
    return Object.keys(map || {}).reduce(function (n, k) { return n + map[k]; }, 0);
  }

  function deleteProjectFlow(code, name) {
    if (!FLAGS.projectAdmin) { notify('删除项目会连同它的进度、目标、问题与风险一起移除，只有管理员和 PMO 能做。'); return; }
    fetch('/api/projects/impact?code=' + encodeURIComponent(code), { credentials: 'same-origin' })
      .then(function (response) {
        if (!response.ok) {
          return response.json().catch(function () { return {}; }).then(function (body) {
            throw new Error(body.detail || ('HTTP ' + response.status));
          });
        }
        return response.json();
      })
      .then(function (impact) { confirmDeleteProject(code, name, impact); })
      .catch(function (error) { notify('算不出这个项目的影响范围：' + error.message, true); });
  }

  function confirmDeleteProject(code, name, impact) {
    var goes = pmPhrases(impact.delete);
    var kmN = pmSum(impact.km);
    if (kmN) goes.push('关键指标台账 ' + kmN + ' 条');
    var stays = pmPhrases(impact.keep);

    var h = '<div class="sumbar">将删除项目 <b>' + window.esc(code) + '</b>　' +
      window.esc(name || impact.name || '') + '</div>';
    h += '<div class="hint" style="border-left:3px solid #d9534f">' +
      '<b>一并移除</b>：' + (goes.length ? goes.join('、') : '这个项目名下没有关联数据') +
      '</div>';
    if (stays.length) {
      /* 「孤儿行」是我们内部的叫法，写给业务看只会让人以为数据出了问题。
         对他们成立的是两件事：钱还在账上、总数不变，只是不再按这个项目算。 */
      h += '<div class="hint" style="margin-top:8px"><b>保留不动</b>：' + stays.join('、') +
        '。<br>这些支出仍留在财务底单上，全所「年度已使用」的总数不变，' +
        '只是不再计入这个项目名下。</div>';
    }
    /* 只说后果，不说机制：留没留快照、能不能从库里捞，是我们自己的事，
       业务这边看了只会犯嘀咕。对他们成立的事实只有一条——在页面上恢复不了。 */
    h += '<div class="hint" style="margin-top:8px">' +
      '删除后<b>无法在页面上恢复</b>，请确认项目代码没点错。</div>';
    h += '<div style="margin-top:12px">' +
      '<button class="btn" id="pmDelGo" style="background:#d9534f;border-color:#d9534f" onclick="fire(\'' +
      window.reg(function () { doDeleteProject(code); }) + '\')">确认删除 ' + window.esc(code) +
      '</button> ' +
      '<button class="btn gh" onclick="fire(\'' +
      window.reg(function () { if (window.closeModal) window.closeModal(); }) + '\')">取消</button>' +
      '</div>';
    window.modal('删除项目 · ' + code, h, true);
  }

  function doDeleteProject(code) {
    /* 按下就禁掉：成功之后还要等 700ms 才 reload，这段时间里按钮仍在页面上，
       手快点第二下就是第二个 DELETE。软删幂等，重复请求不会多删东西，但第二个
       多半撞 404，弹一个「删除失败」出来——明明删成功了却报错，最没必要。 */
    var button = document.getElementById('pmDelGo');
    if (button) {
      if (button.disabled) return;
      button.disabled = true;
      button.textContent = '删除中…';
      button.style.opacity = '.6';
      button.style.cursor = 'not-allowed';
    }
    post('/api/projects?code=' + encodeURIComponent(code), { __method: 'DELETE', data: null })
      .then(function () {
        if (window.closeModal) window.closeModal();
        notify('已删除项目 ' + code + '，正在刷新…');
        setTimeout(function () { location.reload(); }, 700);
      }, function () {
        /* 失败要把按钮放回去，否则弹窗还开着但什么也点不动，只能刷新页面。
           这里不再往外抛：post 自己已经 catch 过、也提示过了，再抛就是一个没人接的 rejection。 */
        if (button) {
          button.disabled = false;
          button.textContent = '确认删除 ' + code;
          button.style.opacity = '';
          button.style.cursor = '';
        }
      });
  }

  PMB.init.addDeleteButton = addDeleteButton;
  PMB.init.addBackToProject = addBackToProject;
  /* 网格页的项目删除按钮借这条流程用：影响面要先摊开再确认，抄第二份迟早漂。 */
  PMB.deleteProjectFlow = deleteProjectFlow;
})(window.__PMB__);
