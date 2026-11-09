import { useState, type ReactNode } from 'react';
import { Alert, Button, Flex, Layout, Menu, Space, Tag, Typography } from 'antd';
import { AimOutlined, AlertOutlined, DashboardOutlined, DatabaseOutlined, DesktopOutlined, DollarOutlined,
  FileTextOutlined, LogoutOutlined, MenuFoldOutlined, MenuUnfoldOutlined, ProjectOutlined,
  SafetyCertificateOutlined, ScheduleOutlined, TableOutlined, TeamOutlined, ToolOutlined, WarningOutlined } from '@ant-design/icons';
import { useLocation, useNavigate } from 'react-router';
import { request } from '../api/client';
import { useBoard } from './BoardProvider';
import { menuItems, pageForPath, pageLabels } from './navigation';
import { MonthlyReport } from '../features/report/MonthlyReport';
import { ChatDrawer } from '../features/ai/ChatDrawer';
import { Directives } from '../features/directives/Directives';
import { AlertBell } from '../features/km/AlertBell';

const icons: Record<string, ReactNode> = {
  overview: <DashboardOutlined aria-hidden="true" />, progress: <ScheduleOutlined aria-hidden="true" />, cost: <DollarOutlined aria-hidden="true" />, staff: <TeamOutlined aria-hidden="true" />,
  issues: <AlertOutlined aria-hidden="true" />, risk: <WarningOutlined aria-hidden="true" />, km: <AimOutlined aria-hidden="true" />, it: <DesktopOutlined aria-hidden="true" />,
  engineering: <ToolOutlined aria-hidden="true" />, data: <DatabaseOutlined aria-hidden="true" />, log: <FileTextOutlined aria-hidden="true" />, permissions: <SafetyCertificateOutlined aria-hidden="true" />,
};

export function BoardShell({ children, kmRevision = 0 }: { children: ReactNode; kmRevision?: number }) {
  const { bootstrap, snapshot, stateSaveError, refresh } = useBoard();
  const [collapsed, setCollapsed] = useState(false);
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
  const scope = bootstrap.scope === 'all' ? '全部项目' : bootstrap.scope === 'dept'
    ? bootstrap.dept ?? '科室待确认' : bootstrap.person ?? '本人项目';
  return <Layout className="board-layout">
    <Layout.Sider theme="light" collapsible collapsed={collapsed} onCollapse={setCollapsed}
      breakpoint="lg" collapsedWidth={64} width={208} className="board-sidebar">
      <div className="board-brand">{collapsed ? 'PM' : '项目管理驾驶舱'}</div>
      <Menu aria-label="业务导航" mode="inline" selectedKeys={[selected]}
        items={menuItems(bootstrap).map((item) => item.children
          ? { key: item.key, label: item.label, icon: icons[item.key], children: item.children.map((child) => ({ key: child.key, label: child.label, 'aria-label': child.label,
            icon: child.key.endsWith('overview') ? <ProjectOutlined aria-hidden="true" /> : <TableOutlined aria-hidden="true" /> })) }
          : { key: item.key, label: item.label, 'aria-label': item.label, icon: icons[item.key] })} onClick={({ key }) => void navigateTo(`/${key}`)} />
    </Layout.Sider>
    <Layout>
      <Layout.Header className="board-header">
        <Flex align="center" justify="space-between" gap="small" wrap>
          <Space><Button type="text" aria-label={collapsed ? '展开导航' : '收起导航'}
            icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />} onClick={() => setCollapsed(!collapsed)} />
            <Typography.Title level={4}>{pageLabels[page] ?? '项目管理驾驶舱'}</Typography.Title></Space>
          <Space wrap><Typography.Text>{bootstrap.displayName || '未授权'}</Typography.Text>
            <Tag color="blue">{bootstrap.configuredRole}</Tag><Typography.Text type="secondary">{scope}</Typography.Text>
            {snapshot && bootstrap.flags.exportMonthly && <Button aria-label="月度报告" icon={<FileTextOutlined />} onClick={() => setReportOpen(true)}>月度报告</Button>}
            {snapshot && <Button onClick={() => setChatOpen(true)}>AI 助手</Button>}
            {snapshot && bootstrap.allowedPages.includes('km') && <AlertBell source={snapshot} revision={kmRevision} />}
            {snapshot && bootstrap.allowedPages.some((key) => ['overview', 'progress', 'cost', 'staff', 'issues', 'risk', 'data'].includes(key))
              && <Button onClick={() => setDirectivesOpen(true)}>批示意见</Button>}
            <Button icon={<LogoutOutlined />} loading={loggingOut} onClick={() => void logout()}>退出</Button></Space>
        </Flex>
        {snapshot && <Typography.Text type="secondary" className="finance-cutoff">
          财务数据截止：{snapshot.context.defaultMonth || snapshot.context.financeAsOf || '暂无数据'}
        </Typography.Text>}
      </Layout.Header>
      <Layout.Content className="board-content"><div className="board-main">{stateSaveError && <Alert type="warning" showIcon title={stateSaveError} />}{children}</div></Layout.Content>
      {snapshot && reportOpen && <MonthlyReport snapshot={snapshot} onClose={() => setReportOpen(false)} />}
      {snapshot && <ChatDrawer source={snapshot} page={page} open={chatOpen} onClose={() => setChatOpen(false)} />}
      {snapshot && directivesOpen && <Directives snapshot={snapshot} refresh={refresh} onClose={() => setDirectivesOpen(false)} />}
    </Layout>
  </Layout>;
}
