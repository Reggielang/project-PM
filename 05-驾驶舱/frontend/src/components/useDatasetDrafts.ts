import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { request } from '../api/client';
import type { UiSnapshot } from '../api/types';
import { bindRows, changeCell, collectChanges, type BoundRow, type Drafts } from '../domain/records';
import { fieldRule, goalCompletionError, issueDepartmentEdit, rowsOf, valueError } from '../domain/fields';
import { changesAudit, writeAudit } from '../domain/audit';

export function useDatasetDrafts(dataset: string, snapshot: UiSnapshot, refresh: () => Promise<void>) {
  const [baseline, setBaseline] = useState(snapshot);
  const [drafts, setDrafts] = useState<Drafts>({});
  const held = useRef(drafts);
  const busy = useRef(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [warning, setWarning] = useState('');
  const [failedRows, setFailedRows] = useState<string[]>([]);
  const [needsReload, setNeedsReload] = useState(false);
  const cells = Object.values(drafts).reduce((sum, patch) => sum + Object.keys(patch).length, 0);
  useEffect(() => { if (!cells) setBaseline(snapshot); }, [snapshot, cells]);
  const bound = useMemo(() => bindRows(rowsOf(baseline, dataset), baseline.context.rowKeys[dataset],
    baseline.context.rowVersions[dataset]), [baseline, dataset]);
  const errors = Object.fromEntries(Object.entries(drafts).flatMap(([key, patch]) =>
    Object.entries(patch).map(([field, value]) => [key + '\0' + field,
      valueError(fieldRule(baseline.context.fieldRules, dataset, field), value)])
      .filter(([, message]) => message)));
  for (const [key, patch] of Object.entries(drafts)) {
    if (!['status', 'fin'].some((field) => Object.hasOwn(patch, field))) continue;
    const row = bound.rows.find((item) => item.rowKey === key);
    const message = goalCompletionError(dataset, { ...row?.value, ...patch });
    if (message) errors[key + '\0fin'] = message;
  }
  const edit = useCallback((row: BoundRow, field: string, value: unknown) => {
    const next = changeCell(held.current, row, field, dataset === 'issues' && field === 'respDept'
      ? issueDepartmentEdit(row.value[field], value, baseline.context.issueDepartments) : value);
    held.current = next; setDrafts(next);
    setFailedRows([]);
  }, [dataset, baseline.context.issueDepartments]);
  const discard = useCallback(() => { held.current = {}; setDrafts({}); setError(''); setFailedRows([]); }, []);
  async function reload() {
    try { await refresh(); discard(); setNeedsReload(false); }
    catch (failure) { setError((failure as Error).message); }
  }
  async function save() {
    if (busy.current || needsReload || Object.keys(errors).length) return;
    const changes = collectChanges(dataset, bound, held.current);
    if (!changes.length || changes.some((change) => Object.entries(change.patch).some(([field, value]) =>
      valueError(fieldRule(baseline.context.fieldRules, dataset, field), value)))) return;
    busy.current = true; setSaving(true); setError(''); setWarning(''); setFailedRows([]);
    let acknowledged = false;
    try {
      await request('/api/edits', { method: 'POST', body: { changes: changes.map(change => ({ ...change,
        financeVersion: bound.rows.find(row => row.rowKey === change.rowKey)?.value.financeVersion })), year: baseline.context.annual?.year } });
      acknowledged = true;
      setWarning(await writeAudit(changesAudit(baseline.context.bootstrap, window.location.hash.slice(2).split('/')[0] || 'data', changes,
        { [dataset]: Object.fromEntries(bound.rows.map((row) => [row.rowKey!, row.value])) })));
      await refresh();
      discard();
    } catch (failure) {
      setError(acknowledged ? `数据已保存，但刷新失败。请重新读取后再编辑：${(failure as Error).message}`
        : `保存失败，填写内容已保留：${(failure as Error).message}`);
      setNeedsReload(acknowledged);
      if (!acknowledged) setFailedRows(changes.map((row) => row.rowKey));
    } finally { busy.current = false; setSaving(false); }
  }
  useEffect(() => {
    if (!cells) return;
    const beforeUnload = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', beforeUnload);
    return () => window.removeEventListener('beforeunload', beforeUnload);
  }, [cells]);
  return { baseline, bound, drafts, cells, errors, saving, error, warning, failedRows, needsReload, edit, discard, save, reload };
}
