import type { BusinessRow, UiSnapshot } from '../api/types';
import { exportDate } from '../api/files';
import { achievements, addMonth, done, goalStatus, monthlyData, number, portfolio, projectStats } from './business';
import { budgetRate } from './projectViews';

export const defaultReportMonth = (now = new Date()) => exportDate(now).slice(0, 7);
export const escapeText = (value: unknown) => String(value ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;')
  .replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const percent = (value: number | null, digits = 1) => value === null ? '—' : `${value.toFixed(digits)}%`;
const amount = (value: unknown, digits = 1) => number(value)?.toFixed(digits) ?? '—';
const text = (value: unknown, blank = '—') => value === null || value === undefined || value === '' ? blank : String(value);
export interface ReportSection { title: string; paragraphs: string[]; items: string[][] }

export function reportModel(source: UiSnapshot, month: string, now = new Date()) {
  if (!/^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(month) || month > defaultReportMonth(now)) throw new Error('请选择有效的历史月份或当前月份。');
  const data = monthlyData(source, month), f = portfolio(source), meta = source.data.meta;
  const identity = source.context.bootstrap;
  const person = identity.person || identity.dept || '';
  const scope = identity.role + (person ? ` · ${person}` : '');
  const csvScope = identity.role + (person ? `/${person}` : '');
  const generatedAt = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: 'numeric', day: 'numeric',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' }).format(now);
  const financeMonth = source.context.annual ? source.context.annual.annualAsOf || '暂无支出' : source.context.defaultMonth || source.context.financeAsOf || '未知';
  const goalItems = (rows: BusinessRow[]) => rows.map((goal) => {
    // 报告包含月末当天，以次月首日作为排他的日期边界。
    const state = goalStatus(source, goal, `${addMonth(month, 1)}-01`);
    const status = done(goal) ? `${state === '按期' ? '按期完成' : state}（${goal.fin}）`
      : `${state}（计划 ${goal.planLast || '—'}${state === '滞后' ? '，已过期' : ''}）`;
    return [`${text(goal.code)} ${text(goal.name, '')} — ${text(goal.goal)}${goal.year ? `（归属 ${goal.year} 年）` : ''}`,
      `责任人：${text(goal.owner)}　科室：${text(goal.dept)}　情况：${status}`];
  });
  const sections: ReportSection[] = [
    { title: `一、上月（${data.prev}）应完成事项及实际完成情况`,
      paragraphs: [`上月计划完成 ${data.duePrev.length} 项，其中已完成 ${data.duePrev.filter(done).length} 项，未完成 ${data.duePrev.filter((goal) => !done(goal)).length} 项。`], items: goalItems(data.duePrev) },
    { title: `二、本月（${month}）完成情况`, paragraphs: [`本月实际完成 ${data.finThis.length} 项；本月计划完成 ${data.dueThis.length} 项，已完成 ${data.dueThis.filter(done).length} 项。`], items: goalItems(data.finThis) },
    { title: '三、历史遗留未完成（计划日已过）', paragraphs: [`共 ${data.carry.length} 项，需说明卡点与补救计划。`], items: goalItems(data.carry) },
    { title: `四、下月（${data.next}）工作计划`, paragraphs: [`下月计划完成 ${data.dueNext.length} 项。`], items: goalItems(data.dueNext) },
    { title: `五、需协调解决的问题（未闭环 ${data.iss.length} 条，列前 15 条）`, paragraphs: [],
      items: data.iss.slice(0, 15).map((issue) => [`[${text(issue.prio)}·${text(issue.cat)}] ${issue.code || '全所'}　${String(issue.desc ?? '').slice(0, 120)}`,
        `责任部门：${text(issue.respDept)}　责任人：${text(issue.resp)}　目标闭环：${text(issue.targetYm)}　进度：${issue.prog === null || issue.prog === undefined ? '—' : issue.prog + '%'}`,
        ...(issue.detail ? [`最新反馈：${String(issue.detail).slice(0, 200)}`] : [])]) },
    { title: `六、风险提示（${data.rsk.length} 条，列前 10 条）`, paragraphs: [],
      items: data.rsk.slice(0, 10).map((risk) => [`[${text(risk.type)}] ${text(risk.code)}　${String(risk.desc ?? '').slice(0, 120)}　责任人：${text(risk.owner)}　等级：${risk.level || '待评估'}`]) },
    { title: `七、批示落实情况（${data.dvs.length} 条）`, paragraphs: [], items: data.dvs.map((directive) => [
      `${text(directive.date)}　${text(directive.by)} 批示（${text(directive.code)}）：${text(directive.txt)}`,
      `指派：${text(directive.to)}　状态：${text(directive.st)}`,
      ...(directive.fb ? [`落实反馈（${text(directive.fbBy)}）：${directive.fb}`] : []),
    ]) },
    { title: '八、年度KPI与成本概况', paragraphs: [`财务数据截止：${financeMonth}`,
      `年度目标 ${f.planN} 项，累计完成 ${f.finN} 项（${percent(f.planN ? f.finN / f.planN * 100 : 0)}），其中按期 ${f.onN} 项、滞后完成 ${f.finN - f.onN} 项；绩效得分 ${amount(f.sc, 2)} / ${amount(f.pw, 2)} 分。`
        + (identity.scope === 'all' ? `年度预算 ${amount(meta.yearBudget)} 万元，已使用 ${amount(meta.spendAll)} 万元（${percent(budgetRate(meta.yearBudget, meta.spendAll))}，全口径）。` : '')], items: [] },
  ];
  return { source, month, data, f, sections, title: `研发项目月度工作报告（${month}）`, scope, csvScope, generatedAt, financeMonth };
}
export type MonthlyReportModel = ReturnType<typeof reportModel>;

export function reportDoc(model: MonthlyReportModel) {
  const css = 'body{font-family:"Microsoft YaHei",sans-serif;font-size:11pt;line-height:1.7;color:#222}'
    + 'h1{font-size:18pt;color:#1f5c99;text-align:center;margin:0 0 4pt}'
    + '.sub{text-align:center;color:#666;font-size:9.5pt;margin-bottom:16pt}'
    + 'h5{font-size:12pt;color:#1f5c99;border-bottom:1px solid #cfe2f5;padding-bottom:3pt;margin:16pt 0 6pt}'
    + 'ol{margin:4pt 0;padding-left:18pt}li{margin:4pt 0}p{margin:4pt 0}.muted{color:#888}';
  const body = '<div class="rpt"><p class="muted">按当前记录生成，非历史快照</p>' + model.sections.map((section, index) =>
    `<h5>${escapeText(section.title)}</h5>${section.paragraphs.map((paragraph) => `<p>${escapeText(paragraph)}</p>`).join('')}`
    + (section.items.length ? `<ol>${section.items.map((item) => `<li>${item.map(escapeText).join('<br>')}</li>`).join('')}</ol>`
      : index === model.sections.length - 1 ? '' : '<p class="muted">无</p>')).join('') + '</div>';
  const content = `<html><head><meta charset="utf-8"><title>${escapeText(model.title)}</title><style>${css}</style></head><body>`
    + `<h1>${escapeText(model.title)}</h1><div class="sub">汇宇制药 · 药物研究院　｜　范围：${escapeText(model.scope)}　｜　生成时间：${escapeText(model.generatedAt)}</div>${body}</body></html>`;
  return { filename: `月度工作报告_${model.month}.doc`, mime: 'application/msword', content };
}

export function reportCsv(model: MonthlyReportModel) {
  const lines: string[] = [], { data, f, source } = model, meta = source.data.meta;
  const quote = (value: unknown) => { const raw = String(value ?? ''); return /[",\n]/.test(raw) ? `"${raw.replace(/"/g, '""')}"` : raw; };
  const row = (values: unknown[]) => values.map(quote).join(',');
  const table = (rows: BusinessRow[]) => !rows.length ? '' : [Object.keys(rows[0]).join(','), ...rows.map((item) => row(Object.values(item)))].join('\n');
  const section = (title: string) => lines.push('', title);
  lines.push('研发项目月度报告 · 数据明细', '按当前记录生成，非历史快照', row(['报告月份', model.month, '范围', model.csvScope, '生成', model.generatedAt]));
  section('一、年度目标达成（对标年度KPI）');
  lines.push(table(achievements(source).map((type) => ({ 年度目标: type.goal, 项目大类: type.big, 年度计划数: type.planN, 实际完成: type.finN,
    其中按期: type.onN, 其中滞后完成: type.lateN, 未完成: type.unfinN, '完成率%': type.rate?.toFixed(1) ?? '', '按期完成率%': type.onRate?.toFixed(1) ?? '' }))));
  const goals = (rows: BusinessRow[]) => rows.map((goal) => ({ 项目代码: goal.code, 项目名称: goal.name, 牵头科室: goal.dept, 责任人: goal.owner,
    ...(source.context.annual ? {归属年度: goal.year} : {}), 年度目标: goal.goal, 计划完成: goal.planLast || '', 实际完成: done(goal) ? goal.fin : '',
    情况: goalStatus(source, goal, `${addMonth(model.month, 1)}-01`) }));
  section(`二、上月(${data.prev})应完成 ${data.duePrev.length} 项`); lines.push(table(goals(data.duePrev)));
  section(`三、本月(${model.month})实际完成 ${data.finThis.length} 项`); lines.push(table(goals(data.finThis)));
  section(`四、历史遗留未完成 ${data.carry.length} 项`); lines.push(table(goals(data.carry)));
  section(`五、下月(${data.next})计划 ${data.dueNext.length} 项`); lines.push(table(goals(data.dueNext)));
  section(`六、未闭环问题 ${data.iss.length} 条`);
  lines.push(table(data.iss.map((issue) => ({ 优先级: issue.prio, 类别: issue.cat, 项目: issue.code, 问题描述: issue.desc,
    责任部门: issue.respDept, 责任人: issue.resp, 目标闭环月: issue.targetYm, '进度%': issue.prog, 状态: issue.status, 进度详情: issue.detail }))));
  section('七、项目绩效得分');
  lines.push(table(f.projects.filter((project) => project.pw !== null && project.pw !== undefined).map((project) => {
    const stats = projectStats(source, project.code);
    return { 项目代码: project.code, 项目名称: project.name, 牵头科室: project.dept, 负责人: project.owner, 绩效满分: project.pw,
      年度目标数: stats.total, 已完成: stats.done, '完成度%': stats.cr?.toFixed(1) ?? '', 绩效得分: stats.score?.toFixed(3) ?? '' };
  })));
  section(`八、成本（财务数据截止：${model.financeMonth}）`);
  lines.push(row(['年度总预算(万元)', meta.yearBudget, '已明确到项目', meta.namedBudget, '其他预算(机动)', meta.otherBudget]));
  const yearRate = budgetRate(meta.yearBudget, meta.spendAll);
  lines.push(row(['年度累计支出-全口径(万元)', meta.spendAll, '年度预算使用率', yearRate === null ? '' : percent(yearRate, 2)]));
  lines.push(table(f.projects.map((project) => ({ 项目代码: project.code, 项目名称: project.name, 立项总预算: project.totB, 累计支出: project.totS,
    '立项使用率%': budgetRate(project.totB, project.totS)?.toFixed(1) ?? '', 年度预算: project.yrB === null || project.yrB === undefined ? (source.context.annual ? '待维护' : '(机动)') : project.yrB,
    年度支出: project.yrS, '年度使用率%': budgetRate(project.yrB, project.yrS)?.toFixed(1) ?? '' }))));
  return { filename: `月度报告数据明细_${model.month}.csv`, mime: 'text/csv', content: lines.join('\n') };
}
