import { useRef, useState } from 'react';
import { Alert, App, Button, Form, Input, Modal, Select, Space, Typography, Upload } from 'antd';
import type { BusinessRow } from '../../api/types';
import { ApiError, request } from '../../api/client';
import { exportDate } from '../../api/files';
import type { KmModule, KmRow } from './types';
import { normalizeChain, rowValues } from './fields';
import { Attachments } from './Attachments';
import { uploadFile } from './files';

export function KmRowEditor({ module, code, row, canEdit, onSaved, onClose, onDirty }: {
  module: KmModule; code: string; row?: KmRow; canEdit: boolean; onSaved: () => Promise<void>; onClose: () => void; onDirty: (value: boolean) => void;
}) {
  const [original] = useState(row), [form] = Form.useForm<BusinessRow>(), [files, setFiles] = useState<File[]>([]);
  const [rowKey, setRowKey] = useState(row?.rowKey ?? ''), [accepted, setAccepted] = useState(false), [uncertain, setUncertain] = useState(false);
  const [saving, setSaving] = useState(false), [dirty, setDirty] = useState(false), [error, setError] = useState(''), working = useRef(false);
  const pending = useRef<File[]>([]), { modal, message } = App.useApp();
  const chainField = module.fields.find((field) => field.kind === 'chain');
  const chain = Form.useWatch(chainField?.key ?? '__no_chain__', form) as string[] | undefined;
  const editable = canEdit && module.enabled && !accepted && !saving && !uncertain;
  const markDirty = () => { setDirty(true); onDirty(true); };
  function close() {
    if (saving) return;
    if (dirty || pending.current.length) modal.confirm({ title: '台账内容或附件尚未保存，是否放弃？', okText: '放弃修改', cancelText: '继续填写', onOk: onClose });
    else onClose();
  }
  async function save() {
    if (working.current || uncertain || !canEdit || !module.enabled) return;
    working.current = true; setSaving(true); setError('');
    let savedRow = accepted, savedKey = rowKey;
    try {
      if (!accepted) {
        const entered = await form.validateFields(), values = rowValues(module, entered, original);
        if (original && !Object.keys(values).length && !pending.current.length) { onClose(); return; }
        const result = await request<{ rowKey: string }>(`/api/km/${encodeURIComponent(module.key)}${savedKey ? `/${encodeURIComponent(savedKey)}` : ''}`, {
          method: savedKey ? 'PATCH' : 'POST', body: { code, values },
        });
        if (!result.rowKey) { setUncertain(true); throw new Error('台账已保存，但未返回行键，无法绑定附件，请重新读取台账。'); }
        savedRow = true; savedKey = result.rowKey; setRowKey(savedKey); setAccepted(true); setDirty(false); onDirty(pending.current.length > 0);
      }
      while (pending.current.length) {
        await uploadFile({ code, module: module.key, rowKey: savedKey, sectionKey: '' }, pending.current[0]);
        pending.current = pending.current.slice(1); setFiles([...pending.current]);
      }
      onDirty(false); await onSaved(); void message.success(original ? '台账已保存。' : '台账已新增。'); onClose();
    } catch (failure) {
      setError(`${savedRow ? '本行已保存；附件上传或列表刷新未完成：' : ''}${(failure as Error).message || '请检查输入。'}`);
      if (failure instanceof ApiError && failure.status === 0) setUncertain(true);
    } finally { working.current = false; setSaving(false); }
  }
  async function remove() {
    if (working.current || !original || !canEdit) return;
    working.current = true; setSaving(true); setError('');
    let deleted = false;
    try { await request(`/api/km/${encodeURIComponent(module.key)}/${encodeURIComponent(original.rowKey)}`, { method: 'DELETE' }); deleted = true; onDirty(false); await onSaved(); onClose(); }
    catch (failure) { setError(`${deleted ? '本行已删除，但列表刷新失败：' : ''}${(failure as Error).message}`); if (deleted || failure instanceof ApiError && failure.status === 0) setUncertain(true); }
    finally { working.current = false; setSaving(false); }
  }
  return <Modal open width={1000} title={`${original ? canEdit ? '编辑' : '查看' : '新增'} · ${module.title} · ${code}`} onCancel={close} closable={!saving} mask={{ closable: !saving }} keyboard={!saving}
    footer={<Space wrap>{canEdit && !uncertain && <Button type="primary" loading={saving} onClick={() => void save()}>{accepted ? pending.current.length ? '继续上传待提交附件' : '重新读取台账' : '保存台账'}</Button>}
      {original && editable && <Button danger onClick={() => modal.confirm({ title: '删除这一行？', content: '删除会留痕，但页面上不再显示。', okText: '删除本行', cancelText: '取消', onOk: remove })}>删除本行</Button>}
      {uncertain && <Button onClick={() => void onSaved().then(onClose).catch((failure: Error) => setError(failure.message))}>重新读取台账</Button>}
      <Button disabled={saving} onClick={close}>关闭</Button></Space>}>
    {error && <Alert type="error" showIcon title={error} />}
    <Form form={form} layout="vertical" disabled={!editable} initialValues={Object.fromEntries(module.fields.map((field) => [field.key,
      field.kind === 'chain' ? normalizeChain(original?.[field.key], module.chain.length) : String(original?.[field.key] ?? '')]))} onValuesChange={markDirty}>
      <div className="row-editor-fields">{module.fields.filter((field) => !['chain', 'attach'].includes(field.kind)).map((field) => {
        if (field.key === module.chainGateField) return <Form.Item key={field.key} label={field.label} help="由进度链的对应完成日期同步"><Input readOnly aria-label={field.label} value={chain?.[module.chainGate] ?? ''} /></Form.Item>;
        const current = String(original?.[field.key] ?? '');
        return <Form.Item key={field.key} label={field.label} name={field.key} help={field.hint} rules={[{ required: field.required, whitespace: true, message: `请填写${field.label}` }]}>
          {field.kind === 'enum' ? <Select aria-label={field.label} allowClear options={[...new Set(['', ...field.options, ...(current ? [current] : [])])].map((value) => ({ value, label: value || '—' }))} />
            : field.kind === 'longtext' ? <Input.TextArea aria-label={field.label} rows={3} /> : <Input aria-label={field.label} placeholder={field.kind === 'date' ? 'YYYY-MM-DD' : field.kind === 'month' ? 'YYYY-MM' : ''} />}
        </Form.Item>;
      })}</div>
      {chainField && <><Typography.Title level={5}>{chainField.label} · 每一步填写完成日期（留空为未完成）</Typography.Title>
        {module.chain.map((step, index) => <Space wrap key={step} style={{ display: 'flex', marginBottom: 12 }}><Typography.Text strong={index === module.chainGate}>{index + 1}. {step}</Typography.Text>
          <Form.Item name={[chainField.key, index]} noStyle><Input aria-label={`${step}完成日期`} placeholder="YYYY-MM-DD" style={{ width: 160 }} /></Form.Item>
          <Button disabled={!editable} onClick={() => { form.setFieldValue([chainField.key, index], chain?.[index] ? '' : exportDate()); markDirty(); }}>{chain?.[index] ? '清除' : '今天'}</Button></Space>)}
      </>}
    </Form>
    {original ? <Attachments location={{ code, module: module.key, rowKey: original.rowKey, sectionKey: '' }} canEdit={canEdit && !saving && !uncertain} title="本行附件" /> : <>
      <Typography.Title level={5}>本行待提交附件</Typography.Title><Typography.Paragraph type="secondary">保存台账后上传，取消表单不会上传附件。</Typography.Paragraph>
      {files.map((file, index) => <div key={`${file.name}-${index}`}>{file.name}（{Math.ceil(file.size / 1024)} KB）<Button disabled={saving} onClick={() => { pending.current = pending.current.filter((_item, i) => i !== index); setFiles([...pending.current]); onDirty(dirty || pending.current.length > 0); }}>移除</Button></div>)}
      <label htmlFor="km-row-pending-upload">选择本行待提交附件</label><Upload id="km-row-pending-upload" multiple fileList={[]} showUploadList={false} disabled={!editable} beforeUpload={(file) => {
        if (!file.size || file.size > 20 * 1024 * 1024) { setError('附件不能为空，单个文件不能超过20 MB。'); return Upload.LIST_IGNORE; }
        pending.current = [...pending.current, file]; setFiles([...pending.current]); onDirty(true); return false;
      }}><Button disabled={!editable}>选择待提交文件</Button></Upload>
    </>}
  </Modal>;
}
