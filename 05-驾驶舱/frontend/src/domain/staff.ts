import type { BusinessRow, UiSnapshot } from '../api/types';
import { bindRows } from './records';
import { rowsOf } from './fields';
import { cancelled, done, names, number, projectStats, sum } from './business';

export const staffStages = ['在研', '申报', '发补', '变更/工艺优化/协助调查', '评估调研'];
export const staffCounts = ['researchN', 'declarationN', 'supplementN', 'changeN', 'evaluationN'];
export interface StaffFilter { owner: string; dept: string; stage: string }
interface OwnerView { owner: string; rowKeys: string[]; summary: BusinessRow[] }

export function staffRatio(source: UiSnapshot, filter: StaffFilter) {
  const views = (source.data.staff_efficiency_owner_views ?? []) as OwnerView[];
  const view = views.find((item) => item.owner === filter.owner);
  const bound = bindRows(rowsOf(source, 'staff_efficiency_projects'), source.context.rowKeys.staff_efficiency_projects,
    source.context.rowVersions.staff_efficiency_projects);
  return { bound, summary: filter.owner ? view?.summary ?? [] : rowsOf(source, 'staff_efficiency_summary'),
    rows: bound.rows.filter((row) => (!filter.owner || !!row.rowKey && !!view?.rowKeys.includes(row.rowKey))
      && (!filter.dept || row.value.dept === filter.dept) && (!filter.stage || row.value.stageCategory === filter.stage)) };
}

interface PersonEfficiency extends BusinessRow { name: string; projs: string[]; goals: number; done: number; n: number; rate: number | null }
export function staffEfficiency(source: UiSnapshot, deptFilter: string[], stageFilter: string[]) {
  const projects = rowsOf(source, 'projects').filter((project) => (!deptFilter.length || deptFilter.some((dept) => String(project.dept ?? '').includes(dept)))
    && (!stageFilter.length || stageFilter.includes(String(project.stage ?? ''))));
  const departments = rowsOf(source, 'depts').filter((dept) => dept.inEff
    && (source.context.bootstrap.configuredRole !== '科室主任' || !source.context.bootstrap.dept || dept.dept === source.context.bootstrap.dept)
    && (!deptFilter.length || deptFilter.some((name) => String(dept.dept ?? '').includes(name))));
  const perPerson = new Map<string, PersonEfficiency>();
  projects.forEach((project) => {
    for (const name of (project.team ?? []) as string[]) {
      if (!perPerson.has(name)) perPerson.set(name, { name, projs: [], goals: 0, done: 0, n: 0, rate: null });
      perPerson.get(name)!.projs.push(String(project.code));
    }
  });
  rowsOf(source, 'goals').filter((goal) => !cancelled(goal)).forEach((goal) => names(goal.owner).forEach((name) => {
    const person = perPerson.get(name); if (person) { person.goals++; if (done(goal)) person.done++; }
  }));
  const people = [...perPerson.values()].map((person) => {
    const record = rowsOf(source, 'people').find((row) => row.name === person.name) ?? {};
    return { ...person, dept: record.dept ?? '', pos: record.pos ?? '', no: record.no ?? '', n: person.projs.length,
      rate: person.goals ? person.done / person.goals * 100 : null };
  });
  const stats = departments.map((dept): BusinessRow & { gEff: number | null } => {
    const members = projects.filter((project) => String(project.dept ?? '').includes(String(dept.dept)));
    const goals = rowsOf(source, 'goals').filter((goal) => !cancelled(goal) && String(goal.dept ?? '').includes(String(dept.dept))), completed = goals.filter(done).length;
    const headcount = number(dept.n);
    return { ...dept, projN: members.length, eff: headcount ? members.length / headcount : null, goals: goals.length, done: completed,
      gEff: headcount ? completed / headcount : null, rate: goals.length ? completed / goals.length * 100 : null,
      score: members.reduce((total, project) => total + (projectStats(source, project.code).score ?? 0), 0) };
  });
  return { projects, people, departments: stats, effN: sum(departments, 'n') };
}

export function outputLeaders<T>(rows:T[], value:(row:T)=>number|null) {
  const maximum = rows.reduce((best,row)=>Math.max(best,value(row)??0),0);
  return maximum>0 ? rows.filter(row=>value(row)===maximum) : [];
}
