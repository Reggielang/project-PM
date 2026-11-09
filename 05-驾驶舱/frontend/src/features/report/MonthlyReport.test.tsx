import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { snapshot } from '../../test/fixtures';
import { MonthlyReport } from './MonthlyReport';
import { downloadBlob } from '../../api/files';

vi.mock('../../api/files', async (original) => ({ ...await original<typeof import('../../api/files')>(), downloadBlob: vi.fn() }));

describe('月报预览与显式导出', { timeout: 15000 }, () => {
  it('打开只预览，导出先留档，月份和文件内容与当前预览一致', async () => {
    const source = structuredClone(snapshot); source.context.bootstrap.flags.exportMonthly = true;
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(url === '/api/files' ? '{"fileId":8}' : '{"saved":1}'));
    render(<BoardTheme><MonthlyReport snapshot={source} onClose={vi.fn()} /></BoardTheme>);
    const month = await screen.findByRole('textbox', { name: '报告月份' });
    const selected = String((month as HTMLInputElement).value);
    expect(fetcher).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: '导出 Word（.doc）' }));
    await waitFor(() => expect(downloadBlob).toHaveBeenCalledOnce());
    const archive = fetcher.mock.calls.find(([url]) => url === '/api/files');
    expect(JSON.parse(String(archive?.[1]?.body))).toMatchObject({ category: 'report', filename: `月度工作报告_${selected}.doc` });
    expect(JSON.parse(String(archive?.[1]?.body)).content).toContain(`研发项目月度工作报告（${selected}）`);
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/log')).toHaveLength(1);
  });
  it('导出权限缺失时不能下载或留档', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch');
    render(<BoardTheme><MonthlyReport snapshot={snapshot} onClose={vi.fn()} /></BoardTheme>);
    expect(await screen.findByRole('button', { name: '导出 Word（.doc）' })).toBeDisabled();
    expect(screen.getByRole('button', { name: '导出数据明细（.csv）' })).toBeDisabled();
    expect(fetcher).not.toHaveBeenCalled();
  });
});
