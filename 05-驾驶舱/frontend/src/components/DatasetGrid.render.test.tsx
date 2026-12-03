import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { expect, it, vi } from 'vitest';
import { BoardTheme } from '../app/BoardTheme';
import { BoardProvider, useBoard } from '../app/BoardProvider';
import type { BusinessRow } from '../api/types';
import { snapshot } from '../test/fixtures';
import { DatasetGrid } from './DatasetGrid';

const trace = vi.hoisted(() => ({ rendered: [] as string[] }));
vi.mock('./FieldEditor', () => ({ FieldEditor: ({ title, rowKey, value, onChange }: {
  title: string; rowKey: string; value: unknown; onChange: (value: string) => void;
}) => {
  trace.rendered.push(`${title}|${rowKey}`);
  return <input aria-label={`${title} ${rowKey}`} value={String(value ?? '')}
    onChange={(event) => onChange(event.target.value)} />;
} }));

function Ready() { return useBoard().snapshot ? <DatasetGrid dataset="projects" /> : null; }

it('打开新增弹窗和修改单格草稿不重绘其他项目的网格控件', async () => {
  const source = structuredClone(snapshot);
  const original = (source.data.projects as BusinessRow[])[0];
  source.data.projects = [{ ...original }, { ...original, code: 'P2', name: '第二项目' }];
  source.context.rowKeys.projects = ['P1', 'P2'];
  source.context.rowVersions.projects = [4, 4];
  source.context.editableFields.projects = ['name'];
  const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) =>
    new Response(JSON.stringify(url === '/api/bootstrap' ? source.context.bootstrap : source)));
  render(<BoardTheme><MemoryRouter><BoardProvider><Ready /></BoardProvider></MemoryRouter></BoardTheme>);
  const first = await screen.findByRole('textbox', { name: '项目名称 P1' });
  await screen.findByRole('textbox', { name: '项目名称 P2' });

  trace.rendered.length = 0;
  fireEvent.click(screen.getByRole('button', { name: '+ 新增项目' }));
  await screen.findByRole('textbox', { name: '项目代码 新增' });
  expect(trace.rendered.filter((label) => label.endsWith('|P1') || label.endsWith('|P2'))).toEqual([]);
  expect(fetcher.mock.calls.filter(([url]) => ['/api/projects', '/api/edits'].includes(String(url)))).toHaveLength(0);

  fireEvent.click(document.querySelector('.ant-modal-close')!);
  await waitFor(() => expect(screen.queryByRole('textbox', { name: '项目代码 新增' })).not.toBeInTheDocument());
  trace.rendered.length = 0;
  fireEvent.change(first, { target: { value: '已修改' } });
  expect(trace.rendered.filter((label) => label.endsWith('|P2'))).toEqual([]);
  expect(screen.getByRole('textbox', { name: '项目名称 P2' })).toHaveValue('第二项目');
});
