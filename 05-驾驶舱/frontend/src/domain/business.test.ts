import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { achievements, goalLateDays, goalOverdue, goalStatus, monthlyData, normalizeSnapshot, portfolio, projectStats } from './business';
import { snapshot } from '../test/fixtures';

beforeEach(() => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date('2026-10-01T04:00:00Z')); });
afterEach(() => vi.useRealTimers());

function fixture() {
  const source = structuredClone(snapshot);
  source.data.projects = [{ code: 'P1', name: '主数据名称', big: '制剂', owner: '张三;李四、张三', pw: 100, totB: 100, totS: 0 }];
  source.data.goals = [
    { code: 'P1', goal: '申报', big: '制剂', inKpi: '是', planLast: '2026-09-30', fin: '2026-11-01', ontime: '逾期' },
    { code: 'P1', goal: '申报', big: '制剂', inKpi: '是', planLast: '2026-09-30', fin: '', ontime: '' },
    { code: 'P1', goal: '非KPI', inKpi: '否', planLast: '2026-11-30', fin: '2026-11-02' },
  ];
  source.data.achieve = [{ goal: '申报', big: '制剂', planN: 2, group: '年度' }];
  source.data.issues = [{ raiseYm: '26-Aug', prog: 100, status: '进行中' }];
  source.data.risks = [{ code: 'P1', level: '' }, { code: 'P1', level: '低' }];
  return source;
}

describe('当前业务计算基线', () => {
  it('只在展示快照归一多人和派生列，不改行顺序、版本或原始对象', () => {
    const source = fixture(); source.context.derivedFromProject = { goals: ['name', 'owner', 'sub'] };
    const result = normalizeSnapshot(source);
    expect((result.data.projects as Record<string, unknown>[])[0].owner).toBe('张三、李四');
    expect((result.data.goals as Record<string, unknown>[])[0]).toMatchObject({ name: '主数据名称', owner: '张三、李四' });
    expect((result.data.issues as Record<string, unknown>[])[0]).toMatchObject({ raiseYm: '2026-08', status: '已闭环' });
    expect(result.context).toBe(source.context);
    expect((source.data.projects as Record<string, unknown>[])[0].owner).toBe('张三;李四、张三');
  });
  it('实际完成不受财务截止月遮挡，项目完成度包括非KPI目标', () => {
    const source = fixture();
    expect(projectStats(source, 'P1')).toMatchObject({ total: 3, done: 2 });
    expect(projectStats(source, 'P1').cr).toBeCloseTo(200 / 3);
    expect(projectStats(source, 'P1').score).toBeCloseTo(200 / 3);
    const result = portfolio(source, '2026-10-01');
    expect(result).toMatchObject({ planN: 2, finN: 1, onN: 0, pw: 100 });
    expect(result.sc).toBeCloseTo(200 / 3);
    expect(result.overdue).toHaveLength(1);
  });
  it('计划日当天和未来不逾期，昨天逾期，无日期不补造', () => {
    expect(goalOverdue({ planLast: '2026-09-30' })).toBe(true);
    expect(goalOverdue({ planLast: '2026-10-01' })).toBe(false);
    expect(goalOverdue({ planLast: '2026-10-02' })).toBe(false);
    expect(goalOverdue({})).toBe(false);
  });
  it('年度达成按目标类型和大类分组，计划数取服务端', () => {
    expect(achievements(fixture())[0]).toMatchObject({ planN: 2, dataN: 2, finN: 1, onN: 0, lateN: 1, unfinN: 1, rate: 50, onRate: 0 });
  });
  it('月报跨年月份独立于财务截止月，并使用当前记录', () => {
    const source = fixture();
    const result = monthlyData(source, '2026-11');
    expect(result).toMatchObject({ mo: '2026-11', prev: '2026-10', next: '2026-12' });
    expect(result.finThis).toHaveLength(1); expect(result.carry).toHaveLength(1);
    expect(result.iss).toHaveLength(0); expect(result.rsk).toHaveLength(1);
    expect(monthlyData(source, '2027-01').prev).toBe('2026-12');
    expect(source.context.financeAsOf).toBe('2026-09');
  });
  it('缺少目标时完成度与分数为空，明确零预算不返回假使用率', () => {
    const source = fixture(); source.data.goals = [];
    expect(projectStats(source, 'P1')).toEqual({ total: 0, done: 0, cr: null, score: null });
  });
});

describe('年度目标达成情况', () => {
  it.each([
    ['目标自身进行中', { status: '进行中' }, [], '进行中 · 已逾期'],
    ['任务进行中', {}, [{ code: 'P1', ms: 6, status: '进行中' }], '进行中 · 已逾期'],
    ['残留逾期不覆盖进行中', { status: '进行中', ontime: '逾期' }, [], '进行中 · 已逾期'],
    ['完成日期优先', { fin: '2026-11-01', status: '进行中', ontime: '逾期' }, [{ code: 'P1', status: '进行中' }], '滞后完成'],
    ['按期完成优先', { fin: '2026-09-01', status: '进行中' }, [{ code: 'P1', status: '进行中' }], '按期'],
    ['任务已完成', {}, [{ code: 'P1', status: '进行中', fin: '2026-09-01' }], '滞后'],
    ['任务不是进行中', {}, [{ code: 'P1', status: '已完成' }], '滞后'],
    ['其他项目及空代码不关联', {}, [{ code: 'P10', status: '进行中' }, { code: '', status: '进行中' }], '滞后'],
    ['空目标代码不互相关联', { code: '' }, [{ code: '', status: '进行中' }], '滞后'],
    ['没有任务', {}, [], '滞后'],
    ['无计划日期', { planLast: '' }, [], '进行中'],
    ['最早计划回退', { planLast: '', planFirst: '2026-09-30' }, [], '滞后'],
    ['次月计划尚未到期', { planLast: '2026-10-01', ontime: '逾期' }, [], '进行中'],
  ])('%s', (_label, patch, tasks, expected) => {
    const source = fixture(); source.data.tasks = tasks;
    source.data.nodes = [{ code: 'P1', status: '进行中' }];
    const goal = { code: 'P1', ms: 1, fin: '', planLast: '2026-09-30', status: '滞后', ...patch };
    const before = structuredClone({ source, goal });
    expect(goalStatus(source, goal, '2026-10-01')).toBe(expected);
    expect({ source, goal }).toEqual(before);
  });
  it('最后一个进行中任务完成后恢复滞后，目标自身进行中仍优先', () => {
    const source = fixture(), goal = { code: 'P1', planLast: '2026-09-30', status: '滞后' };
    const tasks = [{ code: 'P1', status: '进行中', fin: '' }, { code: 'P1', status: '进行中', fin: '' }];
    source.data.tasks = tasks;
    tasks[0].fin = '2026-10-01'; expect(goalStatus(source, goal)).toBe('进行中 · 已逾期');
    tasks[1].fin = '2026-10-02'; expect(goalStatus(source, goal)).toBe('滞后');
    goal.status = '进行中'; expect(goalStatus(source, goal)).toBe('进行中 · 已逾期');
  });
  it('进行中保留逾期集合，完成数量、达成率与绩效保持原值', () => {
    const source = fixture(); source.data.tasks = [];
    const before = portfolio(source), score = projectStats(source, 'P1'), achieve = achievements(source);
    expect(before.overdue).toHaveLength(1);
    source.data.tasks = [{ code: 'P1', status: '进行中' }];
    expect(portfolio(source)).toEqual(before);
    expect(projectStats(source, 'P1')).toEqual(score); expect(achievements(source)).toEqual(achieve);
  });
});

it('取消覆盖残留完成日期，退出所有统计且可恢复；全部取消不计绩效满分', () => {
  const source = fixture();
  const goals = [
    { code: 'P1', goal: '申报', big: '制剂', inKpi: '是', status: '已取消', fin: '2026-11-01', ontime: '逾期', planLast: '2026-09-30' },
    { code: 'P1', goal: '申报', big: '制剂', inKpi: '是', status: '已取消', fin: '', planLast: '2026-09-30' },
  ];
  source.data.goals = goals;
  source.data.achieve = [{ goal: '申报', big: '制剂', planN: 0 }]; // 服务端已排除取消
  expect(goalStatus(source, goals[0])).toBe('已取消');
  expect(portfolio(source)).toMatchObject({ planN: 0, finN: 0, onN: 0, overdue: [], pw: 0, sc: 0 });
  expect(projectStats(source, 'P1')).toEqual({ total: 0, done: 0, cr: null, score: null });
  expect(achievements(source)[0]).toMatchObject({ dataN: 0, finN: 0, lateN: 0, rate: null });
  expect(monthlyData(source, '2026-11')).toMatchObject({ duePrev: [], finThis: [], carry: [] });
  expect(source.data.goals).toHaveLength(2);
  goals[0].status = '已完成';
  source.data.achieve = [{ goal: '申报', big: '制剂', planN: 1 }];
  expect(projectStats(source, 'P1')).toEqual({ total: 1, done: 1, cr: 100, score: 100 });
  expect(portfolio(source)).toMatchObject({ planN: 1, finN: 1, pw: 100, sc: 100 });
  expect(goalStatus(source, goals[0])).toBe('滞后完成');
});


describe('北京时间逾期与滞后互斥', () => {
  it.each(['2026-08', '2026-12'])('财务月 %s 不改变标签、逾期集合或天数', (financeMonth) => {
    vi.setSystemTime(new Date('2026-11-23T04:00:00Z'));
    const source = fixture(), goal = { code: 'P1', inKpi: '是', status: '滞后', planLast: '2026-10-31' };
    source.context.defaultMonth = financeMonth; source.context.financeAsOf = financeMonth;
    source.data.goals = [goal]; source.data.tasks = [];
    expect(goalStatus(source, goal)).toBe('滞后');
    expect(goalLateDays(goal)).toBe(23);
    expect(portfolio(source).overdue).toEqual([goal]);
    source.data.tasks = [{ code: 'P1', ms: 2, status: '进行中', fin: '' }];
    expect(goalStatus(source, { ...goal, ms: 4 })).toBe('进行中 · 已逾期');
    expect(portfolio(source).overdue).toEqual([goal]);
    expect(goalLateDays(goal)).toBe(23);
    source.data.tasks = []; goal.status = '进行中';
    expect(goalStatus(source, goal)).toBe('进行中 · 已逾期');
    expect(goalStatus(source, { ...goal, fin: '2026-11-01', ontime: '逾期' })).toBe('滞后完成');
    expect(goalLateDays({ ...goal, fin: '2026-11-01' })).toBe(1);
    expect(goalOverdue({ ...goal, fin: '2026-11-01' })).toBe(false);
    expect(goalStatus(source, { ...goal, status: '已取消' })).toBe('已取消');
    expect(goalOverdue({ ...goal, status: '已取消' })).toBe(false);
  });
  it.each([
    ['2026-11-23', '2026-11-23T15:59:59Z', '2026-11-23T16:00:00Z'],
    ['2026-11-30', '2026-11-30T15:59:59Z', '2026-11-30T16:00:00Z'],
    ['2026-12-31', '2026-12-31T15:59:59Z', '2026-12-31T16:00:00Z'],
  ])('计划日 %s 的北京时间次日才逾期', (planLast, before, after) => {
    const source = fixture(), goal = { code: 'P1', planLast, status: '进行中' };
    source.data.tasks = [];
    vi.setSystemTime(new Date(before));
    expect(goalStatus(source, goal)).toBe('进行中'); expect(goalOverdue(goal)).toBe(false);
    expect(goalLateDays(goal)).toBe(0);
    vi.setSystemTime(new Date(after));
    expect(goalStatus(source, goal)).toBe('进行中 · 已逾期'); expect(goalOverdue(goal)).toBe(true);
    expect(goalLateDays(goal)).toBe(1);
    expect(goalStatus(source, { ...goal, status: '滞后' })).toBe('滞后');
  });
  it('最早计划回退与缺日期共用逾期和天数判断', () => {
    const source = fixture(); source.data.tasks = [];
    expect(goalLateDays({ planFirst: '2026-09-30' })).toBe(1);
    expect(goalOverdue({ planLast: '', planFirst: '2026-09-30' })).toBe(true);
    expect(goalStatus(source, { status: '滞后' })).toBe('进行中');
    expect(goalLateDays({})).toBeNull();
  });
});


it('月报显式使用次月首日边界，包含报告月末当天', () => {
  const source = fixture(); source.data.tasks = [];
  const goal = { status: '进行中', planLast: '2026-10-31' };
  expect(goalStatus(source, goal, '2026-11-01')).toBe('进行中 · 已逾期');
  expect(goalStatus(source, { ...goal, planLast: '2026-11-01' }, '2026-11-01')).toBe('进行中');
});
