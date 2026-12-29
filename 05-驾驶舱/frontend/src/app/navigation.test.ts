import { describe, expect, it } from 'vitest';
import { initialPath, menuItems, pageForPath } from './navigation';
import { centerMenu, labels } from '../features/center/menu';
import type { Bootstrap } from '../api/types';

const bootstrap = (pages: string[], admin = false): Bootstrap => ({
  userId: 'u1', displayName: '测试用户', role: '项目负责人', configuredRole: admin ? 'Admin' : 'IT部',
  scope: 'own', dept: null, person: '测试用户', directoryStatus: 'OK', permissions: [],
  allPermissions: [], allowedPages: pages, allPages: [], canManagePermissions: admin,
  flags: { viewAll: false, viewDept: false, viewOwn: true, edit: false, direct: false,
    exportMonthly: false, projectAdmin: false, viewLog: false }, issueAllProjects: false,
});

describe('服务端授权导航', () => {
  it('统筹独立八项，未授权时没有入口，不继承原菜单', () => {
    expect(centerMenu([])).toEqual([]);
    expect(centerMenu([...Object.keys(labels), 'it', 'log', 'engineering', 'risk']).map(i => i.key))
      .toEqual(['overview','progress','meetings','daily','construction','zeyu','launch','optimization']);
    expect(centerMenu(['daily','meetings']).map(i => i.key)).toEqual(['meetings','daily']);
  });
  it('IT双子页共用it授权，工程部为独立键', () => {
    const items = menuItems(bootstrap(['issues', 'it', 'engineering']));
    expect(items.map((i) => i.key)).toEqual(['issues', 'it', 'engineering']);
    expect(items.find((i) => i.key === 'it')?.children?.map((i) => i.key))
      .toEqual(['it/overview', 'it/engineering']);
    expect(pageForPath('/it/overview')).toBe('it');
    expect(pageForPath('/it/engineering')).toBe('it');
  });
  it('无业务页面的Admin仍有管理入口，展示角色不能冒充管理员', () => {
    expect(menuItems(bootstrap([], true)).map((i) => i.key)).toEqual(['permissions']);
    expect(menuItems({ ...bootstrap([]), role: 'Admin' })).toEqual([]);
    expect(initialPath(bootstrap([], true), {}, '')).toBe('/permissions');
  });
  it('恢复旧it状态时默认工程，保留明确选择的总览', () => {
    expect(initialPath(bootstrap(['it']), { page: 'it' }, '')).toBe('/it/engineering');
    expect(initialPath(bootstrap(['it']), { page: 'it', f: { itView: 'overview' } }, '')).toBe('/it/overview');
  });
  it('无权旧状态或hash回退获准页，不扩大授权', () => {
    const boot = bootstrap(['issues']);
    expect(initialPath(boot, { page: 'cost' }, '#/cost')).toBe('/issues');
    expect(initialPath(boot, { page: 'issues' }, '#/permissions')).toBe('/issues');
  });
  it('合法hash和详情路径可恢复，权限仍按业务页验证', () => {
    expect(initialPath(bootstrap(['data']), {}, '#/data/projects')).toBe('/data/projects');
    expect(initialPath(bootstrap(['it']), {}, '#/it/overview')).toBe('/it/overview');
  });
  it('非法子路径回退，不能把任意it/data路径当作已授权页面', () => {
    expect(initialPath(bootstrap(['it']), {}, '#/it/unknown')).toBe('/it/engineering');
    expect(initialPath(bootstrap(['data']), {}, '#/data/unknown')).toBe('/data');
    expect(initialPath(bootstrap(['issues']), {}, '#/issues/unknown')).toBe('/issues');
  });
});

it('预算及承接预测需要分别授权，保留原页面相对顺序',()=>{
  const pages=['overview','progress','cost','staff','issues','risk'];
  const keys=(grants:string[])=>menuItems(bootstrap(grants)).map(i=>i.key);
  expect(keys(pages)).toEqual(pages);
  expect(keys([...pages,'budget','capacity'])).toEqual(['overview','progress','budget','cost','staff','capacity','issues','risk']);
  expect(pageForPath('/budget')).toBe('budget');
  expect(pageForPath('/capacity')).toBe('capacity');
});
