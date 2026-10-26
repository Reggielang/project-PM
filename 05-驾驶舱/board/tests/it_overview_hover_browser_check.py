# -*- coding: utf-8 -*-
"""用真实 IT 总览模块验证原生悬停提示，不连接数据库。"""
import math
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    Path('_work/it-engineering').mkdir(parents=True, exist_ok=True)
    source = Path('static/bridge-it-overview.js').read_text(encoding='utf-8')
    rows = [
        {'id': 'A', 'projectName': '项目 "A" <img src=x onerror=alert(1)>', 'progressPct': 100,
         'requestDept': '生产 "一部" <测试>'},
        {'id': 'B', 'projectName': '项目B', 'progressPct': 50, 'requestDept': '生产 "一部" <测试>'},
        {'id': 'C', 'projectName': '项目C', 'progressPct': 0, 'requestDept': '研发'},
        {'id': 'D', 'projectName': '项目D', 'progressPct': 20, 'requestDept': '生产 "一部" <测试>',
         'dueText': '2026-10-20', 'remarks': '等待供应商'},
        {'id': 'E', 'projectName': '项目E', 'progressPct': None, 'requestDept': '生产 "一部" <测试>'},
    ]
    rows += [
        {'id': 'P', 'projectName': '暂停核对项目', 'progressPct': 65, 'projectStatus': '项目暂停',
         'site': '成都', 'dueText': '2026-10-01'},
        {'id': 'T', 'projectName': '终止核对项目', 'progressPct': None, 'projectStatus': '项目终止',
         'site': '内江', 'dueText': '2026-10-01'},
    ]
    rows[1]['site'] = '内江'
    for row in rows:
        row.setdefault('dueText', '2026-12-01')
        row['currentStage'] = '系统测试'
        row.setdefault('site', '成都')
        row['reportYm'] = '2026-12'
        row['currentDone'] = '本月原文 "含引号" <b>已完成</b>\n第二行完成'
        row['nextPlan'] = "次月原文 'A&B' <script>bad()</script>\n第二行计划"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        try:
            page = browser.new_page(viewport={'width': 1600, 'height': 1000})
            errors = []
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.set_content('<html lang="zh-CN"><head><meta charset="utf-8"></head>'
                             '<body style="margin:20px;background:#f4f8fc;font-family:Arial,sans-serif">'
                             '<main id="wrap"></main></body></html>')
            page.evaluate('window.__PMB__ = {}')
            page.add_script_tag(content=source)
            page.evaluate('window.__PMB__.itOverview.installStyles()')

            def render(records, site=''):
                page.evaluate('''({records,site}) => {
                    const o = window.__PMB__.itOverview;
                    document.getElementById('wrap').innerHTML = o.html(o.calculate(records, '2026-10-23',site));
                }''', {'records': records, 'site': site})

            def ring_hover(angle, expected):
                ring = page.locator('.ito-donut')
                ring.scroll_into_view_if_needed()
                box = ring.bounding_box()
                rad = math.radians(angle - 90)
                x = box['x'] + box['width'] / 2 + box['width'] * .38 * math.cos(rad)
                y = box['y'] + box['height'] / 2 + box['height'] * .38 * math.sin(rad)
                page.mouse.move(x, y)
                hit = page.evaluate('''({x,y}) => {
                    const el = document.elementFromPoint(x,y);
                    return {tag:el.tagName, title:el.querySelector('title')?.textContent};
                }''', {'x': x, 'y': y})
                assert hit == {'tag': 'circle', 'title': expected}, hit

            render(rows)
            expected = ['已完成：1 (20.0%)', '进行中：1 (20.0%)', '未启动：1 (20.0%)',
                        '已滞后：1 (20.0%)', '进度待补齐：1 (20.0%)']
            for width in (1600, 1280, 768, 390, 320):
                page.set_viewport_size({'width': width, 'height': 1000})
                for angle, title in zip((36, 108, 180, 252, 324), expected):
                    ring_hover(angle, title)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.set_viewport_size({'width': 1600, 'height': 1000})
            legend = page.locator('.ito-legend').first.locator('span')
            for index, title in enumerate(expected[:4]):
                legend.nth(index).hover()
                expect(legend.nth(index)).to_have_attribute('title', title)
            department = page.locator('.ito-dept').filter(has_text='生产 "一部" <测试>')
            expect(department).to_have_attribute('title', '生产 "一部" <测试>：4 个项目，已滞后 1 个')
            expect(department.locator('.ito-stack > span').first).to_have_attribute(
                'title', '生产 "一部" <测试> · 已完成：1 (25.0%)')
            expect(department.locator('.ito-missing')).to_have_attribute(
                'title', '生产 "一部" <测试> · 进度待补齐：1 (25.0%)')
            expect(page.locator('.ito-distribution').filter(has_text='测试与验证').first).to_have_attribute(
                'title', '测试与验证：5 (100.0%)')
            expect(page.locator('.ito-distribution').filter(has_text='供应商与资源')).to_have_attribute(
                'title', '供应商与资源：1 (100.0%)')
            expect(page.locator('[data-it-project="D"] .ito-progress')).to_have_attribute(
                'title', '项目D · 测试与验证 · 正常 · 20% · 滞后 3 天\n汇报月份：2026-12\n'
                '本月完成（2026-12）：' + rows[3]['currentDone'] + '\n次月计划（2027-01）：' + rows[3]['nextPlan'])
            for key in ('P', 'T'):
                bar = page.locator('[data-it-project="' + key + '"]')
                expect(bar.locator('.ito-progress')).to_have_attribute(
                    'title', re.compile('不纳入滞后统计.*2026-12.*2027-01', re.S))
                assert 'b92127' not in bar.locator('.ito-track > div').get_attribute('style')
            expect(page.locator('.ito-scope')).to_contain_text('全部 7')
            expect(page.locator('.ito-scope')).to_contain_text('正常 5、暂停 1、终止 1')
            # 触屏与键盘从明细读取完整月度内容，不依赖title。
            page.set_viewport_size({'width': 390, 'height': 1000})
            detail = page.locator('.ito-table tbody tr').filter(has_text='暂停核对项目')
            summary = detail.get_by_text('查看原文与依据', exact=True)
            summary.focus()
            summary.press('Enter')
            expect(detail.locator('.ito-source').nth(0)).to_contain_text('本月完成（2026-12）')
            expect(detail.locator('.ito-source').nth(0).locator('pre')).to_have_text(rows[-2]['currentDone'])
            expect(detail.locator('.ito-source').nth(1)).to_contain_text('次月计划（2027-01）')
            expect(detail.locator('.ito-source').nth(1).locator('pre')).to_have_text(rows[-2]['nextPlan'])
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path='_work/it-engineering/it-overview-monthly-mobile.png', full_page=True)
            page.set_viewport_size({'width': 1600, 'height': 1000})
            expect(page.locator('img')).to_have_count(0)
            output = Path('_work/it-engineering/it-overview-hover.png')
            output.parent.mkdir(parents=True, exist_ok=True)
            page.locator('.it-overview').scroll_into_view_if_needed()
            page.screenshot(path=str(output), full_page=True)
            # 直接计算模块的区域结果；完整页面切换事件由IT工程浏览器脚本覆盖。
            render(rows, '内江')
            expect(page.locator('#itOverviewSite')).to_have_value('内江')
            expect(page.locator('[data-it-metric="total"]')).to_have_text('1')
            expect(page.locator('[data-it-project]')).to_have_count(2)
            expect(page.locator('[data-it-project="A"]')).to_have_count(0)
            expect(page.locator('[data-it-project="B"]')).to_have_count(1)
            expect(page.locator('[data-it-project="T"]')).to_have_count(1)
            render(rows[-2:])
            expect(page.locator('[data-it-metric="total"]')).to_have_text('0')
            expect(page.locator('[data-it-project]')).to_have_count(2)
            expect(page.locator('.ito-risk-count')).to_contain_text('共 0 个项目')
            expect(page.locator('.ito-scope')).to_contain_text('全部 2')
            render([rows[0]])
            expect(page.locator('.ito-donut > g circle')).to_have_count(1)
            for angle in (0, 90, 180, 270):
                ring_hover(angle, '已完成：1 (100.0%)')
            expect(page.locator('.ito-legend').first.locator('span').nth(1)).to_have_attribute(
                'title', '进行中：0 (0.0%)')
            render([])
            expect(page.locator('.ito-donut > g circle')).to_have_count(0)
            ring_hover(90, '暂无项目')
            assert not errors, errors
            print('IT悬停验收通过：环图5种扇区命中、图例、部门分段、阶段/原因、项目进度；'
                  '1600/1280/768/390/320宽度、区域范围、暂停终止另列、跨年月度原文、触屏键盘、0值/100%/空表及文本转义；pageerror=0')
        finally:
            browser.close()


if __name__ == '__main__':
    main()
