import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Modal, Spin, Typography } from 'antd';
import { request } from '../api/client';
import type { UiSnapshot } from '../api/types';
import { auditEntry, writeAudit } from '../domain/audit';
import { datasets } from '../domain/datasets';
import type { BoundRow } from '../domain/records';

interface Impact { delete: Record<string, number>; km: Record<string, number>; keep: Record<string, number> }

export function DeleteRow({ dataset, snapshot, row, refresh, onClose }: {
  dataset: string; snapshot: UiSnapshot; row: BoundRow; refresh: () => Promise<void>; onClose: () => void;
}) {
  const { message } = App.useApp();
  const [source] = useState(snapshot);
  const [impact, setImpact] = useState<Impact | null>(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [needsReload, setNeedsReload] = useState(false);
  const busy = useRef(false);
  const project = dataset === 'projects';
  const allowed = source.context.writableDatasets.includes(dataset) && row.rowKey !== null && row.version !== null
    && (project ? source.context.bootstrap.flags.projectAdmin && source.context.cascadeDeleteDatasets.includes(dataset)
      : source.context.deletableDatasets.includes(dataset));
  useEffect(() => {
    if (!project || !allowed) return;
    let active = true;
    request<Impact>(`/api/projects/impact?code=${encodeURIComponent(row.rowKey!)}`)
      .then((value) => { if (active) setImpact(value); })
      .catch((failure) => { if (active) setError(`无法读取删除影响范围：${failure.message}`); });
    return () => { active = false; };
  }, [project, allowed, row.rowKey]);
  async function remove() {
    if (busy.current || !allowed || (project && !impact)) return;
    busy.current = true; setSaving(true); setError('');
    let acknowledged = false;
    try {
      if (needsReload) { await refresh(); onClose(); return; }
      const key = encodeURIComponent(row.rowKey!);
      await request(project ? `/api/projects?code=${key}` : `/api/rows/${dataset}/${key}?version=${row.version}${source.context.annual ? `&year=${source.context.annual.year}` : ''}`, { method: 'DELETE' });
      acknowledged = true;
      const warning = await writeAudit([auditEntry(source.context.bootstrap,
        window.location.hash.slice(2).split('/')[0] || 'data', project ? '删除项目' : '底单删除行',
        `${datasets[dataset].title} · ${row.rowKey}`)]);
      if (warning) void message.warning(warning);
      await refresh(); onClose();
    } catch (failure) {
      setError(acknowledged ? `已删除，但刷新失败，请重新读取：${(failure as Error).message}` : (failure as Error).message);
      setNeedsReload(acknowledged);
    } finally { busy.current = false; setSaving(false); }
  }
  const counts = (items: Record<string, number>) => Object.entries(items).filter(([, count]) => count)
    .map(([name, count]) => `${datasets[name]?.title ?? name} ${count} 条`).join('、') || '无';
  return <Modal open centered title={project ? `删除项目 · ${row.rowKey}` : `删除确认 · ${datasets[dataset].title}`} width={1240} onCancel={onClose}
    closable={!saving} keyboard={!saving} mask={{ closable: !saving }} footer={<>
      <Button danger type="primary" aria-label={project && !needsReload ? '确认删除' : undefined} loading={saving} disabled={!allowed || (project && !impact)} onClick={() => void remove()}>
        {needsReload ? '重新读取' : project ? `删除项目 ${row.rowKey}` : '确认删除'}</Button><Button disabled={saving} onClick={onClose}>取消</Button></>}>
    {!allowed && <Alert type="error" title="当前无权删除此记录，或行身份不完整。" />}
    {error && <Alert type="error" showIcon title={error} />}
    <div className="drill-summary">{project ? <>删除项目 <b>{row.rowKey}</b>　{String(row.value.name ?? '')}</> : <>将从「{datasets[dataset].title}」删除这一行</>}</div>
    {!project && <div className="delete-record">{datasets[dataset].columns.filter((column) => row.value[column.field] !== null && row.value[column.field] !== undefined && row.value[column.field] !== '').map((column) => <div key={column.field}><span>{column.title}</span><b>{Array.isArray(row.value[column.field]) ? (row.value[column.field] as string[]).join('、') : String(row.value[column.field])}</b></div>)}</div>}
    {project && !impact && !error && <Spin description="正在读取影响范围…" />}
    {project && impact && <>
      <Typography.Paragraph className="km-chain-note"><strong>一并移除：</strong>{counts(impact.delete)}；
        关键指标台账 {Object.values(impact.km).reduce((sum, count) => sum + count, 0)} 条。</Typography.Paragraph>
      <Typography.Paragraph className="km-chain-note"><strong>保留不动：</strong>{counts(impact.keep)}。
        支出仍留在财务底单，全所年度已使用总数不变，不再计入这个项目名下。</Typography.Paragraph>
    </>}
    <div className="km-chain-note">{project ? <>删除后<b>无法在页面上恢复</b>，请确认项目代码没点错。</> : <>删除后它不再出现在任何页面和导出里，<b>页面上恢复不了</b>。</>}</div>
  </Modal>;
}
