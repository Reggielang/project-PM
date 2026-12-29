import type { BusinessRow, UiSnapshot } from '../api/types';
import { achievements, cancelled, done, goalOverdue, number, sum } from './business';
import { rowsOf } from './fields';

export interface ProjectFilters { dept?: string[]; big?: string[]; sub?: string[]; category?: string[]; market?: string[]; goal?: string[] }
const equal = (selected: string[] | undefined, value: unknown) => !selected?.length || selected.includes(String(value ?? ''));
const contains = (selected: string[] | undefined, value: unknown) => !selected?.length || selected.some((item) => String(value ?? '').includes(item));
export function projectMatches(project: BusinessRow, filters: ProjectFilters) {
  return equal(filters.big, project.big) && equal(filters.sub, project.sub) && equal(filters.category, project.prioCat)
    && contains(filters.market, project.mkt) && contains(filters.dept, project.dept);
}
export function budgetRate(budget: unknown, spend: unknown): number | null {
  const base = number(budget), used = number(spend);
  return base && used !== null ? used / base * 100 : null;
}
export function costModel(source: UiSnapshot, filters: ProjectFilters) {
  const rows = rowsOf(source, 'projects').filter((project) => projectMatches(project, filters))
    .map((project): BusinessRow & { totR: number | null; yrR: number | null } =>
      ({ ...project, totR: budgetRate(project.totB, project.totS), yrR: budgetRate(project.yrB, project.yrS) }));
  return { rows, totB: sum(rows, 'totB'), totS: sum(rows, 'totS'),
    over: rows.filter((project) => project.totR !== null && project.totR > 100),
    high: rows.filter((project) => project.totR !== null && project.totR >= 80 && project.totR <= 100),
    yOver: rows.filter((project) => project.yrR !== null && project.yrR > 100) };
}
export function progressModel(source: UiSnapshot, filters: ProjectFilters) {
  const projects = new Map(rowsOf(source, 'projects').map((project) => [project.code, project]));
  const all = rowsOf(source, 'goals');
  const matching = all.filter((goal) => contains(filters.dept, goal.dept) && equal(filters.goal, goal.goal)
    && projectMatches(projects.get(goal.code) ?? {}, { ...filters, dept: [] }));
  const visibleGoals = matching.filter(goal=>goal.inKpi==='是');
  const goals = visibleGoals.filter((goal) => !cancelled(goal));
  const grouped = rowsOf(source, 'achieve').some(type=>type.byGroup);
  const ach = grouped ? achievements(source, goals).filter(type=>type.dataN>0).map(type=>({...type,planN:type.dataN,
    unfinN:type.dataN-type.finN,rate:type.finN/type.dataN*100})) :
    achievements(source, filters.dept?.length ? all.filter((goal) => contains(filters.dept, goal.dept)) : all)
      .filter((type) => equal(filters.goal, type.goal));
  const fin = goals.filter(done), on = fin.filter((goal) => goal.ontime !== '逾期');
  return { goals, matching, visibleGoals, achievements: ach, fin, on, planN: ach.reduce((total, type) => total + (type.planN ?? 0), 0),
    lag: goals.filter((goal) => goalOverdue(goal) || done(goal) && goal.ontime === '逾期') };
}
