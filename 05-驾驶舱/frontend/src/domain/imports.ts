import type { BusinessRow, UiSnapshot } from '../api/types';
import { datasets, importAliases } from './datasets';
import { fieldRule, goalCompletionError, rowsOf } from './fields';

export const importable = new Set(['engineering_worklist', 'it_projects', 'monthly', 'issues']);
const mergeKeys: Record<string, string[]> = { engineering_worklist: ['id'], it_projects: ['id'], projects: ['code'],
  goals: ['code', 'goal'], tasks: ['code', 'ms', 'work'], depts: ['dept'], people: ['no'], issues: ['code', 'cat', 'desc'],
  risks: ['code', 'type', 'desc'], monthly: ['code', 'ym'], achieve: ['goal', 'big'] };
const normHeader = (value: string) => value.replace(/^\uFEFF/, '').replace(/\s+/g, '').trim();

export function parseCSV(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [], current = '', quoted = false;
  const source = text.replace(/^\uFEFF/, '');
  for (let i = 0; i < source.length; i++) {
    const char = source[i];
    if (quoted) {
      if (char === '"') {
        if (source[i + 1] === '"') { current += '"'; i++; } else quoted = false;
      } else current += char;
    } else if (char === '"') quoted = true;
    else if (char === ',') { row.push(current); current = ''; }
    else if (char === '\n') { row.push(current); rows.push(row); row = []; current = ''; }
    else if (char !== '\r') current += char;
  }
  if (current !== '' || row.length) { row.push(current); rows.push(row); }
  return rows.filter((item) => item.some((value) => value.trim()));
}

export function csvForDataset(dataset: string, rows: BusinessRow[]): string {
  const columns = datasets[dataset].columns;
  const quote = (value: unknown) => {
    const text = Array.isArray(value) ? value.join('、') : String(value ?? '');
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  return [columns.map((column) => quote(column.title)).join(','),
    ...rows.map((row) => columns.map((column) => quote(row[column.field])).join(','))].join('\n');
}

function importKey(dataset: string, row: BusinessRow): string | null {
  if (['it_projects', 'engineering_worklist'].includes(dataset) && !row.id) return null;
  return mergeKeys[dataset]?.map((field) => String(row[field] ?? '').trim()).join('|') ?? null;
}

export function mergeImported(dataset: string, before: BusinessRow[], incoming: BusinessRow[]) {
  const rows = [...before], positions = new Map<string, number>();
  rows.forEach((row, i) => { const key = importKey(dataset, row); if (key !== null && !positions.has(key)) positions.set(key, i); });
  let updated = 0, added = 0;
  incoming.forEach((row) => {
    const key = importKey(dataset, row), at = key === null ? undefined : positions.get(key);
    if (at === undefined) {
      if (key !== null) positions.set(key, rows.length);
      rows.push({ ...row }); added++;
    } else {
      rows[at] = { ...rows[at], ...Object.fromEntries(Object.entries(row).filter(([, value]) =>
        value !== '' && value !== null && !(Array.isArray(value) && !value.length))) };
      updated++;
    }
  });
  return { rows, updated, added };
}

export function normalizeMonth(value: unknown): string {
  const text = String(value ?? '').trim();
  const months = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
  let year: number | undefined, month: number | undefined;
  let match = /^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*月?/.exec(text);
  if (match) { year = +match[1]; month = +match[2]; }
  else if ((match = /^(\d{2})\s*[-/.]\s*(\d{1,2})\s*月?$/.exec(text))) { year = 2000 + +match[1]; month = +match[2]; }
  else if ((match = /^(\d{2})\s*[-/.]?\s*([A-Za-z]{3})/.exec(text))) { year = 2000 + +match[1]; month = months.indexOf(match[2].toLowerCase()) + 1; }
  else if ((match = /^([A-Za-z]{3})[a-z]*\s*[-/.]?\s*(\d{2,4})$/.exec(text))) {
    year = +match[2] < 100 ? 2000 + +match[2] : +match[2]; month = months.indexOf(match[1].toLowerCase()) + 1;
  }
  return year && month && month >= 1 && month <= 12 ? `${year}-${String(month).padStart(2, '0')}` : text;
}

export function normalizeIssue(row: BusinessRow): BusinessRow {
  const result = { ...row };
  for (const field of ['raiseYm', 'targetYm']) if (row[field]) result[field] = normalizeMonth(row[field]);
  if ((row.prog !== null && row.prog !== undefined && row.prog !== '' && Number(row.prog) >= 100) || row.status === '已完成')
    result.status = '已闭环';
  return result;
}

export interface ImportPreview { incoming: BusinessRow[]; missing: string[]; warnings: string[]; overwrite: string[] }

export function inspectImport(dataset: string, text: string, snapshot: UiSnapshot): ImportPreview {
  const head = text.slice(0, 2000), line = head.split(/\r?\n/)[0];
  const controls = [...head].filter((char) => { const code = char.charCodeAt(0); return code < 9 || (code > 13 && code < 32); }).length;
  if (head.length && controls / head.length > .05) throw new Error('内容不是文本，可能被加密。请从Excel复制内容或使用未加密的UTF-8 CSV。');
  if (line.length && [...line].filter((char) => char === '\uFFFD').length / line.length > .05)
    throw new Error('文件不是UTF-8编码，请另存为CSV UTF-8或复制内容。');
  const rows = parseCSV(text);
  if (rows.length < 2) throw new Error('CSV至少需要表头和一行数据。');
  const header = rows[0].map(normHeader);
  if (header.length <= 6 && ['年度累计支出(万元)', '项目累计支出(万元)'].every((column) => header.includes(normHeader(column))))
    throw new Error('这是累计口径的老格式。请使用项目代码、月份(YYYY-MM)、本月投入(万元)，累计支出由服务端计算。');
  const counts = Object.entries(datasets).map(([key, definition]) => {
    const positions = definition.columns.map((column) => [column.title, ...(importAliases[definition.title]?.[column.title] ?? [])]
      .map(normHeader).reduce((at, title) => at < 0 ? header.indexOf(title) : at, -1));
    return { key, definition, positions, hit: positions.filter((at) => at >= 0).length };
  });
  const mine = counts.find((item) => item.key === dataset)!;
  const better = counts.filter((item) => item.hit > mine.hit).sort((a, b) => b.hit - a.hit
    || b.hit / b.definition.columns.length - a.hit / a.definition.columns.length)[0];
  if (better) throw new Error(`选择的是「${mine.definition.title}」，表头更像「${better.definition.title}」（${mine.hit}列 / ${better.hit}列）。请核对底单类型。`);
  if (!mine.hit) throw new Error('表头不匹配，未找到可识别的列名。');
  const warnings: string[] = [];
  const incoming = rows.slice(1).map((row) => Object.fromEntries(mine.positions.flatMap((at, index) => {
    if (at < 0) return [];
    const field = mine.definition.columns[index].field, raw = String(row[at] ?? '').trim();
    const rule = fieldRule(snapshot.context.fieldRules, dataset, field);
    let value: unknown = raw;
    if (rule.kind === 'num' || rule.kind === 'int') {
      const number = Number(raw.replace(/[%％]\s*$/, ''));
      value = !raw || !Number.isFinite(number) ? null : number;
      if (raw && value === null && warnings.length < 12) warnings.push(`${mine.definition.columns[index].title} = 「${raw}」无法解析为数字，按空值处理。`);
    } else if (rule.kind === 'list') value = raw ? raw.split('、').filter(Boolean) : [];
    return [[field, value]];
  }))).filter((row) => Object.values(row).some((value) => value !== '' && value !== null && !(Array.isArray(value) && !value.length)));
  incoming.forEach((row, index) => {
    const error = goalCompletionError(dataset, row);
    if (error) throw new Error(`第 ${index + 2} 行：${error}`);
  });
  const overwrite: string[] = [];
  if (dataset === 'monthly') {
    const have = rowsOf(snapshot, 'monthly');
    for (const month of [...new Set(incoming.map((row) => String(row.ym ?? '')).filter(Boolean))].sort()) {
      const existing = have.filter((row) => row.ym === month).length;
      if (existing) overwrite.push(`${month}（库里 ${existing} 行，文件里 ${incoming.filter((row) => row.ym === month).length} 行）`);
    }
  }
  return { incoming, missing: mine.definition.columns.filter((_column, i) => mine.positions[i] < 0).map((column) => column.title), warnings, overwrite };
}
