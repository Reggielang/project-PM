import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { snapshot } from '../test/fixtures';
import { aiRule, analysisPrompt, analysisSource, chatContext, detailLines } from './ai';

beforeEach(() => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date('2026-10-01T04:00:00Z')); });
afterEach(() => vi.useRealTimers());

describe('AI输入与规则', () => {
  it('预算与完成率从当前分子分母计算，零值保留，不读历史比率', () => {
    const source = structuredClone(snapshot);
    source.data.projects = [{ code: 'P1', totB: 10, totS: 20, totR: 999, yrB: 40, yrS: 0, cr: 100 }];
    source.data.goals = [{ code: 'P1', fin: null }, { code: 'P1', fin: '2026-01-01' }];
    const detail = detailLines(source, 'projects').join('\n');
    expect(detail).toContain('1|2|50.0|10|20|200.0|40|0|0.0');
    expect(detail).not.toContain('999');
    expect(aiRule(source, 'cost')).toContain('1 个项目立项预算使用率超 100%');
  });
  it('页面筛选只裁剪服务器可见数据，关联底单不带出其他项目', () => {
    const source = structuredClone(snapshot);
    source.data.projects = [{ code: 'A', dept: '一室' }, { code: 'B', dept: '二室' }];
    source.data.tasks = [{ code: 'A' }, { code: 'B' }];
    const selected = analysisSource(source, 'cost', { dept: ['一室'] });
    expect(selected.data.tasks).toEqual([{ code: 'A' }]);
    expect(chatContext(selected, 'cost')).not.toContain('B|');
    expect(source.data.tasks).toHaveLength(2);
  });
  it('长上下文保留身份、主任、名册，按整行截断且不超过服务端长度', () => {
    const source = structuredClone(snapshot);
    source.data.depts = [{ dept: '测试室', director: '主任甲', inEff: true, n: 1 }];
    source.data.people = [{ name: '名册乙', dept: '测试室' }];
    source.data.projects = Array.from({ length: 4000 }, (_, i) => ({ code: `项目${i}`, name: '合成长名称'.repeat(25) }));
    const context = chatContext(source, 'overview');
    expect(context.length).toBeLessThanOrEqual(58000);
    expect(context.indexOf('主任甲')).toBeLessThan(context.indexOf('项目0'));
    expect(context.indexOf('名册乙')).toBeLessThan(context.indexOf('项目0'));
    expect(context).toContain('后续明细因长度限制未提供');
    const prompt = analysisPrompt(source, 'overview', '要点'.repeat(9000));
    expect(prompt.length).toBeLessThanOrEqual(8000);
    expect(prompt).toContain('【输出要求】');
  });
});

it('本地分析的滞后计数保留逾期进行中目标，仍包含滞后完成', () => {
  const source = structuredClone(snapshot);
  source.data.goals = [{ code: 'P1', inKpi: '是', planLast: '2026-09-30', ontime: '逾期' },
    { code: 'P1', inKpi: '是', fin: '2026-10-01', ontime: '逾期' }];
  source.data.tasks = [{ code: 'P1', status: '进行中' }];
  expect(aiRule(source, 'progress')).toContain('（2/2 项）');
  expect(aiRule(source, 'overview')).toContain('是本月必须处置的例外项');
});


it('进度分析按今天计算超过60天，财务分析仍保留财务月份', () => {
  vi.setSystemTime(new Date('2026-11-23T04:00:00Z'));
  const source = structuredClone(snapshot);
  source.context.defaultMonth = '2026-08';
  source.data.goals = [{ code: 'P1', inKpi: '是', planLast: '2026-09-23', status: '进行中' }];
  expect(aiRule(source, 'progress')).toContain('1 项滞后超 60 天');
  expect(aiRule(source, 'overview')).toContain('截至 2026-11-23');
  expect(chatContext(source, 'overview')).toContain('财务截止月 2026-08');
  expect(chatContext(source, 'overview')).toContain('逾期按北京时间 2026-11-23 判断');
});
