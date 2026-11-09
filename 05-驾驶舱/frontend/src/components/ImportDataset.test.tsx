import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../app/BoardTheme';
import { snapshot } from '../test/fixtures';
import { ImportDataset } from './ImportDataset';

describe('导入预检与提交', { timeout: 15000 }, () => {
  function fixture() {
    const source = structuredClone(snapshot);
    source.context.allowedDatasets.push('monthly'); source.context.writableDatasets.push('monthly');
    source.context.datasetTokens.monthly = 'read-token'; source.context.fieldRules.amt = { kind: 'num' };
    source.context.importableDatasets = ['monthly', 'issues'];
    source.data.monthly = [{ code: 'P2', ym: '2026-08', amt: 5 }];
    return source;
  }
  it('预检不写，确认发送合并行集、读取指纹和原文，409保留输入', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"底单已被其他人修改"}', { status: 409 }));
    const refresh = vi.fn(), close = vi.fn();
    render(<BoardTheme><ImportDataset dataset="monthly" snapshot={fixture()} refresh={refresh} onClose={close} /></BoardTheme>);
    const csv = '项目代码,月份(YYYY-MM),本月投入(万元)\nP1,2026-09,10';
    const input = await screen.findByRole('textbox', { name: 'CSV内容' });
    fireEvent.change(input, { target: { value: csv } });
    fireEvent.click(screen.getByRole('button', { name: '预检导入' }));
    await screen.findByText(/文件 1 行/);
    expect(fetcher).not.toHaveBeenCalled();
    const confirm = screen.getByRole('button', { name: '确认导入' });
    fireEvent.click(confirm); fireEvent.click(confirm);
    await screen.findByText(/底单已被其他人修改/);
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(fetcher.mock.calls[0][0]).toBe('/api/datasets/monthly');
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({ baseToken: 'read-token',
      sourceText: csv, filename: '粘贴导入.csv', rows: [{ code: 'P2', ym: '2026-08', amt: 5 }, { code: 'P1', ym: '2026-09', amt: 10 }] });
    expect(input).toHaveValue(csv); expect(refresh).not.toHaveBeenCalled(); expect(close).not.toHaveBeenCalled();
  });
  it('确认缺列前不能提交，取消零请求', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch');
    const close = vi.fn();
    const source = fixture(); source.context.allowedDatasets.push('issues'); source.context.writableDatasets.push('issues');
    source.context.datasetTokens.issues = 'issue-token';
    render(<BoardTheme><ImportDataset dataset="issues" snapshot={source} refresh={vi.fn()} onClose={close} /></BoardTheme>);
    fireEvent.change(await screen.findByRole('textbox', { name: 'CSV内容' }), { target: { value: '项目代码,问题类别,问题描述\nP1,IT,合成问题' } });
    fireEvent.click(screen.getByRole('button', { name: '预检导入' }));
    await screen.findByText(/缺少列/);
    expect(screen.getByRole('button', { name: '确认导入' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: /取\s*消/ }));
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    expect(fetcher).not.toHaveBeenCalled();
  });
});
