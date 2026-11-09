import { useState } from 'react';
import { Button, Card, Table, Typography } from 'antd';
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
  const identity = [
    ['钉钉 userId', bootstrap.userId], ['姓名', bootstrap.displayName], ['授权角色', bootstrap.configuredRole], ['看板角色', bootstrap.role],
    ['可见范围', bootstrap.scope], ['本科室', bootstrap.dept], ['本人', bootstrap.person], ['通讯录查询', bootstrap.directoryStatus],
  ];
  return <main className="whoami-page"><Typography.Title level={2}>驾驶舱权限自检</Typography.Title>
    <Typography.Paragraph className="whoami-sub">本页显示服务端按当前 MySQL 授权判定出的结果。看板在 <a href="/">首页</a>。</Typography.Paragraph>
    <Card title="身份" size="small"><Table showHeader={false} pagination={false} size="small" rowKey="label" dataSource={identity.map(([label,value]) => ({label,value}))} columns={[
      {dataIndex:'label',width:168,render:(value: string) => <strong className="whoami-label">{value}</strong>},
      {dataIndex:'value',render:(value: string) => value ? <code>{value}</code> : <span className="off">—</span>},
    ]} /></Card>
    <Card title="权限位" size="small">{bootstrap.allPermissions.map((name) => {const granted=bootstrap.permissions.includes(name);return <div className="whoami-permission" key={name}><span>{name}</span><span className={granted ? 'on' : 'off'}>{granted ? '✓ 有' : '— 无'}</span></div>;})}</Card>
    <Card title="可见业务页面" size="small">{bootstrap.allPages.map((key) => {const granted=bootstrap.allowedPages.includes(key);return <div className="whoami-permission" key={key}><span>{key === 'it' ? 'IT项目（总览、工程）' : pageLabels[key] || key}</span><span className={granted ? 'on' : 'off'}>{granted ? '✓ 可见' : '— 不可见'}</span></div>;})}</Card>
    <Button type="link" loading={busy} onClick={() => void logout()}>退出登录</Button>
  </main>;
}
