import { useRef, useState } from 'react';
import { Alert, App, Button, Input, Modal, Typography } from 'antd';
import { downloadFile, exportDate } from '../api/files';
import { request } from '../api/client';
import type { UiSnapshot } from '../api/types';
import { auditEntry, writeAudit } from '../domain/audit';
import { datasets } from '../domain/datasets';
import { rowsOf } from '../domain/fields';
import { csvForDataset, importable, inspectImport, mergeImported, normalizeIssue, type ImportPreview } from '../domain/imports';

export function ImportDataset({ dataset, snapshot, refresh, onClose }: {
  dataset: string; snapshot: UiSnapshot; refresh: () => Promise<void>; onClose: () => void;
}) {
  const { message, modal } = App.useApp();
  const [source] = useState(snapshot);
  const [text, setText] = useState('');
  const [filename, setFilename] = useState('粘贴导入.csv');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [needsReload, setNeedsReload] = useState(false);
  const busy = useRef(false);
  const allowed = importable.has(dataset) && source.context.importableDatasets.includes(dataset)
    && !!source.context.datasetTokens[dataset];
  function changeText(value: string) { setText(value); setError(''); }
  async function readFile(file: File) {
    if (busy.current || needsReload) return;
    busy.current = true; setSaving(true); setError('');
    try {
      let value;
      if (/\.xlsx$/i.test(file.name)) {
        const bytes = new Uint8Array(await file.arrayBuffer());
        if (bytes.length > 6_000_000) throw new Error('Excel文件不能超过6MB。');
        let binary = '';
        for (let start = 0; start < bytes.length; start += 8192) binary += String.fromCharCode(...bytes.subarray(start, start + 8192));
        const result = await request<{ csv: string }>('/api/import/xlsx', { method: 'POST', body: { filename: file.name, contentB64: btoa(binary) } });
        value = result.csv;
      } else value = await file.text();
      changeText(value); setFilename(file.name);
    } catch (failure) { setError((failure as Error).message); }
    finally { busy.current = false; setSaving(false); }
  }
  function inspect() {
    if (busy.current || !allowed) return;
    setError('');
    if (needsReload) { void submit(null); return; }
    try {
      const preview = inspectImport(dataset, text, source);
      const warnings = [...(preview.missing.length ? [`缺少列：${preview.missing.join('、')}。未提供的值不覆盖已有内容。`] : []), ...preview.warnings, ...preview.overwrite.map((item) => `将更新已有月份：${item}。年度支出会随之重算。`)];
      if (warnings.length) {
        busy.current = true;
        modal.confirm({ centered: true, title: '确定继续导入吗？', content: <div style={{ whiteSpace: 'pre-wrap' }}>{warnings.join('\n\n')}</div>, okText: '继续导入', cancelText: '取消', onCancel: () => { busy.current = false; }, onOk: () => { busy.current = false; return submit(preview); } });
      } else void submit(preview);
    } catch (failure) { setError((failure as Error).message); }
  }
  async function downloadCurrent() {
    try {
      const filename = `底单全量_${datasets[dataset].title}_${exportDate()}.csv`;
      const result = await request<{ fileId: number }>('/api/files', { method: 'POST', body: { category: 'dataset', dataset, filename, content: csvForDataset(dataset, rowsOf(source, dataset)) } });
      await downloadFile(`/api/files/${result.fileId}?fmt=csv`, filename);
    } catch (failure) { setError((failure as Error).message); }
  }
  async function submit(preview: ImportPreview | null) {
    if (busy.current || !allowed || !needsReload && !preview) return;
    const merged = preview ? mergeImported(dataset, rowsOf(source, dataset), preview.incoming) : null;
    busy.current = true; setSaving(true); setError('');
    let acknowledged = false;
    try {
      if (needsReload) { await refresh(); onClose(); return; }
      // 工程部由既有服务端事务合并；保留文件原行，避免吞掉重复/未知标识错误。
      let rows = dataset === 'engineering_worklist' ? preview!.incoming : merged!.rows;
      if (dataset === 'issues') rows = rows.map(normalizeIssue);
      await request(`/api/datasets/${dataset}`, { method: 'PUT', body: {
        rows, baseToken: source.context.datasetTokens[dataset], sourceText: text, filename,
      } });
      acknowledged = true;
      const warning = await writeAudit([auditEntry(source.context.bootstrap, 'data', '导入底单(合并)',
        `${datasets[dataset].title}：文件${preview!.incoming.length}行，更新${merged!.updated}，新增${merged!.added}`)]);
      if (warning) void message.warning(warning);
      await refresh(); onClose();
    } catch (failure) {
      setError(acknowledged ? `已导入，但刷新失败，请重新读取：${(failure as Error).message}` : `未完成导入，文件和输入已保留：${(failure as Error).message}`);
      setNeedsReload(acknowledged);
    } finally { busy.current = false; setSaving(false); }
  }
  return <Modal open centered width={1240} title={`导入 · ${datasets[dataset].title}`} onCancel={onClose}
    closable={!saving} mask={{ closable: !saving }} keyboard={!saving} footer={<>
      <Button type="primary" loading={saving} disabled={!allowed} onClick={inspect}>{needsReload ? '重新读取' : '合并导入'}</Button>
      <Button disabled={saving} onClick={onClose}>取消</Button></>}>
    <div className="drill-summary">导入「{datasets[dataset].title}」<br /><small>按主键合并，文件未提到的行保留；空值不会覆盖已有内容。覆盖前系统自动留一份快照，可回退。</small></div>
    <div className="import-concurrency-note">别的人这会儿可能正在这张表上改。你打开页面之后如果有人动过它，这次导入会被拒绝，刷新看过最新内容再导一次。</div>
    {!allowed && <Alert type="error" title="当前没有导入该底单的权限，或缺少底单指纹，请重新读取。" />}
    {error && <Alert type="error" showIcon title={error} />}
    <div style={{ margin: '10px 0' }}><Button disabled={saving} onClick={() => void downloadCurrent()}>⬇ 先下载当前全量 CSV</Button> <Typography.Text type="secondary">用 Excel 改好再选回来</Typography.Text></div>
    <input type="file" aria-label="读取 CSV / Excel" accept=".csv,.xlsx,text/csv" disabled={!allowed || saving || needsReload} style={{ fontSize: 12, marginBottom: 8 }} onChange={(event) => { const file = event.target.files?.[0]; if (file) void readFile(file); }} />
    <Input.TextArea aria-label="CSV内容" rows={4} placeholder="或直接粘贴 CSV 内容（首行为表头）" value={text} disabled={saving || needsReload} onChange={(event) => changeText(event.target.value)} />
  </Modal>;
}
