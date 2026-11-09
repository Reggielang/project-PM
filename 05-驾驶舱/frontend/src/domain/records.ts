import type { BusinessRow, RowChange } from '../api/types';

export interface BoundRow { rowKey: string | null; version: number | null; value: BusinessRow }
export interface BoundDataset { rows: BoundRow[]; editable: boolean; reason?: string }
export type Drafts = Record<string, BusinessRow>;

export function bindRows(values: BusinessRow[], keys: string[] = [], versions: number[] = []): BoundDataset {
  const editable = keys.length === values.length && versions.length === values.length
    && new Set(keys).size === keys.length && keys.every((key) => typeof key === 'string' && key.length > 0)
    && versions.every((version) => Number.isInteger(version) && version > 0);
  return {
    editable, reason: editable ? undefined : '行主键或版本与数据不一致，该底单不可编辑，请刷新后重试。',
    rows: values.map((value, i) => ({ value, rowKey: editable ? keys[i] : null, version: editable ? versions[i] : null })),
  };
}

export function changeCell(drafts: Drafts, row: BoundRow, field: string, value: unknown): Drafts {
  if (row.rowKey === null || row.version === null) throw new Error('行身份不完整，不可编辑。');
  const next = { ...drafts };
  const patch = { ...next[row.rowKey] };
  if (JSON.stringify(value) === JSON.stringify(row.value[field])) delete patch[field];
  else patch[field] = value;
  if (Object.keys(patch).length) next[row.rowKey] = patch;
  else delete next[row.rowKey];
  return next;
}

export function collectChanges(dataset: string, bound: BoundDataset, drafts: Drafts): RowChange[] {
  if (!bound.editable) throw new Error(bound.reason);
  return Object.entries(drafts).map(([rowKey, patch]) => {
    const row = bound.rows.find((item) => item.rowKey === rowKey);
    if (!row || row.version === null) throw new Error('待保存的行已不在当前快照，请核对后重新编辑。');
    return { dataset, rowKey, version: row.version, patch };
  });
}
