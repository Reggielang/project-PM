import { describe, expect, it } from 'vitest';
import { inspectImport, mergeImported, parseCSV, csvForDataset, normalizeIssue } from './imports';
import { snapshot } from '../test/fixtures';

describe('标准底单导入导出', () => {
  it('CSV保留引号、逗号、换行，跳过空行且支持BOM', () => {
    expect(parseCSV('\uFEFF项目,描述\r\nP1,"首行,\n""引号"""\r\n,,\r\n')).toEqual([
      ['项目', '描述'], ['P1', '首行,\n"引号"'],
    ]);
  });
  it('按底单字段规则解析百分数与枚举，保留历史自由文本', () => {
    const fixture = structuredClone(snapshot);
    fixture.context.fieldRules = { 'issues.prio': { kind: 'enum', values: ['高', '中', '低'] }, prog: { kind: 'num' } };
    const result = inspectImport('issues', '项目代码,问题类别,问题处理优先级,问题描述,完成进度%\nP1,IT,高,历史原文,90%', fixture);
    expect(result.incoming).toEqual([{ code: 'P1', cat: 'IT', prio: '高', desc: '历史原文', prog: 90 }]);
    expect(result.missing).toContain('责任人');
  });
  it('数值无法解析时列明警告，不拿空值覆盖原有数据', () => {
    const fixture = structuredClone(snapshot); fixture.context.fieldRules.amt = { kind: 'num' };
    const result = inspectImport('monthly', '项目代码,月份(YYYY-MM),本月投入(万元)\nCR287,2026-09,不是数字', fixture);
    expect(result.warnings[0]).toContain('不是数字');
    expect(mergeImported('monthly', [{ code: 'CR287', ym: '2026-09', amt: 20 }], result.incoming).rows)
      .toEqual([{ code: 'CR287', ym: '2026-09', amt: 20 }]);
  });
  it('主键合并保留未提到的行和原字段，不修改输入对象', () => {
    const before = [{ code: 'P1', ym: '2026-09', amt: 20, note: '保留' }, { code: 'P2', ym: '2026-09', amt: 30 }];
    const result = mergeImported('monthly', before, [{ code: 'P1', ym: '2026-09', amt: 0, note: '' }, { code: 'P1', ym: '2026-10', amt: 5 }]);
    expect(result).toMatchObject({ updated: 1, added: 1 });
    expect(result.rows).toEqual([{ code: 'P1', ym: '2026-09', amt: 0, note: '保留' }, before[1], { code: 'P1', ym: '2026-10', amt: 5 }]);
    expect(before[0].amt).toBe(20);
  });
  it('稳定记录有ID时匹配，没有ID时逐条新增', () => {
    expect(mergeImported('it_projects', [{ id: 'a', projectName: '原项目' }], [
      { id: 'a', projectName: '' }, { projectName: '同名' }, { projectName: '同名' },
    ])).toEqual({ updated: 1, added: 2, rows: [{ id: 'a', projectName: '原项目' }, { projectName: '同名' }, { projectName: '同名' }] });
  });
  it('累计口径文件和更像其他底单的文件均拒绝', () => {
    expect(() => inspectImport('monthly', '项目代码,年度累计支出(万元),项目累计支出(万元)\nP1,100,200', snapshot)).toThrow('累计口径');
    expect(() => inspectImport('issues', '项目代码,月份(YYYY-MM),本月投入(万元)\nP1,2026-09,2', snapshot)).toThrow('月度累计支出底单');
    expect(() => inspectImport('issues', '不能识别\nP1', snapshot)).toThrow('表头不匹配');
  });
  it('二进制和编码错误分别提示，不猜测修复', () => {
    expect(() => inspectImport('issues', '\0'.repeat(40), snapshot)).toThrow('加密');
    expect(() => inspectImport('issues', '����\nP1', snapshot)).toThrow('UTF-8');
  });
  it('月度覆盖列出已有月份，导出只使用已保存行和标准列序', () => {
    const fixture = structuredClone(snapshot); fixture.data.monthly = [{ code: 'P1', ym: '2026-09', amt: 2 }];
    fixture.context.fieldRules.amt = { kind: 'num' };
    const result = inspectImport('monthly', '项目代码,月份(YYYY-MM),本月投入(万元)\nP1,2026-09,3', fixture);
    expect(result.overwrite).toEqual(['2026-09（库里 1 行，文件里 1 行）']);
    expect(csvForDataset('monthly', fixture.data.monthly as Record<string, unknown>[])).toBe('项目代码,月份(YYYY-MM),本月投入(万元)\nP1,2026-09,2');
  });
  it('问题月份归一，100%及已完成归为闭环，不由状态反推数值', () => {
    expect(normalizeIssue({ raiseYm: '26-Aug', targetYm: '2026年9月', prog: 100, status: '处理中' }))
      .toEqual({ raiseYm: '2026-08', targetYm: '2026-09', prog: 100, status: '已闭环' });
    expect(normalizeIssue({ prog: null, status: '已完成' })).toEqual({ prog: null, status: '已闭环' });
  });
});


it('年度目标导入检查拒绝缺少完成日期的完成状态', () => {
  const text = csvForDataset('goals', [{ code: 'P1', goal: '申报', status: '已完成', fin: '' }]);
  expect(() => inspectImport('goals', text, snapshot)).toThrow('第 2 行：选择已完成或滞后完成时，必须填写有效的实际完成日期。');
  const cancelled = csvForDataset('goals', [{ code: 'P1', goal: '申报', status: '已取消', fin: '' }]);
  expect(inspectImport('goals', cancelled, snapshot).incoming[0].status).toBe('已取消');
});

describe('带行版本的底单批量修改',()=>{
  function exportPeople(){
    const source=structuredClone(snapshot);
    source.context.bootstrap.allowedPages=['data'];
    source.context.allowedDatasets=['people'];
    source.context.writableDatasets=['people'];
    source.context.editableFields.people=['name'];
    source.context.rowKeys.people=['#0','#1'];
    source.context.rowVersions.people=[3,4];
    const rows=[{no:'001',name:'张一',dept:'一室'},{no:'002',name:'张二',dept:'二室'}];
    source.data.people=rows;
    const csv=csvForDataset('people',rows.slice(1),source).replace('张二','新姓名');
    return {source,csv};
  }
  it('筛选导出后依然只更新匹配行，保留空白',()=>{
    const {csv,source}=exportPeople();
    expect(inspectImport('people',csv.replace('二室',''),source).changes)
      .toEqual([{dataset:'people',rowKey:'#1',version:4,patch:{name:'新姓名'}}]);
  });
  it('拒绝重复、陈旧、未知行和受限字段，撤权后不再受理',()=>{
    const {csv,source}=exportPeople();
    const inspect=(text:string)=>()=>inspectImport('people',text,source);
    expect(inspect(csv+'\n'+csv.split('\n')[1])).toThrow('行标识重复');
    expect(inspect(csv.replace('people|#1','people|#2'))).toThrow('可见记录');
    expect(inspect(csv.replace('二室','其他'))).toThrow('不可修改');
    source.context.rowVersions.people[1]++;
    expect(inspect(csv)).toThrow('版本已变化');
    source.context.writableDatasets=[];
    expect(inspect(csv)).toThrow('不允许批量更新');
  });
});
