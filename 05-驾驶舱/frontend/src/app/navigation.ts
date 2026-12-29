import type { Bootstrap } from '../api/types';
import { datasets } from '../domain/datasets';

export const pageLabels: Record<string, string> = {
  overview: '项目总览', progress: '项目进度', budget: '项目预算', cost: '成本分析', staff: '人员效率', capacity: '承接预测',
  issues: '问题闭环', risk: '风险预警', it: 'IT项目', engineering: '工程部', km: '关键指标', data: '数据中心', log: '系统日志', permissions: '权限管理',
};
export interface NavigationItem { key: string; label: string; children?: NavigationItem[] }
export const multipleState = (value: unknown): string[] => Array.isArray(value) ? value.map(String) : value ? [String(value)] : [];
export function savedFilters(state: Record<string, unknown>): Record<string, unknown> {
  return state.f && typeof state.f === 'object' && !Array.isArray(state.f) ? state.f as Record<string, unknown> : {};
}

export function menuItems(bootstrap: Bootstrap): NavigationItem[] {
  const items = Object.keys(pageLabels).filter((key) => bootstrap.allowedPages.includes(key))
    .map((key) => key === 'it' ? { key, label: pageLabels[key], children: [
      { key: 'it/overview', label: 'IT项目总览' }, { key: 'it/engineering', label: 'IT工程' },
    ] } : { key, label: pageLabels[key] });
  if (bootstrap.canManagePermissions) items.push({ key: 'permissions', label: pageLabels.permissions });
  return items;
}

export function pageForPath(path: string): string {
  return path.replace(/^\//, '').split('/')[0];
}

export function canOpen(bootstrap: Bootstrap, path: string): boolean {
  const page = pageForPath(path);
  if (page === 'data') {
    if (path !== '/data' && !Object.keys(datasets).some((dataset) => path === `/data/${dataset}`)) return false;
  } else if (page === 'it') {
    if (!['/it', '/it/overview', '/it/engineering'].includes(path)) return false;
  } else if (path !== `/${page}`) return false;
  return page === 'permissions' ? bootstrap.canManagePermissions : bootstrap.allowedPages.includes(page);
}

export function initialPath(bootstrap: Bootstrap, state: Record<string, unknown>, hash: string): string {
  const requested = hash.replace(/^#/, '');
  if (requested.startsWith('/') && canOpen(bootstrap, requested)) return requested;
  const oldPage = typeof state.page === 'string' ? state.page : '';
  const oldPath = oldPage === 'it' ? `/it/${(state.f as Record<string, unknown> | undefined)?.itView === 'overview' ? 'overview' : 'engineering'}` : `/${oldPage}`;
  if (oldPage && canOpen(bootstrap, oldPath)) return oldPath;
  const first = bootstrap.allowedPages.find((key) => key in pageLabels);
  return first === 'it' ? '/it/engineering' : first ? `/${first}` : bootstrap.canManagePermissions ? '/permissions' : '';
}
