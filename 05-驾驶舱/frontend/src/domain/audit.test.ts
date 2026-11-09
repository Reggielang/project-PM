import { describe, expect, it, vi } from 'vitest';
import { changesAudit, writeAudit } from './audit';
import { snapshot } from '../test/fixtures';

describe('业务操作日志', () => {
  it('按原值记录每个字段，保留单位并限制展示长度', () => {
    const entries = changesAudit(snapshot.context.bootstrap, 'data', [{ dataset: 'projects', rowKey: 'P1', version: 4,
      patch: { yrB: 0, tech: ['甲', '乙'], name: '长'.repeat(41) } }], { projects: { P1: { yrB: 100, tech: [] } } },
    new Date('2026-11-06T08:00:00Z'));
    expect(entries).toHaveLength(1);
    expect(entries[0]).toMatchObject({ t: '2026/11/06 16:00:00', who: '合成用户', pg: '数据中心', act: '底单网格编辑' });
    expect(entries[0].det).toContain('年度预算(万元) 100 → 0；工艺人员 空 → 甲、乙');
    expect(entries[0].det).toContain('长'.repeat(40) + '…');
  });
  it('超过200条分批追加，失败明确提示但不重试', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(new Response('{}'))
      .mockResolvedValueOnce(new Response('{"detail":"日志不可用"}', { status: 503 }));
    const warning = await writeAudit(Array.from({ length: 201 }, () => ({ act: '保存' })));
    expect(fetcher).toHaveBeenCalledTimes(2);
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body)).entries).toHaveLength(200);
    expect(warning).toContain('数据操作已成功，但操作日志未完整写入');
  });
});
