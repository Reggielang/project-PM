import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Form, Input, Select } from 'antd';
import type { BusinessRow } from '../../api/types';
import { ApiError, request } from '../../api/client';
import { Attachments } from './Attachments';
import { TemplateBox } from './TemplateBox';
import { validDate } from './fields';
import type { KmModule } from './types';

const fields = [['notify_date', '收到通知日'], ['insp_date', '预计检查日'], ['actual_date', '实际检查日'], ['inspector', '检查官/团队'], ['contact', '我方联络人'], ['scope', '受检品种/场地'], ['note', '检查范围与备注（FDA 来函要点、语言与陪同安排）']];
const types = ['PAI 批准前检查', 'GMP 常规检查', 'For-Cause 有因检查', '远程文件审查(RRA)', '预约会议/其他'];
const states = ['未收到通知', '已收到通知', '准备中', '检查进行中', '已完成待结论', '已收到 483', '已关闭'];
export function FdaSection({ code, module, canEdit, onSaved, onDirty }: { code: string; module: KmModule; canEdit: boolean; onSaved: () => Promise<void>; onDirty: (value: boolean) => void }) {
  const [data, setData] = useState<BusinessRow | null>(null), [form] = Form.useForm<BusinessRow>(), [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false), [needsReload, setNeedsReload] = useState(false), [error, setError] = useState(''), working = useRef(false), { modal, message } = App.useApp();
  const apply = (values: BusinessRow) => { setData(values); form.setFieldsValue(values); setDirty(false); onDirty(false); };
  useEffect(() => {
    let active = true;
    void request<BusinessRow>(`/api/km-extra/fda?${new URLSearchParams({ code })}`).then((values) => { if (active) apply(values); })
      .catch((failure) => { if (active) setError((failure as Error).message); });
    return () => { active = false; };
  }, [code]);
  async function reload() {
    const read = async () => {
      try { apply(await request<BusinessRow>(`/api/km-extra/fda?${new URLSearchParams({ code })}`)); setNeedsReload(false); setError(''); }
      catch (failure) { setError((failure as Error).message); }
    };
    if (dirty) modal.confirm({ title: '检查信息尚未保存，是否放弃并重新读取？', okText: '放弃并读取', cancelText: '继续填写', onOk: read }); else await read();
  }
  async function save() {
    if (working.current || needsReload || !canEdit) return;
    working.current = true; setSaving(true); setError(''); let accepted = false;
    try {
      const values = await form.validateFields();
      const result = await request<BusinessRow>('/api/km-extra/fda', { method: 'PUT', body: { code, values } });
      accepted = true; apply(result); setNeedsReload(true); await onSaved(); setNeedsReload(false); void message.success('检查信息已保存。');
    } catch (failure) { setError(`${accepted ? '检查信息已保存，但刷新失败：' : ''}${(failure as Error).message || '请检查输入。'}`); if (accepted || failure instanceof ApiError && failure.status === 0) setNeedsReload(true); }
    finally { working.current = false; setSaving(false); }
  }
  return <><section className="km-extra-panel"><h4>FDA 检查基本信息</h4>
    {error && <Alert type="error" showIcon title={error} action={<Button onClick={() => void reload()}>重新读取检查信息</Button>} />}
    <Form form={form} layout="vertical" disabled={!canEdit || saving || needsReload} onValuesChange={() => { setDirty(true); onDirty(true); }}>
      {data && <>
      <div className="km-extra-fields"><Form.Item label="检查类型" name="inspection_type"><Select allowClear options={types.map((value) => ({ value, label: value }))} /></Form.Item>
        <Form.Item label="当前状态" name="status"><Select allowClear options={states.map((value) => ({ value, label: value }))} /></Form.Item>
        {fields.map(([key, label]) => <Form.Item key={key} label={label} name={key} rules={[{ max: 4000 }, ...(key.endsWith('_date') ? [{ validator: async (_rule: unknown, value: unknown) => {
          if (!validDate(String(value ?? ''))) throw new Error('请输入有效日期YYYY-MM-DD。');
        } }] : [])]}>{key === 'note' ? <Input.TextArea rows={2} /> : <Input type={key.endsWith('_date') ? 'date' : 'text'} />}</Form.Item>)}
      </div>
    <Attachments location={{ code, module: 'fda', rowKey: '', sectionKey: 'info' }} canEdit={canEdit && !saving} title="FDA 来函与陪同材料附件" />
      {canEdit && <Button aria-label="保存检查信息" type="primary" loading={saving} disabled={needsReload} onClick={() => void save()}>保存检查信息</Button>}
      </>}
    </Form>

  </section><TemplateBox code={code} module={module} canEdit={canEdit} dirty={dirty} onSaved={onSaved} /></>;
}
