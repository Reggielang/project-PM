import { useRef, useState } from 'react';
import { Alert, App, Button, Checkbox, Form, Select, Space, Typography } from 'antd';
import type { Role, PermissionsMeta } from './types';
import { roleName, rolePageAllowed, operationCodes, rolePermissions, scopeOf } from './types';
import { pageLabels } from '../../app/navigation';
import { request } from '../../api/client';

interface Values { scope: string; operations: string[]; pages: string[]; allCategories: boolean; categories: string[] }
export function RoleEditor({ role, meta, onSaved, onDirty }: {
  role: Role; meta: PermissionsMeta; onSaved: () => Promise<void>; onDirty: (value: boolean) => void;
}) {
  const [original] = useState(role), [form] = Form.useForm<Values>(), [error, setError] = useState('');
  const [saving, setSaving] = useState(false), [saved, setSaved] = useState(false), busy = useRef(false), { modal } = App.useApp();
  const allCategories = Form.useWatch('allCategories', form);
  async function save() {
    if (busy.current || saved) return;
    busy.current = true; setSaving(true); setError('');
    try {
      const values = await form.validateFields();
      await request(`/api/admin/roles/${encodeURIComponent(original.role)}`, { method: 'PUT', body: {
        expectedVersion: original.version, permissions: rolePermissions(original, values.scope, values.operations),
        allowedPages: values.pages, issueCategories: values.allCategories ? null : values.categories,
      } });
      setSaved(true); onDirty(false);
      modal.success({ centered: true, width: 420, className: 'permission-save-dialog', icon: <div className="permission-save-icon">✓</div>, title: '角色权限已保存', content: `“${roleName(original.role)}”的权限已更新。${original.memberCount ? `${original.memberCount} 名成员已生效。` : '当前暂无成员，之后加入的成员将使用新权限。'}`, okText: '知道了' });
      await onSaved();
    } catch (failure) { setError((failure as Error).message || '请检查表单。'); }
    finally { busy.current = false; setSaving(false); }
  }
  return <Form form={form} layout="vertical" disabled={saved || saving} initialValues={{ scope: scopeOf(original),
    operations: operationCodes.filter((code) => original.permissions.includes(code)), pages: original.allowedPages.filter((page) => rolePageAllowed(original.role, page)),
    allCategories: original.issueCategories === null, categories: original.issueCategories ?? [],
  }} onValuesChange={() => onDirty(true)}>
    {error && <Alert type="error" showIcon title={error} />}
    {saved && <Alert type="success" title="角色权限已保存。" action={<Button onClick={() => void onSaved().catch((failure: Error) => setError(failure.message))}>重新读取</Button>} />}
    <Form.Item label="项目范围" name="scope"><Select options={[{ value: 'none', label: '无项目权限' }, { value: 'own', label: '本人项目' }, { value: 'dept', label: '本科室项目' }, { value: 'all', label: '全部项目' }].filter(item=>original.role!=='科室副主任'||['none','dept'].includes(item.value))} /></Form.Item>
    {original.role === '项目负责人' && <Typography.Paragraph type="secondary">承接预测仅显示本人负责的项目，需同时授权人员效率。</Typography.Paragraph>}
    {original.role === '科室副主任' && <Typography.Paragraph type="secondary">仅限已确认的本科室。预算审定和年度人效填报需同时授予对应页面及编辑权限。</Typography.Paragraph>}
    {original.role === 'IT部' && <Typography.Paragraph type="secondary">IT 部获准访问问题闭环时，可查看全部项目的所选类别；上方项目范围仅用于其他页面和底单。</Typography.Paragraph>}
    <Form.Item label="操作权限" name="operations"><Checkbox.Group options={operationCodes.map((code) => ({ value: code, label: code,
      disabled: original.role === 'PMO' || (original.role === '项目管理' && code !== '编辑/导出'),
    }))} /></Form.Item>
    <Form.Item label="可见业务页面（系统日志仅管理员可见）" name="pages"><Checkbox.Group options={meta.pages.map((page) => ({ value: page,
      label: page === 'it' ? 'IT项目（总览、工程）' : pageLabels[page] ?? page,
      disabled: !rolePageAllowed(original.role, page),
    }))} /></Form.Item>
    <Form.Item label="问题闭环类别数据权限" name="allCategories" valuePropName="checked"><Checkbox>不限类别</Checkbox></Form.Item>
    <Form.Item name="categories"><Checkbox.Group disabled={allCategories || saving || saved} options={meta.issueCategories} /></Form.Item>
    <Space wrap><Button type="primary" loading={saving} onClick={() => void save()}>保存角色权限</Button><Typography.Text type="secondary">将影响 {original.memberCount} 名成员</Typography.Text></Space>
  </Form>;
}
