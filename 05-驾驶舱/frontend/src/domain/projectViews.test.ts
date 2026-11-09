import { describe, expect, it } from 'vitest';
import { snapshot } from '../test/fixtures';
import { costModel, progressModel } from './projectViews';

describe('进度与成本口径', () => {
  it('进度大类子类和市场按项目主数据过滤，达成计划数保留服务端口径', () => {
    const source = structuredClone(snapshot);
    source.data.projects = [{ code: 'P1', big: '制剂', sub: '复杂制剂', mkt: '中国、美国', prioCat: '在研' }];
    source.data.goals = [{ code: 'P1', big: '原料药', goal: '申报', dept: '一室', inKpi: '是', fin: '2026-11-01' }];
    source.data.achieve = [{ goal: '申报', big: '原料药', planN: 4 }];
    const result = progressModel(source, { big: ['制剂'], sub: ['复杂制剂'], market: ['美国'] });
    expect(result.goals).toHaveLength(1); expect(result.fin).toHaveLength(1); expect(result.planN).toBe(4);
    expect(progressModel(source, { big: ['原料药'] }).goals).toHaveLength(0);
  });
  it('进度滞后含滞后完成，完成日不受财务月影响', () => {
    const source = structuredClone(snapshot);
    source.data.goals = [{ code: 'P1', inKpi: '是', fin: '2026-11-01', ontime: '逾期' },
      { code: 'P1', inKpi: '是', fin: '', planLast: '2026-09-30' },
      { code: 'P1', inKpi: '否', fin: '', planLast: '2026-09-01' }];
    const goals = source.data.goals as Record<string, unknown>[];
    expect(progressModel(source, {})).toMatchObject({ goals: goals.slice(0, 2), fin: [goals[0]], lag: goals.slice(0, 2) });
  });
  it('预算使用率现场计算，0支出保留，零和空预算不补造使用率', () => {
    const source = structuredClone(snapshot);
    source.data.projects = [{ code: 'zero-spend', totB: 100, totS: 0, totR: 99, yrB: 0, yrS: 10 },
      { code: 'zero-budget', totB: 0, totS: 20, totR: 200 }, { code: 'missing', totB: null, totS: 10 },
      { code: 'over', totB: 100, totS: 120, yrB: 50, yrS: 60 }];
    const result = costModel(source, {});
    expect(result.rows.map((row) => row.totR)).toEqual([0, null, null, 120]);
    expect(result.over.map((row) => row.code)).toEqual(['over']);
    expect(result.yOver.map((row) => row.code)).toEqual(['over']);
    expect(result).toMatchObject({ totB: 200, totS: 150 });
    expect((source.data.projects as Record<string, unknown>[])[0].totR).toBe(99);
  });
});
