import { goalCompletionError } from './fields';
import { describe, expect, it } from 'vitest';
import { coerceValue, fieldOptions, fieldRule, issueDepartmentEdit, issueDepartments, sortedOptions, valueError } from './fields';
import { issueDirectory, snapshot } from '../test/fixtures';
import { datasets } from './datasets';

describe('原字段值域与多值格式', () => {
  it('问题类别按服务端可见类别收口，不把全局枚举当成授权', () => {
    const current = { ...snapshot, data: { ...snapshot.data, meta: { issueCats: ['IT'] } }, context: { ...snapshot.context,
      fieldRules: { 'issues.cat': { kind: 'enum', values: ['IT', '研发', '生产'] } } } };
    expect(fieldOptions(current, 'issues', 'cat', { cat: 'IT' })).toEqual(['IT']);
  });
  it('科室序号扩展到五至十室时仍排在药理室之前', () => {
    expect(sortedOptions(['药理室', '化学研究五室', '化学研究一室', '未分配'], true))
      .toEqual(['化学研究一室', '化学研究五室', '药理室', '未分配']);
  });
  it('底单字段规则优先于同名通用规则', () => {
    const rules = { prio: { kind: 'num' }, 'issues.prio': { kind: 'enum', values: ['高', '中', '低'] } };
    expect(fieldRule(rules, 'issues', 'prio').kind).toBe('enum');
    expect(valueError(fieldRule(rules, 'issues', 'prio'), '高')).toBe('');
    expect(valueError(fieldRule(rules, 'projects', 'prio'), '高')).toContain('数字');
  });
  it.each(['2026-13-45', '2026-02-29', '2026-04-31'])('拒绝不存在的日期 %s', (value) => {
    expect(valueError({ kind: 'date' }, value)).not.toBe('');
  });
  it('允许真实日期、闰日和清空，不把非法数字当清空', () => {
    expect(valueError({ kind: 'date' }, '2024-02-29')).toBe('');
    expect(valueError({ kind: 'date' }, '')).toBe('');
    expect(coerceValue({ kind: 'num' }, '')).toBeNull();
    expect(coerceValue({ kind: 'num' }, 'abc')).toBe('abc');
    expect(valueError({ kind: 'num' }, 'abc')).toContain('数字');
    expect(coerceValue({ kind: 'num' }, '0')).toBe(0);
    expect(valueError({ kind: 'int', min: 0, max: 100 }, 1.2)).toContain('整数');
    expect(valueError({ kind: 'num', min: 0 }, -1)).not.toBe('');
    expect(valueError({ kind: 'num', max: 100 }, 101)).not.toBe('');
  });
  it('数组人名按换行和原分隔符解析，长文本保留换行', () => {
    expect(coerceValue({ kind: 'list' }, '张三\n李四、王五')).toEqual(['张三', '李四', '王五']);
    expect(coerceValue({ kind: 'text' }, '第一行\n第二行')).toBe('第一行\n第二行');
    expect(coerceValue({ kind: 'enum', multi: true }, '制剂、\n原料药')).toBe('制剂、原料药');
  });
  it('人员选项为名册与存量值并集，保留名册外名字并按拼音排序', () => {
    const current = { ...snapshot, data: { ...snapshot.data,
      people: [{ name: '张三' }, { name: '李四' }], issues: [{ resp: '王五、张三' }] } };
    expect(fieldOptions(current, 'issues', 'resp', {})).toEqual(['李四', '王五', '张三']);
  });
  it('责任部门只从同步的钉钉部门生成，历史人名、岗位和当前行不能进入候选', () => {
    const current = { ...snapshot, context: { ...snapshot.context, issueDepartments: issueDirectory },
      data: { ...snapshot.data, depts: [{ dept: '化学研究一室' }], issues: [{ respDept: '历史人名、生产基地总经理' }] } };
    const choices = fieldOptions(current, 'issues', 'respDept', { respDept: '其他旧称' });
    expect(choices).toEqual(sortedOptions(issueDirectory.paths.map((parts) => parts.join('-')), true));
    expect(fieldOptions(current, 'issues', 'respDept', {})).toBe(choices);
    expect(fieldOptions({ ...current, context: snapshot.context }, 'issues', 'respDept', { respDept: '旧称' })).toEqual([]);
    expect(fieldOptions(current, 'projects', 'dept', {})).toEqual(['化学研究一室']);
    expect(fieldOptions(current, 'issues', 'resp', { resp: '张三、李四' })).toEqual(expect.arrayContaining(['张三', '李四']));
  });
  it('简称和唯一同名部门映射到完整路径，未匹配的原文不丢失', () => {
    expect(issueDepartments(' 国际注册 、质量部、国际注册部、、国内注册、质量部、国内注册部一组、旧称 ', issueDirectory))
      .toEqual(['汇宇制药-国际注册部', '汇宇制药-质量部', '汇宇制药-国内注册部', '汇宇制药-国内注册部一组', '旧称']);
  });
  it('恢复部门集合撤销草稿，其他实际改动保留选择顺序', () => {
    const raw = ' 国内注册、质量部、国内注册部 ';
    expect(issueDepartmentEdit(raw, '汇宇制药-质量部、汇宇制药-国内注册部', issueDirectory)).toBe(raw);
    expect(issueDepartmentEdit(raw, '汇宇制药-国际注册部、汇宇制药-质量部', issueDirectory)).toBe('汇宇制药-国际注册部、汇宇制药-质量部');
    expect(issueDepartmentEdit(raw, '')).toBe('');
    expect(issueDepartmentEdit(undefined, '')).toBeUndefined();
  });
  it('同一快照复用来源，逐行历史值与新快照人员仍即时更新', () => {
    const current = { ...snapshot, data: { ...snapshot.data, people: [{ name: '张三' }], projects: [] } };
    const first = fieldOptions(current, 'projects', 'owner', { owner: '张三' });
    expect(fieldOptions(current, 'projects', 'owner', { owner: '张三' })).toBe(first);
    expect(fieldOptions(current, 'projects', 'owner', { owner: '李四' })).toEqual(['李四', '张三']);
    const refreshed = { ...current, data: { ...current.data, people: [{ name: '王五' }] } };
    expect(fieldOptions(refreshed, 'projects', 'owner', { owner: '王五' })).toEqual(['王五']);
    expect(first).toEqual(['张三']);
  });
  it('年度目标按大类取登记值，存量值仍保留', () => {
    const current = { ...snapshot, data: { ...snapshot.data,
      achieve: [{ big: '制剂', goal: '制剂目标' }, { big: '原料药', goal: '原料药目标' }] } };
    expect(fieldOptions(current, 'goals', 'goal', { big: '制剂', goal: '旧目标' })).toEqual(['旧目标', '制剂目标']);
  });
  it('项目尚未登记子类时使用服务端元数据候选并保留当前原文', () => {
    const current = { ...snapshot, data: { ...snapshot.data, meta: { subtypes: { '制剂': ['复杂制剂'], '原料药': ['化学原料药'] } } } };
    expect(fieldOptions(current, 'goals', 'sub', { code: '不存在', sub: '旧子类' })).toEqual(['复杂制剂', '化学原料药', '旧子类']);
  });
  it('枚举保持服务端业务顺序，历史原文只补到当前行选项', () => {
    const values = ['需求与方案', '开发与实施', '测试与验证', '上线试运行', '验收'];
    const current = { ...snapshot, context: { ...snapshot.context,
      fieldRules: { 'it_projects.currentStage': { kind: 'enum', values } } } };
    expect(fieldOptions(current, 'it_projects', 'currentStage', { currentStage: ' 历史阶段 ' }))
      .toEqual([...values, ' 历史阶段 ']);
    expect(fieldOptions(current, 'it_projects', 'currentStage', { currentStage: '开发与实施' })).toEqual(values);
  });
  it('导出列序保持现行月度字段和独立IT标识', () => {
    expect(datasets.monthly.columns.map((c) => c.field)).toEqual(['code', 'ym', 'amt']);
    expect(datasets.monthly.columns[2].title).toBe('本月投入(万元)');
    expect(datasets.it_projects.columns.some((c) => c.field === 'id')).toBe(true);
    expect(datasets.cost).toBeUndefined();
    for (const dataset of Object.values(datasets)) {
      expect(new Set(dataset.columns.map((c) => c.title)).size).toBe(dataset.columns.length);
    }
  });
});

it.each(['已完成', '滞后完成'])('年度目标 %s 必须有有效实际完成日期', (status) => {
  expect(goalCompletionError('goals', { status })).toContain('实际完成日期');
  expect(goalCompletionError('goals', { status, fin: '2026-02-30' })).toContain('实际完成日期');
  expect(goalCompletionError('goals', { status, fin: '2026-11-20' })).toBe('');
  expect(goalCompletionError('goals', { status: '已取消' })).toBe('');
});
