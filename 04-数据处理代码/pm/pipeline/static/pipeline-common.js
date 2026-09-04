const data = window.__PIPELINE_DATA__;
    const state = {
      view: 'overview', domain: '', type: '', planStage: '', status: '', health: '', search: '',
      projectSort: { key: 'project_code', direction: 'asc' }, peopleStageDomain: '', peopleStageName: ''
    };
    const titles = { overview: '组合情况总览', progress: '项目进度', cost: '预算和花费', people: '项目人员与科室', issues: '问题闭环跟进', risks: '风险预警与处置' };
    const healthMeta = {
      GREEN: { label: '成本正常', className: 'tag-green', color: '#109c72', description: '预算使用率不超过 120%' },
      YELLOW: { label: '需要关注', className: 'tag-amber', color: '#dd900d', description: '预算使用率超过 120% 且不超过 150%' },
      RED: { label: '严重风险', className: 'tag-red', color: '#dd4b55', description: '预算使用率超过 150%' },
      UNKNOWN: { label: '预算待配置', className: 'tag-slate', color: '#8494a8', description: '未配置有效立项总预算' }
    };
    const warningMeta = {
      RED: { evidence: '预算使用率超过 150%', action: '优先复核费用与预算方案' },
      YELLOW: { evidence: '预算使用率超过 120% 且不超过 150%', action: '核查费用执行与后续投入' },
      UNKNOWN: { evidence: '未配置有效立项总预算', action: '补齐预算后再判断成本风险' }
    };
    let lastFocusedElement = null;
    let lastPersonFocusedElement = null;
    const $ = id => document.getElementById(id);
    const text = value => value === null || value === undefined || value === '' ? '未配置' : String(value);
    const esc = value => text(value).replace(/[&<>'"]/g, char => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', "'":'&#39;', '"':'&quot;' }[char]));
    const number = value => Number.isFinite(Number(value)) ? Number(value) : 0;
    const yuanToWan = value => number(value) / 10000;
    const money = value => yuanToWan(value).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const signedMoney = value => { const amount = yuanToWan(value); if (!Number.isFinite(amount)) return '--'; return (amount > 0 ? '+' : '') + amount.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
    const rate = value => value === null || value === undefined ? '--' : (number(value) * 100).toFixed(1) + '%';
    const limitedPercent = value => Math.max(0, Math.min(100, number(value)));
    const displayDate = value => { if (!value) return '未配置'; const parsed = new Date(String(value).replace(' ', 'T')); return Number.isNaN(parsed.getTime()) ? text(value) : parsed.toLocaleDateString('zh-CN'); };
    const displayDateTime = value => { if (!value) return '未配置'; const parsed = new Date(String(value).replace(' ', 'T')); return Number.isNaN(parsed.getTime()) ? text(value) : parsed.toLocaleString('zh-CN', { hour12: false }); };
    const health = value => healthMeta[value] || healthMeta.UNKNOWN;
    const sourceLabel = project => {
      const source = project.status_source;
      if (source === 'F1.制剂项目阶段') return '制剂项目阶段';
      if (source === 'F1.原料药项目阶段') return '原料药项目阶段';
      return '项目阶段待补充';
    };
    const projectDomain = project => { const value = String(project.project_type || '').trim().toUpperCase(); return ['API', '原料药', '辅料'].includes(value) || value.includes('原料药') || value.includes('辅料') ? '原料药/辅料' : '制剂'; };
    const projectHealthTag = project => '<span class="tag ' + health(project.health).className + '">' + esc(health(project.health).label) + '</span>';
    const projectSearchText = project => [project.project_code, project.project_name, project.owner_name, project.department_name, project.project_status, project.formulation_stage, project.api_stage].join(' ').toLowerCase();
    const projectOptions = values => Array.from(new Set(values.map(value => String(value || '').trim()).filter(Boolean))).sort((a, b) => a.localeCompare(b, 'zh-CN'));
    const memberKey = member => member.memberUserId ? 'userid:' + member.memberUserId : 'name:' + member.memberName;
