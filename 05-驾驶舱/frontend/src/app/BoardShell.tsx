import { useState, type ReactNode } from 'react';
import { Alert, App, Select, Badge, Button, Layout, Menu, Typography } from 'antd';
import { useLocation, useNavigate } from 'react-router';
import { request } from '../api/client';
import { useBoard } from './BoardProvider';
import { menuItems, pageForPath, pageLabels } from './navigation';
import { MonthlyReport } from '../features/report/MonthlyReport';
import { ChatDrawer } from '../features/ai/ChatDrawer';
import { Directives } from '../features/directives/Directives';
import { AlertBell } from '../features/km/AlertBell';

const glyphs: Record<string, string> = { overview: '◧', progress: '▤', budget: '▥', cost: '¥', staff: '☗', capacity: '◷', issues: '◍', risk: '⚠', it: '▦', engineering: '▦', km: '◈', data: '⛁', log: '☷', permissions: '☷' };

export function BoardShell({ children, kmRevision = 0 }: { children: ReactNode; kmRevision?: number }) {
  const { bootstrap, snapshot, stateSaveError, refresh } = useBoard();
  const { message } = App.useApp();
  const [switching, setSwitching] = useState(false);
  const annual = snapshot?.context.annual;
  async function selectYear(year: number) {
    if (switching || !window.dispatchEvent(new CustomEvent('board-year', { cancelable: true, detail: year }))) return;
    setSwitching(true);
    try { await refresh(year); } catch (e) { void message.error((e as Error).message); }
    finally { setSwitching(false); }
  }
  const [loggingOut, setLoggingOut] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [directivesOpen, setDirectivesOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  if (!bootstrap) return null;
  const page = pageForPath(location.pathname);
  const selected = page === 'it' ? location.pathname.replace(/^\//, '') : page;
  async function navigateTo(path: string) {
    if (window.location.pathname === '/admin/permissions' && path !== '/permissions') { window.location.assign(`/#${path}`); return; }
    await navigate(path);
  }
  async function logout() {
    if (loggingOut) return;
    setLoggingOut(true);
    try { await request('/auth/logout', { method: 'POST' }); }
    catch { /* 退出失败也离开当前业务页面。 */ }
    finally { window.location.replace('/'); }
  }
  const scope = bootstrap.scope === 'all' ? '可见全部项目' : bootstrap.scope === 'dept'
    ? bootstrap.dept ?? '科室待确认' : bootstrap.person ?? '本人项目';
  const title = page === 'it' ? selected.endsWith('overview') ? 'IT项目总览' : 'IT工程' : pageLabels[page] ?? '项目管理驾驶舱';
  const nav = menuItems(bootstrap);
  if (page === 'permissions') return <div className="permissions-layout">
    <aside className="permissions-sidebar"><div className="permissions-brand">研发项目管理驾驶舱</div><p>角色权限管理</p>
      <Button type="text" onClick={() => window.location.assign('/')}>◧ 返回驾驶舱</Button><Button type="text" className="current">☷ 权限管理</Button>
    </aside><main className="permissions-main">{children}</main>
  </div>;
  return <Layout className="board-layout">
    <Layout.Sider theme="dark" width={196} className="board-sidebar">
      <div className="board-brand"><strong>研发项目管理驾驶舱</strong><span>汇宇制药 · 药物研究院</span></div>
      <Menu theme="dark" aria-label="业务导航" mode="inline" selectedKeys={[selected]}
        items={nav.filter((item) => item.key !== 'permissions').map((item) => item.children
          ? { key: item.key, label: item.label, icon: <span aria-hidden="true">{glyphs[item.key]}</span>, children: item.children.map((child) => ({ key: child.key, label: child.label, 'aria-label': child.label })) }
          : { key: item.key, label: item.label, 'aria-label': item.label, icon: <span aria-hidden="true">{glyphs[item.key]}</span> })} onClick={({ key }) => void navigateTo(`/${key}`)} />
      <div className="board-side-bottom">
        {bootstrap.canManagePermissions && <Menu theme="dark" mode="inline" selectedKeys={[selected]} items={[{ key: 'permissions', label: '权限管理', icon: <span aria-hidden="true">☷</span> }]} onClick={() => void navigateTo('/permissions')} />}
        {snapshot && <div className="finance-cutoff">财务数据截止 <b>{annual && ['overview','progress','budget','staff','capacity','cost','data'].includes(page) ? annual.annualAsOf || '暂无数据' : snapshot.context.defaultMonth || snapshot.context.financeAsOf || '暂无数据'}</b></div>}
      </div>
    </Layout.Sider>
    <Layout className="board-workspace">
      <Layout.Header className="board-header">
        <Typography.Title level={4}>{title}</Typography.Title>
        {annual && ['overview','progress','budget','staff','capacity','cost','data'].includes(page) &&
          <Select aria-label="业务年度" value={annual.year} disabled={switching} loading={switching} style={{width:110}}
            options={annual.years.filter(year=>year!==2025).map(year=>({value:year,label:year+' 年'}))} onChange={selectYear} />}
        <div className="board-identity"><span>{bootstrap.displayName || '未授权'}</span><span className="role-static">{bootstrap.configuredRole}</span><span className="scope-static">{scope}</span></div>
        <Button type="text" href="/portal?choose=1">返回门户</Button>
        <Button type="text" loading={loggingOut} onClick={() => void logout()}>退出登录</Button>
        {snapshot && bootstrap.allowedPages.includes('km') && <AlertBell source={snapshot} revision={kmRevision} />}
        {snapshot && bootstrap.allowedPages.some((key) => ['overview', 'progress', 'cost', 'staff', 'issues', 'risk', 'data'].includes(key))
          && <Badge size="small" count={snapshot.context.directives.filter((item) => item.st !== '已落实').length}><Button aria-label="批示意见" onClick={() => setDirectivesOpen(true)}>批示意见</Button></Badge>}
        {snapshot && <Button aria-label="AI 助手" onClick={() => setChatOpen(true)}>🤖 AI 助手</Button>}
        {snapshot && bootstrap.flags.exportMonthly && <Button type="primary" aria-label="月度报告" onClick={() => setReportOpen(true)}>📄 月度工作报告</Button>}
      </Layout.Header>
      <Layout.Content className="board-content"><div className="board-main" key={annual?.year}>{stateSaveError && <Alert type="warning" showIcon title={stateSaveError} />}{children}</div></Layout.Content>
      {snapshot && reportOpen && <MonthlyReport snapshot={snapshot} onClose={() => setReportOpen(false)} />}
      {snapshot && <ChatDrawer source={snapshot} page={page} open={chatOpen} onClose={() => setChatOpen(false)} />}
      {snapshot && directivesOpen && <Directives snapshot={snapshot} refresh={refresh} onClose={() => setDirectivesOpen(false)} />}
    </Layout>
  </Layout>;
}
