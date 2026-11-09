import { describe, expect, it, vi } from 'vitest';
import { ApiError, request } from './client';

const response = (status: number, body: unknown) => new Response(JSON.stringify(body), {
  status, headers: { 'Content-Type': 'application/json' },
});

describe('同源API请求', () => {
  it('带同源Cookie读取JSON', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(response(200, { value: 3 }));
    expect(await request('/api/bootstrap')).toEqual({ value: 3 });
    expect(fetcher).toHaveBeenCalledWith('/api/bootstrap', expect.objectContaining({ credentials: 'same-origin' }));
  });
  it.each([401, 403, 409, 422, 503])('保留HTTP %s和服务端detail，不自动重试', async (status) => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(response(status, { detail: '原始错误' }));
    await expect(request('/api/edits', { method: 'POST', body: { changes: [] } }))
      .rejects.toMatchObject({ status, message: '原始错误' });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
  it('将Pydantic字段错误转成可读提示并保留原详情', async () => {
    const detail = [{ loc: ['body', 'changes', 0, 'version'], msg: 'Field required' }];
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(response(422, { detail }));
    await expect(request('/api/edits')).rejects.toMatchObject({
      status: 422, detail, message: 'changes.0.version：Field required',
    });
  });
  it('网络中断只发送一次写入，说明结果需要核对', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Failed to fetch'));
    await expect(request('/api/rows', { method: 'POST', body: { dataset: 'issues' } }))
      .rejects.toMatchObject({ status: 0, message: expect.stringContaining('核对') });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
  it('成功但非JSON不能误报写入成功', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('<html>登录</html>'));
    await expect(request('/api/edits', { method: 'POST', body: {} })).rejects.toBeInstanceOf(ApiError);
  });
  it('发送原有JSON请求格式', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(response(200, { ok: true }));
    const body = { changes: [{ dataset: 'projects', rowKey: 'P1', version: 4, patch: { name: '项目' } }] };
    await request('/api/edits', { method: 'POST', body });
    expect(fetcher).toHaveBeenCalledWith('/api/edits', expect.objectContaining({
      method: 'POST', body: JSON.stringify(body), headers: { 'content-type': 'application/json' },
    }));
  });
});
