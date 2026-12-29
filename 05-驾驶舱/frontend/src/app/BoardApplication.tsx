import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { Button, Card, Result, Spin, Typography } from 'antd';
import { createHashRouter, Navigate, RouterProvider, useLocation } from 'react-router';
import { BudgetPage } from '../features/annual/BudgetPage';
import { StaffAnnual } from '../features/annual/StaffAnnual';
import { BoardTheme } from './BoardTheme';
import { BoardProvider, useBoard } from './BoardProvider';
import { BoardShell } from './BoardShell';
import { canOpen, initialPath, pageForPath } from './navigation';
import { DataCenterPage } from '../features/data/DataCenterPage';
import { EngineeringPage, ItPage } from '../features/it/ItPage';
import { StaffPage } from '../features/staff/StaffPage';
import { CorePage } from '../features/projects/CorePage';
import { PermissionsPage } from '../features/permissions/PermissionsPage';
import { LogPage } from '../features/log/LogPage';
import { KmPage } from '../features/km/KmPage';
import { readUiEntry } from '../features/auth/entry';
import { LoginPage } from '../features/auth/LoginPage';
import { WhoamiPage } from '../features/auth/WhoamiPage';

const Portal = lazy(() => import('../features/center/Portal'));

function CurrentPage() {
  const { bootstrap, userState, saveUserState } = useBoard();
  const { pathname } = useLocation();
  const opened = useRef(false);
  const previousPath = useRef('');
  const [kmRevision, setKmRevision] = useState(0);
  useEffect(() => {
    if (!bootstrap || pathname === '/' || !canOpen(bootstrap, pathname)) return;
    if (previousPath.current === pathname) return;
    previousPath.current = pathname;
    if (!opened.current) { opened.current = true; return; }
    const page = pageForPath(pathname);
    if (page === 'permissions') return;
    saveUserState({ page, ...(page === 'it' ? { f: { itView: pathname.endsWith('/overview') ? 'overview' : 'engineering' } } : {}) });
  }, [pathname, bootstrap, saveUserState]);
  if (!bootstrap) return null;
  if (pathname === '/' && window.location.pathname === '/admin/permissions') return <Navigate to="/permissions" replace />;
  if (pathname === '/' || !canOpen(bootstrap, pathname)) {
    const target = initialPath(bootstrap, userState, pathname === '/' ? '' : `#${pathname}`);
    return target ? <Navigate to={target} replace /> : <Result status="403" title="暂无可访问的业务页面" />;
  }
  return <BoardShell kmRevision={kmRevision}>{pathname === '/data' || pathname.startsWith('/data/') ? <DataCenterPage />
    : pathname === '/it' || pathname.startsWith('/it/') ? <ItPage />
    : pathname === '/engineering' ? <EngineeringPage />
    : pathname === '/budget' ? <BudgetPage />
    : pathname === '/capacity' ? <StaffAnnual capacity />
    : pathname === '/staff' ? <StaffPage />
    : pathname === '/permissions' ? <PermissionsPage />
    : pathname === '/log' ? <LogPage />
    : pathname === '/km' ? <KmPage onChanged={() => setKmRevision((before) => before + 1)} />
    : ['/overview', '/progress', '/cost', '/issues', '/risk'].includes(pathname)
      ? <CorePage key={pathname} view={pathname.slice(1) as 'overview' | 'progress' | 'cost' | 'issues' | 'risk'} />
    : <Result status="404" title="页面不存在" />}</BoardShell>;
}

function ApplicationRoot() {
  const { loading, error, bootstrap } = useBoard();
  const [router] = useState(() => createHashRouter([{ path: '*', element: <CurrentPage /> }]));
  if (loading) return <div className="application-loading"><Spin description="正在读取服务端数据…" /></div>;
  if (error) return <Result status={error.status === 403 ? '403' : error.status === 401 ? 'warning' : 'error'}
    title={error.status === 401 ? '请先登录驾驶舱' : '无法读取驾驶舱'} subTitle={error.message}
    extra={<Button onClick={() => window.location.reload()}>重新读取</Button>} />;
  if (!bootstrap) return null;
  return <RouterProvider router={router} />;
}

function WhoamiRoot() {
  const { loading, error, bootstrap } = useBoard();
  if (loading) return <div className="application-loading"><Spin description="正在读取权限…" /></div>;
  if (error || !bootstrap) return <Result status="error" title="无法读取当前权限" subTitle={error?.message} extra={<Button href="/">返回首页</Button>} />;
  return <WhoamiPage bootstrap={bootstrap} />;
}

export function BoardApplication() {
  const [mode] = useState(readUiEntry);
  if (mode.kind === 'login') return <BoardTheme><LoginPage clientId={mode.clientId || ''} corpId={mode.corpId || ''} /></BoardTheme>;
  if (mode.kind === 'denied') return <BoardTheme><main className="auth-page"><Card className="denied-card"><Typography.Title level={2}>暂无驾驶舱访问权限</Typography.Title><p>{mode.displayName ? `当前人员：${mode.displayName}。` : ''}请联系 Admin 在驾驶舱「权限管理」中添加授权。</p></Card></main></BoardTheme>;
  if (mode.kind === 'whoami') return <BoardTheme>{mode.bootstrap ? <WhoamiPage bootstrap={mode.bootstrap} />
    : <BoardProvider entry="whoami"><WhoamiRoot /></BoardProvider>}</BoardTheme>;
  if (location.pathname === '/portal') return <BoardTheme><Suspense fallback={<Spin />}><Portal /></Suspense></BoardTheme>;
  const entry = mode.kind === 'permissions' ? 'permissions' : 'board';
  return <BoardTheme><BoardProvider entry={entry}><ApplicationRoot /></BoardProvider></BoardTheme>;
}
