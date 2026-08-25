
    (() => {
      const data = window.__DASHBOARD_DATA__ || {};
      const $ = (id) => document.getElementById(id);
      const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
      const num = (value, digits = 0) => value === null || value === undefined || value === '' ? '—' : Number(value).toLocaleString('zh-CN', { maximumFractionDigits: digits });
      const pct = (value) => value === null || value === undefined || value === '' ? '—' : `${(Number(value) * 100).toFixed(2)}%`;
      const empty = () => '<div class="empty"><span class="empty-icon" aria-hidden="true">⌁</span><span>暂无数据</span></div>';
      const set = (id, html) => { if ($(id)) $(id).innerHTML = html; };
      const rows = (value) => Array.isArray(value) ? value : [];

      function bars(items, labelKey, valueKey, formatter = num, color = 'var(--blue)') {
        if (!items.length) return empty();
        const max = Math.max(...items.map((item) => Number(item[valueKey]) || 0), 1);
        return `<div class="bars">${items.slice(0, 12).map((item) => {
          const value = Number(item[valueKey]) || 0;
          return `<div class="bar-row"><span class="bar-label" title="${esc(item[labelKey])}">${esc(item[labelKey] || '未填写')}</span><span class="bar-track"><span class="bar-fill" style="width:${Math.max(value / max * 100, value ? 2 : 0)}%;background:${color}"></span></span><span class="bar-value">${esc(formatter(value))}</span></div>`;
        }).join('')}</div>`;
      }

      function donut(items) {
        if (!items.length) return empty();
        const total = items.reduce((sum, item) => sum + (Number(item.project_count) || 0), 0) || 1;
        const colors = ['#1687e8', '#f39a38', '#20a86b', '#8b65d6', '#18b6d9', '#e96369'];
        let cursor = 0;
        const stops = items.slice(0, 8).map((item, index) => {
          const start = cursor; cursor += (Number(item.project_count) || 0) / total * 360;
          return `${colors[index % colors.length]} ${start}deg ${cursor}deg`;
        }).join(',');
        return `<div class="donut-wrap"><div class="donut" style="background:conic-gradient(${stops})"></div><div class="legend">${items.slice(0, 8).map((item, index) => `<div class="legend-item"><span class="legend-dot" style="background:${colors[index % colors.length]}"></span><span>${esc(item.project_type || '未填写')}</span><strong>${pct((Number(item.project_count) || 0) / total)}</strong></div>`).join('')}</div></div>`;
      }

      function groupedBars(items, labelKey, firstKey, secondKey, firstName, secondName) {
        if (!items.length) return empty();
        const max = Math.max(...items.flatMap((item) => [Number(item[firstKey]) || 0, Number(item[secondKey]) || 0]), 1);
        return `<div class="bars">${items.slice(0, 10).map((item) => `<div><div class="bar-label" title="${esc(item[labelKey])}">${esc(item[labelKey])}</div><div class="bar-row"><span class="bar-label">${esc(firstName)}</span><span class="bar-track"><span class="bar-fill" style="width:${(Number(item[firstKey]) || 0) / max * 100}%;background:#55a9e8"></span></span><span class="bar-value">${num(item[firstKey])}</span></div><div class="bar-row"><span class="bar-label">${esc(secondName)}</span><span class="bar-track"><span class="bar-fill" style="width:${(Number(item[secondKey]) || 0) / max * 100}%;background:#20a86b"></span></span><span class="bar-value">${num(item[secondKey])}</span></div></div>`).join('')}</div><div class="footer-note">${esc(firstName)} / ${esc(secondName)}</div>`;
      }

      function lineChart(items) {
        if (!items.length) return empty();
        const width = 720, height = 210, pad = 30;
        const max = Math.max(...items.flatMap((item) => [Number(item.planned_cumulative_milestones) || 0, Number(item.actual_cumulative_milestones) || 0]), 1);
        const point = (item, key, index) => `${pad + index * (width - pad * 2) / Math.max(items.length - 1, 1)},${height - pad - (Number(item[key]) || 0) / max * (height - pad * 2)}`;
        const plan = items.map((item, index) => point(item, 'planned_cumulative_milestones', index)).join(' ');
        const actual = items.map((item, index) => point(item, 'actual_cumulative_milestones', index)).join(' ');
        return `<div class="line-chart"><svg viewBox="0 0 ${width} ${height}" role="img" aria-label="S曲线"><line class="axis" x1="${pad}" y1="${height-pad}" x2="${width-pad}" y2="${height-pad}"/><line class="axis" x1="${pad}" y1="${pad}" x2="${pad}" y2="${height-pad}"/><polyline class="line-plan" points="${plan}"/><polyline class="line-actual" points="${actual}"/><text class="line-label" x="${pad}" y="${height - 6}">${esc(items[0].date || '')}</text><text class="line-label" x="${width - pad - 70}" y="${height - 6}">${esc(items[items.length - 1].date || '')}</text></svg></div><div class="footer-note"><span style="color:#55a9e8">● 计划</span>&nbsp;&nbsp;<span style="color:#20a86b">● 实际</span></div>`;
      }

      function heatmap(items) {
        if (!items.length) return empty();
        return `<table class="heatmap"><thead><tr><th>项目</th><th>阶段</th><th>偏差天数</th><th>RAG</th></tr></thead><tbody>${items.slice(0, 14).map((item) => { const delay = Number(item.deviation_days) || 0; const color = delay > 30 ? '#d9535b' : delay > 14 ? '#ec9340' : '#62b68d'; return `<tr><td>${esc(item.project_code)}</td><td>${esc(item.stage)}</td><td class="heat-cell" style="background:${color}">${num(delay)}</td><td>${esc(item.rag || item.risk_level || '—')}</td></tr>`; }).join('')}</tbody></table>`;
      }

      function table(headers, items, renderers = {}) {
        if (!items.length) return empty();
        return `<div style="overflow:auto"><table class="data-table"><thead><tr>${headers.map(([key, label]) => `<th>${esc(label)}</th>`).join('')}</tr></thead><tbody>${items.slice(0, 12).map((item) => `<tr>${headers.map(([key]) => `<td>${renderers[key] ? renderers[key](item[key], item) : esc(item[key] ?? '—')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
      }

      const kpi = data.kpi || {};
      const kpis = [
        ['项目总数', num(kpi.project_total)], ['阶段完成率', pct(kpi.stage_completion_rate)], ['成本风险项目数', num(kpi.cost_risk_project_count)],
        ['预警总数', num(kpi.alert_total)], ['滞后项目占比', pct(kpi.lag_project_ratio)], ['平均滞后天数', `${num(kpi.avg_lag_days, 1)} 天`],
      ];
      set('kpi-grid', kpis.map(([label, value]) => `<div class="kpi"><div class="kpi-label">${label}</div><div class="kpi-value">${value}</div></div>`).join(''));
      set('served-at', `数据读取：${data.servedAt || '—'}`);

      set('stage-chart', bars(rows(data.project?.stage), 'project_stage', 'project_count'));
      set('type-chart', donut(rows(data.project?.type)));
      set('category-chart', bars(rows(data.project?.category), 'product_category', 'project_count', num, 'var(--cyan)'));
      set('yearly-chart', groupedBars(rows(data.progress?.yearlyTarget), 'stage', 'target_count', 'completed_count', '目标', '完成'));
      set('scurve-chart', lineChart(rows(data.progress?.sCurve)));
      set('heatmap-chart', heatmap(rows(data.progress?.heatmap)));
      set('forecast-table', table([['project_code','项目代码'],['approval_target_date','目标日期'],['estimated_approval_date','预计日期'],['estimated_delay_days','延迟天数']], rows(data.progress?.forecast), { estimated_delay_days: (v) => `<span class="pill ${Number(v) > 30 ? 'danger' : 'warn'}">${num(v)} 天</span>` }));
      set('lag-table', table([['project_code','项目代码'],['stage','阶段'],['deviation_days','偏差天数'],['risk_level','风险等级'],['rag','RAG']], rows(data.progress?.lagList), { deviation_days: (v) => `<span class="pill ${Number(v) > 30 ? 'danger' : 'warn'}">${num(v)} 天</span>` }));
      set('dept-chart', bars(rows(data.people?.department), 'department', 'project_count'));
      set('per-owner-chart', bars(rows(data.people?.department), 'department', 'projects_per_owner', (v) => num(v, 1), 'var(--cyan)'));
      set('team-chart', bars(rows(data.people?.projectTeam), 'project_code', 'team_size', num, 'var(--green)'));
      set('saturation-table', table([['department','科室'],['unique_owner_count','负责人数'],['projects_per_owner','人均项目数'],['saturation','饱和度']], rows(data.people?.department), { saturation: (v) => `<span class="pill ${v === '饱和' ? 'danger' : ''}">${esc(v || '—')}</span>` }));
      set('stage-cost-chart', bars(rows(data.cost?.project), 'project_stage', 'budget_usage_rate', pct, 'var(--orange)'));
      set('budget-chart', bars(rows(data.cost?.project), 'project_code', 'budget_usage_rate', pct, 'var(--red)'));
      set('yearly-cost-chart', groupedBars(rows(data.cost?.yearly), 'year', 'annual_budget', 'cumulative_actual_usage', '年度预算', '累计使用'));
      set('risk-table', table([['project_code','项目代码'],['budget_usage_rate','预算使用率'],['overspend_amount','超支金额'],['cost_risk','成本风险']], rows(data.cost?.project).filter((item) => item.cost_risk === '高' || Number(item.budget_usage_rate) > 1), { budget_usage_rate: (v) => `<span class="pill danger">${pct(v)}</span>`, overspend_amount: (v) => num(v, 2) }));
      set('alert-table', table([['project_code','项目代码'],['alert_type','预警类型'],['severity','预警级别'],['alert_message','预警文案']], rows(data.cost?.alerts), { severity: (v) => `<span class="pill ${v === '红' ? 'danger' : 'warn'}">${esc(v || '—')}</span>` }));

      document.querySelectorAll('.tab').forEach((tab) => tab.addEventListener('click', () => {
        document.querySelectorAll('.tab').forEach((item) => { item.classList.remove('active'); item.setAttribute('aria-selected', 'false'); });
        document.querySelectorAll('.tab-panel').forEach((panel) => panel.classList.remove('active'));
        tab.classList.add('active'); tab.setAttribute('aria-selected', 'true'); $(tab.dataset.tab).classList.add('active');
      }));
      $('refresh').addEventListener('click', () => window.location.reload());
    })();
  
