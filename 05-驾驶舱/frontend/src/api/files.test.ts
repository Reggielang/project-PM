import { describe, expect, it, vi } from 'vitest';
import { archiveDataset, exportDate } from './files';

describe('标准底单文件', () => {
  it('文件日期使用北京时间，财务月份不参与文件名', () => {
    expect(exportDate(new Date('2026-12-31T16:00:00Z'))).toBe('2027-01-01');
  });
  it('先以标准中文列序留档，再返回真正xlsx下载地址', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"fileId":17}'));
    expect(await archiveDataset('monthly', [{ code: 'P2', ym: '2026-08', amt: 0 }, { code: 'P1', ym: '2026-09', amt: 10 }], new Date('2026-11-06T08:00:00Z')))
      .toEqual({ url: '/api/files/17?fmt=xlsx', filename: '底单_月度累计支出底单_2026-11-06.xlsx' });
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({ category: 'dataset', dataset: 'monthly',
      filename: '底单_月度累计支出底单_2026-11-06.csv', content: '项目代码,月份(YYYY-MM),本月投入(万元)\nP2,2026-08,0\nP1,2026-09,10' });
  });
  it('留档失败不返回可下载文件，不自动重试', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"留档失败"}', { status: 503 }));
    await expect(archiveDataset('monthly', [])).rejects.toThrow('留档失败');
    expect(fetcher).toHaveBeenCalledTimes(1);
  });
});
