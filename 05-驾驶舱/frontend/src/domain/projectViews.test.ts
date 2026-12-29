import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { snapshot } from '../test/fixtures';
import { costModel, progressModel } from './projectViews';

beforeEach(() => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date('2026-10-01T04:00:00Z')); });
afterEach(() => vi.useRealTimers());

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

it('滞后清单保留逾期进行中并排除未到期残留逾期，跨里程碑任务作用于同项目全部未完成目标', () => {
  const source = structuredClone(snapshot);
  const goals = [
    { code: 'P1', inKpi: '是', goal: '目标甲', ms: 1, status: '滞后', planLast: '2026-09-30', ontime: '逾期' },
    { code: 'P1', inKpi: '是', goal: '目标乙', ms: 2, status: '滞后', planLast: '2026-09-30' },
    { code: 'P1', inKpi: '是', goal: '完成目标', fin: '2026-10-01', ontime: '逾期' },
    { code: 'P2', inKpi: '是', goal: '目标甲', planLast: '2026-09-30' },
    { code: 'P3', inKpi: '是', goal: '目标甲', status: '进行中', planLast: '2026-09-30' },
    { code: 'P4', inKpi: '是', goal: '目标甲', planLast: '2026-10-01', ontime: '逾期' },
  ];
  source.data.goals = goals; source.data.tasks = [{ code: 'P1', ms: 6, status: '进行中' }];
  const result = progressModel(source, {});
  expect(result.lag).toEqual(goals.slice(0, 5)); expect(result.fin).toEqual([goals[2]]);
  expect(result.lag[0]).toBe(goals[0]);
  expect(progressModel(source, { goal: ['目标甲'] }).lag).toEqual([goals[0], goals[3], goals[4]]);
});

it('取消保留于甘特源行，退出滞后及完成统计', () => {
  const source = structuredClone(snapshot);
  const goal = { code: 'P1', inKpi: '是', status: '已取消', fin: '2026-10-01', ontime: '逾期' };
  source.data.goals = [goal];
  expect(progressModel(source, {})).toMatchObject({ visibleGoals: [goal], goals: [], fin: [], lag: [] });
});


it('当前日期决定滞后集合，未来财务月不能使今天和未来目标提前逾期', () => {
  vi.setSystemTime(new Date('2026-11-23T04:00:00Z'));
  const source = structuredClone(snapshot);
  const goals = ['2026-10-31', '2026-11-23', '2026-11-24'].map((planLast) => ({ code: 'P1', inKpi: '是', status: '进行中', planLast }));
  source.data.goals = goals;
  for (const month of ['2026-09', '2026-12']) {
    source.context.defaultMonth = month;
    expect(progressModel(source, {}).lag).toEqual([goals[0]]);
  }
});

it('127 个年度目标、125 个纳入考核，取消项只退出有效分母',()=>{
  const source=structuredClone(snapshot);
  source.data.goals=Array.from({length:127},(_,i)=>({code:'P1',goal:'年度目标'+i,inKpi:i<125?'是':'否',
    planLast:i===0?'':i===1?'2027-01-02':'2026-01-02',status:i===3?'已取消':'进行中'}));
  const result=progressModel(source,{});
  expect([result.matching.length,result.visibleGoals.length,result.goals.length]).toEqual([127,125,124]);
});
