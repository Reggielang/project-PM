import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Form, Input, Select, Space, Typography } from 'antd';
import { ApiError, request } from '../../api/client';
import { Attachments } from './Attachments';
import { TemplateBox } from './TemplateBox';
import type { KmModule } from './types';

const formulationFields = ['拟定处方组成', '参比处方组成', '专利申请与规避', '工艺路线示图', '拟考察项目', '批准批量'];
const stepFields = [['equation', '化学反应方程式'], ['mechanism', '反应机理'], ['process', '工艺描述'], ['control_method', '中控方法'], ['risk', '风险评估']];
interface Step { rowKey?: string; equation: string; mechanism: string; process: string; control_method: string; risk: string }
interface Profile { form_type: string; synthesis_route: string; formulation: Record<string, string>; issues: string[]; steps: Step[]; updated_by?: string; updated_at?: string }
interface Values extends Omit<Profile, 'issues'> { issuesText: string }
export function FormulaSection({ code, module, canEdit, onSaved, onDirty }: {
  code: string; module: KmModule; canEdit: boolean; onSaved: () => Promise<void>; onDirty: (value: boolean) => void;
}) {
  const [profile, setProfile] = useState<Profile | null>(null), [form] = Form.useForm<Values>();
  const [dirty, setDirty] = useState(false), [saving, setSaving] = useState(false), [needsReload, setNeedsReload] = useState(false), [error, setError] = useState('');
  const working = useRef(false), { message, modal } = App.useApp();
  const currentSteps = Form.useWatch('steps', form) as Step[] | undefined;
  const apply = (data: Profile) => { setProfile(data); form.setFieldsValue({ ...data, issuesText: data.issues.join('\n') }); setDirty(false); onDirty(false); };
  useEffect(() => {
    let active = true;
    void request<Profile>(`/api/km-extra/formula?${new URLSearchParams({ code })}`)
      .then((data) => { if (active) apply(data); }).catch((failure) => { if (active) setError((failure as Error).message); });
    return () => { active = false; };
  }, [code]);
  function reload() {
    const read = () => request<Profile>(`/api/km-extra/formula?${new URLSearchParams({ code })}`).then((data) => { apply(data); setNeedsReload(false); setError(''); }).catch((failure: Error) => setError(failure.message));
    if (dirty) modal.confirm({ title: '处方档案尚未保存，是否放弃并重新读取？', okText: '放弃并读取', cancelText: '继续填写', onOk: read }); else void read();
  }
  async function save() {
    if (working.current || !canEdit || needsReload) return;
    working.current = true; setSaving(true); setError('');
    let accepted = false;
    try {
      const entered = await form.validateFields();
      const values = { form_type: entered.form_type || '', synthesis_route: entered.synthesis_route || '', formulation: entered.formulation || {},
        issues: entered.issuesText.split('\n').map((item) => item.trim()).filter(Boolean), steps: entered.steps || [] };
      const result = await request<Profile>('/api/km-extra/formula', { method: 'PUT', body: { code, values } });
      accepted = true; apply(result); setNeedsReload(true); await onSaved(); setNeedsReload(false); void message.success('处方档案已保存。');
    } catch (failure) { setError(`${accepted ? '处方已保存，但刷新失败：' : ''}${(failure as Error).message || '请检查输入。'}`); if (accepted || failure instanceof ApiError && failure.status === 0) setNeedsReload(true); }
    finally { working.current = false; setSaving(false); }
  }
  return <><Card size="small" title="原料药合成路线、反应步骤与制剂处方">
    {error && <Alert type="error" showIcon title={error} action={<Button onClick={reload}>重新读取档案</Button>} />}
    <Form form={form} layout="vertical" disabled={!canEdit || saving || needsReload} onValuesChange={() => { setDirty(true); onDirty(true); }}>
      {profile && <>
      <Form.Item label="合成路线总览" name="synthesis_route" rules={[{ max: 4000 }]}><Input.TextArea rows={3} /></Form.Item>
      <Attachments location={{ code, module: 'frm', rowKey: '', sectionKey: 'route' }} canEdit={canEdit && !saving} title="合成路线附件" />
      <Form.List name="steps">{(fields, { add, remove }) => <>
        {fields.map((field, index) => <Card key={field.key} size="small" title={`反应步骤${index + 1}`} extra={canEdit && <Button disabled={saving || needsReload} onClick={() => { remove(field.name); setDirty(true); onDirty(true); }}>移除反应步骤</Button>}>
          <Form.Item name={[field.name, 'rowKey']} hidden><Input /></Form.Item>
          <div className="row-editor-fields">{stepFields.map(([key, label]) => <Form.Item key={key} label={label} name={[field.name, key]} rules={[{ max: 4000 }]}><Input.TextArea rows={3} /></Form.Item>)}</div>
          {currentSteps?.[field.name]?.rowKey && <Attachments key={currentSteps[field.name].rowKey} location={{ code, module: 'frm', rowKey: '', sectionKey: `step:${currentSteps[field.name].rowKey}` }}
            canEdit={canEdit && !saving && !dirty} title="本步骤附件" />}
          {!currentSteps?.[field.name]?.rowKey && <Typography.Text type="secondary">保存档案后可上传本步骤附件。</Typography.Text>}
        </Card>)}
        {canEdit && <Button disabled={saving || needsReload || fields.length >= 100} onClick={() => { add({ equation: '', mechanism: '', process: '', control_method: '', risk: '' }); setDirty(true); onDirty(true); }}>增加反应步骤</Button>}
      </>}</Form.List>
      <Typography.Title level={5}>制剂处方与工艺</Typography.Title>
      <div className="row-editor-fields">{formulationFields.map((name) => <Form.Item key={name} label={name} name={['formulation', name]} rules={[{ max: 4000 }]}><Input.TextArea rows={3} /></Form.Item>)}</div>
      <Attachments location={{ code, module: 'frm', rowKey: '', sectionKey: 'formulation' }} canEdit={canEdit && !saving} title="制剂章节附件" />
      <Form.Item label="制剂类型" name="form_type"><Select allowClear options={['简单制剂', '复杂制剂'].map((value) => ({ value, label: value }))} /></Form.Item>
      <Form.Item label="研发过程中的问题（每行一项）" name="issuesText" rules={[{ validator: async (_rule, value: string) => {
        const issues = String(value || '').split('\n').map((item) => item.trim()).filter(Boolean);
        if (issues.length > 100 || issues.some((item) => item.length > 4000)) throw new Error('研发问题最多100项，每项最多4000字。');
      } }]}><Input.TextArea rows={4} /></Form.Item>
      {canEdit && <Space><Button type="primary" loading={saving} disabled={needsReload} onClick={() => void save()}>保存处方档案</Button>
        <Typography.Text type="secondary">{profile.updated_at ? `上次保存：${profile.updated_at} · ${profile.updated_by || ''}` : '尚未保存处方档案'}</Typography.Text></Space>}
      </>}
    </Form>
  </Card><TemplateBox code={code} module={module} canEdit={canEdit} form={profile?.form_type || ''} dirty={dirty} onSaved={onSaved} /></>;
}
