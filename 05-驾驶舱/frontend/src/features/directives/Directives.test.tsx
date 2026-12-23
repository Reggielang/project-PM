import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { snapshot } from '../../test/fixtures';
import { Directives } from './Directives';

function source() {
  const value = structuredClone(snapshot);
  value.context.bootstrap.flags.direct = true;
  value.context.directives = [{ code: '全部', txt: '历史批示内容', date: '2026-01-01', by: '历史批示人', fbBy: '历史反馈人', st: '待落实' }];
  return value;
}
describe('共享批示与反馈', { timeout: 45000 }, () => {
  it('打开零写入，刷新不重置表单，409保留输入和历史署名', async () => {
    const initial = source(), fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"已有其他新增批示"}', { status: 409 }));
    const app = render(<BoardTheme><Directives snapshot={initial} refresh={vi.fn()} onClose={vi.fn()} /></BoardTheme>);
    expect(fetcher).not.toHaveBeenCalled();
    expect(screen.getByRole('textbox', { name: '批示人' })).toHaveAttribute('readonly');
    fireEvent.change(screen.getByRole('textbox', { name: '批示内容' }), { target: { value: '当前填写内容' } });
    const refreshed = source(); refreshed.context.directives.push({ txt: '后台新记录' });
    app.rerender(<BoardTheme><Directives snapshot={refreshed} refresh={vi.fn()} onClose={vi.fn()} /></BoardTheme>);
    expect(screen.getByRole('textbox', { name: '批示内容' })).toHaveValue('当前填写内容');
    fireEvent.click(screen.getByRole('button', { name: '下达批示' }));
    await screen.findByText('已有其他新增批示');
    const payload = JSON.parse(String(fetcher.mock.calls[0][1]?.body)).payload;
    expect(payload[0]).toMatchObject({ by: '历史批示人', fbBy: '历史反馈人', txt: '历史批示内容' });
    expect(payload[1]).toMatchObject({ by: initial.context.bootstrap.displayName, txt: '当前填写内容' });
    expect(payload).toHaveLength(2); expect(fetcher).toHaveBeenCalledOnce();
    expect(screen.getByRole('textbox', { name: '批示内容' })).toHaveValue('当前填写内容');
  });
  it('批示转问题时使用钉钉完整部门路径', async () => {
    const initial = source(); initial.data.meta.issueCats = ['批示事项']; initial.context.writableDatasets.push('issues'); initial.context.createFields.issues = ['desc'];
    initial.context.issueDepartments = { paths: [['汇宇制药', '化学药物研究所']], aliases: { 化学药物研究所: '汇宇制药-化学药物研究所' } };
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('{"status":"saved"}'));
    const close = vi.fn();
    render(<BoardTheme><Directives snapshot={initial} refresh={vi.fn()} onClose={close} /></BoardTheme>);
    fireEvent.change(screen.getByRole('textbox', { name: '批示内容' }), { target: { value: '新的批示' } });
    fireEvent.click(screen.getByRole('button', { name: '下达批示' }));
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    const row = fetcher.mock.calls.find(([url]) => url === '/api/rows');
    expect(JSON.parse(String(row?.[1]?.body)).payload.respDept).toBe('汇宇制药-化学药物研究所');
  });
  it('批示保存成功而关联问题失败后锁住提交，避免重新创建', async () => {
    const initial = source(); initial.data.meta.issueCats = ['批示事项']; initial.context.writableDatasets.push('issues'); initial.context.createFields.issues = ['desc'];
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => url === '/api/rows'
      ? new Response('{"detail":"问题写入失败"}', { status: 503 }) : new Response('{"status":"saved"}'));
    const close = vi.fn();
    render(<BoardTheme><Directives snapshot={initial} refresh={vi.fn()} onClose={close} /></BoardTheme>);
    await waitFor(() => expect(screen.getByText(/钉钉中未匹配到唯一部门/)).toBeVisible(), { timeout: 5000 });
    fireEvent.change(screen.getByRole('textbox', { name: '批示内容' }), { target: { value: '新的批示' } });
    fireEvent.click(screen.getByRole('button', { name: '下达批示' }));
    await screen.findByText(/批示已保存；关联问题操作或刷新未完成/);
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/shared/directives')).toHaveLength(1);
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/log')).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: '下达批示' }));
    await waitFor(() => expect(fetcher.mock.calls.filter(([url]) => url === '/api/rows')).toHaveLength(1));
    const row = fetcher.mock.calls.find(([url]) => url === '/api/rows');
    expect(JSON.parse(String(row?.[1]?.body)).payload.respDept).toBe('');
    expect(screen.getByRole('button', { name: '重新读取' })).toBeEnabled(); expect(close).not.toHaveBeenCalled();
  });
});
