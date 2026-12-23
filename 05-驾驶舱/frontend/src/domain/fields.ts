import type { BusinessRow, FieldRule, UiSnapshot } from '../api/types';

export const multipleFields = new Set(['projects.owner', 'issues.resp', 'issues.respDept']);
export const rowsOf = (snapshot: UiSnapshot, dataset: string) => (snapshot.data[dataset] ?? []) as BusinessRow[];
export const splitValues = (value: unknown) => String(value ?? '').split('、').map((v) => v.trim()).filter(Boolean);

const registrationNames = new Map([['国内注册', '国内注册部'], ['国际注册', '国际注册部']]);

const registrationDepartments = new Set(registrationNames.values());
export const isRegistrationDepartment = (value: string) => registrationDepartments.has(value);

export function issueDepartments(value: unknown): string[] {
  const names = Array.isArray(value) ? value.map((v) => String(v ?? '').trim()).filter(Boolean) : splitValues(value);
  return [...new Set(names.map((name) => registrationNames.get(name) ?? name))];
}

// 恢复原集合时交回原文，避免简称、重复项或顺序变化产生额外的保存字段。
export function issueDepartmentEdit(original: unknown, value: unknown): unknown {
  const before = issueDepartments(original);
  if (!before.length && !value) return original;
  if (!before.some(isRegistrationDepartment)) return value;
  const after = issueDepartments(value);
  return before.length === after.length && before.every((name) => after.includes(name)) ? original : value;
}

export function fieldRule(rules: Record<string, FieldRule>, dataset: string, field: string): FieldRule {
  return rules[`${dataset}.${field}`] ?? rules[field] ?? { kind: 'text', max: 500 };
}

export function coerceValue(rule: FieldRule, raw: unknown): unknown {
  if (rule.kind === 'list') return String(raw ?? '').split(/[、,，;；\r\n]/).map((v) => v.trim()).filter(Boolean);
  const text = String(raw ?? '').trim();
  if (rule.kind === 'num' || rule.kind === 'int') return text === '' ? null : Number.isNaN(Number(text)) ? text : Number(text);
  return rule.kind === 'enum' ? text.replace(/[\r\n]+/g, '') : text;
}

export function valueError(rule: FieldRule, value: unknown): string {
  if (value === null || value === undefined || value === '') return '';
  if (rule.kind === 'enum') {
    if (typeof value !== 'string') return '要从给定的选项里选';
    const parts = rule.multi ? splitValues(value) : [value];
    const outside = parts.filter((part) => !(rule.values ?? []).includes(part));
    return outside.length ? `「${outside.join('、')}」不在可选范围内` : '';
  }
  if (rule.kind === 'num' || rule.kind === 'int') {
    if (typeof value !== 'number' || !Number.isFinite(value)) return '要填数字';
    if (rule.kind === 'int' && !Number.isInteger(value)) return '要填整数';
    if (rule.min !== undefined && value < rule.min) return `不能小于 ${rule.min}`;
    if (rule.max !== undefined && value > rule.max) return `不能大于 ${rule.max}`;
    return '';
  }
  if (rule.kind === 'date' || rule.kind === 'month') {
    const withDay = rule.kind === 'date';
    if (typeof value !== 'string' || !(withDay ? /^\d{4}-\d{2}-\d{2}$/ : /^\d{4}-\d{2}$/).test(value))
      return `格式要写成 ${withDay ? 'YYYY-MM-DD' : 'YYYY-MM'}`;
    const [year, month, day = 1] = value.split('-').map(Number);
    const probe = new Date(year, month - 1, day);
    return probe.getFullYear() === year && probe.getMonth() === month - 1 && probe.getDate() === day
      ? '' : '不是一个真实存在的日期';
  }
  if (rule.kind === 'list') {
    if (!Array.isArray(value) || value.some((item) => typeof item !== 'string')) return '要填一组人名';
    return value.join('').length > 500 ? '整体不能超过500字' : '';
  }
  if (typeof value !== 'string') return '要填文本';
  return value.length > (rule.max ?? 500) ? `不能超过 ${rule.max ?? 500} 字` : '';
}

export function goalCompletionError(dataset: string, row: BusinessRow): string {
  if (dataset !== 'goals' || !['已完成', '滞后完成'].includes(String(row.status))) return '';
  return !row.fin || valueError({ kind: 'date' }, row.fin) ? '选择已完成或滞后完成时，必须填写有效的实际完成日期。' : '';
}

export function sortedOptions(values: unknown[], department = false): string[] {
  const unique = [...new Set(values.map((v) => String(v ?? '').trim()).filter(Boolean))];
  const order = ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十'];
  return unique.sort((a, b) => {
    if (department) {
      const rank = (v: string) => {
        const room = /^化学研究([一二三四五六七八九十]+)室$/.exec(v);
        return room ? order.includes(room[1]) ? order.indexOf(room[1]) : 50 : v === '药理室' ? 90 : v.startsWith('未分配') ? 999 : 99;
      };
      if (rank(a) !== rank(b)) return rank(a) - rank(b);
    }
    return a.localeCompare(b, 'zh-CN', { numeric: true });
  });
}

const optionSources = new WeakMap<UiSnapshot, Map<string, string[]>>();

function cachedOptions(snapshot: UiSnapshot, key: string, collect: () => unknown[], department = false): string[] {
  let byField = optionSources.get(snapshot);
  if (!byField) { byField = new Map(); optionSources.set(snapshot, byField); }
  let options = byField.get(key);
  if (!options) { options = sortedOptions(collect(), department); byField.set(key, options); }
  return options;
}

export function fieldOptions(snapshot: UiSnapshot, dataset: string, field: string, row: BusinessRow): string[] | undefined {
  const rule = fieldRule(snapshot.context.fieldRules, dataset, field);
  const id = `${dataset}.${field}`;
  const multi = multipleFields.has(id) || rule.multi;
  const current = id === 'issues.respDept' ? issueDepartments(row[field])
    : Array.isArray(row[field]) ? row[field] : multi ? splitValues(row[field]) : [row[field]];
  const merge = (values: unknown[]) => sortedOptions([...values, ...current], ['dept', 'respDept'].includes(field));
  const shared = (key: string, collect: () => unknown[]) => {
    const options = cachedOptions(snapshot, key, collect, ['dept', 'respDept'].includes(field));
    return current.every((value) => !String(value ?? '').trim() || options.includes(String(value).trim()))
      ? options : merge(options);
  };
  if (multipleFields.has(id)) {
    return shared(id, () => {
      const source = field === 'respDept' ? rowsOf(snapshot, 'depts').map((r) => r.dept)
        : rowsOf(snapshot, 'people').map((r) => r.name);
      const values = [...source, ...rowsOf(snapshot, dataset).flatMap((r) => splitValues(r[field]))];
      return id === 'issues.respDept' ? issueDepartments(values) : values;
    });
  }
  if (id === 'goals.goal') return shared(`${id}:${String(row.big ?? '')}`,
    () => rowsOf(snapshot, 'achieve').filter((r) => !row.big || r.big === row.big).map((r) => r.goal));
  if (id === 'goals.group' || id === 'achieve.group') return shared(id, () => rowsOf(snapshot, 'achieve').map((r) => r.group));
  if (id === 'achieve.goal') return shared(id, () => [...rowsOf(snapshot, 'achieve'), ...rowsOf(snapshot, 'goals')].map((r) => r.goal));
  if (dataset === 'goals' && ['big', 'sub'].includes(field)) {
    const project = rowsOf(snapshot, 'projects').find((r) => r.code === row.code);
    if (project?.[field]) return merge([project[field]]);
    if (field === 'big') return merge(['制剂', '原料药']);
    const subtypes = snapshot.data.meta.subtypes as Record<string, string[]> | undefined;
    return shared(id, () => Object.values(subtypes ?? {}).flat());
  }
  if (id === 'issues.cat' && Array.isArray(snapshot.data.meta.issueCats)) {
    const allowed = snapshot.data.meta.issueCats.map(String);
    return [...allowed, ...current.filter((value) => value !== null && value !== undefined && value !== ''
      && !allowed.includes(String(value))).map(String)];
  }
  if (rule.kind === 'enum') {
    const values = (rule.values ?? []).map(String);
    return [...values, ...current.filter((value) => value !== null && value !== undefined && value !== ''
      && !values.includes(String(value))).map(String)];
  }
  if (field === 'code') return shared(id, () => rowsOf(snapshot, 'projects').map((r) => r.code));
  if (['dept', 'respDept'].includes(field)) return shared(id, () => rowsOf(snapshot, 'depts').map((r) => r.dept));
  if (['owner', 'resp', 'director'].includes(field) && dataset !== 'engineering_worklist')
    return shared(id, () => rowsOf(snapshot, 'people').map((r) => r.name));
  if (dataset !== 'engineering_worklist' && ['status', 'ontime', 'cat', 'prio', 'level', 'type', 'inKpi', 'group', 'pos', 'ms', 'mkt', 'yrBelong'].includes(field)) {
    const options = shared(id, () => rowsOf(snapshot, dataset).map((r) => r[field]));
    if (options.length > 0 && options.length <= 12) return options;
  }
  return undefined;
}
