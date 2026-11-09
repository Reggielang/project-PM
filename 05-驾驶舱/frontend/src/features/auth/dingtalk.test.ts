import { describe, expect, it, vi } from 'vitest';
import { requestLogin } from './dingtalk';

describe('钉钉原免登协议', () => {
  it('legacy接收clientId/corpId及两套回调，重复成功回调只交换一次授权码', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"userId":"u1"}'));
    const redirect = vi.fn(), fail = vi.fn(), status = vi.fn();
    const requestAuthCode = vi.fn(function (this: unknown, options) { expect(this).toBe(permission); expect(options.clientId).toBe('public-client'); expect(options.corpId).toBe('public-corp');
      options.onSuccess({ code: 'one-use-code' }); options.success({ authCode: 'one-use-code' }); });
    const permission = { requestAuthCode };
    requestLogin({ clientId: 'public-client', corpId: 'public-corp' }, { ready: (callback) => callback(), runtime: { permission } }, { redirect, fail, status });
    await vi.waitFor(() => expect(redirect).toHaveBeenCalledWith('/', true));
    expect(fetcher).toHaveBeenCalledOnce(); expect(fetcher.mock.calls[0][0]).toBe('/auth/dingtalk/login');
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({ authCode: 'one-use-code' }); expect(fail).not.toHaveBeenCalled();
  });
  it('modern回调保留服务端拒绝信息，不自动重试；无SDK使用原OAuth入口', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"账号未授权"}', { status: 403 }));
    const handlers = { redirect: vi.fn(), fail: vi.fn(), status: vi.fn() };
    requestLogin({ clientId: 'id', corpId: 'corp' }, { requestAuthCode: (options) => options.success({ authCode: 'code' }) }, handlers);
    await vi.waitFor(() => expect(handlers.fail).toHaveBeenCalledWith('账号未授权'));
    expect(fetcher).toHaveBeenCalledOnce(); expect(handlers.redirect).not.toHaveBeenCalled();
    requestLogin({ clientId: 'id', corpId: 'corp' }, undefined, handlers);
    expect(handlers.redirect).toHaveBeenCalledWith('/auth/dingtalk/start', false);
  });
  it('公开配置缺失或授权码为空时不发送登录请求', () => {
    const fetcher = vi.spyOn(globalThis, 'fetch'), handlers = { redirect: vi.fn(), fail: vi.fn(), status: vi.fn() };
    requestLogin({ clientId: '', corpId: '' }, undefined, handlers);
    requestLogin({ clientId: 'id', corpId: 'corp' }, { requestAuthCode: (options) => options.onSuccess({}) }, handlers);
    expect(fetcher).not.toHaveBeenCalled(); expect(handlers.fail).toHaveBeenCalledTimes(2);
  });
});
