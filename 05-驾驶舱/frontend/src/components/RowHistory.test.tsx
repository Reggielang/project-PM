import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../app/BoardTheme';
import { RowHistory } from './RowHistory';

describe('记录历史', { timeout: 15000 }, () => {
  it('分页读取原记录标识，历史原文按文本显示且没有恢复写入入口', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      items: [{ id: 8, actor: '原操作人', createdAt: '2026-11-06T09:00:00', before: { currentDone: '原文' },
        after: { currentDone: '<script>不可执行</script>' } }], page: 1, total: 51, pageSize: 50,
    })));
    render(<BoardTheme><RowHistory dataset="it_projects" rowKey="stable-id" onClose={vi.fn()} /></BoardTheme>);
    const entry = await screen.findByText(/原操作人/);
    fireEvent.click(entry);
    expect(screen.getByText('<script>不可执行</script>')).toBeInTheDocument();
    expect(document.querySelector('script')).toBeNull();
    fireEvent.click(await screen.findByRole('button', { name: '下一页' }));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    expect(fetcher.mock.calls[1][0]).toBe('/api/it-projects/stable-id/history?page=2');
    expect(fetcher.mock.calls.every(([, init]) => !init?.method)).toBe(true);
    expect(screen.queryByRole('button', { name: '恢复' })).not.toBeInTheDocument();
  });
});
