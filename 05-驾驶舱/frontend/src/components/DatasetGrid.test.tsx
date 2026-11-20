import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../app/BoardTheme';
import { BoardProvider, useBoard } from '../app/BoardProvider';
import { snapshot } from '../test/fixtures';
import { DatasetGrid } from './DatasetGrid';

function Ready() { return useBoard().snapshot ? <DatasetGrid dataset="projects" /> : null; }
function mount(status = 200, fixture = snapshot) {
  const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
    if (url === '/api/edits') return new Response(JSON.stringify(status === 200 ? { ok: true } : { detail: '这一行已被其他人修改' }), { status });
    return new Response(JSON.stringify(url === '/api/bootstrap' ? fixture.context.bootstrap : fixture));
  });
  render(<BoardTheme><MemoryRouter><BoardProvider><Ready /></BoardProvider></MemoryRouter></BoardTheme>);
  return fetcher;
}

// Windows本机首次挂载完整Ant Design表格实测超过5秒；此处不作性能断言。
describe('可编辑底单组件', { timeout: 15000 }, () => {
  it('非法日期完整保留并阻止保存，不能静默回退成上一次日期', async () => {
    const fetcher = mount();
    const date = await screen.findByRole('textbox', { name: '项目启动时间 P1' });
    fireEvent.change(date, { target: { value: '2026-02-30' } });
    expect(screen.getByRole('button', { name: /保存（1/ })).toBeDisabled();
    expect(date).toHaveValue('2026-02-30');
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/edits')).toHaveLength(0);
  });
  it('明确零财务来源锁定支出，缺少来源允许手填', async () => {
    const source = structuredClone(snapshot);
    source.context.editableFields.projects.push('yrS', 'totS');
    source.context.spendSources.P1 = { baseline: 0 };
    mount(200, source);
    await screen.findByRole('textbox', { name: '项目名称 P1' });
    expect(screen.queryByRole('textbox', { name: '年度支出(万元) P1' })).not.toBeInTheDocument();
    expect(screen.getByText('20')).toBeInTheDocument();
  });
  it('输入不即时保存，点击保存才发送原主键与读取版本', async () => {
    const fetcher = mount();
    const name = await screen.findByRole('textbox', { name: '项目名称 P1' });
    fireEvent.change(name, { target: { value: '修改后名称' } });
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/edits')).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: /保存（1/ }));
    await waitFor(() => expect(fetcher.mock.calls.some(([url]) => url === '/api/edits')).toBe(true));
    const sent = fetcher.mock.calls.find(([url]) => url === '/api/edits');
    expect(JSON.parse(String(sent?.[1]?.body))).toEqual({ changes: [
      { dataset: 'projects', rowKey: 'P1', version: 4, patch: { name: '修改后名称' } },
    ] });
  });
  it('409后保留输入、读取版本和错误反馈，不自动重试', async () => {
    const fetcher = mount(409);
    const name = await screen.findByRole('textbox', { name: '项目名称 P1' });
    fireEvent.change(name, { target: { value: '冲突草稿' } });
    fireEvent.click(screen.getByRole('button', { name: /保存（1/ }));
    await screen.findByText(/这一行已被其他人修改/);
    expect(name).toHaveValue('冲突草稿');
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/edits')).toHaveLength(1);
  });
  it('校验错误不允许保存，放弃恢复原值', async () => {
    mount();
    const budget = await screen.findByRole('textbox', { name: '年度预算(万元) P1' });
    fireEvent.change(budget, { target: { value: 'abc' } });
    expect(screen.getByRole('button', { name: /保存（1/ })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: '放弃修改' }));
    expect(budget).toHaveValue('100');
  });
  it('输入小数点时保留中间文本，不把1.提前改回1', async () => {
    mount();
    const budget = await screen.findByRole('textbox', { name: '年度预算(万元) P1' });
    fireEvent.change(budget, { target: { value: '1.' } });
    expect(budget).toHaveValue('1.');
    fireEvent.change(budget, { target: { value: '1.5' } });
    expect(budget).toHaveValue('1.5');
  });
  it('人员多行输入保留回车，保存为多个姓名', async () => {
    const fixture = structuredClone(snapshot);
    (fixture.data.projects as Record<string, unknown>[])[0].tech = ['张三'];
    fixture.context.editableFields.projects.push('tech');
    fixture.context.fieldRules.tech = { kind: 'list' };
    const fetcher = mount(200, fixture);
    const people = await screen.findByRole('textbox', { name: '工艺人员 P1' });
    fireEvent.change(people, { target: { value: '张三\n' } });
    expect(people).toHaveValue('张三\n');
    fireEvent.change(people, { target: { value: '张三\n李四' } });
    fireEvent.click(screen.getByRole('button', { name: /保存（1/ }));
    await waitFor(() => expect(fetcher.mock.calls.some(([url]) => url === '/api/edits')).toBe(true));
    const sent = fetcher.mock.calls.find(([url]) => url === '/api/edits');
    expect(JSON.parse(String(sent?.[1]?.body)).changes[0].patch.tech).toEqual(['张三', '李四']);
  });

});


it('年度目标网格清空完成日期后禁止保存且不发请求', async () => {
  const source = structuredClone(snapshot);
  source.context.allowedDatasets.push('goals'); source.context.writableDatasets.push('goals');
  source.context.rowKeys.goals = ['G1']; source.context.rowVersions.goals = [4];
  source.context.editableFields.goals = ['fin', 'status']; source.context.fieldRules.fin = { kind: 'date' };
  source.data.goals = [{ code: 'P1', goal: '申报', status: '已完成', fin: '2026-11-20' }];
  const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) =>
    new Response(JSON.stringify(url === '/api/bootstrap' ? source.context.bootstrap : source)));
  function GoalGrid() { return useBoard().snapshot ? <DatasetGrid dataset="goals" /> : null; }
  render(<BoardTheme><MemoryRouter><BoardProvider><GoalGrid /></BoardProvider></MemoryRouter></BoardTheme>);
  fireEvent.change(await screen.findByRole('textbox', { name: '实际完成 G1' }), { target: { value: '' } });
  expect(await screen.findByText('选择已完成或滞后完成时，必须填写有效的实际完成日期。')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: /保存（1/ })).toBeDisabled();
  expect(fetcher.mock.calls.filter(([url]) => url === '/api/edits')).toHaveLength(0);
}, 15000);
