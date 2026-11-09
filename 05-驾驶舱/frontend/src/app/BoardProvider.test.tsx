import { StrictMode } from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardProvider, useBoard } from './BoardProvider';
import { bootstrap, snapshot } from '../test/fixtures';

const ok = (value: unknown) => new Response(JSON.stringify(value), { headers: { 'Content-Type': 'application/json' } });
function Probe() {
  const board = useBoard();
  return <><span>{board.bootstrap?.displayName}</span><span>{board.snapshot?.context.rowVersions.projects[0]}</span>
    <button onClick={() => void board.refresh().catch(() => undefined)}>刷新测试</button><span>{board.error?.message}</span></>;
}

function StateProbe() {
  const board = useBoard();
  return <><span>{board.bootstrap?.displayName}</span><button onClick={() => {
    board.saveUserState({ page: 'cost', f: { cdept: ['一室'] } });
    board.saveUserState({ f: { big: ['制剂'] } });
  }}>保存筛选</button></>;
}

describe('完整快照共享', () => {
  it('个人状态只由显式操作保存，顺序提交并合并原有筛选', async () => {
    const source = structuredClone(snapshot); source.context.state = { page: 'overview', f: { gran: 'quarter' } };
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) =>
      ok(url === '/api/bootstrap' ? bootstrap : url === '/api/ui-context' ? source : { status: 'saved' }));
    render(<BoardProvider><StateProbe /></BoardProvider>);
    await screen.findByText('合成用户');
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    expect(fetcher.mock.calls.some(([url]) => url === '/api/user-state')).toBe(false);
    await act(async () => { screen.getByRole('button', { name: '保存筛选' }).click(); });
    const writes = fetcher.mock.calls.filter(([url]) => url === '/api/user-state');
    expect(writes).toHaveLength(2);
    expect(JSON.parse(String(writes[1][1]?.body))).toEqual({ state: {
      page: 'cost', f: { gran: 'quarter', cdept: ['一室'], big: ['制剂'] },
    } });
  });
  it('业务保存后的刷新故障保持页面及旧快照，由当前表单处理失败', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => ok(String(url) === '/api/bootstrap' ? bootstrap : snapshot));
    render(<BoardProvider><Probe /></BoardProvider>);
    await screen.findByText('4');
    fetcher.mockResolvedValueOnce(new Response('{"detail":"读取故障"}', { status: 503 }));
    await act(async () => { screen.getByRole('button', { name: '刷新测试' }).click(); });
    expect(screen.getByText('4')).toBeInTheDocument();
    expect(screen.queryByText('读取故障')).not.toBeInTheDocument();
  });
  it('只读取服务端身份和快照，不提交本地残留，也不自动调用模型', async () => {
    localStorage.setItem('pmc_edits_v4', '{"projects":{"P9":{"name":"旧值"}}}');
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) =>
      ok(String(url) === '/api/bootstrap' ? bootstrap : snapshot));
    render(<StrictMode><BoardProvider><Probe /></BoardProvider></StrictMode>);
    expect(await screen.findByText('合成用户')).toBeInTheDocument();
    expect(await screen.findByText('4')).toBeInTheDocument();
    expect(fetcher.mock.calls.every(([url, init]) => ['/api/bootstrap', '/api/ui-context'].includes(String(url))
      && !init?.method)).toBe(true);
  });
  it('保存后刷新连同身份、版本和内容指纹整体替换', async () => {
    let current = snapshot;
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => ok(String(url) === '/api/bootstrap' ? bootstrap : current));
    render(<BoardProvider><Probe /></BoardProvider>);
    await screen.findByText('4');
    current = { ...snapshot, context: { ...snapshot.context, bootstrap: { ...bootstrap, displayName: '最新身份' },
      rowVersions: { projects: [5] }, datasetTokens: { projects: 'new-token' } } };
    await act(async () => { screen.getByRole('button', { name: '刷新测试' }).click(); });
    expect(await screen.findByText('5')).toBeInTheDocument();
    expect(screen.getByText('最新身份')).toBeInTheDocument();
  });
  it('仅管理入口不依赖业务快照', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(ok({ ...bootstrap, allowedPages: [], canManagePermissions: true }));
    render(<BoardProvider entry="permissions"><Probe /></BoardProvider>);
    await screen.findByText('合成用户');
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    expect(fetcher.mock.calls[0][0]).toBe('/api/bootstrap');
  });
});
