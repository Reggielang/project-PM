import { request } from '../api/client';
import type { Bootstrap, BusinessRow, RowChange } from '../api/types';
import { pageLabels } from '../app/navigation';
import { datasets, projectEditorColumns, staffDatasets } from './datasets';

export function auditEntry(identity: Bootstrap, page: string, action: string, detail: string, now = new Date()): BusinessRow {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' })
    .formatToParts(now).map(({ type, value }) => [type, value]));
  return { t: `${parts.year}/${parts.month}/${parts.day} ${parts.hour}:${parts.minute}:${parts.second}`,
    who: identity.displayName, pg: pageLabels[page] ?? page, act: action, det: detail };
}

export function changesAudit(identity: Bootstrap, page: string, changes: RowChange[],
  before: Record<string, Record<string, BusinessRow>>, now?: Date): BusinessRow[] {
  const display = (value: unknown) => {
    const text = Array.isArray(value) ? value.join('、') : String(value ?? '');
    return !text ? '空' : text.length > 40 ? text.slice(0, 40) + '…' : text;
  };
  return changes.map((change) => {
    const definition = datasets[change.dataset] ?? staffDatasets[change.dataset];
    const columns = change.dataset === 'projects' ? [...datasets.projects.columns, ...projectEditorColumns]
      : definition?.columns ?? [];
    const detail = Object.entries(change.patch).map(([field, value]) => {
      const title = (columns.find((column) => column.field === field)?.title ?? field).replace(/（[^）]*）/g, '');
      return `${title} ${display(before[change.dataset]?.[change.rowKey]?.[field])} → ${display(value)}`;
    }).join('；');
    return auditEntry(identity, page, '底单网格编辑', `${definition?.title ?? change.dataset} · ${change.rowKey}：${detail}`, now);
  });
}

export async function writeAudit(entries: BusinessRow[]): Promise<string> {
  try {
    for (let start = 0; start < entries.length; start += 200)
      await request('/api/log', { method: 'POST', body: { entries: entries.slice(start, start + 200) } });
    return '';
  } catch (failure) {
    return `数据操作已成功，但操作日志未完整写入：${(failure as Error).message}`;
  }
}
