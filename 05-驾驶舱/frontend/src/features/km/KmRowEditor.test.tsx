import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { KmRowEditor } from './KmRowEditor';
import type { KmModule } from './types';

const module: KmModule = { key: 'ref', title: '参比制剂', icon: '', enabled: true, anchorField: '', anchorLabel: '', summary: '', chain: [],
  chainGate: -1, chainGateField: '', draft: false, statusField: '', doneStates: [], fields: [{ key: 'name', label: '名称', kind: 'text', required: true, options: [], hint: '' }] };
describe('专项新建行附件绑定', { timeout: 45000 }, () => {
  it('选附件后取消零请求；确认放弃才关闭', async () => {
    const fetcher = vi.spyOn(globalThis, 'fetch'), close = vi.fn();
    render(<BoardTheme><KmRowEditor code="P1" module={module} canEdit onSaved={vi.fn()} onDirty={vi.fn()} onClose={close} /></BoardTheme>);
    fireEvent.change(screen.getByLabelText('选择本行待提交附件'), { target: { files: [new File(['test'], 'test.pdf')] } });
    await screen.findByText(/test.pdf（/);
    fireEvent.click(screen.getAllByRole('button', { name: /关\s*闭/ }).at(-1)!);
    expect(fetcher).not.toHaveBeenCalled(); expect(close).not.toHaveBeenCalled();
    fireEvent.click(await screen.findByRole('button', { name: '放弃修改' }));
    await waitFor(() => expect(close).toHaveBeenCalledOnce()); expect(fetcher).not.toHaveBeenCalled();
  });
  it('先建行再上传，失败保留待附件，重试不重复创建行', async () => {
    let uploads = 0;
    const fetcher = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      if (url === '/api/km/ref') return new Response('{"rowKey":"km-new-1"}');
      uploads++;
      return uploads === 1 ? new Response('{"detail":"附件暂不可用"}', { status: 503 }) : new Response('{"id":9}');
    });
    const close = vi.fn();
    render(<BoardTheme><KmRowEditor code="P1" module={module} canEdit onSaved={vi.fn().mockResolvedValue(undefined)} onDirty={vi.fn()} onClose={close} /></BoardTheme>);
    fireEvent.change(screen.getByRole('textbox', { name: '名称' }), { target: { value: '新的参比制剂' } });
    fireEvent.change(screen.getByLabelText('选择本行待提交附件'), { target: { files: [new File(['test'], 'test.pdf', { type: 'application/pdf' })] } });
    fireEvent.click(screen.getByRole('button', { name: '保存台账' }));
    await screen.findByText(/本行已保存；附件上传或列表刷新未完成/);
    expect(screen.getByText(/test.pdf（/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '继续上传待提交附件' }));
    await waitFor(() => expect(close).toHaveBeenCalledOnce());
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/km/ref')).toHaveLength(1);
    const requests = fetcher.mock.calls.filter(([url]) => url === '/api/km-attachments');
    expect(requests).toHaveLength(2);
    expect(JSON.parse(String(requests[1][1]?.body))).toMatchObject({ code: 'P1', module: 'ref', rowKey: 'km-new-1', filename: 'test.pdf' });
  });
});
