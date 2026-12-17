import { useEffect, useRef, useState } from 'react';
import { Button, Card, Typography } from 'antd';
import { requestLogin, sdkUrl } from './dingtalk';

export function LoginPage({ clientId, corpId }: { clientId: string; corpId: string }) {
  const [busy, setBusy] = useState(false), [status, setStatus] = useState(''), [error, setError] = useState('');
  const working = useRef(false);
  useEffect(() => {
    if(location.pathname==='/portal'){
      if(location.hash)sessionStorage.setItem('pm-portal-target',location.hash);
      else sessionStorage.removeItem('pm-portal-target');
    }
  }, []);
  function login() {
    if (working.current) return;
    working.current = true; setBusy(true); setError('');
    requestLogin({ clientId, corpId }, window.dd, {
      status: setStatus, fail: (message) => { setError(message); setStatus(''); working.current = false; setBusy(false); },
      redirect: (path, replace) => { if (location.pathname === '/portal') path = replace ? '/portal' + location.hash : path + '?portal=true'; if (replace) window.location.replace(path); else window.location.assign(path); },
    });
  }
  useEffect(() => {
    if (window.dd) { login(); return; }
    const script = document.createElement('script'); script.src = sdkUrl; script.async = true;
    script.onload = () => { if (window.dd) login(); };
    script.onerror = () => setError('钉钉SDK读取失败，可使用下方普通浏览器登录入口。');
    document.head.appendChild(script);
    return () => { script.onload = null; script.onerror = null; script.remove(); };
  }, []);
  return <main className="auth-page"><Card className="auth-card"><div className="auth-mark">PM</div>
    <Typography.Title level={2}>{location.pathname==='/portal'?'项目管理工作空间':'项目管理驾驶舱'}</Typography.Title>
    <Typography.Paragraph type="secondary">请从钉钉工作台打开本应用；普通浏览器可使用钉钉账号登录。</Typography.Paragraph>
    <div className="auth-actions"><Button type="primary" loading={busy} onClick={login}>钉钉免登</Button><a href={location.pathname === '/portal' ? '/auth/dingtalk/start?portal=true' : '/auth/dingtalk/start'}>普通浏览器使用钉钉登录</a></div>
    <div className="auth-status" role="status" aria-live="polite">{error || status}</div>
    <div className="auth-hint">登录后可访问已授权的空间。</div>
  </Card></main>;
}
