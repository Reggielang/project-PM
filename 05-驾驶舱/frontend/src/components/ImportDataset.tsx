import { useRef, useState } from 'react';
import { Alert, App, Button, Checkbox, Flex, Input, Modal, Table, Typography, Upload } from 'antd';
import { UploadOutlined } from '@ant-design/icons';
import { request } from '../api/client';
import type { UiSnapshot } from '../api/types';
import { auditEntry, writeAudit } from '../domain/audit';
import { datasets } from '../domain/datasets';
import { rowsOf } from '../domain/fields';
import { importable, inspectImport, mergeImported, normalizeIssue, type ImportPreview } from '../domain/imports';

export function ImportDataset({ dataset, snapshot, refresh, onClose }: {
  dataset: string; snapshot: UiSnapshot; refresh: () => Promise<void>; onClose: () => void;
}) {
  const { message } = App.useApp();
  const [source] = useState(snapshot);
  const [text, setText] = useState('');
  const [filename, setFilename] = useState('粘贴导入.csv');
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [needsReload, setNeedsReload] = useState(false);
  const busy = useRef(false);
  const allowed = importable.has(dataset) && source.context.importableDatasets.includes(dataset)
    && !!source.context.datasetTokens[dataset];
  function changeText(value: string) { setText(value); setPreview(null); setConfirmed(false); setError(''); }
  async function readFile(file: File) {
    if (busy.current || needsReload) return;
    busy.current = true; setSaving(true); setError(''); setPreview(null); setConfirmed(false);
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
    setError(''); setConfirmed(false); setPreview(null);
    try { setPreview(inspectImport(dataset, text, source)); }
    catch (failure) { setError((failure as Error).message); }
  }
  const merged = preview ? mergeImported(dataset, rowsOf(source, dataset), preview.incoming) : null;
  const needsConfirmation = !!preview && (preview.missing.length > 0 || preview.warnings.length > 0 || preview.overwrite.length > 0);
  async function submit() {
    if (busy.current || !allowed || (!needsReload && (!preview || !merged || (needsConfirmation && !confirmed)))) return;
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
  return <Modal open width={960} title={`导入 · ${datasets[dataset].title}`} onCancel={onClose}
    closable={!saving} mask={{ closable: !saving }} keyboard={!saving} footer={<>
      <Button disabled={saving} onClick={onClose}>取消</Button>
      <Button disabled={!allowed || saving || needsReload} onClick={inspect}>预检导入</Button>
      <Button type="primary" loading={saving} disabled={!allowed || (!needsReload && (!preview || (needsConfirmation && !confirmed)))}
        onClick={() => void submit()}>{needsReload ? '重新读取' : '确认导入'}</Button></>}>
    <Flex vertical gap="middle">
      <Alert type="info" title="按主键合并，文件未提到的行保留；空值不会覆盖已有内容。" showIcon />
      {!allowed && <Alert type="error" title="当前没有导入该底单的权限，或缺少底单指纹，请重新读取。" />}
      {error && <Alert type="error" showIcon title={error} />}
      <Upload accept=".csv,.xlsx" maxCount={1} disabled={!allowed || saving || needsReload}
        beforeUpload={(file) => { void readFile(file); return Upload.LIST_IGNORE; }}>
        <Button icon={<UploadOutlined />}>读取 CSV / Excel</Button>
      </Upload>
      <Typography.Text type="secondary">{filename}；也可以直接粘贴CSV内容。Excel读取仅转换格式，确认导入才写底单。</Typography.Text>
      <Input.TextArea aria-label="CSV内容" rows={7} value={text} disabled={saving || needsReload}
        onChange={(event) => changeText(event.target.value)} />
      {preview && merged && <>
        <Typography.Text>文件 {preview.incoming.length} 行；更新 {merged.updated} 行，新增 {merged.added} 行；合并后 {merged.rows.length} 行。</Typography.Text>
        {preview.missing.length > 0 && <Alert type="warning" title={`缺少列：${preview.missing.join('、')}。未提供的值不覆盖已有内容。`} />}
        {preview.overwrite.length > 0 && <Alert type="warning" title={`将更新已有月份：${preview.overwrite.join('；')}。年度支出会随之重算。`} />}
        {preview.warnings.map((warning) => <Alert key={warning} type="warning" title={warning} />)}
        {needsConfirmation && <Checkbox checked={confirmed} disabled={saving || needsReload} onChange={(event) => setConfirmed(event.target.checked)}>
          已核对缺列、数值及月份提示，继续导入</Checkbox>}
        <Table size="small" pagination={{ pageSize: 5, showSizeChanger: false }} scroll={{ x: 'max-content' }}
          rowKey={(_row, i) => String(i)} dataSource={preview.incoming} columns={datasets[dataset].columns.map((column) => ({
            title: column.title, dataIndex: column.field, render: (value: unknown) => Array.isArray(value) ? value.join('、') : String(value ?? ''),
          }))} />
      </>}
    </Flex>
  </Modal>;
}
