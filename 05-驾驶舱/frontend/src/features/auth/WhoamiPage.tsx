import { useState } from 'react';
import { Button, Card, Descriptions, Space, Table, Tag, Typography } from 'antd';
import type { Bootstrap } from '../../api/types';
import { pageLabels } from '../../app/navigation';
import { request } from '../../api/client';

export function WhoamiPage({ bootstrap }: { bootstrap: Bootstrap }) {
  const [busy, setBusy] = useState(false);
  async function logout() {
    if (busy) return; setBusy(true);
    try { await request('/auth/logout', { method: 'POST' }); }
    catch { /* 退出失败也离开当前业务页面。 */ }
    finally { window.location.replace('/'); }
  }
  return <main className="whoami-page"><Typography.Title level={2}>驾驶舱权限自检</Typography.Title>
    <Typography.Paragraph type="secondary">本页显示服务端按当前授权判定的结果。</Typography.Paragraph>
    <Card title="身份" size="small"><Descriptions bordered column={1} items={[
      ['钉钉userId', bootstrap.userId], ['姓名', bootstrap.displayName], ['授权角色', bootstrap.configuredRole], ['看板角色', bootstrap.role],
      ['可见范围', bootstrap.scope], ['本科室', bootstrap.dept], ['本人', bootstrap.person], ['通讯录查询', bootstrap.directoryStatus],
    ].map(([label, value]) => ({ key: label!, label, children: value || '—' }))} /></Card>
    <Card title="权限位" size="small"><Table size="small" pagination={false} rowKey="name" dataSource={bootstrap.allPermissions.map((name) => ({ name, granted: bootstrap.permissions.includes(name) }))}
      columns={[{ title: '权限', dataIndex: 'name' }, { title: '判定', dataIndex: 'granted', render: (granted) => <Tag color={granted ? 'green' : 'default'}>{granted ? '有' : '无'}</Tag> }]} /></Card>
    <Card title="可见业务页面" size="small"><Table size="small" pagination={false} rowKey="key" dataSource={bootstrap.allPages.map((key) => ({ key, label: key === 'it' ? 'IT项目（总览、工程）' : pageLabels[key] || key, granted: bootstrap.allowedPages.includes(key) }))}
      columns={[{ title: '页面', dataIndex: 'label' }, { title: '判定', dataIndex: 'granted', render: (granted) => <Tag color={granted ? 'green' : 'default'}>{granted ? '可见' : '不可见'}</Tag> }]} /></Card>
    <Space><Button href="/">返回驾驶舱</Button>{bootstrap.canManagePermissions && <Button href="/admin/permissions">权限管理</Button>}<Button loading={busy} onClick={() => void logout()}>退出登录</Button></Space>
  </main>;
}
