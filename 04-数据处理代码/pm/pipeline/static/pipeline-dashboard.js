    function projectMembers(project) {
      const names = String(project.team_member_names || '').split('、').map(name => name.trim()).filter(Boolean);
      let userIds = [];
      try {
        const parsed = JSON.parse(project.team_member_user_ids_json || '[]');
        userIds = Array.isArray(parsed) ? parsed : [];
      } catch (_error) {}
      return names.map((name, index) => ({ name, userId: userIds[index] || null }));
    }
    function personProjects(member) {
      const userId = member.memberUserId || null;
      return data.projects.filter(project => projectMembers(project).some(projectMember => (
        userId ? projectMember.userId === userId : !projectMember.userId && projectMember.name === member.memberName
      ))).sort((left, right) => String(left.project_code).localeCompare(String(right.project_code), 'zh-CN'));
    }
    function qualityIssues() {
      const quality = data.sync.quality || {};
      const people = data.people || {};
      const issues = [];
      const add = (count, text) => { if (number(count)) issues.push(number(count) + text); };
      add(quality.formulation_stage_missing_count, ' 个制剂项目尚未填写项目阶段');
      add(quality.api_stage_missing_count, ' 个原料药或辅料项目尚未填写项目阶段');
      add(quality.f3_unmatched_project_count, ' 条费用记录未找到对应项目');
      add(quality.f2_unmatched_project_count, ' 条项目更新未找到对应项目');
      add(quality.f5_duplicate_product_code_count, ' 个原料药项目存在重复记录，系统已保留最新记录');
      add(quality.f1_duplicate_project_code_count, ' 个项目编号存在重复记录，系统已保留最新修改记录');
      add(quality.f8_duplicate_instance_id_count, ' 条问题记录出现重复来源实例，系统已保留最新修改记录');
      add(quality.f9_duplicate_instance_id_count, ' 条风险记录出现重复来源实例，系统已保留最新修改记录');
      add(quality.f8_missing_instance_id_count, ' 条问题记录缺少来源实例 ID，未进入看板');
      add(quality.f9_missing_instance_id_count, ' 条风险记录缺少来源实例 ID，未进入看板');
      add(quality.f8_unmatched_project_count, ' 条问题记录未精确匹配 F1 项目代码');
      add(quality.f9_unmatched_project_count, ' 条风险记录未精确匹配 F1 项目代码');
      add(people.missingPersonnelProjectCount, ' 项未配置工艺、质量、药理人员');
      add(people.missingOwnerProjectCount, ' 项未配置负责人');
      add(people.missingDepartmentProjectCount, ' 项未配置负责科室');
      return issues;
    }
    function appendOptions(id, values, firstOption) {
      const control = $(id);
      control.innerHTML = '';
      const start = document.createElement('option');
      start.value = '';
      start.textContent = firstOption;
      control.append(start);
      projectOptions(values).forEach(value => {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = value;
        control.append(option);
      });
    }
    function filteredProjects() {
      const term = state.search.trim().toLowerCase();
      return data.projects.filter(project => (
        (!state.domain || projectDomain(project) === state.domain) &&
        (!state.type || project.project_type === state.type) &&
        (!state.planStage || project.project_status === state.planStage) &&
        (!state.status || project.project_status === state.status) &&
        (!state.health || project.health === state.health) &&
        (!term || projectSearchText(project).includes(term))
      ));
    }
    function projectMilestoneSummary(project) {
      const milestones = Array.isArray(project.milestones) ? project.milestones : [];
      const completed = milestones.filter(item => number(item.is_completed)).length;
      const current = milestones.find(item => number(item.is_current));
      return {
        completed, total: milestones.length, current,
        progress: milestones.length ? completed / milestones.length : null
      };
    }
    function projectSortValue(project, key) {
      if (key === 'milestone_progress') return projectMilestoneSummary(project).progress;
      if (key === 'health') return ({ GREEN: 1, YELLOW: 2, RED: 3, UNKNOWN: 4 })[project.health] || 5;
      return project[key];
    }
    function sortedProjects(projects) {
      const { key, direction } = state.projectSort;
      return projects.slice().sort((left, right) => {
        const leftValue = projectSortValue(left, key);
        const rightValue = projectSortValue(right, key);
        const leftMissing = leftValue === null || leftValue === undefined || leftValue === '';
        const rightMissing = rightValue === null || rightValue === undefined || rightValue === '';
        if (leftMissing !== rightMissing) return leftMissing ? 1 : -1;
        if (leftMissing) return 0;
        const leftNumber = Number(leftValue);
        const rightNumber = Number(rightValue);
        const comparison = Number.isFinite(leftNumber) && Number.isFinite(rightNumber)
          ? leftNumber - rightNumber
          : String(leftValue).localeCompare(String(rightValue), 'zh-CN');
        return direction === 'asc' ? comparison : -comparison;
      });
    }
    function renderProjectSortHeaders() {
      document.querySelectorAll('[data-project-sort]').forEach(button => {
        const active = button.dataset.projectSort === state.projectSort.key;
        const direction = active ? state.projectSort.direction : 'none';
        button.setAttribute('aria-sort', direction === 'asc' ? 'ascending' : (direction === 'desc' ? 'descending' : 'none'));
        button.querySelector('.sort-indicator').textContent = direction === 'asc' ? '↑' : (direction === 'desc' ? '↓' : '↕');
      });
    }
    function openProject(code) {
      const project = data.projects.find(item => item.project_code === code);
      if (!project) return;
      if ($('person-dialog').classList.contains('open')) closePerson(false);
      lastFocusedElement = document.activeElement;
      $('modal-title').textContent = text(project.project_name);
      $('modal-chips').innerHTML = '<span class="tag tag-blue">' + esc(project.project_code) + '</span><span class="tag">' + esc(project.project_type) + '</span><span class="tag">' + esc(project.project_status) + '</span>' + projectHealthTag(project);
      const detail = (label, value) => '<div class="detail"><label>' + esc(label) + '</label><b title="' + esc(value) + '">' + esc(value) + '</b></div>';
      const cost = (label, value) => '<div class="cost-item"><label>' + esc(label) + '</label><b>' + esc(value) + '</b></div>';
      const milestoneList = project.milestones || [];
      const milestoneState = item => number(item.is_completed) ? 'done' : (number(item.is_current) ? 'current' : '');
      const milestoneSegments = milestoneList.map(item => '<i class="seg ' + milestoneState(item) + '" title="' + esc(text(item.milestone_name) + ' · ' + displayDate(item.target_date)) + '"></i>').join('');
      const milestoneAxis = milestoneList.map(item => '<span class="' + milestoneState(item) + '">' + esc(item.milestone_name) + (number(item.is_current) ? '（下一个）' : '') + '</span>').join('');
      const completedMilestones = milestoneList.filter(item => number(item.is_completed)).length;
      $('modal-body').innerHTML =
        '<div class="detail-grid">' +
        detail('项目编码', project.project_code) + detail('项目类型', project.project_type) +
        detail('当前状态', project.project_status) + detail('状态来源', sourceLabel(project)) +
         detail('负责人', project.owner_name) +
        detail('项目成员', project.team_member_names) + detail('团队人数', project.team_size === null || project.team_size === undefined ? '未配置' : project.team_size + ' 人') +
        detail('立项通过时间', displayDate(project.project_started_at)) + '</div>' +
        '<h3 class="modal-section">成本执行</h3><div class="cost-grid">' +
        cost('累计预算（万元）', money(project.approved_budget_yuan)) +
        cost('累计实际使用（万元）', money(project.actual_usage_yuan)) +
         cost('累计差额（万元）', signedMoney(project.overspend_yuan)) +
        cost('预算使用率', rate(project.budget_usage_rate)) + '</div>' +
        '<h3 class="modal-section">最近一次项目更新</h3><p class="update">填报周期：' + esc(project.latest_update_period) + '\n改进措施：' + esc(project.latest_corrective_action) + '</p>' +
        '<h3 class="modal-section">项目节点进度</h3><p class="update">已完成 ' + completedMilestones + ' / ' + number(milestoneList.length) + ' 个节点；第一个未完成节点为下一节点。</p>' + (milestoneList.length ? '<div class="milestone-progress"><div class="milestone-bar" role="img" aria-label="项目节点进度，已完成 ' + completedMilestones + ' / ' + milestoneList.length + ' 个节点">' + milestoneSegments + '</div><div class="milestone-axis">' + milestoneAxis + '</div></div>' : '<p class="update">尚未配置项目计划节点。</p>') +
        '<p class="source-note">页面展示最近一次同步的数据。数据更新时间：' + esc(displayDateTime((data.sync || {}).publishedAt)) + '。</p>';
      $('project-dialog').classList.add('open');
      $('project-dialog').setAttribute('aria-hidden', 'false');
      $('modal-close').focus();
    }
    function closeProject() {
      $('project-dialog').classList.remove('open');
      $('project-dialog').setAttribute('aria-hidden', 'true');
      if (lastFocusedElement && typeof lastFocusedElement.focus === 'function') lastFocusedElement.focus();
    }
    function openPerson(key) {
      const member = (data.people.memberRows || []).find(item => memberKey(item) === key);
      if (!member) return;
      lastPersonFocusedElement = document.activeElement;
      const projects = personProjects(member);
      const detail = (label, value) => '<div class="detail"><label>' + esc(label) + '</label><b title="' + esc(value) + '">' + esc(value) + '</b></div>';
      const projectRows = projects.length ? projects.map(project => '<tr class="project-row" role="button" tabindex="0" data-project-code="' + esc(project.project_code) + '" aria-label="查看 ' + esc(project.project_name) + ' 项目详情"><td><span class="project-name">' + esc(project.project_name) + '</span><span class="project-code">' + esc(project.project_code) + '</span></td><td>' + esc(project.project_type) + '</td><td>' + esc(project.project_status) + '</td><td>' + projectHealthTag(project) + '</td></tr>').join('') : '<tr><td colspan="4" class="data-note">当前快照未找到该成员关联的项目。</td></tr>';
      const identityNote = member.memberUserId ? '按钉钉人员 ID 精确关联项目。' : '该成员缺少人员 ID，项目仅按姓名关联；同名人员可能无法区分。';
      $('person-modal-title').textContent = text(member.memberName) + '｜负责项目';
      $('person-modal-chips').innerHTML = '<span class="tag tag-blue">' + esc(member.departmentName) + '</span>' + (member.memberUserId ? '<span class="tag">人员 ID 已匹配</span>' : '<span class="tag tag-amber">人员 ID 待补</span>');
      $('person-modal-body').innerHTML = '<div class="detail-grid">' +
        detail('所属科室', member.departmentName) + detail('在研项目数', number(member.activeProjectCount) + ' 项') +
        detail('全部项目数', number(member.projectCount) + ' 项') + detail('成本风险项目', number(member.riskProjectCount) + ' 项') +
        '</div><h3 class="modal-section">负责项目（' + projects.length + ' 项）</h3><div class="table-wrap"><table><thead><tr><th>项目</th><th>类型</th><th>当前状态</th><th>成本情况</th></tr></thead><tbody>' + projectRows + '</tbody></table></div><p class="source-note">' + esc(identityNote) + ' 点击项目可继续查看项目详情。</p>';
      $('person-dialog').classList.add('open');
      $('person-dialog').setAttribute('aria-hidden', 'false');
      $('person-modal-close').focus();
    }
    function closePerson(restoreFocus = true) {
      $('person-dialog').classList.remove('open');
      $('person-dialog').setAttribute('aria-hidden', 'true');
      if (restoreFocus && lastPersonFocusedElement && typeof lastPersonFocusedElement.focus === 'function') lastPersonFocusedElement.focus();
    }
    function renderDirectiveList(rows) {
      const target = $('directive-list');
      target.innerHTML = rows && rows.length ? rows.map(row => '<article class="followup-card"><div class="followup-card-head"><div><h2>' + esc(row.authorName || '未署名') + '</h2><div class="followup-card-meta">' + esc(displayDateTime(row.createdAt)) + '</div></div></div><div class="followup-description">' + esc(row.content || '') + '</div></article>').join('') : '<div class="followup-empty">暂时没有已保存的批示。</div>';
    }
    async function loadDirectives() {
      try {
        const response = await fetch('/api/v1/pipeline/directives', { credentials: 'same-origin' });
        if (!response.ok) throw new Error('批示读取失败');
        renderDirectiveList(await response.json());
      } catch (_error) {
        renderDirectiveList([]);
        $('directive-status').textContent = '最近批示暂时无法读取。';
      }
    }
    function openDirective() {
      $('directive-dialog').classList.add('open');
      $('directive-dialog').setAttribute('aria-hidden', 'false');
      $('directive-status').textContent = '';
      $('directive-input').focus();
      loadDirectives();
    }
    function closeDirective() {
      $('directive-dialog').classList.remove('open');
      $('directive-dialog').setAttribute('aria-hidden', 'true');
    }
    async function submitDirective(event) {
      event.preventDefault();
      const input = $('directive-input');
      const submit = $('directive-submit');
      const content = input.value.trim();
      if (!content) return;
      submit.disabled = true;
      $('directive-status').textContent = '正在保存…';
      try {
        const response = await fetch('/api/v1/pipeline/directives', {
          method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ content })
        });
        if (!response.ok) throw new Error('批示保存失败');
        input.value = '';
        $('directive-status').textContent = '已保存';
        loadDirectives();
      } catch (_error) {
        $('directive-status').textContent = '保存失败，请稍后重试。';
      } finally {
        submit.disabled = false;
      }
    }
    function projectTableRow(project) {
      const usageClass = project.health === 'RED' ? 'usage-risk' : '';
      const milestone = projectMilestoneSummary(project);
      const nodeLabel = milestone.current
        ? '下一节点：' + text(milestone.current.milestone_name)
        : (milestone.total && milestone.completed === milestone.total ? '全部节点已完成' : '暂无节点计划');
      const nodeProgress = milestone.total ? milestone.completed / milestone.total * 100 : 0;
      return '<tr class="project-row" role="button" tabindex="0" data-project-code="' + esc(project.project_code) + '" aria-label="查看 ' + esc(project.project_name) + ' 项目详情">' +
        '<td><span class="project-code">' + esc(project.project_code) + '</span></td>' +
        '<td><span class="project-name">' + esc(project.project_name) + '</span><span class="project-code">' + esc(project.treatment_area) + '</span></td>' +
        '<td><span class="tag tag-blue">' + esc(project.project_type) + '</span></td>' +
        '<td>' + esc(project.project_status) + '<span class="stage-label">' + esc(sourceLabel(project)) + '</span></td>' +
        '<td><div class="project-node"><span>' + milestone.completed + ' / ' + milestone.total + ' 节点</span><div class="stage-mini-track"><i style="width:' + limitedPercent(nodeProgress) + '%"></i></div><em>' + esc(nodeLabel) + '</em></div></td>' +
        '<td>' + projectHealthTag(project) + '</td><td>' + esc(project.owner_name) + '</td>' +
        '<td class="align-right">' + money(project.approved_budget_yuan) + '</td><td class="align-right ' + usageClass + '">' + money(project.actual_usage_yuan) + '</td><td class="align-right ' + usageClass + '">' + esc(rate(project.budget_usage_rate)) + '</td></tr>';
    }
    function renderProjectTable() {
      const projects = sortedProjects(filteredProjects());
      $('project-rows').innerHTML = projects.map(projectTableRow).join('');
      $('projects-empty').classList.toggle('hidden', projects.length !== 0);
      $('project-count').textContent = projects.length + ' / ' + data.projectCount + ' 个项目';
      renderProjectSortHeaders();
    }
    function renderOrbit() {
      return;
    }
    function renderHealth() {
      const counts = data.overview.health.costCounts || {};
      const rows = [
        ['GREEN', '成本正常'], ['YELLOW', '需要关注'], ['RED', '严重风险'], ['UNKNOWN', '预算待配置']
      ];
      $('health-distribution').innerHTML = rows.map(item => {
        const meta = health(item[0]);
        return '<div class="health-item"><i class="health-dot" style="background:' + meta.color + '"></i><div><strong>' + item[1] + '</strong><span>' + meta.description + '</span></div><b>' + number(counts[item[0]]) + '</b></div>';
      }).join('');
      $('health-foot').innerHTML = rows.filter(item => number(counts[item[0]]) > 0).map(item => '<i title="' + esc(item[1]) + ' ' + number(counts[item[0]]) + ' 项" style="flex:' + number(counts[item[0]]) + ';background:' + health(item[0]).color + '"></i>').join('');
    }
    function renderWarningSummary() {
      const counts = data.overview.health.costCounts || {};
      const issues = qualityIssues();
      $('warning-red-count').innerHTML = number(counts.RED) + '<small>项</small>';
      $('warning-yellow-count').innerHTML = number(counts.YELLOW) + '<small>项</small>';
      $('warning-unknown-count').innerHTML = number(counts.UNKNOWN) + '<small>项</small>';
      $('warning-quality-count').innerHTML = issues.length + '<small>条</small>';
      $('warning-quality-detail').textContent = issues.length ? '请查看下方数据完整性提示' : '当前未发现待补数据项';
    }
    function budgetRows(rows) {
      if (!rows.length) return '<p class="data-note">暂无可汇总的预算数据。</p>';
      return rows.map(item => {
        const usage = item.usageRate;
        const isRisk = usage !== null && number(usage) > 1;
        return '<div class="budget-row ' + (isRisk ? 'risk' : '') + '"><strong>' + esc(item.projectType) + '（' + number(item.projectCount) + '）</strong><span>' + money(item.actualYuan) + ' / ' + money(item.budgetYuan) + '</span><div class="budget-bar"><i style="width:' + limitedPercent(number(usage) * 100) + '%"></i></div></div>';
      }).join('');
    }
    function focusRows(rows) {
      if (!rows.length) return '<tr><td colspan="6" class="data-note">当前快照没有超支项目。</td></tr>';
       return rows.slice(0, 5).map(item => '<tr class="project-row" role="button" tabindex="0" data-project-code="' + esc(item.project_code) + '" aria-label="查看 ' + esc(item.project_name) + ' 项目详情"><td><span class="project-name">' + esc(item.project_name) + '</span><span class="project-code">' + esc(item.project_code) + '</span></td><td>' + esc(item.project_status) + '</td><td>' + esc(item.owner_name) + '</td><td>' + projectHealthTag(item) + '</td><td class="align-right">' + esc(rate(item.budget_usage_rate)) + '</td><td class="align-right usage-risk">' + signedMoney(item.overspend_yuan) + '</td></tr>').join('');
    }
    function renderOverview() {
      const completion = data.overview.stageCompletion || {};
      const cost = data.cost || {};
      const counts = data.overview.health.costCounts || {};
      const metrics = data.overview.metrics || {};
      $('metric-total').innerHTML = number(data.projectCount) + '<small>项</small>';
      $('metric-active').innerHTML = number(metrics.activeProjectCount) + '<small>项</small>';
      $('metric-approved').innerHTML = number(metrics.approvedProjectCount) + '<small>项</small>';
      $('metric-progress-red').innerHTML = metrics.progressRedProjectCount === null || metrics.progressRedProjectCount === undefined ? '--<small>项</small>' : number(metrics.progressRedProjectCount) + '<small>项</small>';
      $('metric-active-sub').innerHTML = '当前快照中的全部项目';
      const completionByDomain = completion.byDomain || {};
      const formulationCompletion = completionByDomain['制剂'] || completion;
      const rawCompletion = completionByDomain['原料药/辅料'] || {};
      const completionText = item => item.rate === null || item.rate === undefined ? '--' : (number(item.rate) * 100).toFixed(1) + '%';
      $('metric-completion').classList.add('metric-dual');
      $('metric-completion').innerHTML = '<span class="metric-dual-item">制剂 <b>' + completionText(formulationCompletion) + '</b></span><span class="metric-dual-item">原料药/辅料 <b>' + completionText(rawCompletion) + '</b></span>';
      $('metric-completion-sub').innerHTML = '制剂完成 <strong>' + number(formulationCompletion.completedProjectCount) + ' 项</strong>；原料药/辅料完成 <strong>' + number(rawCompletion.completedProjectCount) + ' 项</strong>';
      $('metric-budget').innerHTML = money(cost.budgetYuan) + '<small>万元</small>';
      $('metric-actual').innerHTML = money(cost.actualYuan) + '<small>万元</small>';
      $('metric-usage').innerHTML = (cost.usageRate === null || cost.usageRate === undefined ? '--' : (number(cost.usageRate) * 100).toFixed(1)) + '<small>%</small>';
      $('metric-usage-bar').style.width = limitedPercent(number(cost.usageRate) * 100) + '%';
      $('metric-budget-sub').innerHTML = '预算 <strong>' + money(cost.budgetYuan) + ' 万元</strong>';
      $('focus-projects').innerHTML = focusRows(cost.topOverspend || []);
      $('overview-budget-by-type').innerHTML = budgetRows(cost.byType || []);
      renderHealth();
    }
    function renderStageBars() {
      const bars = data.overview.stageBars || {};
      ['制剂', '原料药/辅料'].forEach((domain, index) => {
        const target = index ? $('raw-stage-bars') : $('formulation-stage-bars');
        const rows = bars[domain] || [];
        const max = Math.max(1, ...rows.map(item => number(item.projectCount)));
        target.innerHTML = rows.length ? rows.map(item => '<button class="distribution-row stage-filter-row" type="button" data-stage-filter="' + esc(item.stageName) + '" data-stage-domain="' + esc(domain) + '"><span>' + esc(item.stageName) + '</span><div class="track"><i style="width:' + limitedPercent(number(item.projectCount) / max * 100) + '%"></i></div><b>' + number(item.projectCount) + '</b></button>').join('') : '<p class="data-note">当前没有已配置阶段的项目。</p>';
      });
    }
    const progressMilestones = [
      ['formulation', '处方工艺'], ['nonclinical', '非临床研究'], ['clinical', '临床研究'],
      ['validation', '工艺验证'], ['registration', '注册申报'], ['supplement', '发补回复'], ['approval', '产品获批']
    ];
    function progressColumnCode(project) {
      const current = (project.milestones || []).find(item => number(item.is_current));
      if (current && current.milestone_code) return current.milestone_code;
      const milestones = project.milestones || [];
      if (milestones.length && milestones.every(item => number(item.is_completed))) return 'approval';
      return 'unclassified';
    }
    function renderStageBoard() {
      const projects = data.projects.slice().sort((left, right) => String(left.project_code).localeCompare(String(right.project_code), 'zh-CN'));
      const groups = { '制剂': [], '原料药/辅料': [] };
      projects.forEach(project => groups[projectDomain(project)].push(project));
      const renderCard = project => {
        const completed = (project.milestones || []).filter(item => number(item.is_completed)).length;
        const total = (project.milestones || []).length;
        const next = (project.milestones || []).find(item => number(item.is_current));
        const riskClass = project.health === 'RED' ? 'risk' : (project.health === 'YELLOW' ? 'watch' : '');
        return '<button class="kanban-card ' + riskClass + '" type="button" data-project-code="' + esc(project.project_code) + '"><h3>' + esc(project.project_name) + '</h3><p>' + esc(project.project_code) + ' · ' + esc(project.project_status) + '</p><div class="stage-mini-track"><i style="width:' + limitedPercent(completed / Math.max(1, total) * 100) + '%"></i></div><footer><span>' + completed + ' / ' + total + ' 节点已完成</span><span>' + esc(next ? '下一节点：' + next.milestone_name : '全部节点已完成') + '</span></footer></button>';
      };
      const renderDomain = (domain, items) => {
        const columns = {};
        progressMilestones.forEach(([code, name]) => { columns[code] = { name, projects: [] }; });
        columns.unclassified = { name: '节点未识别', projects: [] };
        items.forEach(project => {
          const code = progressColumnCode(project);
          (columns[code] || columns.unclassified).projects.push(project);
        });
        const visibleColumns = progressMilestones.map(([code]) => code).concat(columns.unclassified.projects.length ? ['unclassified'] : []);
        return '<section class="progress-domain-group"><div class="progress-domain-head"><h3>' + esc(domain) + '计划节点</h3><span>' + items.length + ' 个项目</span></div><div class="kanban">' + visibleColumns.map(code => '<section class="kanban-column"><header class="kanban-head"><h2>' + esc(columns[code].name) + '</h2><span>' + columns[code].projects.length + '</span></header>' + (columns[code].projects.length ? columns[code].projects.map(renderCard).join('') : '<p class="data-note">暂无项目</p>') + '</section>').join('') + '</div></section>';
      };
      $('stage-board').innerHTML = Object.entries(groups).map(([domain, items]) => renderDomain(domain, items)).join('');
      $('stage-board-note').innerHTML = '<strong>说明：</strong>上方条形图按 F1 当前项目阶段统计；下方两套计划节点看板按实际填写日期边界划分已完成、下一节点和未开始，二者不是同一口径。';
      renderStageBars();
    }
    function renderCost() {
      const cost = data.cost || {};
      $('cost-budget').innerHTML = money(cost.budgetYuan) + '<small>万</small>';
      $('cost-actual').innerHTML = money(cost.actualYuan) + '<small>万</small>';
      $('cost-actual-sub').innerHTML = '计划投入使用率 <strong>' + esc(rate(cost.usageRate)) + '</strong>';
      $('cost-overspend').innerHTML = signedMoney(cost.overspendYuan) + '<small>万</small>';
      $('cost-overspend-sub').innerHTML = '正数为超支，负数为预算结余';
      $('cost-usage').innerHTML = (cost.usageRate === null || cost.usageRate === undefined ? '--' : (number(cost.usageRate) * 100).toFixed(1)) + '<small>%</small>';
      $('cost-usage-bar').style.width = limitedPercent(number(cost.usageRate) * 100) + '%';
      renderWarningSummary();
      $('cost-by-type').innerHTML = budgetRows(cost.byType || []);
      const top = cost.topOverspend || [];
      $('cost-insights').innerHTML =
        '<div class="health-item"><i class="health-dot" style="background:#dd4b55"></i><div><strong>超支项目</strong><span>预算使用率超过 120% 的项目</span></div><b>' + number(cost.riskProjectCount) + '</b></div>' +
        '<div class="health-item"><i class="health-dot" style="background:#dd900d"></i><div><strong>预算差额</strong><span>实际支出 − 计划投入</span></div><b>' + signedMoney(cost.overspendYuan) + '</b></div>' +
        '<div class="health-item"><i class="health-dot" style="background:#1677ff"></i><div><strong>超支清单</strong><span>实际花费已按项目编码核对</span></div><b>' + top.length + '</b></div>';
      $('cost-risk-rows').innerHTML = top.length ? top.map(item => '<tr class="project-row" role="button" tabindex="0" data-project-code="' + esc(item.project_code) + '" aria-label="查看 ' + esc(item.project_name) + ' 项目详情"><td><span class="project-name">' + esc(item.project_name) + '</span><span class="project-code">' + esc(item.project_code) + '</span></td><td>' + esc(item.project_type) + '</td><td>' + esc(item.project_status) + '</td><td>' + esc(item.owner_name) + '</td><td>' + projectHealthTag(item) + '</td><td class="align-right">' + esc(rate(item.budget_usage_rate)) + '</td><td class="align-right usage-risk">' + signedMoney(item.overspend_yuan) + '</td></tr>').join('') : '<tr><td colspan="7" class="data-note">当前快照没有超支项目。</td></tr>';
      const annual = cost.annual || [];
      $('annual-cost-rows').innerHTML = annual.length ? annual.map(item => '<tr><td><strong>' + number(item.year) + '</strong></td><td class="align-right">' + money(item.budgetYuan) + '</td><td class="align-right">' + money(item.actualYuan) + '</td><td class="align-right">' + esc(rate(item.usageRate)) + '</td><td class="align-right ' + (number(item.varianceYuan) > 0 ? 'usage-risk' : '') + '">' + signedMoney(item.varianceYuan) + '</td></tr>').join('') : '<tr><td colspan="5" class="data-note">暂无年度预算数据。</td></tr>';
    }
    function isActiveProject(project) {
      return !['已获批', '已备案', '已完成'].includes(String(project.project_status || '').trim());
    }
    function selectedPeopleProjects() {
      if (!state.peopleStageDomain || !state.peopleStageName) return data.projects;
      return data.projects.filter(project => (
        projectDomain(project) === state.peopleStageDomain && project.project_status === state.peopleStageName
      ));
    }
    function memberParticipatesInProject(member, project) {
      const userId = member.memberUserId || null;
      return projectMembers(project).some(projectMember => (
        userId ? projectMember.userId === userId : !projectMember.userId && projectMember.name === member.memberName
      ));
    }
    function filteredPeopleMembers(members, projects) {
      return members.map(member => {
        const assigned = projects.filter(project => memberParticipatesInProject(member, project));
        return {
          ...member,
          projectCount: assigned.length,
          activeProjectCount: assigned.filter(isActiveProject).length,
          riskProjectCount: assigned.filter(project => ['YELLOW', 'RED'].includes(project.health)).length
        };
      }).filter(member => member.projectCount > 0).sort((left, right) => (
        number(right.projectCount) - number(left.projectCount) ||
        number(right.riskProjectCount) - number(left.riskProjectCount) ||
        String(left.memberName).localeCompare(String(right.memberName), 'zh-CN')
      ));
    }
    function renderStagePeopleChart(stageRows) {
      const max = Math.max(1, ...stageRows.map(item => number(item.memberCount)));
      const selected = state.peopleStageDomain && state.peopleStageName;
      $('stage-people-chart').innerHTML = stageRows.length ? stageRows.map(item => {
        const active = item.stageDomain === state.peopleStageDomain && item.stageName === state.peopleStageName;
        const height = Math.max(24, number(item.memberCount) / max * 100);
        return '<button class="stage-personnel-bar ' + (active ? 'is-selected' : '') + '" type="button" data-people-stage="' + esc(item.stageName) + '" data-people-stage-domain="' + esc(item.stageDomain) + '" aria-pressed="' + active + '" aria-label="筛选' + esc(item.stageDomain) + esc(item.stageName) + '阶段的项目成员，共' + number(item.memberCount) + '人"><span class="stage-personnel-scale"><i class="stage-personnel-column" style="height:' + height + '%"><b class="stage-personnel-count">' + number(item.memberCount) + '</b></i></span><span class="stage-personnel-label"><small>' + esc(item.stageDomain) + '</small><strong>' + esc(item.stageName) + '</strong><small>' + number(item.projectCount) + ' 个项目</small></span></button>';
      }).join('') : '<p class="data-note">当前快照没有阶段人员数据。</p>';
      $('stage-people-filter-status').textContent = selected
        ? '已筛选：' + state.peopleStageDomain + '｜' + state.peopleStageName + '。'
        : '当前显示全部项目成员。';
      $('clear-people-stage-filter').classList.toggle('hidden', !selected);
    }
    function renderPeople() {
      const people = data.people || {};
      const allMembers = people.memberRows || [];
      const departments = people.departmentRows || [];
      const projects = selectedPeopleProjects();
      const members = filteredPeopleMembers(allMembers, projects);
      const selected = state.peopleStageDomain && state.peopleStageName;
      $('owner-load-caption').textContent = selected
        ? '当前筛选：' + state.peopleStageDomain + '｜' + state.peopleStageName + '（' + projects.length + ' 个项目）；点击成员可查看其全部负责项目。'
        : '点击成员可查看其负责的全部项目。';
      $('owner-load').innerHTML = members.length ? members.map(item => '<tr class="project-row" role="button" tabindex="0" data-person-key="' + esc(memberKey(item)) + '" aria-label="查看 ' + esc(item.memberName) + ' 负责的项目"><td><span class="person"><i class="avatar">' + esc(String(item.memberName || '未').slice(0, 1)) + '</i><span><b>' + esc(item.memberName) + '</b><span>点击查看负责项目</span></span></span></td><td>' + esc(item.departmentName) + '</td><td class="load-count">' + number(item.activeProjectCount) + ' 项</td><td class="align-right">' + number(item.projectCount) + '</td><td class="align-right ' + (number(item.riskProjectCount) ? 'usage-risk' : '') + '">' + number(item.riskProjectCount) + '</td></tr>').join('') : '<tr><td colspan="5" class="data-note">该阶段没有可统计的项目成员。</td></tr>';
      const max = Math.max(1, ...departments.map(item => number(item.projectCount)));
      $('department-load').innerHTML = departments.length ? departments.map(item => '<div class="distribution-row"><span>' + esc(item.departmentName) + '</span><div class="track"><i style="width:' + limitedPercent(number(item.projectCount) / max * 100) + '%"></i></div><b>' + number(item.projectCount) + '</b></div>').join('') : '<p class="data-note">当前快照没有科室数据。</p>';
      renderStagePeopleChart(people.stageRows || []);
      const notes = [];
      if (number(people.missingPersonnelProjectCount)) notes.push('<li><b>' + number(people.missingPersonnelProjectCount) + '</b> 项未配置工艺、质量、药理人员。</li>');
      if (number(people.missingOwnerProjectCount)) notes.push('<li><b>' + number(people.missingOwnerProjectCount) + '</b> 项未配置项目负责人。</li>');
      if (number(people.missingOwnerDepartmentProjectCount)) notes.push('<li><b>' + number(people.missingOwnerDepartmentProjectCount) + '</b> 项负责人的所属科室暂未找到。</li>');
      if (number(people.missingDepartmentProjectCount)) notes.push('<li><b>' + number(people.missingDepartmentProjectCount) + '</b> 项未配置负责科室，已单列为“负责科室未配置”。</li>');
      if (number(people.missingMemberUserIdCount)) notes.push('<li><b>' + number(people.missingMemberUserIdCount) + '</b> 名项目成员的身份信息不完整，所属科室暂不推测。</li>');
      if (number(people.missingMemberDepartmentCount)) notes.push('<li><b>' + number(people.missingMemberDepartmentCount) + '</b> 名项目成员的所属科室暂未找到，已单列为“人员科室待匹配”。</li>');
      if (!notes.length) notes.push('<li>三类项目成员、项目负责人和负责科室字段在当前快照中均已配置。</li>');
      notes.push('<li>目前只统计项目数量，没有工时数据，因此不显示负荷百分比。</li>');
      $('people-quality').innerHTML = notes.join('');
    }
    function followupData(kind) {
      return data[kind] || { rows: [], summary: {} };
    }
    function followupStatusTag(row) {
      const status = row.computedStatus || row.sourceStatus || '待处理';
      const className = row.isOverdue ? 'tag-red' : (row.isClosed ? 'tag-green' : (status.includes('处理') || status.includes('整改') ? 'tag-blue' : 'tag-amber'));
      return '<span class="tag ' + className + '">' + esc(status) + '</span>';
    }
    function riskLevelTag(level) {
      const value = String(level || '').trim();
      const className = value.includes('高') || value.includes('重大') ? 'tag-red' : (value.includes('中') ? 'tag-amber' : 'tag-slate');
      return value ? '<span class="tag ' + className + '">' + esc(value) + '</span>' : '';
    }
    function priorityTag(value) {
      return value === null || value === undefined || value === '' ? '' : '<span class="tag tag-blue">优先级 ' + esc(value) + '</span>';
    }
    function followupCard(row, kind) {
      const isIssue = kind === 'issue';
      const type = row[isIssue ? 'issue_type' : 'risk_type'];
      const outcome = row.outcome;
      const projectName = row.project_name || (row.project_code ? '项目名称待匹配' : '未关联项目');
      const mismatch = row.statusDateMismatch ? '<div class="followup-alert' + (row.isOverdue ? ' is-critical' : '') + '">状态与实际闭环日期不一致，暂不计入已闭环。</div>' : '';
      const overdue = row.isOverdue ? '<span><b>已逾期：</b>' + number(row.overdueDays) + ' 天</span>' : '';
      const outcomeBlock = outcome ? '<div class="followup-outcome"><b>' + (isIssue ? '处理措施：' : '处理结果：') + '</b>' + esc(outcome) + '</div>' : '';
      return '<article class="followup-card' + (row.isOverdue ? ' is-overdue' : '') + (row.isClosed ? ' is-closed' : '') + '">' +
        '<div class="followup-card-head"><div><h2>' + esc(projectName) + (row.project_code ? '<span class="project-code">' + esc(row.project_code) + '</span>' : '') + '</h2><div class="followup-card-meta">' + esc(type || (isIssue ? '问题类型未填写' : '预警类型未填写')) + ' · 责任部门：' + esc(row.department_name) + '</div></div><div class="followup-card-tags">' + (isIssue ? priorityTag(row.priority_order) : riskLevelTag(row.risk_level)) + followupStatusTag(row) + '</div></div>' +
        '<div class="followup-description">' + esc(row.description || (isIssue ? '未填写问题描述' : '未填写风险描述')) + '</div>' +
        '<div class="followup-details"><span><b>责任人：</b>' + esc(row.owner_name) + '</span><span><b>提出日期：</b>' + esc(displayDate(row.reported_at)) + '</span><span><b>计划解决：</b>' + esc(displayDate(row.planned_close_at)) + '</span>' + (row.closed_at ? '<span><b>实际闭环：</b>' + esc(displayDate(row.closed_at)) + '</span>' : '') + overdue + '</div>' + outcomeBlock + mismatch +
      '</article>';
    }
    function matchesFollowup(row, query, status, level) {
      if (status && row.computedStatus !== status) return false;
      if (level && row.risk_level !== level) return false;
      if (!query) return true;
      return [row.project_code, row.project_name, row.issue_type, row.risk_type, row.owner_name, row.department_name, row.description].some(value => String(value || '').toLowerCase().includes(query));
    }
    function renderIssues() {
      const issueData = followupData('issues');
      const summary = issueData.summary || {};
      const query = $('issue-search').value.trim().toLowerCase();
      const status = $('issue-status').value;
      const rows = (issueData.rows || []).filter(row => matchesFollowup(row, query, status, ''));
      $('issue-total').innerHTML = number(summary.total) + '<small>条</small>';
      $('issue-open').innerHTML = number(summary.open) + '<small>条</small>';
      $('issue-overdue').innerHTML = number(summary.overdue) + '<small>条</small>';
      $('issue-closed').innerHTML = number(summary.closed) + '<small>条</small>';
      $('issue-rate-note').textContent = '按期闭环率：' + (summary.onTimeRate === null || summary.onTimeRate === undefined ? '--' : rate(summary.onTimeRate));
      $('issue-list-count').textContent = rows.length + ' / ' + number(summary.total) + ' 条';
      $('issue-list').innerHTML = rows.length ? rows.map(row => followupCard(row, 'issue')).join('') : '<div class="followup-empty">当前筛选条件下没有问题记录。提交记录后会在下一次驾驶舱刷新中显示。</div>';
    }
    function renderRisks() {
      const riskData = followupData('risks');
      const summary = riskData.summary || {};
      const query = $('risk-search').value.trim().toLowerCase();
      const status = $('risk-status').value;
      const level = $('risk-level').value;
      const rows = (riskData.rows || []).filter(row => matchesFollowup(row, query, status, level));
      $('risk-total').innerHTML = number(summary.total) + '<small>条</small>';
      $('risk-high').innerHTML = number(summary.highRisk) + '<small>条</small>';
      $('risk-open').innerHTML = number(summary.open) + '<small>条</small>';
      $('risk-overdue').innerHTML = number(summary.overdue) + '<small>条</small>';
      $('risk-list-count').textContent = rows.length + ' / ' + number(summary.total) + ' 条';
      $('risk-list').innerHTML = rows.length ? rows.map(row => followupCard(row, 'risk')).join('') : '<div class="followup-empty">当前筛选条件下没有风险记录。提交记录后会在下一次驾驶舱刷新中显示。</div>';
      const costRisks = data.projects.filter(project => project.health === 'YELLOW' || project.health === 'RED').sort((left, right) => number(right.overspend_yuan) - number(left.overspend_yuan));
      $('risk-system-count').textContent = costRisks.length + ' 项';
      $('risk-system-rows').innerHTML = costRisks.length ? costRisks.map(project => {
        const warning = warningMeta[project.health] || { action: '核查预算执行情况' };
        return '<tr class="project-row" role="button" tabindex="0" data-project-code="' + esc(project.project_code) + '" aria-label="查看 ' + esc(project.project_name) + ' 项目详情"><td><span class="project-name">' + esc(project.project_name) + '</span><span class="project-code">' + esc(project.project_code) + '</span></td><td>' + esc(project.owner_name) + '</td><td>' + esc(project.project_status) + '</td><td>' + projectHealthTag(project) + '</td><td class="align-right">' + esc(rate(project.budget_usage_rate)) + '</td><td>' + esc(warning.action) + '</td></tr>';
      }).join('') : '<tr><td colspan="6" class="data-note">当前快照没有可判定的成本风险项目。</td></tr>';
    }
    function renderQuality() {
      const notes = qualityIssues();
      $('quality-summary').textContent = notes.length ? notes.join('；') + '。' : '当前数据完整，暂未发现需要补充的项目或人员信息。';
    }
    function showView(view) {
      if (!titles[view]) return;
      state.view = view;
      document.querySelectorAll('[data-view]').forEach(button => {
        const active = button.dataset.view === view;
        button.classList.toggle('active', active);
        button.setAttribute('aria-current', active ? 'page' : 'false');
      });
      document.querySelectorAll('.view').forEach(section => section.classList.toggle('is-active', section.id === view));
      $('topbar-title').textContent = titles[view];
    }
    function initialize() {
      const sync = data.sync || {};
      const viewer = data.viewer || {};
      $('viewer-name').textContent = viewer.displayName || '当前用户';
      $('snapshot-time').textContent = data.available ? displayDateTime(sync.publishedAt) : '尚未生成';
      $('scope-text').textContent = data.available ? '全部 ' + data.projectCount + ' 个项目' : '暂无快照';
      $('sidebar-status').textContent = data.available ? displayDate(sync.publishedAt) : '尚未生成';
      $('sidebar-detail').textContent = data.available ? '最近一次已发布数据' : '请先刷新驾驶舱';
      $('empty-banner').classList.toggle('hidden', data.available);
      $('overview-chip').textContent = data.available ? '最新数据' : '尚无可用数据';
      $('project-view-chip').textContent = data.projectCount + ' 项';
      $('ai-chat-snapshot-time').textContent = data.available ? displayDateTime(sync.publishedAt) : '尚未生成';
      aiState.conversationId = newConversationId();
      clearAiChat();
      appendOptions('filter-type', data.projects.map(item => item.project_type), '全部类型');
      appendOptions('filter-plan-stage', data.projects.map(item => item.project_status), '全部当前阶段');
      appendOptions('filter-status', data.projects.map(item => item.project_status), '全部当前状态');
      appendOptions('issue-status', followupData('issues').rows.map(item => item.computedStatus), '全部状态');
      appendOptions('risk-status', followupData('risks').rows.map(item => item.computedStatus), '全部状态');
      appendOptions('risk-level', followupData('risks').rows.map(item => item.risk_level), '全部风险等级');
      renderOverview();
      renderProjectTable();
      renderStageBoard();
      renderCost();
      renderPeople();
      renderIssues();
      renderRisks();
      renderQuality();
    }
    async function logout() {
      const button = $('logout-user');
      button.disabled = true;
      try { await fetch('/auth/logout', { method: 'POST', credentials: 'same-origin' }); }
      finally { window.location.replace('/pipeline'); }
    }
    function bind() {
      document.querySelector('.nav').addEventListener('click', event => { const button = event.target.closest('[data-view]'); if (button) showView(button.dataset.view); });
      document.querySelectorAll('[data-view-link]').forEach(button => button.addEventListener('click', () => showView(button.dataset.viewLink)));
      $('filter-type').addEventListener('change', event => { state.domain = ''; state.type = event.target.value; renderProjectTable(); });
      $('filter-plan-stage').addEventListener('change', event => { state.domain = ''; state.planStage = event.target.value; renderProjectTable(); });
      $('filter-status').addEventListener('change', event => { state.domain = ''; state.status = event.target.value; renderProjectTable(); });
      $('filter-health').addEventListener('change', event => { state.health = event.target.value; renderProjectTable(); });
      $('project-search').addEventListener('input', event => { state.search = event.target.value; renderProjectTable(); });
      document.querySelectorAll('[data-project-sort]').forEach(button => button.addEventListener('click', () => {
        const key = button.dataset.projectSort;
        state.projectSort = {
          key,
          direction: state.projectSort.key === key && state.projectSort.direction === 'asc' ? 'desc' : 'asc'
        };
        renderProjectTable();
      }));
      $('clear-project-filters').addEventListener('click', () => {
        state.domain = ''; state.type = ''; state.planStage = ''; state.status = ''; state.health = ''; state.search = '';
        ['filter-type', 'filter-plan-stage', 'filter-status', 'filter-health', 'project-search'].forEach(id => { $(id).value = ''; });
        renderProjectTable();
      });
      $('clear-people-stage-filter').addEventListener('click', () => {
        state.peopleStageDomain = ''; state.peopleStageName = '';
        renderPeople();
      });
      $('issue-search').addEventListener('input', renderIssues);
      $('issue-status').addEventListener('change', renderIssues);
      $('risk-search').addEventListener('input', renderRisks);
      $('risk-status').addEventListener('change', renderRisks);
      $('risk-level').addEventListener('change', renderRisks);
      document.addEventListener('click', event => {
        const peopleStageTarget = event.target.closest('[data-people-stage]');
        if (peopleStageTarget) {
          const domain = peopleStageTarget.dataset.peopleStageDomain || '';
          const name = peopleStageTarget.dataset.peopleStage || '';
          const wasSelected = domain === state.peopleStageDomain && name === state.peopleStageName;
          state.peopleStageDomain = wasSelected ? '' : domain;
          state.peopleStageName = wasSelected ? '' : name;
          renderPeople();
          return;
        }
        const stageTarget = event.target.closest('[data-stage-filter]');
        if (stageTarget) { state.domain = stageTarget.dataset.stageDomain || ''; state.type = ''; state.planStage = ''; state.status = stageTarget.dataset.stageFilter || ''; $('filter-type').value = ''; $('filter-plan-stage').value = ''; $('filter-status').value = state.status; showView('overview'); renderProjectTable(); return; }
        const projectTarget = event.target.closest('[data-project-code]');
        if (projectTarget) { openProject(projectTarget.dataset.projectCode); return; }
        const personTarget = event.target.closest('[data-person-key]');
        if (personTarget) openPerson(personTarget.dataset.personKey);
      });
      document.addEventListener('keydown', event => {
        if (event.key === 'Escape' && $('ai-chat-drawer').classList.contains('open')) { closeAiChat(); return; }
        const projectRow = event.target.closest && event.target.closest('.project-row[data-project-code]');
        if (projectRow && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); openProject(projectRow.dataset.projectCode); }
        const personRow = event.target.closest && event.target.closest('.project-row[data-person-key]');
        if (personRow && (event.key === 'Enter' || event.key === ' ')) { event.preventDefault(); openPerson(personRow.dataset.personKey); }
        if (event.key === 'Escape' && $('project-dialog').classList.contains('open')) closeProject();
        else if (event.key === 'Escape' && $('person-dialog').classList.contains('open')) closePerson();
        else if (event.key === 'Escape' && $('directive-dialog').classList.contains('open')) closeDirective();
      });
      $('modal-close').addEventListener('click', closeProject);
      $('project-dialog').addEventListener('click', event => { if (event.target === $('project-dialog')) closeProject(); });
      $('person-modal-close').addEventListener('click', closePerson);
      $('person-dialog').addEventListener('click', event => { if (event.target === $('person-dialog')) closePerson(); });
      $('open-directive').addEventListener('click', openDirective);
      $('directive-close').addEventListener('click', closeDirective);
      $('directive-dialog').addEventListener('click', event => { if (event.target === $('directive-dialog')) closeDirective(); });
      $('directive-form').addEventListener('submit', submitDirective);
      $('logout-user').addEventListener('click', logout);
      $('open-ai-chat').addEventListener('click', openAiChat);
      $('close-ai-chat').addEventListener('click', closeAiChat);
      $('ai-chat-drawer').addEventListener('click', event => { if (event.target === $('ai-chat-drawer')) closeAiChat(); });
      $('ai-chat-form').addEventListener('submit', event => { event.preventDefault(); submitAiQuestion(); });
      $('ai-chat-stop').addEventListener('click', () => { if (aiState.controller) aiState.controller.abort(); });
      $('ai-chat-clear').addEventListener('click', clearAiChat);
      document.querySelectorAll('[data-ai-question]').forEach(button => button.addEventListener('click', () => {
        $('ai-chat-input').value = button.dataset.aiQuestion || '';
        $('ai-chat-input').focus();
      }));
    }
    initialize();
    bind();
