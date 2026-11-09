import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { snapshot } from '../../test/fixtures';
import { ChatDrawer } from './ChatDrawer';

describe('AI对话与未完成历史', { timeout: 20000 }, () => {
  it('打开零请求；缺少done保留部分回答，下次仅发送完整历史', async () => {
    let calls = 0;
    const payloads: { history: unknown[] }[] = [];
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (_url, init) => {
      payloads.push(JSON.parse(String(init?.body))); calls++;
      return new Response(`event: delta\ndata: {"text":"${calls === 1 ? '未完整片段' : '完整回答'}"}\n\n${calls === 1 ? '' : 'event: done\ndata: {"chars":4}\n\n'}`);
    });
    render(<BoardTheme><ChatDrawer source={snapshot} page="overview" open onClose={vi.fn()} /></BoardTheme>);
    expect(fetcher).not.toHaveBeenCalled();
    async function send(question: string) {
      fireEvent.change(screen.getByRole('textbox', { name: '向AI提问' }), { target: { value: question } });
      fireEvent.click(screen.getByRole('button', { name: /发\s*送/ }));
      await waitFor(() => expect(screen.getByRole('textbox', { name: '向AI提问' })).toBeEnabled());
    }
    await send('第一问');
    expect(screen.getByText('未完整片段')).toBeInTheDocument();
    expect(screen.getByText('未完成')).toBeInTheDocument();
    await send('第二问');
    expect(payloads[1].history).toEqual([]);
    await send('第三问');
    expect(payloads[2].history).toEqual([{ role: 'user', content: '第二问' }, { role: 'assistant', content: '完整回答' }]);
    for (let i = 4; i <= 9; i++) await send(`第${i}问`);
    expect(payloads.at(-1)?.history).toHaveLength(12);
  });
});
