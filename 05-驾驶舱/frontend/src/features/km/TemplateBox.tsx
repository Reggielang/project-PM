import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Modal, Select, Space, Table, Typography } from 'antd';
import type { BusinessRow } from '../../api/types';
import { ApiError, request } from '../../api/client';
import type { KmModule } from './types';

interface Preview { existing: number; new: number; etag: string; templateVersion: string; rows: BusinessRow[] }
interface Batch { batchId: number; actor: string; createdAt: string; restored: boolean; existing: number; new: number }
export function TemplateBox({ code, module, form = '', canEdit, dirty = false, onSaved }: {
  code: string; module: KmModule; form?: string; canEdit: boolean; dirty?: boolean; onSaved: () => Promise<void>;
}) {
  const [market, setMarket] = useState('中国'), [batches, setBatches] = useState<Batch[]>([]);
  const [preview, setPreview] = useState<{ value: Preview; args: { code: string; module: string; market: string; form: string } } | null>(null);
  const [busy, setBusy] = useState(false), [needsReload, setNeedsReload] = useState(false), [error, setError] = useState('');
  const working = useRef(false), { modal, message } = App.useApp();
  const selectedMarket = module.key === 'dos' ? market : '';
  const loadBatches = useCallback(async () => {
    const data = await request<{ batches: Batch[] }>(`/api/km/templates/batches?${new URLSearchParams({ code, module: module.key, market: selectedMarket })}`);
    setBatches(data.batches);
  }, [code, module.key, selectedMarket]);
  useEffect(() => {
    let active = true;
    setBatches([]); setPreview(null); setError('');
    void request<{ batches: Batch[] }>(`/api/km/templates/batches?${new URLSearchParams({ code, module: module.key, market: selectedMarket })}`)
      .then((data) => { if (active) setBatches(data.batches); }).catch((failure) => { if (active) setError((failure as Error).message); });
    return () => { active = false; };
  }, [code, module.key, selectedMarket]);
  async function showPreview() {
    if (working.current || needsReload || dirty) return;
    if (module.key === 'frm' && !form) { setError('请先选择并保存制剂类型。'); return; }
    working.current = true; setBusy(true); setError('');
    const args = { code, module: module.key, market: selectedMarket, form: module.key === 'frm' ? form : '' };
    try { setPreview({ args, value: await request<Preview>(`/api/km/templates/preview?${new URLSearchParams(args)}`) }); }
    catch (failure) { setError((failure as Error).message); }
    finally { working.current = false; setBusy(false); }
  }
  async function mutate(batch?: Batch) {
    if (working.current || needsReload || !canEdit || dirty || !batch && !preview) return;
    working.current = true; setBusy(true); setError('');
    let accepted = false;
    try {
      await request(batch ? `/api/km/templates/restore/${batch.batchId}` : '/api/km/templates/generate', { method: 'POST',
        body: batch ? { code } : { ...preview!.args, etag: preview!.value.etag } });
      accepted = true; setNeedsReload(true); setPreview(null);
      await onSaved(); await loadBatches(); setNeedsReload(false);
      void message.success(batch ? '批次已恢复。' : '标准清单已生成。');
    } catch (failure) {
      setError(`${accepted ? '清单操作已成功，但刷新失败：' : ''}${(failure as Error).message}`);
      if (accepted || failure instanceof ApiError && failure.status === 0) setNeedsReload(true);
    } finally { working.current = false; setBusy(false); }
  }
  return <Card size="small" title="标准清单与历史批次">
    {error && <Alert type="error" showIcon title={error} />}
    <Space wrap>{module.key === 'dos' && <Select aria-label="清单申报市场" value={market} disabled={busy || needsReload} options={['中国', '美国', '欧洲'].map((value) => ({ value, label: value }))} onChange={setMarket} />}
      <Button aria-label="预览标准清单" loading={busy} disabled={needsReload || dirty} onClick={() => void showPreview()}>预览标准清单</Button>
      {needsReload && <Button onClick={() => void onSaved().then(loadBatches).then(() => setNeedsReload(false)).catch((failure: Error) => setError(failure.message))}>重新读取清单</Button>}
      <Typography.Text type="secondary">确认生成后替换当前{module.key === 'dos' ? selectedMarket + '市场' : ''}清单的已有记录；历史批次保留。</Typography.Text>
    </Space>
    {dirty && <Typography.Paragraph type="warning">请先保存本章节草稿，再预览或恢复标准清单。</Typography.Paragraph>}
    <Table<Batch> size="small" rowKey="batchId" dataSource={batches} pagination={false} scroll={{ x: 750 }} columns={[
      { title: '批次', dataIndex: 'batchId' }, { title: '生成时间', dataIndex: 'createdAt' }, { title: '操作人', dataIndex: 'actor' },
      { title: '原记录', dataIndex: 'existing' }, { title: '新记录', dataIndex: 'new' }, { title: '状态', render: (_value, item) => item.restored ? '已恢复' : '已生成' },
      { title: '操作', render: (_value, item) => canEdit && <Button disabled={busy || needsReload || dirty || item.restored} onClick={() => modal.confirm({
        title: `恢复批次 ${item.batchId} 生成前的清单？`, content: '服务端会检查生成后的清单是否发生变化，有冲突时拒绝恢复。', okText: '恢复清单', cancelText: '取消', onOk: () => mutate(item),
      })}>恢复生成前清单</Button> },
    ]} locale={{ emptyText: '暂无生成批次' }} />
    {preview && <Modal open width={1000} title="标准清单预览" onCancel={() => { if (!busy) setPreview(null); }} footer={<Space>
      <Button disabled={busy} onClick={() => setPreview(null)}>取消</Button><Button type="primary" loading={busy} disabled={!canEdit || needsReload || dirty} onClick={() => void mutate()}>确认生成</Button>
    </Space>}>
      <Alert type="warning" showIcon title={`将生成${preview.value.new}条标准清单，替换当前${preview.value.existing}条记录。模板版本：${preview.value.templateVersion}`} />
      <Table<BusinessRow> size="small" dataSource={preview.value.rows} rowKey={(item) => String(preview.value.rows.indexOf(item))} scroll={{ x: 'max-content' }} pagination={{ pageSize: 50, showSizeChanger: false }}
        columns={module.fields.filter((field) => !['attach', 'chain'].includes(field.kind)).map((field) => ({ title: field.label, dataIndex: field.key, width: 200, render: (value: unknown) => String(value ?? '') || '—' }))} />
    </Modal>}
  </Card>;
}
