import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Modal, Select, Space, Typography } from 'antd';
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
  const working = useRef(false), { message } = App.useApp();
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
  async function mutate() {
    if (working.current || needsReload || !canEdit || dirty || !preview) return;
    working.current = true; setBusy(true); setError('');
    let accepted = false;
    try {
      await request('/api/km/templates/generate', { method: 'POST', body: { ...preview!.args, etag: preview!.value.etag } });
      accepted = true; setNeedsReload(true); setPreview(null);
      await onSaved(); await loadBatches(); setNeedsReload(false);
      void message.success('标准清单已生成。');
    } catch (failure) {
      setError(`${accepted ? '清单操作已成功，但刷新失败：' : ''}${(failure as Error).message}`);
      if (accepted || failure instanceof ApiError && failure.status === 0) setNeedsReload(true);
    } finally { working.current = false; setBusy(false); }
  }
  const titles: Record<string, string> = { frm: '处方研究项目', dos: '申报资料标准清单', dev: '标准 DHF 清单', fda: '标准迎检风险清单' };
  return <section className="km-extra-panel">
    <h4>{titles[module.key]}</h4>
    {error && <Alert type="error" showIcon title={error} />}
    <Space wrap>{module.key === 'dos' && <label>申报市场 <Select aria-label="清单申报市场" value={market} disabled={busy || needsReload} options={['中国', '美国', '欧洲'].map((value) => ({ value, label: value }))} onChange={setMarket} /></label>}
      {canEdit && <Button type="primary" aria-label="生成标准清单" loading={busy} disabled={needsReload || dirty} onClick={() => void showPreview()}>生成标准清单</Button>}
      {needsReload && <Button onClick={() => void onSaved().then(loadBatches).then(() => setNeedsReload(false)).catch((failure: Error) => setError(failure.message))}>重新读取清单</Button>}
    </Space>
    <div className="detail-muted">生成前会确认条目数量；确认后将替换当前清单中的已有记录。</div>
    {dirty && <Typography.Paragraph type="warning">请先保存本章节草稿，再生成标准清单。</Typography.Paragraph>}
    {batches.map((batch) => <div className="detail-muted" key={batch.batchId}>批次 {batch.batchId} · {batch.createdAt} · 旧 {batch.existing} → 新 {batch.new} · {batch.actor}{batch.restored ? ' · 已恢复' : ''}</div>)}
    {preview && <Modal open centered width={480} title="生成标准清单" onCancel={() => { if (!busy) setPreview(null); }} footer={<Space>
      <Button disabled={busy} onClick={() => setPreview(null)}>取消</Button><Button type="primary" loading={busy} disabled={!canEdit || needsReload || dirty} onClick={() => void mutate()}>确认生成</Button>
    </Space>}>
      将生成 {preview.value.new} 条标准清单，替换当前 {preview.value.existing} 条记录。确认继续？
    </Modal>}
  </section>;
}
