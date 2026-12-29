import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { RoleEditor } from './RoleEditor';
import { rolePermissions } from './types';
import type { PermissionsMeta, Role } from './types';

const meta: PermissionsMeta = { roles: ['Admin', 'IT部', 'PMO'], permissions: [], pages: ['overview', 'issues', 'it', 'engineering'], issueCategories: ['IT', 'AI相关'] };
const role: Role = { role: 'IT部', version: 7, memberCount: 2, permissions: ['查看本人项目', '编辑/导出'], allowedPages: ['it', 'issues'], issueCategories: null };
describe('角色策略表单', { timeout: 15000 }, () => {
  it('打开零写入，不限类别提交null；版本固定，工程授权独立', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"role":{}}'));
    render(<BoardTheme><RoleEditor role={role} meta={meta} onDirty={vi.fn()} onSaved={vi.fn().mockResolvedValue(undefined)} /></BoardTheme>);
    expect(fetcher).not.toHaveBeenCalled();
    expect(screen.getByRole('checkbox', { name: '工程部' })).toBeDisabled();
    expect(screen.getByRole('checkbox', { name: 'IT项目（总览、工程）' })).toBeEnabled();
    fireEvent.click(screen.getByRole('button', { name: '保存角色权限' }));
    await waitFor(() => expect(fetcher).toHaveBeenCalledOnce());
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toMatchObject({ expectedVersion: 7, issueCategories: null, allowedPages: ['it', 'issues'] });
  });
  it('取消不限且空选提交空数组，冲突不重试、不恢复原勾选', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"角色版本冲突"}', { status: 409 }));
    render(<BoardTheme><RoleEditor role={role} meta={meta} onDirty={vi.fn()} onSaved={vi.fn()} /></BoardTheme>);
    fireEvent.click(screen.getByRole('checkbox', { name: /不限类别$/ }));
    fireEvent.click(screen.getByRole('button', { name: '保存角色权限' }));
    await screen.findByText('角色版本冲突');
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body)).issueCategories).toEqual([]);
    expect(screen.getByRole('checkbox', { name: /不限类别$/ })).not.toBeChecked();
    expect(fetcher).toHaveBeenCalledOnce();
  });
  it('范围未改时保留原来多条查看权限，显式改范围才替换', () => {
    const multi = { ...role, permissions: ['查看全部项目', '查看本人项目', '编辑/导出'] };
    expect(rolePermissions(multi, 'all', ['编辑/导出'])).toEqual(multi.permissions);
    expect(rolePermissions(multi, 'none', [])).toEqual([]);
  });
});

it.each([
  ['董事长', true, true, true, true],
  ['所长', false, false, true, true],
  ['PMO', false, false, false, false],
  ['项目管理', false, false, true, true],
  ['项目负责人', false, false, true, true],
] as const)('校验 %s 可授予的业务菜单', (name, itPage, engineering, budget, capacity) => {
  const metadata = { ...meta, pages: [...meta.pages, 'budget', 'capacity', 'staff', 'data'] };
  render(<BoardTheme><RoleEditor role={{ ...role, role: name }} meta={metadata}
    onDirty={vi.fn()} onSaved={vi.fn()} /></BoardTheme>);
  for (const [label, enabled] of Object.entries({ 'IT项目（总览、工程）': itPage, 工程部: engineering, 项目预算: budget, 承接预测: capacity })) {
    expect(screen.getByRole('checkbox', { name: label })).toHaveProperty('disabled', !enabled);
  }
  if (name === '项目管理') {
    expect(screen.getByRole('checkbox', { name: '人员效率' })).toBeDisabled();
    expect(screen.getByRole('checkbox', { name: '编辑/导出' })).toBeEnabled();
  }
  if (name === 'PMO') expect(screen.getByRole('checkbox', { name: '编辑/导出' })).toBeDisabled();
});
