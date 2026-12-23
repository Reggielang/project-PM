import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../app/BoardTheme';
import { issueDirectory, snapshot } from '../test/fixtures';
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
  it('新增问题按简称搜索、取消一次移除整组，按选择顺序提交全称', async () => {
    const source = structuredClone(snapshot);
    source.context.writableDatasets.push('issues');
    source.context.createFields.issues = ['respDept'];
    source.context.issueDepartments = issueDirectory;
    source.data.issues = [{ respDept: '国际注册、国际注册部、国际注册部一组、国内注册' }];
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('{"rowKey":"I1"}'));
    const close = vi.fn();
    render(<BoardTheme><RowEditor dataset="issues" snapshot={source} refresh={vi.fn()} onClose={close}
      defaults={{ respDept: '质量部、国际注册、国际注册部、项目管理部' }} /></BoardTheme>);
    const input = await screen.findByRole('combobox', { name: '责任部门 新增' });
    fireEvent.mouseDown(input);
    fireEvent.change(input, { target: { value: '国际注册' } });
    const option = (name: string) => screen.findByText(name, { selector: '.ant-select-tree-title' });
    expect(await option('国际注册部一组')).toBeInTheDocument();
    fireEvent.click(await option('国际注册部'));
    fireEvent.change(input, { target: { value: '' } });
    fireEvent.click(await option('国内注册部'));
    fireEvent.click(screen.getByRole('button', { name: /新\s*增/ }));
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    const sent = fetcher.mock.calls.find(([url]) => url === '/api/rows');
    expect(JSON.parse(String(sent?.[1]?.body))).toEqual({ dataset: 'issues', payload: { respDept: '汇宇制药-质量部、汇宇制药-项目管理部、汇宇制药-国内注册部' } });
  });
  it('旧问题恢复同一部门集合后只提交进度', async () => {
    const source = structuredClone(snapshot);
    source.context.writableDatasets.push('issues');
    source.context.editableFields.issues = ['respDept', 'prog'];
    source.context.issueDepartments = issueDirectory;
    source.context.fieldRules.prog = { kind: 'num' };
    const row = { rowKey: 'I1', version: 5, value: { respDept: ' 国内注册、质量部、国内注册部 ', prog: 20 } };
    source.data.issues = [row.value];
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('{"ok":true}'));
    const close = vi.fn();
    render(<BoardTheme><RowEditor dataset="issues" row={row} snapshot={source} refresh={vi.fn()} onClose={close} /></BoardTheme>);
    fireEvent.mouseDown(await screen.findByRole('combobox', { name: '责任部门 I1' }));
    const option = await screen.findByText('国内注册部', { selector: '.ant-select-tree-title' });
    fireEvent.click(option);
    fireEvent.click(option);
    fireEvent.change(screen.getByRole('textbox', { name: '进度 I1' }), { target: { value: '55' } });
    fireEvent.click(screen.getByRole('button', { name: /保\s*存/ }));
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    expect(JSON.parse(String(fetcher.mock.calls[0][1]?.body))).toEqual({
      changes: [{ dataset: 'issues', rowKey: 'I1', version: 5, patch: { prog: 55 } }],
    });
  });
  it('新增项目使用专用payload接口，允许填写全新代码且不重复提交', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(url === '/api/log' ? '{"saved":1}' : '{"code":"P-NEW"}'));
    const refresh = vi.fn().mockResolvedValue(undefined);
    const close = vi.fn();
    render(<BoardTheme><RowEditor dataset="projects" snapshot={snapshot} refresh={refresh} onClose={close} /></BoardTheme>);
    fireEvent.change(await screen.findByRole('textbox', { name: '项目代码 新增' }), { target: { value: 'P-NEW' } });
    fireEvent.change(screen.getByRole('textbox', { name: '项目名称 新增' }), { target: { value: '新增项目' } });
    fireEvent.click(screen.getByRole('button', { name: /新\s*增/ }));
    fireEvent.click(screen.getByRole('button', { name: /新\s*增/ }));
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
    fireEvent.click(screen.getByRole('button', { name: /新\s*增/ }));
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
    fireEvent.click(await screen.findByRole('button', { name: /关\s*闭/ }));
    expect(close).toHaveBeenCalledTimes(1);
    expect(fetcher).not.toHaveBeenCalled();
  });
  it('业务问题删除入口先确认，取消零写入，确认仅按原行版本删除一次', async () => {
    const source = structuredClone(snapshot);
    source.context.writableDatasets.push('issues'); source.context.deletableDatasets.push('issues');
    source.context.editableFields.issues = ['prog', 'status', 'targetYm', 'prio', 'inPerf', 'detail'];
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(url === '/api/log' ? '{"saved":1}' : '{"ok":true}'));
    const close = vi.fn();
    render(<BoardTheme><RowEditor business dataset="issues" snapshot={source} row={{ rowKey:'I1',version:4,value:{code:'P1',cat:'IT',desc:'合成问题',prog:20} }} refresh={vi.fn().mockResolvedValue(undefined)} onClose={close} /></BoardTheme>);
    fireEvent.click(screen.getByRole('button', { name:'删除这条问题' }));
    fireEvent.click(await screen.findByRole('button', { name:/取\s*消/ }));
    expect(fetcher).not.toHaveBeenCalled(); expect(close).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name:'删除这条问题' }));
    const confirm = await screen.findByRole('button', { name:'确认删除' });
    fireEvent.click(confirm); fireEvent.click(confirm);
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    expect(fetcher.mock.calls.filter(([,init]) => init?.method === 'DELETE')).toHaveLength(1);
    expect(fetcher.mock.calls[0][0]).toBe('/api/rows/issues/I1?version=4');
  });

  it('人效分母标记按原位置展示，服务端派生字段不进入保存请求', async () => {
    const source = structuredClone(snapshot);
    source.context.writableDatasets.push('depts');source.context.editableFields.depts=['director','n'];
    source.context.fieldRules.n={kind:'int',min:0,max:100000};
    const fetcher = vi.spyOn(globalThis,'fetch').mockImplementation(async (url) => new Response(url==='/api/log' ? '{"saved":1}' : '{"ok":true}'));
    const close=vi.fn();
    render(<BoardTheme><RowEditor business dataset="depts" snapshot={source} row={{rowKey:'D1',version:2,value:{dept:'一室',director:'张三',n:3,inEff:true}}} refresh={vi.fn().mockResolvedValue(undefined)} onClose={close} /></BoardTheme>);
    expect(await screen.findByRole('combobox',{name:'是否计入人效分母 D1'})).toBeDisabled();
    fireEvent.change(screen.getByRole('textbox',{name:'总人数（人效比分母） D1'}),{target:{value:'4'}});
    fireEvent.click(screen.getByRole('button',{name:/保\s*存/}));
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    const call=fetcher.mock.calls.find(([url])=>url==='/api/edits');
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({changes:[{dataset:'depts',rowKey:'D1',version:2,patch:{n:4}}]});
  });

});


it.each(['已完成', '滞后完成'])('弹窗不允许清空 %s 目标的完成日期，保留草稿且不发请求', async (status) => {
  const source = structuredClone(snapshot);
  source.context.writableDatasets.push('goals');
  source.context.editableFields.goals = ['fin', 'status', 'ontime'];
  source.context.fieldRules.fin = { kind: 'date' };
  const fetcher = vi.spyOn(globalThis, 'fetch'), close = vi.fn(), refresh = vi.fn();
  render(<BoardTheme><RowEditor business dataset="goals" snapshot={source}
    row={{ rowKey: 'G1', version: 4, value: { code: 'P1', goal: '申报', status, fin: '2026-11-20' } }}
    refresh={refresh} onClose={close} /></BoardTheme>);
  fireEvent.change(await screen.findByRole('textbox', { name: '实际完成 G1' }), { target: { value: '' } });
  fireEvent.click(screen.getByRole('button', { name: /保\s*存/ }));
  await screen.findByText('选择已完成或滞后完成时，必须填写有效的实际完成日期。');
  expect(fetcher).not.toHaveBeenCalled(); expect(close).not.toHaveBeenCalled(); expect(refresh).not.toHaveBeenCalled();
  expect(screen.getByRole('textbox', { name: '实际完成 G1' })).toHaveValue('');
}, 15000);
