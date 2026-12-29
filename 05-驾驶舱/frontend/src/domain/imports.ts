import type { BusinessRow, RowChange, UiSnapshot } from '../api/types';
import { datasets, importAliases } from './datasets';
import { bindRows } from './records';
import { valueError, fieldRule, goalCompletionError, rowsOf } from './fields';

export const importable = new Set(['goals', 'projects', 'engineering_worklist', 'it_projects', 'monthly', 'issues']);
// 无整表导入权限的明细沿用逐行编辑接口，文件只能更新原记录。
export const updateSheets = new Set(['tasks','nodes','deviation','depts','people','risks','achieve']);
function boundSheet(dataset:string,snapshot:UiSnapshot) {
  const c=snapshot.context;
  return bindRows(rowsOf(snapshot,dataset),c.rowKeys[dataset],c.rowVersions[dataset]);
}
export function canImport(dataset:string,snapshot:UiSnapshot) {
  const c=snapshot.context;
  if(!c.allowedDatasets.includes(dataset)||!c.bootstrap.allowedPages.includes('data'))return false;
  if(!updateSheets.has(dataset))return importable.has(dataset)&&c.importableDatasets.includes(dataset)&&!!c.datasetTokens[dataset];
  const rows=rowsOf(snapshot,dataset);
  return c.writableDatasets.includes(dataset)&&!!c.editableFields[dataset]?.length&&rows.length>0
    &&!(dataset==='achieve'&&rows.some(r=>r.byGroup))&&boundSheet(dataset,snapshot).editable;
}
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

export function csvForDataset(dataset: string, rows: BusinessRow[], snapshot?:UiSnapshot): string {
  const columns = dataset==='goals' && rows.some(r=>r.year)
    ? [{field:'year',title:'归属年度'},...(rows.some(r=>r.sourceId)?[{field:'sourceId',title:'来源编号'}]:[]),...datasets[dataset].columns] : datasets[dataset].columns;
  if(snapshot && updateSheets.has(dataset) && canImport(dataset,snapshot)){
    const bound=boundSheet(dataset,snapshot);
    const identities=new Map(bound.rows.map(r=>[r.value,r]));
    const values=rows.map(r=>{
      const entry=identities.get(r);
      if(!entry)throw new Error('导出行已变化，请刷新后重试。');
      return {...r,_key:dataset+'|'+entry.rowKey,_version:entry.version};
    });
    return csvRows([...columns,{field:'_key',title:'行标识'},{field:'_version',title:'行版本'}],values);
  }
  return csvRows(columns,rows);
}
export function csvRows(columns:{field:string;title:string}[],rows:BusinessRow[]){
  const quote = (value: unknown) => {
    const text = Array.isArray(value) ? value.join('、') : String(value ?? '');
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  return [columns.map((column) => quote(column.title)).join(','),
    ...rows.map((row) => columns.map((column) => quote(row[column.field])).join(','))].join('\n');
}

function importKey(dataset: string, row: BusinessRow): string | null {
  if (['it_projects', 'engineering_worklist'].includes(dataset) && !row.id) return null;
  if (dataset==='goals' && row.sourceId) return JSON.stringify([row.code,row.goal,row.sourceId]);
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

function inspectUpdates(dataset:string,snapshot:UiSnapshot,header:string[],rows:string[][],positions:number[]):RowChange[] {
  if(!canImport(dataset,snapshot))throw new Error('该底单当前不允许批量更新。');
  const key=header.indexOf('行标识'),version=header.indexOf('行版本');
  if(key<0||version<0)throw new Error('请先导出当前 Excel，保留行标识和行版本。');
  if(new Set(header.filter(Boolean)).size!==header.filter(Boolean).length)throw new Error('表头重复，请核对文件。');
  const bound=boundSheet(dataset,snapshot);
  const index=new Map(bound.rows.map(r=>[dataset+'|'+r.rowKey,r]));
  const used=new Set<string>(),changes:RowChange[]=[];
  rows.forEach((row,i)=>{
    const id=row[key],current=index.get(id),line='第 '+(i+2)+' 行';
    if(!current?.rowKey||!current.version)throw new Error(line+'没有对应的可见记录，不允许新增。');
    if(used.has(id))throw new Error(line+'行标识重复。');
    used.add(id);
    if(Number(row[version])!==current.version)throw new Error(line+'版本已变化，请重新导出。');
    const patch:BusinessRow={};
    positions.forEach((at,j)=>{
      const raw=row[at]?.trim();
      if(!raw)return;
      const {field,title}=datasets[dataset].columns[j];
      const old=current.value[field];
      const original=Array.isArray(old)?old.join('、'):String(old??'');
      if(raw.replace(/\r\n/g,'\n')===original.trim().replace(/\r\n/g,'\n'))return;
      if(!snapshot.context.editableFields[dataset].includes(field))throw new Error(line+'「'+title+'」不可修改。');
      const rule=fieldRule(snapshot.context.fieldRules,dataset,field);
      const value=rule.kind==='num'||rule.kind==='int'?Number(raw.replace(/[%％]$/,'')):rule.kind==='list'?raw.split('、'):raw;
      const reason=valueError(rule,value);
      if(reason)throw new Error(line+'「'+title+'」'+reason);
      if(value!==old)patch[field]=value;
    });
    if(Object.keys(patch).length)changes.push({dataset,rowKey:current.rowKey,version:current.version,patch});
  });
  if(!changes.length)throw new Error('文件与底单一致，没有需要更新的内容。');
  return changes;
}
export interface ImportPreview { changes?:RowChange[]; incoming: BusinessRow[]; missing: string[]; warnings: string[]; overwrite: string[] }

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
  if(updateSheets.has(dataset)){
    const changes=inspectUpdates(dataset,snapshot,header,rows.slice(1),mine.positions);
    const cells=changes.reduce((n,c)=>n+Object.keys(c.patch).length,0);
    return {changes,incoming:[],missing:[],overwrite:[],warnings:['将更新 '+changes.length+' 行、'+cells+' 个单元格。空白保留原值，不新增或删除记录。']};
  }
  if ((dataset==='goals'||dataset==='projects')&&snapshot.context.annual) {
    const y = snapshot.context.annual.year;
    const at = header.findIndex(h=>['年度','归属年度','年份','year'].includes(h));
    if (at>=0 && rows.slice(1).some(r=>r[at]?.trim() && r[at].trim()!==String(y))) throw new Error('文件归属年度与当前年度不符。');
    warnings.push('请确认本批数据属于 '+y+' 年。'+(dataset==='projects'?'项目基础资料跨年共用，已归集支出沿用财务数据。':'仅合并所选年目标。'));
  }
  const sourceIndex=dataset==='goals'&&snapshot.context.annual?header.indexOf('来源编号'):-1;
  const incoming = rows.slice(1).map((row) => ({...(sourceIndex>=0&&row[sourceIndex]?.trim()?{sourceId:row[sourceIndex].trim()}:{}),...Object.fromEntries(mine.positions.flatMap((at, index) => {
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
  }))} as BusinessRow)).filter((row) => Object.values(row).some((value) => value !== '' && value !== null && !(Array.isArray(value) && !value.length)));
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
