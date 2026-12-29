import type { BusinessRow, UiSnapshot } from '../api/types';
import { exportDate } from '../api/files';
import { normalizeIssue } from './imports';
import { rowsOf } from './fields';

export function number(value: unknown): number | null {
  if (value === null || value === undefined || value === '') return null;
  const result = Number(value); return Number.isFinite(result) ? result : null;
}
export const sum = (rows: BusinessRow[], field: string) => rows.reduce((total, row) => total + (number(row[field]) ?? 0), 0);
export const cancelled = (goal: BusinessRow) => goal.status === '已取消';
export const done = (goal: BusinessRow) => !cancelled(goal) && !!goal.fin;
export const names = (value: unknown) => [...new Set((Array.isArray(value) ? value.join('、') : String(value ?? ''))
  .split(/[、,，;；]/).map((name) => name.trim()).filter(Boolean))];

export function normalizeSnapshot(source: UiSnapshot): UiSnapshot {
  const data = { ...source.data };
  const projects: BusinessRow[] = rowsOf(source, 'projects').map((project) => ({ ...project, owner: names(project.owner).join('、') }));
  if (Array.isArray(data.projects)) data.projects = projects;
  const byCode = new Map(projects.map((project) => [project.code, project]));
  const annualTargets=!!source.context.annual && rowsOf(source,'achieve').some(r=>r.byGroup);
  for (const [dataset, fields] of Object.entries(source.context.derivedFromProject)) {
    if (!Array.isArray(data[dataset])) continue;
    data[dataset] = rowsOf(source, dataset).map((row) => {
      const project = byCode.get(row.code);
      if (dataset === 'goals' && (row.sourceId || annualTargets)) return row;
      const derived = project as BusinessRow | undefined;
      return !derived ? row : { ...row, ...Object.fromEntries(fields.filter((field) => derived[field] !== null
        && derived[field] !== undefined && derived[field] !== '').map((field) => [field, derived[field]])) };
    });
  }
  if (Array.isArray(data.issues)) data.issues = (data.issues as BusinessRow[]).map(normalizeIssue);
  return { data, context: source.context };
}

export function goalLateDays(goal: BusinessRow, today = exportDate()): number | null {
  const plan = goal.planLast || goal.planFirst;
  if (cancelled(goal) || !plan) return null;
  const end = done(goal) ? String(goal.fin).slice(0, 10) : today;
  const days = (Date.parse(end) - Date.parse(String(plan).slice(0, 10))) / 86400000;
  return Number.isFinite(days) ? Math.round(days) : null;
}

export const goalOverdue = (goal: BusinessRow, today = exportDate()) => !cancelled(goal) && !done(goal) && (goalLateDays(goal, today) ?? 0) > 0;

export function goalStatus(source: UiSnapshot, goal: BusinessRow, today = exportDate()) {
  if (cancelled(goal)) return '已取消';
  if (done(goal)) return goal.ontime === '逾期' ? '滞后完成' : '按期';
  if (goal.status === '进行中' || goal.code && rowsOf(source, 'tasks').some((task) =>
    task.code === goal.code && task.status === '进行中' && !done(task))) return goalOverdue(goal, today) ? '进行中 · 已逾期' : '进行中';
  return goalOverdue(goal, today) ? '滞后' : '进行中';
}

export function projectStats(source: UiSnapshot, code: unknown) {
  const goals = rowsOf(source, 'goals').filter((goal) => goal.code === code && !cancelled(goal));
  const completed = goals.filter(done).length;
  const cr = goals.length ? completed / goals.length * 100 : null;
  const weight = number(rowsOf(source, 'projects').find((project) => project.code === code)?.pw);
  return { total: goals.length, done: completed, cr, score: weight !== null && cr !== null ? weight * cr / 100 : null };
}

export interface Achievement {
  goal: unknown; big: unknown; group: unknown; planN: number | null; dataN: number; finN: number; onN: number;
  lateN: number; unfinN: number; rate: number | null; onRate: number | null; rows: BusinessRow[];
}
export function achievements(source: UiSnapshot, goals = rowsOf(source, 'goals')): Achievement[] {
  return rowsOf(source, 'achieve').map((type) => {
    const rows = goals.filter((goal) => !cancelled(goal) && goal.inKpi === '是' && (type.byGroup ? goal.group === type.group : goal.goal === type.goal && goal.big === type.big));
    const finN = rows.filter(done).length, lateN = rows.filter((goal) => done(goal) && goal.ontime === '逾期').length;
    const planN = number(type.planN), onN = finN - lateN;
    return { goal: type.goal, big: type.big, group: type.group, planN, rows, dataN: rows.length, finN, lateN, onN,
      unfinN: (planN ?? 0) - finN, rate: planN ? finN / planN * 100 : null, onRate: finN ? onN / finN * 100 : null };
  });
}

export function portfolio(source: UiSnapshot, today = exportDate()) {
  const projects = rowsOf(source, 'projects'), goals = rowsOf(source, 'goals').filter((goal) => !cancelled(goal) && goal.inKpi === '是');
  const fin = goals.filter(done), on = fin.filter((goal) => goal.ontime !== '逾期');
  const performanceProjects = projects.filter((project) => {
    const related = rowsOf(source, 'goals').filter((goal) => goal.code === project.code);
    return (!source.context.annual && !related.length) || related.some((goal) => !cancelled(goal));
  });
  return { projects, performanceProjects, goals, fin, on, finN: fin.length, onN: on.length,
    overdue: goals.filter((goal) => goalOverdue(goal, today)),
    planN: achievements(source).reduce((total, item) => total + (item.planN ?? 0), 0),
    pw: sum(performanceProjects, 'pw'), sc: performanceProjects.reduce((total, project) => total + (projectStats(source, project.code).score ?? 0), 0) };
}

export function addMonth(month: string, delta: number): string {
  const [year, mon] = month.split('-').map(Number), date = new Date(year, mon - 1 + delta, 1);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`;
}

export function monthlyData(source: UiSnapshot, month: string) {
  const prev = addMonth(month, -1), next = addMonth(month, 1);
  const goals = (source.context.annual?.reportGoals ?? rowsOf(source,'goals')).filter((goal) => !cancelled(goal) && goal.inKpi === '是');
  const inMonth = (date: unknown, target: string) => !!date && String(date).slice(0, 7) === target;
  const codes = new Set(rowsOf(source, 'projects').map((project) => project.code));
  return { mo: month, prev, next,
    duePrev: goals.filter((goal) => inMonth(goal.planLast, prev)),
    dueThis: goals.filter((goal) => inMonth(goal.planLast, month)), dueNext: goals.filter((goal) => inMonth(goal.planLast, next)),
    finThis: goals.filter((goal) => inMonth(goal.fin, month)),
    carry: goals.filter((goal) => goal.planLast && String(goal.planLast).slice(0, 7) < month && !done(goal)),
    iss: rowsOf(source, 'issues').map(normalizeIssue).filter((issue) => issue.status !== '已闭环'),
    rsk: rowsOf(source, 'risks').filter((risk) => risk.level === '高' || !risk.level),
    dvs: source.context.directives.filter((directive) => source.context.bootstrap.scope === 'all' || directive.code === '全部' || codes.has(directive.code)) };
}
