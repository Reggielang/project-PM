import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { snapshot } from '../../test/fixtures';
import { AnalysisPanel } from './AnalysisPanel';

describe('AI只读缓存和显式分析', () => {
  it('首屏和数据刷新只读缓存，按钮才调用模型，文本不当作HTML', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(JSON.stringify(
      url === '/api/ai/analyze' ? { content: '<img src=x onerror=alert(1)>\n**分析**', at: '2026-11-01T00:00:00Z' } : {})));
    const app = render(<BoardTheme><AnalysisPanel source={snapshot} page="overview" /></BoardTheme>);
    await screen.findByText(/以上是规则引擎/);
    expect(fetcher.mock.calls).toHaveLength(1);
    const next = structuredClone(snapshot); next.data.projects = [];
    app.rerender(<BoardTheme><AnalysisPanel source={next} page="overview" /></BoardTheme>);
    expect(fetcher.mock.calls).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: '重新分析' }));
    await waitFor(() => expect(fetcher.mock.calls.filter(([url]) => url === '/api/log')).toHaveLength(1));
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/ai/analyze')).toHaveLength(1);
    expect(screen.getByText(/<img src=x/)).toBeInTheDocument();
    expect(app.container.querySelector('img')).toBeNull();
    const body = JSON.parse(String(fetcher.mock.calls.find(([url]) => url === '/api/ai/analyze')?.[1]?.body));
    expect(body).toMatchObject({ page: 'overview', refresh: true, asOf: snapshot.context.defaultMonth });
    expect(body.prompt).toContain('可见项目 0 个');
  });
});
