import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { snapshot } from '../../test/fixtures';
import { BoardTheme } from '../../app/BoardTheme';
import { LogPage } from './LogPage';
import { downloadBlob } from '../../api/files';

const source = vi.hoisted(() => ({ snapshot: null as unknown }));
vi.mock('../../app/BoardProvider', () => ({ useBoard: () => source }));
vi.mock('../../api/files', () => ({ downloadBlob: vi.fn() }));
describe('系统日志服务端查询', { timeout: 15000 }, () => {
  it('无日志资格零读取；查询条件只在提交时生效，导出原已加载日志', async () => {
    source.snapshot = { ...snapshot, context: { ...snapshot.context, bootstrap: { ...snapshot.context.bootstrap, flags: { ...snapshot.context.bootstrap.flags, viewLog: false } } } };
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify({ items: [{ id: 8, who: '查询结果用户', det: '<img src=x>' }], page: 1, pageSize: 50, total: 1 })));
    const app = render(<BoardTheme><LogPage /></BoardTheme>);
    expect(fetcher).not.toHaveBeenCalled();
    source.snapshot = { ...snapshot, context: { ...snapshot.context, log: [{ who: '原加载用户', t: '2026-10-01', det: '原明细' }], bootstrap: { ...snapshot.context.bootstrap, flags: { ...snapshot.context.bootstrap.flags, viewLog: true } } } };
    app.rerender(<BoardTheme><LogPage /></BoardTheme>);
    await screen.findByText('查询结果用户');
    fireEvent.change(screen.getByRole('textbox', { name: '操作人' }), { target: { value: ' 张三 ' } });
    expect(fetcher).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole('button', { name: /查\s*询/ }));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    expect(String(fetcher.mock.calls[1][0])).toContain('actor=%E5%BC%A0%E4%B8%89');
    fireEvent.click(screen.getByRole('button', { name: '导出已加载日志' }));
    const blob = vi.mocked(downloadBlob).mock.calls[0][0];
    const text = await new Promise<string>((resolve) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result)); reader.readAsText(blob); });
    expect(text).toContain('原加载用户'); expect(text).not.toContain('查询结果用户');
    expect(app.container.querySelector('img')).toBeNull();
  });
});
