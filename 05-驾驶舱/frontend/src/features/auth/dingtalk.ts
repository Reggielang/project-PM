import { request } from '../../api/client';

interface Reply { code?: string; authCode?: string }
interface CodeOptions { clientId: string; corpId: string; onSuccess: (result: Reply) => void; success: (result: Reply) => void;
  onFail: (error: unknown) => void; fail: (error: unknown) => void }
type RequestCode = (options: CodeOptions) => unknown;
export interface DingTalk { ready?: (callback: () => void) => void; requestAuthCode?: RequestCode;
  runtime?: { permission?: { requestAuthCode?: RequestCode } } }
declare global { interface Window { dd?: DingTalk } }
export const sdkUrl = 'https://g.alicdn.com/dingding/dingtalk-jsapi/2.15.1/dingtalk.open.js';

export function requestLogin(config: { clientId: string; corpId: string }, sdk: DingTalk | undefined,
  handlers: { status: (message: string) => void; fail: (message: string) => void; redirect: (path: string, replace: boolean) => void }) {
  if (!config.clientId || !config.corpId) { handlers.fail('服务端尚未配置钉钉Client ID或CorpId。'); return; }
  if (!sdk) { handlers.redirect('/auth/dingtalk/start', false); return; }
  let completed = false;
  function fail(error: unknown) {
    const message = typeof error === 'string' ? error : error && typeof error === 'object' && 'message' in error ? String(error.message) : '钉钉免登失败，请重试。';
    handlers.fail(message);
  }
  function complete(result: Reply) {
    if (completed) return;
    const code = result?.code || result?.authCode;
    if (!code) { fail('未获取到钉钉授权码，请从钉钉工作台重新打开。'); return; }
    completed = true; handlers.status('正在验证当前人员权限…');
    void request(location.pathname === '/portal' ? '/auth/dingtalk/login?portal=true' : '/auth/dingtalk/login', { method: 'POST', body: { authCode: code } })
      .then(() => handlers.redirect('/', true)).catch((error: Error) => fail(error.message));
  }
  function invoke() {
    const legacy = sdk!.runtime?.permission?.requestAuthCode, modern = sdk!.requestAuthCode, api = legacy || modern;
    if (!api) { fail('当前钉钉版本不支持免登，请升级钉钉后重试。'); return; }
    handlers.status('正在获取钉钉身份…');
    try { api.call(legacy ? sdk!.runtime!.permission : sdk, { ...config, onSuccess: complete, success: complete,
      onFail: (error) => { if (!completed) fail(error); }, fail: (error) => { if (!completed) fail(error); } }); }
    catch (error) { fail(error); }
  }
  if (typeof sdk.ready === 'function') sdk.ready(invoke); else invoke();
}
