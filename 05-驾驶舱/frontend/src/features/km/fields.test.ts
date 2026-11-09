import { describe, expect, it } from 'vitest';
import { normalizeChain, rowValues, validDate } from './fields';
import type { KmModule } from './types';

export const module: KmModule = { key: 'ref', title: '参比制剂', icon: '', enabled: true, anchorField: 'gate', anchorLabel: '', summary: '',
  chain: ['申请', '获批'], chainGate: 1, chainGateField: 'gate', draft: false, statusField: '', doneStates: [], fields: [
    { key: 'name', label: '名称', kind: 'text', required: true, options: [], hint: '' },
    { key: 'amount', label: '数量', kind: 'num', required: false, options: [], hint: '' },
    { key: 'steps', label: '采购进度', kind: 'chain', required: false, options: [], hint: '' },
    { key: 'gate', label: '获批日期', kind: 'date', required: false, options: [], hint: '' },
    { key: 'status', label: '状态', kind: 'enum', required: false, options: ['待办', '已完成'], hint: '' },
  ] };

describe('专项字段与采购日期链', () => {
  it('日期不接受滚动到下月，月份必须真实有效', () => {
    expect(validDate('2026-02-29')).toBe(false); expect(validDate('2024-02-29')).toBe(true);
    expect(validDate('2026-13', true)).toBe(false); expect(validDate('2026-01', true)).toBe(true);
  });
  it('不从旧计数捏造日期，兼容历史日期对象和数组长度', () => {
    expect(normalizeChain(2, 2)).toEqual(['', '']);
    expect(normalizeChain([{ date: '2026-01-01' }, { d: '2026-01-02' }, '2026-01-03'], 2)).toEqual(['2026-01-01', '2026-01-02']);
  });
  it('数字零保留，派生锚点不能提交，无效值不静默改写', () => {
    expect(rowValues(module, { name: 'A', amount: 0, gate: '1900-01-01', steps: ['2026-01-01', ''] })).toEqual({ name: 'A', amount: '0', steps: ['2026-01-01', ''], status: '' });
    expect(() => rowValues(module, { name: 'A', amount: 'Infinity' })).toThrow('有限数字');
    expect(() => rowValues(module, { name: 'A', steps: ['2026-02-31'] })).toThrow('无效完成日期');
  });
  it('修改只发真实变化，历史状态不因改其他字段而覆盖或丢失', () => {
    expect(rowValues(module, { name: 'B', amount: 0, status: '历史状态', steps: [] }, { name: 'A', amount: '0', status: '历史状态', steps: [] })).toEqual({ name: 'B' });
    expect(() => rowValues(module, { name: 'B', status: '任意新状态' })).toThrow('标准选项');
  });
});
