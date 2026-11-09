import type { BusinessRow } from '../api/types';

export const itStages = ['需求与方案', '开发与实施', '测试与验证', '上线试运行', '验收'];
export const itStates = [
  { key: 'completed', name: '已完成', color: '#129a50' }, { key: 'running', name: '进行中', color: '#1677ef' },
  { key: 'notStarted', name: '未启动', color: '#758094' }, { key: 'late', name: '已滞后', color: '#b92127' },
] as const;
type Status = 'completed' | 'running' | 'notStarted' | 'late' | 'missing';
const counts = () => ({ completed: 0, running: 0, notStarted: 0, late: 0, missing: 0 });
const reasonGroups = [
  { name: '需求与方案', words: ['需求变更', '需求未确认', '方案未定', '需求调整'] },
  { name: '供应商与资源', words: ['等待供应商', '供应商延期', '人员不足', '资源不足', '设备未到', '采购延期'] },
  { name: '开发与集成', words: ['开发未完成', '接口未打通', '接口问题', '集成受阻', '功能缺陷'] },
  { name: '测试与验证', words: ['测试未通过', '验证未通过', '测试失败', '验证失败', '测试受阻', '验证受阻'] },
  { name: '验收与业务配合', words: ['验收延期', '等待验收', '业务未确认', '业务部门未确认', '验收未通过'] },
];
interface Reason { category: string; matches: { category: string; field: string; word: string; text: string }[] }
export interface ItItem {
  row: BusinessRow; id: string; name: string; department: string; stage: string; projectStatus: string;
  progress: number | null; dueDay: number | null; status: Status | null; isLate: boolean; lateDays: number;
  reason: Reason | null; risks: { level: number; title: string; evidence: string }[]; riskLevel: number;
}

function day(value: unknown): number | null {
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return null;
  const time = Date.parse(value + 'T00:00:00Z');
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value ? time / 86400000 : null;
}
export function stageOf(value: unknown): string {
  const text = String(value ?? '').trim();
  if (itStages.includes(text)) return text;
  if (/验收/.test(text)) return '验收';
  if (/上线|试运行|测试运行/.test(text)) return '上线试运行';
  if (/测试|验证|OQ/i.test(text)) return '测试与验证';
  if (/开发|实施|施工|进场/.test(text)) return '开发与实施';
  if (/需求|调研|方案/.test(text)) return '需求与方案';
  return '阶段待确认';
}
function reasonOf(row: BusinessRow): Reason {
  const matches: Reason['matches'] = [];
  for (const category of reasonGroups) for (const [key, field] of [['currentDone', '当月完成'], ['nextPlan', '次月计划'], ['remarks', '备注']]) {
    const text = String(row[key] ?? '');
    for (const word of category.words) if (text.includes(word)) matches.push({ category: category.name, field, word, text });
  }
  return { category: matches[0]?.category ?? '未填写原因', matches };
}
function risksOf(item: ItItem, base: number): ItItem['risks'] {
  const risks: ItItem['risks'] = [], row = item.row;
  const add = (level: number, title: string, evidence: string) => risks.push({ level, title, evidence });
  if (item.isLate) add(0, '计划已滞后', `${row.dueText} · 进度 ${item.progress}% · 滞后 ${item.lateDays} 天`);
  if (row.priority === '高' && item.progress !== null && item.progress < 100 && item.dueDay !== null
    && item.dueDay >= base && item.dueDay <= base + 7) add(0, '高优先级项目7天内到期', `${row.dueText} · 进度 ${item.progress}%`);
  if (item.progress === null) add(1, '进度待补齐', `整体进度：${row.progressPct ?? '未填'}`);
  if (item.dueDay === null) add(1, '日期待补齐', `完成时间：${row.dueText || '未填'}`);
  if (item.stage === '阶段待确认') add(1, '阶段待确认', `当前阶段：${row.currentStage || '未填'}`);
  if (item.department === '未填需求部门') add(1, '需求部门未填', '需求部门：未填');
  if (item.isLate && item.reason?.category === '未填写原因') add(2, '滞后原因待确认', '三列原文没有命中具体归因词组');
  return risks;
}
const priority = (item: ItItem) => { const at = ['高', '中', '低'].indexOf(String(item.row.priority)); return at < 0 ? 3 : at; };

export function calculateIt(input: BusinessRow[], baseDate: string, site = '') {
  const scoped = input.filter((row) => !site || String(row.site ?? '').trim() === site), base = day(baseDate) ?? 0;
  const statuses = counts(), stages = [...itStages, '阶段待确认'].map((name) => ({ name, count: 0 }));
  const reasons = [...reasonGroups.map((group) => group.name), '未填写原因'].map((name) => ({ name, count: 0 }));
  const departments = new Map<string, { name: string; total: number; late: number; counts: ReturnType<typeof counts> }>();
  const rows: ItItem[] = [], paused: ItItem[] = [], terminated: ItItem[] = [];
  let validProgress = 0, progressSum = 0, dateMissing = 0, highPriority = 0, highLate = 0, lateCount = 0, lateSum = 0, maxLate = 0;
  scoped.forEach((row, index) => {
    const progress = typeof row.progressPct === 'number' && Number.isFinite(row.progressPct) && row.progressPct >= 0 && row.progressPct <= 100 ? row.progressPct : null;
    const dueDay = day(row.dueText), projectStatus = String(row.projectStatus || '正常'), normal = projectStatus === '正常';
    const isLate = normal && progress !== null && progress < 100 && dueDay !== null && dueDay < base;
    const status: Status = progress === null ? 'missing' : progress === 100 ? 'completed' : isLate ? 'late' : progress > 0 ? 'running' : 'notStarted';
    const item: ItItem = { row, id: String(row.id || index), name: String(row.projectName || '未填项目名'),
      department: String(row.requestDept ?? '').trim() || '未填需求部门', stage: stageOf(row.currentStage), projectStatus,
      progress, dueDay, status: normal ? status : null, isLate, lateDays: isLate ? base - dueDay! : 0,
      reason: isLate ? reasonOf(row) : null, risks: [], riskLevel: 3 };
    if (!normal) { (projectStatus === '项目暂停' ? paused : terminated).push(item); return; }
    if (item.reason) reasons.find((reason) => reason.name === item.reason!.category)!.count++;
    item.risks = risksOf(item, base); item.riskLevel = item.risks.reduce((level, risk) => Math.min(level, risk.level), 3);
    rows.push(item); statuses[status]++;
    if (progress !== null) { validProgress++; progressSum += progress; }
    if (dueDay === null) dateMissing++;
    if (row.priority === '高') { highPriority++; if (isLate) highLate++; }
    if (isLate) { lateCount++; lateSum += item.lateDays; maxLate = Math.max(maxLate, item.lateDays); }
    stages.find((stage) => stage.name === item.stage)!.count++;
    if (!departments.has(item.department)) departments.set(item.department, { name: item.department, total: 0, late: 0, counts: counts() });
    const department = departments.get(item.department)!; department.total++; department.counts[status]++; if (isLate) department.late++;
  });
  rows.sort((a, b) => Number(b.isLate) - Number(a.isLate) || b.lateDays - a.lateDays || priority(a) - priority(b) || a.id.localeCompare(b.id));
  for (const independent of [paused, terminated]) independent.sort((a, b) => priority(a) - priority(b) || a.id.localeCompare(b.id));
  return { baseDate, site, scopedTotal: scoped.length, total: rows.length, completed: statuses.completed, statuses, stages, reasons,
    rows, paused, terminated, allRows: [...rows, ...paused, ...terminated], validProgress, averageProgress: validProgress ? progressSum / validProgress : null,
    lateCount, averageLate: lateCount ? lateSum / lateCount : 0, maxLate, highPriority, highLate, dateMissing,
    departments: [...departments.values()].sort((a, b) => b.late - a.late || b.total - a.total || a.name.localeCompare(b.name, 'zh-CN')),
    risks: rows.filter((item) => item.risks.length).sort((a, b) => a.riskLevel - b.riskLevel || b.lateDays - a.lateDays || a.id.localeCompare(b.id)) };
}
