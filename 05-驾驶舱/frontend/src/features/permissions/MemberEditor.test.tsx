import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { MemberEditor } from './MemberEditor';
import type { Person, PermissionsMeta } from './types';

const person: Person = { userId: 'u/1', displayName: '张三', departments: ['一室'], inRoster: true,
  grant: { version: 8, role: 'Admin', boardPersonName: '张三(2)' } };
const meta: PermissionsMeta = { roles: ['Admin', 'PMO'], permissions: [], pages: [], issueCategories: [] };
describe('成员授权表单', { timeout: 15000 }, () => {
  it('409保留匹配姓名和原版本，不自动重发', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"授权版本冲突"}', { status: 409 }));
    const close = vi.fn();
    render(<BoardTheme><MemberEditor person={person} selectedRole="PMO" meta={meta} onSaved={vi.fn()} onClose={close} /></BoardTheme>);
    fireEvent.change(screen.getByRole('textbox', { name: '看板匹配姓名' }), { target: { value: '张三(3)' } });
    fireEvent.click(screen.getByRole('button', { name: '保存成员' }));
    await screen.findByText('授权版本冲突');
    expect(fetcher.mock.calls[0][0]).toBe('/api/admin/permissions/u%2F1');
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({ expectedVersion: 8, role: 'Admin', boardPersonName: '张三(3)' });
    expect(screen.getByRole('textbox', { name: '看板匹配姓名' })).toHaveValue('张三(3)');
    expect(close).not.toHaveBeenCalled(); expect(fetcher).toHaveBeenCalledOnce();
  });
  it('未授权成员取消零写入，不能撤销不存在的授权', () => {
    const fetcher = vi.spyOn(globalThis, 'fetch'), close = vi.fn();
    render(<BoardTheme><MemberEditor person={{ ...person, grant: null }} selectedRole="PMO" meta={meta} onSaved={vi.fn()} onClose={close} /></BoardTheme>);
    expect(screen.getByRole('button', { name: '撤销授权' })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: /取\s*消/ }));
    expect(close).toHaveBeenCalledOnce(); expect(fetcher).not.toHaveBeenCalled();
  });
});
