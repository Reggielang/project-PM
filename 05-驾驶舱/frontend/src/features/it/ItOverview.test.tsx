import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { BoardTheme } from '../../app/BoardTheme';
import { ItOverview } from './ItOverview';

describe('IT总览展示', { timeout: 15000 }, () => {
  it('主统计排除暂停，三组保留完整跨年原文，文本不会执行HTML', async () => {
    vi.useFakeTimers({ toFake: ['Date'] }); vi.setSystemTime(new Date('2026-10-26T08:00:00Z'));
    const original = '完成 "含税" <b>原文</b>\n' + '长'.repeat(600);
    render(<BoardTheme><ItOverview rows={[
      { id: 'N', site: '成都', projectName: '<script>项目</script>', progressPct: 30, dueText: '2026-10-02', reportYm: '2026-12', currentDone: original, nextPlan: '跨年计划' },
      { id: 'P', site: '成都', projectName: '暂停合成项目', projectStatus: '项目暂停', progressPct: 65, reportYm: '2026-12', currentDone: original, nextPlan: '跨年计划' },
      { id: 'T', site: '内江', projectName: '终止合成项目', projectStatus: '项目终止', progressPct: null },
    ]} /></BoardTheme>);
    expect(await screen.findByText('当前区域全部 3 个项目：正常 1、暂停 1、终止 1。主指标与图表仅统计正常状态项目。')).toBeInTheDocument();
    expect(document.querySelector('[data-it-metric="total"]')).toHaveTextContent('1');
    const titles = [...document.querySelectorAll('[data-it-project] [title]')].map((element) => element.getAttribute('title'));
    expect(titles.some((title) => title?.includes(original) && title.includes('2027-01'))).toBe(true);
    expect(screen.getAllByText('<script>项目</script>').length).toBeGreaterThan(0);
    expect(document.querySelector('script')).toBeNull();
    vi.useRealTimers();
  });
  it('空集显示空态，不出现NaN或Infinity', () => {
    const view = render(<BoardTheme><ItOverview rows={[]} /></BoardTheme>);
    expect(screen.getByText('当前区域暂无项目')).toBeInTheDocument();
    expect(view.container.textContent).not.toMatch(/NaN|Infinity/);
  });
});
