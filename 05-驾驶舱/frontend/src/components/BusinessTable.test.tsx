import { fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { BoardTheme } from '../app/BoardTheme';
import { snapshot } from '../test/fixtures';
import { BusinessTable } from './BusinessTable';

beforeEach(() => { vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date('2026-10-01T04:00:00Z')); });
afterEach(() => vi.useRealTimers());

it('目标下钻和滞后清单优先度取项目主数据，空名次排最后且编辑仍绑定原行', async () => {
  const source = structuredClone(snapshot), edit = vi.fn();
  source.data.projects = [{ code: 'P1', prio: 2 }, { code: 'P2', prio: 1 }, { code: 'P3', prio: null }];
  const rows = [{ code: 'P3', name: '无名次', goal: '第三条' }, { code: 'P1', name: '第二名', goal: '第二条' }, { code: 'P2', name: '第一名', goal: '第一条' }];
  render(<BoardTheme><BusinessTable dataset="goals" source={source} rows={rows} onEdit={edit} /></BoardTheme>);
  await screen.findByRole('columnheader', { name: /优先度/ });
  const rendered = screen.getAllByRole('row').filter((row) => within(row).queryByRole('button', { name: /编\s*辑/ }));
  expect(rendered.map((row) => row.textContent)).toEqual([expect.stringContaining('第一条'), expect.stringContaining('第二条'), expect.stringContaining('第三条')]);
  within(rendered[0]).getByRole('button', { name: /编\s*辑/ }).click();
  expect(edit).toHaveBeenCalledWith(rows[2]);
}, 15000);

it('原表头首次降序，随后升降切换，排序不增加清空步骤', async () => {
  render(<BoardTheme><BusinessTable dataset="projects" source={snapshot} rows={[
    {code:'A',yrB:10},{code:'B',yrB:30},{code:'C',yrB:20},
  ]} fields={['code','yrB']} rowActions={false} /></BoardTheme>);
  const header=await screen.findByRole('columnheader',{name:'年度预算'});
  const codes=()=>screen.getAllByRole('row').filter(row=>within(row).queryAllByRole('cell').length>0)
    .map(row=>within(row).getAllByRole('cell')[0].textContent);
  fireEvent.click(header);expect(codes()).toEqual(['B','C','A']);
  fireEvent.click(header);expect(codes()).toEqual(['A','C','B']);
  fireEvent.click(header);expect(codes()).toEqual(['B','C','A']);
},15000);

it('达成标签和排序使用派生状态，双击仍传回原始行对象', async () => {
  const source = structuredClone(snapshot), edit = vi.fn();
  const rows = [{ code: 'P1', goal: '任务进行中', status: '滞后', planLast: '2026-09-30' },
    { code: 'P2', goal: '实际滞后', status: '已完成', planLast: '2026-09-30' },
    { code: 'P3', goal: '按期目标', status: '进行中', fin: '2026-09-01' }];
  source.data.tasks = [{ code: 'P1', status: '进行中' }];
  render(<BoardTheme><BusinessTable dataset="goals" source={source} rows={rows} fields={['goal','status']} onEdit={edit} /></BoardTheme>);
  const header = await screen.findByRole('columnheader', { name: '达成情况' });
  const rendered = () => screen.getAllByRole('row').filter((row) => within(row).queryByRole('button', { name: /编\s*辑/ }));
  fireEvent.click(header);
  expect(rendered().map((row) => row.querySelector('.business-tag')?.textContent)).toEqual(['滞后', '进行中 · 已逾期', '按期']);
  fireEvent.click(header);
  expect(rendered().map((row) => row.querySelector('.business-tag')?.textContent)).toEqual(['按期', '进行中 · 已逾期', '滞后']);
  fireEvent.doubleClick(rendered()[1]); expect(edit.mock.calls.at(-1)?.[0]).toBe(rows[0]);
  expect(rows[0].status).toBe('滞后');
}, 15000);
