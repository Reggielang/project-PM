import { fireEvent, render, screen } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { issueDirectory, snapshot } from '../../test/fixtures';
import { CorePage } from './CorePage';

const saveUserState = vi.fn();
vi.mock('../../app/BoardProvider', () => ({ useBoard: () => ({
  snapshot: { ...snapshot, context: { ...snapshot.context, issueDepartments: issueDirectory }, data: { ...snapshot.data, issues: [
    { desc: '旧简称', respDept: '质量部、国内注册', status: '进行中' },
    { desc: '新全称', respDept: '项目管理部、国内注册部', status: '已闭环' },
    { desc: '相似部门', respDept: '国内注册部一组', status: '进行中' },
    { desc: '共同负责', respDept: '国际注册、国际注册部、国内注册', status: '进行中' },
    { desc: '国际问题', respDept: '国际注册部、其他科室', status: '已闭环' },
  ] } },
  userState: { f: { idept: ['国际注册', '国际注册部'] } }, saveUserState,
}) }));
vi.mock('../ai/AnalysisPanel', () => ({ AnalysisPanel: () => null }));

it('问题台账按指定顺序显示十二列，仍绑定原问题字段', async () => {
  const router = createMemoryRouter([{ path: '/', element: <CorePage view="issues" /> }]);
  const { container } = render(<BoardTheme><RouterProvider router={router} /></BoardTheme>);
  await screen.findByText('共同负责');
  const headers = Array.from(container.querySelectorAll('.ant-table-thead .ant-table-column-title'), (el) => el.textContent);
  expect(headers).toEqual(['提出月', '重要级别', '类别', '项目', '事项具体内容', '责任部门', '责任人', '预计完成时间',
    '当前任务状态', '完成进度', '进度详情', '是否纳入绩效考核']);
  const cells = screen.getByText('共同负责').closest('tr')!.cells;
  expect(cells[4]).toHaveTextContent('共同负责');
  expect(cells[5]).toHaveTextContent('国际注册');
  expect(cells[8]).toHaveTextContent('进行中');
});

it('部门筛选恢复旧简称，多选按问题去重，与状态取交集，清除后恢复原表', { timeout: 20000 }, async () => {
  const router = createMemoryRouter([{ path: '/', element: <CorePage view="issues" /> }]);
  const { container } = render(<BoardTheme><RouterProvider router={router} /></BoardTheme>);
  const count = () => container.querySelector('.filter-summary b')?.textContent;
  const rows = () => container.querySelector('.ant-table-tbody')?.textContent;
  const combo = await screen.findByRole('combobox', { name: '责任部门' });
  expect(count()).toBe('2');
  expect(rows()).toContain('共同负责');
  expect(rows()).toContain('国际问题');
  expect(saveUserState).not.toHaveBeenCalled();
  fireEvent.mouseDown(combo);
  const option = (name: string) => screen.findByText(name, { selector: '.ant-select-item-option-content' });
  const domestic = await screen.findByText('国内注册部', { selector: '.ant-select-tree-title' });
  expect(document.querySelectorAll('.ant-select-tree-checkbox-checked')).toHaveLength(1);
  expect(container.querySelector('.filter-bar')).toHaveTextContent('汇宇制药-国际注册部');
  expect(document.querySelector('.ant-select-dropdown')).toHaveTextContent('其他科室');
  expect(document.querySelector('.ant-select-dropdown')).not.toHaveTextContent('生产体系');
  fireEvent.click(domestic);
  expect(count()).toBe('4');
  expect(rows()).toContain('旧简称');
  expect(rows()).toContain('新全称');
  expect(rows()).not.toContain('相似部门');
  expect(saveUserState).toHaveBeenLastCalledWith({ f: expect.objectContaining({ idept: ['汇宇制药-国际注册部', '汇宇制药-国内注册部'] }) });
  fireEvent.mouseDown(screen.getByRole('combobox', { name: '状态' }));
  fireEvent.click(await option('进行中'));
  expect(count()).toBe('2');
  expect(rows()).toContain('共同负责');
  expect(rows()).toContain('旧简称');
  fireEvent.click(screen.getByRole('button', { name: '清除筛选' }));
  expect(count()).toBe('5');
  expect(saveUserState).toHaveBeenLastCalledWith({ f: expect.objectContaining({ idept: [], ist: [] }) });
});
