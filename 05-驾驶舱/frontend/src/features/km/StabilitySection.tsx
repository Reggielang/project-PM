import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Form, Input, Modal, Select, Space, Table, Tag, Typography, Upload } from 'antd';
import type { BusinessRow } from '../../api/types';
import { ApiError, request } from '../../api/client';
import { number } from '../../domain/business';
import type { KmRow } from './types';
import { fileContent } from './files';

interface Limit extends BusinessRow { metric: string; unit: string }
interface Point extends BusinessRow { condition_key: string; batch: string; metric: string; month: string; value: string; unit: string; level?: string }
interface Curve { condition_key: string; batch: string; metric: string; unit: string; level: string; points: Point[]; limit?: Limit; analysis?: BusinessRow }
interface Data { limits: Limit[]; points: Point[]; curves: Curve[]; analyses: BusinessRow[] }
type Kind = 'limit' | 'point' | 'analysis';
const levels = (level?: string) => level === 'shelf' ? '超限 P1' : level === 'warn' ? '警戒 P2' : '—';
const limitFields = [['metric', '关键质量指标'], ['unit', '单位'], ['warning_lower', '警戒线下限'], ['warning_upper', '警戒线上限'], ['shelf_lower', '货架期限度下限'], ['shelf_upper', '货架期限度上限'], ['basis', '限度依据']];
const pointFields = [['batch', '批号'], ['metric', '指标'], ['unit', '单位'], ['month', '时间点(月)'], ['value', '数值'], ['standard_lower', '标准下限'], ['standard_upper', '标准上限']];
const analysisFields = [['anomaly', '异常现象'], ['cause', '可能原因'], ['action', '已做或拟做处置']];
const numeric = ['warning_lower', 'warning_upper', 'shelf_lower', 'shelf_upper', 'month', 'value', 'standard_lower', 'standard_upper'];

export function StabilityChart({ curve }: { curve: Curve }) {
  const points = curve.points.filter((point) => number(point.month) !== null && number(point.value) !== null);
  if (!points.length) return <Typography.Text type="secondary">暂无可绘制数据</Typography.Text>;
  const limits = ['warning_lower', 'warning_upper', 'shelf_lower', 'shelf_upper'].map((field) => ({ field, value: number(curve.limit?.[field]) })).filter((item) => item.value !== null);
  const xs = points.map((point) => Number(point.month)), ys = [...points.map((point) => Number(point.value)), ...limits.map((item) => item.value!)];
  const x0 = Math.min(...xs), x1 = Math.max(...xs) === x0 ? x0 + 1 : Math.max(...xs);
  const low = Math.min(...ys), high = Math.max(...ys), y0 = low === high ? low - 1 : low, y1 = low === high ? high + 1 : high;
  const x = (value: unknown) => 60 + (Number(value) - x0) / (x1 - x0) * 530, y = (value: unknown) => 220 - (Number(value) - y0) / (y1 - y0) * 170;
  return <svg className="stability-chart" viewBox="0 0 660 265" role="img" aria-label={`${curve.metric}稳定性趋势`}>
    <line x1={60} x2={590} y1={220} y2={220} stroke="#8c939c" /><line x1={60} x2={60} y1={50} y2={220} stroke="#8c939c" />
    {limits.map((item) => <g key={item.field}><line x1={60} x2={590} y1={y(item.value)} y2={y(item.value)} stroke={item.field.startsWith('warning') ? '#d9a300' : '#d34b45'} strokeDasharray="5 4" /><title>{item.field}：{item.value}</title></g>)}
    <polyline fill="none" stroke="#316b9c" strokeWidth={2} points={points.map((point) => `${x(point.month)},${y(point.value)}`).join(' ')} />
    {points.map((point, index) => <circle key={index} cx={x(point.month)} cy={y(point.value)} r={4} fill={point.level === 'shelf' ? '#d34b45' : point.level === 'warn' ? '#d9a300' : '#316b9c'}><title>{point.month}月 · {point.value} {point.unit} · {levels(point.level)}</title></circle>)}
    <text x={60} y={245} fontSize={12}>{x0}月</text><text x={550} y={245} fontSize={12}>{Math.max(...xs)}月</text>
    <text x={2} y={53} fontSize={12}>{y1}</text><text x={2} y={220} fontSize={12}>{y0}</text><text x={60} y={22} fontSize={12}>数值（{curve.unit || '未填单位'}）</text>
  </svg>;
}

function StabilityEditor({ code, kind, initial, rows, onSaved, onClose }: { code: string; kind: Kind; initial: BusinessRow; rows: KmRow[]; onSaved: () => Promise<void>; onClose: () => void }) {
  const [form] = Form.useForm<BusinessRow>(), [saving, setSaving] = useState(false), [needsReload, setNeedsReload] = useState(false), [error, setError] = useState('');
  const working = useRef(false), { message } = App.useApp();
  const confirmed = useRef(false);
  const fields = kind === 'limit' ? limitFields : kind === 'point' ? pointFields : analysisFields;
  const title = kind === 'limit' ? '关键质量指标' : kind === 'point' ? '稳定性检测点' : '趋势异常与原因分析';
  async function save() {
    if (working.current) return;
    working.current = true; setSaving(true); setError(''); let accepted = needsReload;
    try {
      if (!needsReload) {
        const values = await form.validateFields();
        const payload = kind === 'analysis' ? { ...values, condition_key: initial.condition_key, batch: initial.batch, metric: initial.metric } : values;
        await request(`/api/km-extra/stability/${kind === 'point' ? 'points' : kind}`, { method: kind === 'point' ? 'POST' : 'PUT', body: kind === 'point' ? { code, items: [payload] } : { code, values: payload } });
        accepted = true; confirmed.current = true; setNeedsReload(true);
      }
      await onSaved();
      if (confirmed.current) void message.success('稳定性数据已保存。'); else void message.info('已重新读取稳定性数据，请核对提交结果。');
      onClose();
    } catch (failure) { setError(`${accepted ? '数据已保存，但刷新失败：' : ''}${(failure as Error).message || '请检查输入。'}`); if (accepted || failure instanceof ApiError && failure.status === 0) setNeedsReload(true); }
    finally { working.current = false; setSaving(false); }
  }
  return <Modal open title={title} width={800} onCancel={() => { if (!saving) onClose(); }} footer={<Space><Button disabled={saving} onClick={onClose}>取消</Button>
    <Button type="primary" loading={saving} onClick={() => void save()}>{needsReload ? '重新读取稳定性数据' : '保存稳定性数据'}</Button></Space>}>
    {error && <Alert type="error" showIcon title={error} />}
    <Form form={form} layout="vertical" initialValues={initial} disabled={saving || needsReload}>
      {kind === 'point' && <Form.Item label="试验条件" name="condition_key" rules={[{ required: true, message: '请选择试验条件' }]}><Select aria-label="试验条件" options={rows.map((row) => ({ value: row.rowKey, label: `${row.type} / ${row.spec || '—'}` }))} /></Form.Item>}
      <div className="row-editor-fields">{fields.map(([key, label]) => <Form.Item key={key} name={key} label={label} rules={[
        { required: kind === 'limit' && key === 'metric' || kind === 'point' && ['batch', 'metric', 'month', 'value'].includes(key), message: `请填写${label}` },
        { max: key === 'unit' ? 64 : key === 'batch' ? 128 : key === 'metric' ? 255 : 4000 },
        ...(numeric.includes(key) ? [{ validator: async (_rule: unknown, raw: unknown) => {
          const value = String(raw ?? '').trim(); if (value && (!Number.isFinite(Number(value)) || key === 'month' && Number(value) < 0)) throw new Error(`${label}必须是${key === 'month' ? '非负' : ''}有限数字。`);
        } }] : []),
      ]}>{kind === 'analysis' || key === 'basis' ? <Input.TextArea aria-label={label} rows={3} /> : <Input aria-label={label} />}</Form.Item>)}</div>
    </Form>
  </Modal>;
}

function StabilityImport({ code, file, onSaved, onClose }: { code: string; file: File; onSaved: () => Promise<void>; onClose: () => void }) {
  const [preview, setPreview] = useState<{ created: number; updated: number; items: BusinessRow[] } | null>(null), [body, setBody] = useState<{ code: string; content: string } | null>(null);
  const [error, setError] = useState(''), [busy, setBusy] = useState(false), [needsReload, setNeedsReload] = useState(false), working = useRef(false);
  useEffect(() => {
    let active = true;
    void fileContent(file).then(async (content) => { const payload = { code, content }; const result = await request<{ created: number; updated: number; items: BusinessRow[] }>('/api/km-extra/stability/import-preview', { method: 'POST', body: payload });
      if (active) { setPreview(result); setBody(payload); } }).catch((failure) => { if (active) setError((failure as Error).message); });
    return () => { active = false; };
  }, [code, file]);
  async function submit() {
    if (working.current || !body || !preview) return;
    working.current = true; setBusy(true); setError(''); let accepted = needsReload;
    try {
      if (!needsReload) { await request('/api/km-extra/stability/import', { method: 'POST', body }); accepted = true; setNeedsReload(true); }
      await onSaved(); onClose();
    } catch (failure) { setError(`${accepted ? '导入已提交，但刷新失败：' : ''}${(failure as Error).message}`); if (accepted || failure instanceof ApiError && failure.status === 0) setNeedsReload(true); }
    finally { working.current = false; setBusy(false); }
  }
  return <Modal open title="稳定性检测数据导入预检" width={1000} onCancel={() => { if (!busy) onClose(); }} footer={<Space><Button disabled={busy} onClick={onClose}>取消导入</Button>
    <Button type="primary" disabled={!preview || !body} loading={busy} onClick={() => void submit()}>{needsReload ? '重新读取导入结果' : '确认导入检测数据'}</Button></Space>}>
    <Typography.Paragraph>{file.name}；原系统八列模板：试验条件、批号、指标、单位、时间点(月)、数值、标准下限、标准上限。</Typography.Paragraph>
    {error && <Alert type="error" showIcon title={error} />}{preview && <><Alert type="info" title={`预检通过：新增${preview.created}点、更新${preview.updated}点；确认前不写入检测数据。`} />
      <Table<BusinessRow> size="small" rowKey={(item) => String(preview.items.indexOf(item))} dataSource={preview.items} scroll={{ x: 1100 }} columns={[
        ['condition_key', '试验条件'], ...pointFields,
      ].map(([key, title]) => ({ title, dataIndex: key, render: (value: unknown) => String(value ?? '') || '—' }))} pagination={{ pageSize: 50, showSizeChanger: false }} /></>}
  </Modal>;
}

export function StabilitySection({ code, rows, canEdit, onSaved, onDirty }: { code: string; rows: KmRow[]; canEdit: boolean; onSaved: () => Promise<void>; onDirty: (value: boolean) => void }) {
  const [data, setData] = useState<Data | null>(null), [index, setIndex] = useState(0), [error, setError] = useState('');
  const [editing, setEditing] = useState<{ kind: Kind; initial: BusinessRow } | null>(null), [file, setFile] = useState<File | null>(null);
  const reload = useCallback(async () => { const result = await request<Data>(`/api/km-extra/stability?${new URLSearchParams({ code })}`); setData(result); }, [code]);
  useEffect(() => {
    let active = true;
    void request<Data>(`/api/km-extra/stability?${new URLSearchParams({ code })}`).then((result) => { if (active) setData(result); }).catch((failure) => { if (active) setError((failure as Error).message); });
    return () => { active = false; };
  }, [code]);
  const curve = data?.curves[index] ?? data?.curves[0];
  const openEditor = (kind: Kind, initial: BusinessRow = {}) => { setEditing({ kind, initial }); onDirty(true); };
  const closeEditor = () => { setEditing(null); setFile(null); onDirty(false); };
  const afterSave = async () => { await reload(); await onSaved(); };
  return <Card size="small" title="稳定性质量指标、检测数据与趋势">
    {error && <Alert type="error" showIcon title={error} action={<Button onClick={() => void reload().then(() => setError('')).catch((failure: Error) => setError(failure.message))}>重新读取稳定性</Button>} />}
    <Typography.Title level={5}>关键质量指标与限度</Typography.Title>
    <Table<Limit> size="small" dataSource={data?.limits ?? []} rowKey="metric" scroll={{ x: 900 }} pagination={false} columns={[
      { title: '指标', dataIndex: 'metric' }, { title: '单位', dataIndex: 'unit' },
      { title: '警戒线 下～上', render: (_value, item) => `${item.warning_lower ?? '—'} ～ ${item.warning_upper ?? '—'}` },
      { title: '货架期限度 下～上', render: (_value, item) => `${item.shelf_lower ?? '—'} ～ ${item.shelf_upper ?? '—'}` },
      { title: '依据', dataIndex: 'basis' }, { title: '操作', render: (_value, item) => canEdit && <Button onClick={() => openEditor('limit', item)}>编辑限度</Button> },
    ]} />
    {canEdit && <Space wrap><Button onClick={() => openEditor('limit')}>维护指标限度</Button><Button disabled={!rows.length} onClick={() => openEditor('point', { condition_key: rows[0]?.rowKey ?? '' })}>录入检测点</Button>
      <label htmlFor="km-stability-upload">导入稳定性Excel</label><Upload id="km-stability-upload" accept=".xlsx" fileList={[]} showUploadList={false} beforeUpload={(selected) => {
        if (!selected.name.toLocaleLowerCase().endsWith('.xlsx')) { setError('请选择.xlsx检测数据文件。'); return Upload.LIST_IGNORE; }
        setFile(selected); onDirty(true); return false;
      }}><Button>选择检测数据文件</Button></Upload></Space>}
    <Typography.Title level={5}>稳定性检测数据与趋势</Typography.Title>
    {curve ? <><Select aria-label="稳定性曲线" value={Math.min(index, (data?.curves.length ?? 1) - 1)} style={{ width: '100%' }} options={data!.curves.map((item, i) => ({ value: i, label: `${item.condition_key} · ${item.batch} · ${item.metric} · ${levels(item.level)}` }))} onChange={setIndex} />
      <StabilityChart curve={curve} /><Typography.Paragraph>判定：<Tag color={curve.level === 'shelf' ? 'red' : curve.level === 'warn' ? 'orange' : 'default'}>{levels(curve.level)}</Tag>警戒线含等号，货架期限度超出才算超限。</Typography.Paragraph>
      <Typography.Paragraph style={{ whiteSpace: 'pre-wrap' }}>异常：{String(curve.analysis?.anomaly || '未记录')}；原因：{String(curve.analysis?.cause || '未记录')}；处置：{String(curve.analysis?.action || '未记录')}
        {curve.analysis && `；记录人：${curve.analysis.updated_by || '—'}；更新时间：${curve.analysis.updated_at || '—'}`}</Typography.Paragraph>
      {canEdit && <Button onClick={() => openEditor('analysis', { ...curve.analysis, condition_key: curve.condition_key, batch: curve.batch, metric: curve.metric })}>记录异常、原因与处置</Button>}
    </> : <Typography.Paragraph type="secondary">尚无检测数据，无需审批即可录入。</Typography.Paragraph>}
    <Table<Point> size="small" rowKey={(point) => JSON.stringify([point.condition_key, point.batch, point.metric, point.month])} dataSource={data?.points ?? []} scroll={{ x: 1200 }} pagination={{ pageSize: 50, showSizeChanger: false }} columns={[
      ...[['condition_key', '条件'], ['batch', '批号'], ['metric', '指标'], ['month', '月'], ['value', '数值'], ['unit', '单位'], ['standard_lower', '标准下限'], ['standard_upper', '标准上限']].map(([key, title]) => ({ title, dataIndex: key, render: (value: unknown) => String(value ?? '') || '—' })),
      { title: '判定', render: (_value, point) => levels(data?.curves.find((item) => item.condition_key === point.condition_key && item.batch === point.batch && item.metric === point.metric)?.points.find((item) => item.month === point.month)?.level) },
    ]} />
    {editing && <StabilityEditor key={`${editing.kind}-${JSON.stringify(editing.initial)}`} code={code} kind={editing.kind} initial={editing.initial} rows={rows} onSaved={afterSave} onClose={closeEditor} />}
    {file && <StabilityImport code={code} file={file} onSaved={afterSave} onClose={closeEditor} />}
  </Card>;
}
