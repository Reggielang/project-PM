import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Form, Input, Select, Space, Typography } from 'antd';
import type { Person, PermissionsMeta } from './types';
import { roleName } from './types';
import { request } from '../../api/client';

export function MemberEditor({ person, selectedRole, meta, onSaved, onClose }: {
  person: Person; selectedRole: string; meta: PermissionsMeta; onSaved: () => Promise<void>; onClose: () => void;
}) {
  const [original] = useState(person), [form] = Form.useForm<{ name: string; role: string }>();
  const [busy, setBusy] = useState(false), [saved, setSaved] = useState(false), [error, setError] = useState('');
  const working = useRef(false), { modal, message } = App.useApp();
  const region = useRef<HTMLElement>(null);
  useEffect(() => { region.current?.scrollIntoView({ block: 'nearest' }); }, []);
  async function perform(revoke: boolean) {
    if (working.current || saved) return;
    working.current = true; setBusy(true); setError('');
    try {
      const value = revoke ? null : await form.validateFields();
      await request(`/api/admin/permissions/${encodeURIComponent(original.userId)}${revoke ? `?expectedVersion=${original.grant!.version}` : ''}`, {
        method: revoke ? 'DELETE' : 'PUT', ...(value ? { body: { expectedVersion: original.grant?.version ?? 0, role: value.role, boardPersonName: value.name.trim() } } : {}),
      });
      setSaved(true); void message.success(revoke ? '授权已撤销。' : '成员已保存。'); await onSaved(); onClose();
    } catch (failure) { setError((failure as Error).message || '请检查表单。'); }
    finally { working.current = false; setBusy(false); }
  }
  return <section ref={region} className="member-editor" aria-label={`成员授权 · ${original.displayName}`}><Typography.Title level={5}>{original.displayName}</Typography.Title>
    <Typography.Paragraph type="secondary">userId: {original.userId} · {original.inRoster ? original.departments.join('、') : '未在花名册'}</Typography.Paragraph>
    {error && <Alert type="error" showIcon title={error} />}
    {saved && <Alert type="success" title="授权操作已成功；列表读取失败时请重新读取，不能重复提交。" />}
    <Form form={form} layout="vertical" disabled={busy || saved} initialValues={{ name: original.grant?.boardPersonName ?? original.displayName, role: original.grant?.role ?? selectedRole }}>
      <Form.Item label="看板匹配姓名" name="name" rules={[{ required: true, whitespace: true, message: '请填写看板匹配姓名' }, { max: 191 }]}><Input /></Form.Item>
      <Typography.Paragraph type="secondary">“本人项目”按此姓名匹配底单；重名后缀请保留。</Typography.Paragraph>
      <Form.Item label="所属角色" name="role" rules={[{ required: true }]}><Select options={meta.roles.map((role) => ({ value: role, label: roleName(role) }))} /></Form.Item>
    </Form>
    <Space wrap>
    {saved ? <Button onClick={() => void onSaved().then(onClose).catch((failure: Error) => setError(failure.message))}>重新读取</Button> : <>
      <Button type="primary" loading={busy} onClick={() => void perform(false)}>保存成员</Button>
      <Button danger type="primary" disabled={busy || !original.grant} onClick={() => modal.confirm({ title: `确定撤销 ${original.userId} 的驾驶舱授权？`,
        content: '撤销后，该账号下一次请求立即失去授权。', okText: '撤销授权', okButtonProps: { danger: true }, cancelText: '取消', onOk: () => perform(true) })}>撤销授权</Button>
    </>}<Button onClick={onClose}>取消</Button>
  </Space>
  </section>;
}
