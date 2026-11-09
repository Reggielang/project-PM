import { describe, expect, it } from 'vitest';
import type { BusinessRow } from '../api/types';
import { calculateIt, itStages, stageOf } from './itOverview';

const row = (id: string, progressPct: unknown, dueText = '2026-10-22', extra: BusinessRow = {}): BusinessRow =>
  ({ id, projectName: id, progressPct, dueText, currentStage: '系统测试', requestDept: '研发', ...extra });

describe('IT总览原业务计算', () => {
  it('空进度不当0，平均只用有效样本', () => {
    expect(calculateIt([row('A', 100), row('B', 50), row('C', null)], '2026-10-23')).toMatchObject({
      total: 3, averageProgress: 75, validProgress: 2, statuses: { completed: 1, late: 1, missing: 1 },
    });
  });
  it('零进度过期只归滞后，当天到期不逾期', () => {
    expect(calculateIt([row('A', 0), row('B', 50, '2026-10-23')], '2026-10-23')).toMatchObject({
      statuses: { late: 1, running: 1, notStarted: 0 }, averageLate: 1,
    });
  });
  it('月份和非法日期不补造，空集平均为null', () => {
    expect(calculateIt([row('A', 20, '11月'), row('B', 0, '2026-02-30')], '2026-10-23')).toMatchObject({ dateMissing: 2, lateCount: 0 });
    expect(calculateIt([], '2026-10-23').averageProgress).toBeNull();
  });
  it('22种历史阶段确定归并，验收优先于上线，不改变原行', () => {
    const groups = [['需求沟通', '系统调研阶段', '方案确定', '需求调研和确认阶段'],
      ['系统实施阶段', '系统开发', '软件系统开发', '供应商进场，项目实施', '进场施工'],
      ['OQ性能确认', '系统验证', '系统测试', '外部结算模块数据验证'], ['测试运行', '上线运行'],
      ['系统验收', '验收完成', '项目验收', '完成验收', '验收阶段', '已上线待验收', '系统验收（应领导及业务部门要求需增加开发完成二维码功能再验收）']];
    groups.forEach((values, i) => values.forEach((value) => expect(stageOf(value)).toBe(itStages[i])));
    expect(stageOf('未知文字')).toBe('阶段待确认');
    const input = [row('A', 40)], before = structuredClone(input); calculateIt(input, '2026-10-23'); expect(input).toEqual(before);
  });
  it('部门组合不拆分，按滞后数、总数和名称排序，图表合计一致', () => {
    const model = calculateIt([row('A', 100, '2026-10-20', { requestDept: ' 甲 ' }),
      row('B', 20, '2026-10-20', { requestDept: '生产/质量' }), row('C', null, '待定', { requestDept: '' })], '2026-10-23');
    expect(model.departments[0].name).toBe('生产/质量');
    expect(model.departments.reduce((sum, item) => sum + item.total, 0)).toBe(model.total);
    expect(model.stages.reduce((sum, item) => sum + item.count, 0)).toBe(model.total);
  });
  it('原因只辅助滞后判断，多命中不重复计数，普通任务文字不编原因', () => {
    const model = calculateIt([row('A', 20, '2026-10-20', { currentDone: '需求变更', remarks: '等待供应商' }),
      row('B', 30, '2026-10-20', { nextPlan: '下月继续开发' }), row('C', 100, '2026-10-20', { remarks: '接口问题' })], '2026-10-23');
    expect(model.rows.find((item) => item.id === 'A')?.reason).toMatchObject({ category: '需求与方案', matches: [{ word: '需求变更' }, { word: '等待供应商' }] });
    expect(model.rows.find((item) => item.id === 'B')?.reason?.category).toBe('未填写原因');
    expect(model.rows.find((item) => item.id === 'C')?.reason).toBeNull();
    expect(model.reasons.reduce((sum, item) => sum + item.count, 0)).toBe(model.lateCount);
  });
  it('7天风险边界含当天和第7天，不包含第8天', () => {
    const model = calculateIt([row('today', 20, '2026-10-23', { priority: '高' }), row('seven', 20, '2026-10-30', { priority: '高' }),
      row('eight', 20, '2026-10-31', { priority: '高' })], '2026-10-23');
    expect(model.rows.map((item) => item.riskLevel)).toEqual([3, 0, 0]);
  });
  it('暂停和终止排除于主统计、原因、风险，仍按独立集合保留原文', () => {
    const model = calculateIt([row('N', 65, '2026-10-02', { priority: '高', currentDone: '等待供应商' }),
      row('P', 65, '2026-10-02', { projectStatus: '项目暂停', currentDone: '等待供应商' }),
      row('T', null, '待定', { projectStatus: '项目终止', requestDept: '', currentStage: '' })], '2026-10-26');
    expect(model).toMatchObject({ scopedTotal: 3, total: 1, lateCount: 1, dateMissing: 0, averageLate: 24, maxLate: 24 });
    expect(model.risks.map((item) => item.id)).toEqual(['N']);
    [...model.paused, ...model.terminated].forEach((item) => expect(item).toMatchObject({ isLate: false, reason: null, risks: [] }));
  });
  it('区域匹配去空白后的完整值，同名记录按稳定标识独立保留', () => {
    const input = [row('C', 100, '2026-10-02', { site: ' 成都 ', projectName: '同名' }),
      row('C2', 20, '2026-10-02', { site: '成都研发中心', projectName: '同名' }), row('N', 40, '2026-10-02', { site: '内江' })];
    expect(calculateIt(input, '2026-10-26', '成都').allRows.map((item) => item.id)).toEqual(['C']);
    expect(calculateIt(input, '2026-10-26').allRows).toHaveLength(3);
  });
  it('恢复正常后仍按原日期判断，不推迟计划、不替换汇报月份', () => {
    const input = row('P', 65, '2026-10-02', { projectStatus: '项目暂停', reportYm: '2026-09', currentDone: '保留完成' });
    const model = calculateIt([{ ...input, projectStatus: '正常' }], '2026-10-26');
    expect(model.rows[0]).toMatchObject({ isLate: true, lateDays: 24, row: { dueText: '2026-10-02', reportYm: '2026-09', currentDone: '保留完成' } });
    expect(input.projectStatus).toBe('项目暂停');
  });
  it('所有无效进度归缺失，0和100有效，缺失日期不造滞后', () => {
    const input = [null, undefined, true, '50', Infinity, NaN, -1, 101].map((value, i) => row(`bad${i}`, value, '待定'));
    input.push(row('zero', 0, '2026-10-26'), row('done', 100, '2026-01-01'));
    expect(calculateIt(input, '2026-10-26')).toMatchObject({ total: 10, statuses: { missing: 8, notStarted: 1, completed: 1 },
      validProgress: 2, averageProgress: 50, lateCount: 0, dateMissing: 8 });
  });
});
