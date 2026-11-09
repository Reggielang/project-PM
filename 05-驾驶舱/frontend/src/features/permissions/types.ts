export interface PermissionsMeta { roles: string[]; permissions: string[]; pages: string[]; issueCategories: string[] }
export interface Role { role: string; memberCount: number; version: number; permissions: string[]; allowedPages: string[]; issueCategories: string[] | null; missingPolicy?: boolean }
export interface Grant { role: string; version: number; boardPersonName: string }
export interface Person { userId: string; displayName: string; inRoster: boolean; departments: string[]; grant: Grant | null }
export const views: Record<string, string> = { all: '查看全部项目', dept: '查看本科室项目', own: '查看本人项目' };
export const operationCodes = ['编辑/导出', '下达批示', '导出月度报告'];
export const scopeOf = (role: Role) => Object.keys(views).find((key) => role.permissions.includes(views[key])) ?? 'none';
export function rolePermissions(role: Role, scope: string, operations: string[]) {
  // 原策略可能含多条查看权限；未修改范围时保留，不能仅打开表单就隐式改窄。
  const selected = scope === scopeOf(role) ? role.permissions.filter((code) => Object.values(views).includes(code)) : views[scope] ? [views[scope]] : [];
  return [...selected, ...operations];
}
