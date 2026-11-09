import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../app/BoardTheme';
import { snapshot } from '../test/fixtures';
import { RowEditor } from './RowEditor';

const project = { rowKey: 'P1', version: 8, value: (snapshot.data.projects as Record<string, unknown>[])[0] };

describe('新建与项目编辑弹窗', { timeout: 15000 }, () => {
  it('年度目标实际完成日改变时，同批保存按期判定，避免沿用旧状态', async () => {
    const source = structuredClone(snapshot);
    source.context.writableDatasets.push('goals');
    source.context.editableFields.goals = ['fin', 'planLast', 'ontime'];
    source.context.fieldRules.fin = { kind: 'date' }; source.context.fieldRules.planLast = { kind: 'date' };
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(url === '/api/log' ? '{"saved":1}' : '{"ok":true}'));
    const close = vi.fn();
    render(<BoardTheme><RowEditor dataset="goals" snapshot={source} row={{ rowKey: 'G1', version: 6,
      value: { code: 'P1', goal: '申报', planLast: '2026-11-30', fin: '2026-12-01', ontime: '逾期' } }} refresh={vi.fn().mockResolvedValue(undefined)} onClose={close} /></BoardTheme>);
    fireEvent.change(await screen.findByRole('textbox', { name: '实际完成 G1' }), { target: { value: '2026-11-15' } });
    fireEvent.click(screen.getByRole('button', { name: /保\s*存/ }));
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({ changes: [{ dataset: 'goals', rowKey: 'G1', version: 6, patch: { fin: '2026-11-15', ontime: '按期' } }] });
  });
  it('新增项目使用专用payload接口，允许填写全新代码且不重复提交', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(url === '/api/log' ? '{"saved":1}' : '{"code":"P-NEW"}'));
    const refresh = vi.fn().mockResolvedValue(undefined);
    const close = vi.fn();
    render(<BoardTheme><RowEditor dataset="projects" snapshot={snapshot} refresh={refresh} onClose={close} /></BoardTheme>);
    fireEvent.change(await screen.findByRole('textbox', { name: '项目代码 新增' }), { target: { value: 'P-NEW' } });
    fireEvent.change(screen.getByRole('textbox', { name: '项目名称 新增' }), { target: { value: '新增项目' } });
    fireEvent.click(screen.getByRole('button', { name: /保\s*存/ }));
    fireEvent.click(screen.getByRole('button', { name: /保\s*存/ }));
    await waitFor(() => expect(close).toHaveBeenCalledTimes(1));
    expect(fetcher.mock.calls.filter(([url]) => url !== '/api/log')).toHaveLength(1);
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/log')).toHaveLength(1);
    expect(fetcher.mock.calls[0][0]).toBe('/api/projects');
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toMatchObject({ payload: { code: 'P-NEW', name: '新增项目' } });
    expect(refresh).toHaveBeenCalledTimes(1);
  });
  it('普通IT建行走原通用接口，按服务器必填字段提交，不带记录ID', async () => {
    const source = structuredClone(snapshot);
    source.context.writableDatasets.push('it_projects');
    source.context.createFields.it_projects = ['site', 'projectName', 'reportYm', 'projectStatus'];
    source.context.requiredFields.it_projects = ['site', 'projectName', 'reportYm'];
    source.context.fieldRules['it_projects.reportYm'] = { kind: 'month' };
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(url === '/api/log' ? '{"saved":1}' : '{"rowKey":"server-id"}'));
    const close = vi.fn();
    render(<BoardTheme><RowEditor dataset="it_projects" snapshot={source} refresh={vi.fn().mockResolvedValue(undefined)} onClose={close} /></BoardTheme>);
    fireEvent.change(await screen.findByRole('textbox', { name: '所属基地 新增' }), { target: { value: '成都' } });
    fireEvent.change(screen.getByRole('textbox', { name: '在建项目 新增' }), { target: { value: '合成新增IT项目' } });
    fireEvent.change(screen.getByRole('textbox', { name: '汇报月份 新增' }), { target: { value: '2026-11' } });
    fireEvent.click(screen.getByRole('button', { name: /保\s*存/ }));
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    const sent = fetcher.mock.calls.find(([url]) => url === '/api/rows');
    expect(JSON.parse(String(sent?.[1]?.body))).toEqual({ dataset: 'it_projects', payload: {
      site: '成都', projectName: '合成新增IT项目', reportYm: '2026-11', projectStatus: '正常',
    } });
  });
  it('后台快照和行版本更新不替换已打开弹窗的原版本或输入', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"版本冲突"}', { status: 409 }));
    const close = vi.fn(), refresh = vi.fn();
    const view = render(<BoardTheme><RowEditor dataset="projects" snapshot={snapshot} row={project} refresh={refresh} onClose={close} /></BoardTheme>);
    const budget = await screen.findByRole('textbox', { name: '年度预算(万元) P1' });
    fireEvent.change(budget, { target: { value: '200' } });
    const latest = structuredClone(snapshot); latest.context.rowVersions.projects = [99];
    view.rerender(<BoardTheme><RowEditor dataset="projects" snapshot={latest}
      row={{ ...project, version: 99, value: { ...project.value, yrB: 300 } }} refresh={refresh} onClose={close} /></BoardTheme>);
    expect(budget).toHaveValue('200');
    fireEvent.click(screen.getByRole('button', { name: /保\s*存/ }));
    await screen.findByText('版本冲突');
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({ changes: [{ dataset: 'projects', rowKey: 'P1', version: 8, patch: { yrB: 200 } }] });
  });
  it('项目编辑保留打开时版本，409不关闭、不刷新、不丢输入', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response('{"detail":"版本冲突"}', { status: 409 }));
    const refresh = vi.fn();
    const close = vi.fn();
    render(<BoardTheme><RowEditor dataset="projects" snapshot={snapshot} row={project} refresh={refresh} onClose={close} /></BoardTheme>);
    const budget = await screen.findByRole('textbox', { name: '年度预算(万元) P1' });
    fireEvent.change(budget, { target: { value: '200' } });
    fireEvent.click(screen.getByRole('button', { name: /保\s*存/ }));
    await screen.findByText('版本冲突');
    expect(budget).toHaveValue('200');
    expect(refresh).not.toHaveBeenCalled();
    expect(close).not.toHaveBeenCalled();
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({ changes: [
      { dataset: 'projects', rowKey: 'P1', version: 8, patch: { yrB: 200 } },
    ] });
  });
  it('取消不发送业务请求', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch');
    const close = vi.fn();
    render(<BoardTheme><RowEditor dataset="projects" snapshot={snapshot} refresh={vi.fn()} onClose={close} /></BoardTheme>);
    fireEvent.click(await screen.findByRole('button', { name: /取\s*消/ }));
    expect(close).toHaveBeenCalledTimes(1);
    expect(fetcher).not.toHaveBeenCalled();
  });
});
