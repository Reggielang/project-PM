import { describe, expect, it } from 'vitest';
import { staffEfficiency, staffRatio } from './staff';
import { snapshot } from '../test/fixtures';

describe('人员效率与人效比', () => {
  it('负责人筛选使用服务端对应行键和汇总，未知负责人为空', () => {
    const source = structuredClone(snapshot);
    source.data.staff_efficiency_projects = [{ sourceCode: 'P1', dept: '一室', stageCategory: '在研' },
      { sourceCode: 'P2', dept: '一室', stageCategory: '申报' }];
    source.context.rowKeys.staff_efficiency_projects = ['stable-one', 'stable-two'];
    source.context.rowVersions.staff_efficiency_projects = [4, 8];
    source.data.staff_efficiency_owner_views = [{ owner: '张三', rowKeys: ['stable-two'], summary: [{ dept: '一室', weightedProjects: 0, ratio: null }] }];
    expect(staffRatio(source, { owner: '张三', dept: '', stage: '' }).rows.map((row) => [row.rowKey, row.version])).toEqual([['stable-two', 8]]);
    expect(staffRatio(source, { owner: '张三', dept: '', stage: '' }).summary[0]).toMatchObject({ weightedProjects: 0, ratio: null });
    expect(staffRatio(source, { owner: '不存在', dept: '', stage: '' })).toMatchObject({ rows: [], summary: [] });
    expect(staffRatio(source, { owner: '张三', dept: '', stage: '在研' }).rows).toEqual([]);
  });
  it('多人负责人各计一份目标，科室和阶段多选保留既有口径', () => {
    const source = structuredClone(snapshot);
    source.data.projects = [{ code: 'P1', dept: '一室', stage: '在研', team: ['张三', '李四'] }, { code: 'P2', dept: '二室', stage: '申报', team: ['王五'] }];
    source.data.depts = [{ dept: '一室', inEff: true, n: 2 }, { dept: '二室', inEff: true, n: 1 }, { dept: '所级', inEff: false, n: 3 }];
    source.data.goals = [{ code: 'P1', dept: '一室', owner: '张三、李四', fin: '2026-11-01' }];
    source.data.people = [{ name: '张三', no: '1', dept: '一室' }];
    const model = staffEfficiency(source, ['一室'], ['在研']);
    expect(model.effN).toBe(2); expect(model.projects).toHaveLength(1);
    expect(model.people.map((person) => [person.name, person.goals, person.done])).toEqual([['张三', 1, 1], ['李四', 1, 1]]);
    expect(model.departments[0]).toMatchObject({ projN: 1, eff: .5, goals: 1, done: 1, gEff: .5, rate: 100 });
  });
});


it('取消目标退出个人与科室完成率，不删除项目或人员', () => {
  const source = structuredClone(snapshot);
  source.data.projects = [{ code: 'P1', dept: '一室', team: ['张三'], pw: 100 }];
  source.data.depts = [{ dept: '一室', inEff: true, n: 1 }];
  source.data.goals = [{ code: 'P1', dept: '一室', owner: '张三', fin: '2026-11-01' },
    { code: 'P1', dept: '一室', owner: '张三', fin: '2026-11-02', status: '已取消' },
    { code: 'P1', dept: '一室', owner: '张三', fin: '', status: '已取消' }];
  const result = staffEfficiency(source, [], []);
  expect(result.projects).toHaveLength(1);
  expect(result.people[0]).toMatchObject({ goals: 1, done: 1, rate: 100 });
  expect(result.departments[0]).toMatchObject({ goals: 1, done: 1, rate: 100, score: 100 });
});
