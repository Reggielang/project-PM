import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../app/BoardTheme';
import { snapshot } from '../test/fixtures';
import { DeleteRow } from './DeleteRow';

describe('删除确认', { timeout: 15000 }, () => {
  it('项目先读取具体影响，取消不发送DELETE', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
      delete: { goals: 3 }, km: { sample: 2 }, keep: { monthly: 8 },
    })));
    const close = vi.fn();
    render(<BoardTheme><DeleteRow dataset="projects" snapshot={snapshot}
      row={{ rowKey: 'P/1', version: 4, value: { code: 'P/1', name: '合成项目' } }} refresh={vi.fn()} onClose={close} /></BoardTheme>);
    await screen.findByText(/年度目标明细底单 3 条/);
    await waitFor(() => expect(screen.getByText(/关键指标台账 2 条/)).toBeVisible());
    expect(screen.getByText(/月度累计支出底单 8 条/)).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: /取\s*消/ }));
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(fetcher.mock.calls[0][0]).toBe('/api/projects/impact?code=P%2F1');
  });
  it('普通行使用原版本，确认重复点击只删除一次，409保留确认内容', async () => {
    const fixture = structuredClone(snapshot);
    fixture.context.writableDatasets.push('it_projects'); fixture.context.deletableDatasets.push('it_projects');
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"行已修改"}', { status: 409 }));
    const refresh = vi.fn();
    render(<BoardTheme><DeleteRow dataset="it_projects" snapshot={fixture}
      row={{ rowKey: 'stable-id', version: 7, value: { projectName: '目标IT项目' } }} refresh={refresh} onClose={vi.fn()} /></BoardTheme>);
    await waitFor(() => expect(screen.getByText('目标IT项目')).toBeVisible());
    const confirm = screen.getByRole('button', { name: '确认删除' });
    fireEvent.click(confirm);
    fireEvent.click(confirm);
    await screen.findByText('行已修改');
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(fetcher.mock.calls[0][0]).toBe('/api/rows/it_projects/stable-id?version=7');
    expect(refresh).not.toHaveBeenCalled();
  });
});
