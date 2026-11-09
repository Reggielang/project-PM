import { describe, expect, it } from 'vitest';
import { bindRows, changeCell, collectChanges, type Drafts } from './records';

describe('底单稳定行身份与草稿', () => {
  it('在显示排序前绑定服务端主键和版本', () => {
    const result = bindRows([{ name: '乙', budget: 10 }, { name: '甲', budget: 20 }], ['P2', 'P1'], [8, 3]);
    const sorted = [...result.rows].sort((a, b) => String(a.value.name).localeCompare(String(b.value.name), 'zh-CN'));
    const drafts = changeCell({}, sorted[0], 'budget', 23);
    expect(collectChanges('projects', result, drafts)).toEqual([
      { dataset: 'projects', rowKey: 'P1', version: 3, patch: { budget: 23 } },
    ]);
    expect(result.rows[0].rowKey).toBe('P2');
  });
  it.each([
    [['P1'], [2, 3]], [['P1', 'P2'], [2]], [['P1', 'P1'], [2, 3]], [['P1', 'P2'], [2, 0]],
  ])('映射缺失、重复或版本无效时整表只读', (keys, versions) => {
    const result = bindRows([{ name: '甲' }, { name: '乙' }], keys as string[], versions as number[]);
    expect(result.editable).toBe(false);
    expect(() => collectChanges('projects', result, { P1: { name: '改值' } })).toThrow('不可编辑');
  });
  it('一行多格合成一个patch，隐藏行仍提交，改回原值撤销草稿', () => {
    const result = bindRows([{ name: '甲', amount: 0 }, { name: '乙', amount: null }], ['P1', 'P2'], [2, 4]);
    let drafts: Drafts = changeCell({}, result.rows[0], 'name', '新甲');
    drafts = changeCell(drafts, result.rows[0], 'amount', 5);
    drafts = changeCell(drafts, result.rows[1], 'amount', 0);
    expect(collectChanges('projects', result, drafts)).toHaveLength(2);
    drafts = changeCell(drafts, result.rows[0], 'name', '甲');
    expect(drafts.P1).toEqual({ amount: 5 });
    drafts = changeCell(drafts, result.rows[0], 'amount', 0);
    expect(drafts.P1).toBeUndefined();
    expect(drafts.P2).toEqual({ amount: 0 });
  });
  it('只读行不能通过缺少版本的写入猜测身份', () => {
    const result = bindRows([{ name: '甲' }], [], []);
    expect(() => changeCell({}, result.rows[0], 'name', '乙')).toThrow('行身份');
  });
});
