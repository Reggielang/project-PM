# -*- coding: utf-8 -*-
"""在固定隔离库及本地HTTP服务上验收IT工程；不用真实钉钉账号。"""
import io
import json
import math
import os
import socket
import subprocess
import sys
import time
from csv import DictReader
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from playwright.sync_api import expect, sync_playwright

from config import MYSQL
from auth.session import Principal, SESSION_COOKIE_NAME, encode_session
from db import engine
from scripts.load_it_projects import DEFAULT_SOURCE, parse_workbook
from tests.test_it_projects_mysql import connect, seed


BASE = "http://127.0.0.1:18777"
OUT = Path("_work/it-engineering")


def main():
    if not os.environ.get("PM_ACCESS_TEST_PORT"):
        raise RuntimeError("必须指定隔离MySQL")
    engine.get_conn = connect
    seed()
    # Admin 同时装载关键指标和系统日志，覆盖它们重建导航后的 IT 分组。
    conn = connect()
    try:
        with conn.cursor() as cur:
            cur.execute("UPDATE board_role_policies SET allowed_pages=%s WHERE role='Admin'",
                        (json.dumps(['overview', 'km', 'it', 'data', 'log']),))
        conn.commit()
    finally:
        conn.close()
    rows, _ = parse_workbook(DEFAULT_SOURCE)
    engine.initialize_it_projects(rows)
    engine.create_dataset_row("issues", "EXPORT-ISSUE", {"code": "", "cat": "IT",
        "desc": "导出命名验收问题", "raiseYm": "2026-08", "targetYm": "2026-10",
        "prog": 10, "status": "进行中"}, "test")
    engine.create_dataset_row("meta", "meta", {"asOf": "2026-09", "msName": {},
        "subtypes": {"制剂": [], "原料药": []}, "issueCats": ["IT", "AI相关"], "directors": {}}, "test")
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        contexts = []
        errors = []
        log_uploads, verified_logs = [], []

        def account(role, suffix="1"):
            # 重跑时不继承上轮日志页及其会话查询缓存。
            engine.save_user_state(role + suffix, {"page": "overview"})
            context = browser.new_context(viewport={"width": 1600, "height": 1000})
            context.add_cookies([{"name": SESSION_COOKIE_NAME, "value": encode_session(
                Principal(role + suffix, role + suffix), secret="test-secret", max_age=3600), "url": BASE}])
            page = context.new_page()
            page.clock.install(time=datetime.fromisoformat("2026-10-22T10:00:00+08:00"))
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("request", lambda request: log_uploads.extend(request.post_data_json['entries'])
                    if request.url.endswith('/api/log') and request.method == 'POST' else None)
            response = page.goto(BASE, wait_until="networkidle")
            assert response.status == 200, (role, response.status, page.content()[:500])
            contexts.append(context)
            if role in ('IT部', 'Admin'):
                expect(page.locator('#itNavGroup')).to_have_count(1)
                parent = page.get_by_role('button', name='IT项目', exact=True)
                if parent.get_attribute('aria-expanded') == 'false':
                    parent.click()
            return context, page

        def open_engineering(page):
            parent = page.get_by_role('button', name='IT项目', exact=True)
            if parent.get_attribute('aria-expanded') == 'false':
                parent.click()
            page.get_by_role('button', name='IT工程', exact=True).click()

        def check_saved_log(response, row_key, changed_value):
            assert response.status == 200, response.text()
            entries = response.request.post_data_json['entries']
            assert len(entries) == 1 and entries[0]['act'] == '底单网格编辑'
            entry = entries[0]
            assert 'IT工程底单 · ' + row_key in entry['det'] and '备注 ' in entry['det']
            assert '→ ' + changed_value in entry['det']
            assert entry in log_uploads
            assert any(row['act'] == entry['act'] and row['det'] == entry['det']
                       for row in engine.fetch_action_log('', everyone=True))
            verified_logs.append(entry)

        def check_log_page(page, role):
            page.locator('#nav .nv[data-k="log"]').click()
            for entry in verified_logs:
                expect(page.locator('#wrap tbody')).to_contain_text(entry['det'])
            page.reload(wait_until='networkidle')
            for entry in verified_logs:
                expect(page.locator('#wrap tbody')).to_contain_text(entry['det'])
            assert page.evaluate('window.IT_XSS') is None
            page.screenshot(path=str(OUT / ('it-operation-log-' + role + '.png')), full_page=True)
            with page.expect_download() as downloaded:
                page.get_by_role('button', name='导出已加载日志', exact=True).click()
            target = OUT / ('it-operation-log-' + role + '.csv')
            downloaded.value.save_as(str(target))
            exported = list(DictReader(io.StringIO(target.read_text(encoding='utf-8-sig'))))
            for entry in verified_logs:
                assert any(row['act'] == entry['act'] and row['det'] == entry['det'] for row in exported)

        def compact_layout(page):
            wrap = page.locator('#gridBox .gwrap')
            wrap.evaluate('(node) => { node.scrollLeft = 0; node.scrollTop = 0; }')
            metrics = page.locator('#gridBody table').evaluate("""table => {
                const head = Array.from(table.tHead.rows[0].cells).slice(0, 2);
                const body = Array.from(table.tBodies[0].rows[0].cells).slice(0, 2);
                return {widths: head.map(n => n.getBoundingClientRect().width),
                    rowHeight: table.tBodies[0].rows[0].getBoundingClientRect().height,
                    headX: head.map(n => n.getBoundingClientRect().x),
                    bodyX: body.map(n => n.getBoundingClientRect().x)};
            }""")
            assert abs(metrics['widths'][0] - 36) < 1 and abs(metrics['widths'][1] - 88) < 1, metrics
            assert metrics['rowHeight'] <= 64, metrics
            assert all(abs(a-b) < 1 for a,b in zip(metrics['headX'], metrics['bodyX'])), metrics
            wrap.evaluate('(node) => node.scrollLeft = 400')
            after = page.locator('#gridBody table').evaluate("""table => {
                const cells = [...Array.from(table.tHead.rows[0].cells).slice(0, 2),
                    ...Array.from(table.tBodies[0].rows[0].cells).slice(0, 2)];
                return cells.map(node => node.getBoundingClientRect().x);
            }""")
            assert all(abs(a-b) < 1 for a,b in zip(after, metrics['headX'] + metrics['bodyX'])), (metrics, after)
            field = page.locator('[data-gk="completionCriteria"]').first
            original, height = field.input_value(), field.bounding_box()['height']
            field.focus()
            assert field.bounding_box()['height'] > height
            page.locator('#gq').focus()
            assert field.input_value() == original
            assert field.bounding_box()['height'] == height
            wrap.evaluate('(node) => { node.scrollLeft = 0; node.scrollTop = 0; }')
            return metrics

        def check_overview(page, context):
            page.get_by_role('button', name='IT项目总览', exact=True).click()
            expect(page.locator('#pgTitle')).to_have_text('IT项目总览')
            expect(page.locator('#itNavGroup .nv.on')).to_have_count(1)
            records = context.request.get(BASE + '/api/datasets').json()['it_projects']
            records = [r for r in records if (r.get('projectStatus') or '正常') == '正常']
            progress = [r['progressPct'] for r in records if isinstance(r.get('progressPct'), (int, float))]
            expected = {'total': str(len(records)), 'completed': str(sum(v == 100 for v in progress)),
                        'averageProgress': f'{sum(progress)/len(progress):.1f}%'}
            for key, value in expected.items():
                expect(page.locator('[data-it-metric="' + key + '"]')).to_have_text(value)
            expect(page.locator('.ito-baseline')).to_contain_text('2026-10-22')
            expect(page.locator('.ito-project')).to_have_count(len(records))
            for width in (1600, 1280, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                metrics = page.locator('.it-overview').evaluate("""node => {
                    const box = node.getBoundingClientRect();
                    return {left: box.left, right: box.right, width: innerWidth,
                        scroll: document.documentElement.scrollWidth};
                }""")
                assert metrics['left'] >= -1 and metrics['right'] <= width + 1, metrics
                assert metrics['scroll'] <= width + 1, metrics
                page.screenshot(path=str(OUT / f'it-overview-{width}.png'), full_page=False)
            page.set_viewport_size({'width': 1600, 'height': 1000})
            page.reload(wait_until='networkidle')
            expect(page.locator('#pgTitle')).to_have_text('IT项目总览')
            open_engineering(page)
            print('IT总览验收：六卡与独立计算一致，1600/1280/768/390布局无横向溢出，子视图刷新恢复')

        def check_status_and_stage(page, context):
            before = context.request.get(BASE + '/api/datasets').json()['it_projects'][0]
            status = page.locator('[data-gk="projectStatus"][data-grk="' + rows[0]['id'] + '"]')
            assert status.input_value() == '正常'
            status.select_option('项目暂停')
            with page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as saved, page.expect_response(
                    lambda r: r.url.endswith('/api/log') and r.request.method == 'POST') as logged:
                page.locator('#gsave button').filter(has_text='保存').click()
            assert saved.value.status == 200
            assert '项目状态 正常 → 项目暂停' in logged.value.request.post_data_json['entries'][0]['det']
            after = context.request.get(BASE + '/api/datasets').json()['it_projects'][0]
            assert after == {**before, 'projectStatus': '项目暂停'}
            stage = page.locator('[data-gk="currentStage"][data-grk="' + rows[1]['id'] + '"]')
            stage.select_option('测试与验证')
            with page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as saved:
                page.locator('#gsave button').filter(has_text='保存').click()
            assert saved.value.status == 200
            page.locator('#nav .nv[data-k="data"]').click()
            page.get_by_text('IT工程底单', exact=True).click()
            assert page.locator('[data-gk="projectStatus"][data-grk="' + rows[0]['id'] + '"]').input_value() == '项目暂停'
            assert page.locator('[data-gk="currentStage"][data-grk="' + rows[1]['id'] + '"]').input_value() == '测试与验证'
            open_engineering(page)
            print('IT状态验收：暂停只改状态，阶段下拉保存，工程/数据中心双入口一致')

        def check_menu_drafts(page):
            writes = []
            page.on('request', lambda r: writes.append(r.url)
                    if r.url.endswith('/api/edits') and r.method == 'POST' else None)
            for entry in ('engineering', 'data'):
                if entry == 'data':
                    page.locator('#nav .nv[data-k="data"]').click()
                    page.get_by_text('IT工程底单', exact=True).click()
                else:
                    open_engineering(page)
                original = page.locator('[data-gk="remarks"]').first.input_value()
                page.locator('[data-gk="remarks"]').first.fill('尚未保存的菜单验收')
                parent = page.get_by_role('button', name='IT项目', exact=True)
                parent.click()
                assert page.locator('[data-gk="remarks"]').first.input_value() == '尚未保存的菜单验收'
                parent.click()
                page.once('dialog', lambda dialog: dialog.dismiss())
                page.get_by_role('button', name='IT项目总览', exact=True).click()
                assert page.locator('[data-gk="remarks"]').first.input_value() == '尚未保存的菜单验收'
                assert page.evaluate('S.page') == ('it' if entry == 'engineering' else 'data')
                page.once('dialog', lambda dialog: dialog.accept())
                page.get_by_role('button', name='IT项目总览', exact=True).click()
                expect(page.locator('#pgTitle')).to_have_text('IT项目总览')
                open_engineering(page)
                assert page.locator('[data-gk="remarks"]').first.input_value() == original
            assert writes == [], writes
            print('IT菜单验收：父项折叠保留草稿；工程/数据中心取消离开保留，确认离开不自动保存')

        def check_it_views(page, context):
            # 原23行、日志及授权流程已经完成；以下夹具仅作用于固定隔离库。
            for key, record, version in engine.fetch_dataset_rows_with_versions(('it_projects',))['it_projects']:
                engine.soft_delete_row('it_projects', key, 'test', version=version)
            fixture = []
            for index in range(55):
                fixture.append({'id': f'VIEW-CD-{index:02d}', 'sourceNo': str(1000 + index),
                    'site': ' 成都 ' if index == 1 else '成都',
                    'projectName': 'IT视图验收-同名项目' if index == 0 else f'IT视图验收-成都未完成-{index:02d}',
                    'priority': '高' if index % 2 == 0 else '中', 'progressPct': index,
                    'requestDept': '成都需求部', 'currentStage': '测试与验证', 'projectStatus': '正常',
                    'dueText': '2026-10-01', 'reportYm': '2026-12',
                    'currentDone': 'CD_MONTH_SENTINEL "<script>window.IT_VIEWS_XSS=1</script>\n第二行' if index == 0 else f'成都独有完成{index}',
                    'nextPlan': 'CD_PLAN_SENTINEL "次月"\n完整原文' if index == 0 else f'成都独有计划{index}',
                    'remarks': f'成都原备注{index}', 'completionCriteria': '按URS完成\n验收'})
            fixture.extend([
                {'id': 'VIEW-CD-DONE', 'sourceNo': '2001', 'site': '成都',
                 'projectName': 'IT视图验收-成都已完成', 'progressPct': 100, 'projectStatus': '正常'},
                {'id': 'VIEW-CD-MISSING', 'sourceNo': '', 'site': '成都',
                 'projectName': 'IT视图验收-成都未填进度', 'projectStatus': '正常'},
                {'id': 'VIEW-NJ-PAUSE', 'sourceNo': '3001', 'site': '内江',
                 'projectName': 'IT视图验收-同名项目', 'progressPct': 65, 'projectStatus': '项目暂停',
                 'currentDone': 'NJ_MONTH_SENTINEL "已暂停"\n完整原文', 'nextPlan': 'NJ_PLAN_SENTINEL <内江计划>'},
                {'id': 'VIEW-NJ-STOP', 'sourceNo': '3002', 'site': '内江',
                 'projectName': 'IT视图验收-同名项目', 'progressPct': 45, 'projectStatus': '项目终止',
                 'currentDone': 'NJ_STOP_SENTINEL', 'nextPlan': '内江收尾'},
                {'id': 'VIEW-OTHER', 'sourceNo': '4001', 'site': '成都研发中心',
                 'projectName': 'IT视图验收-其他基地', 'progressPct': 10, 'projectStatus': '正常'},
                {'id': 'VIEW-EMPTY', 'sourceNo': '4002', 'site': '',
                 'projectName': 'IT视图验收-空基地', 'progressPct': 20, 'projectStatus': '正常'},
            ])
            for record in fixture:
                record.setdefault('requestDept', '内江需求部' if record['site'] == '内江' else '成都需求部')
                record.setdefault('currentStage', '测试与验证')
                record.setdefault('priority', '高')
                record.setdefault('dueText', '2026-09-28' if record['site'] == '内江' else '2026-10-01')
                record.setdefault('reportYm', '2026-12')
                record.setdefault('currentDone', '独立完成原文')
                record.setdefault('nextPlan', '独立计划原文')
                record.setdefault('completionCriteria', '按URS完成\n验收')
                engine.create_dataset_row('it_projects', record['id'], record, 'test')

            def records_by_id():
                return {r['id']: r for r in context.request.get(BASE + '/api/datasets').json()['it_projects']}

            def version_of(key):
                return page.evaluate("""key => {
                    const bridge = window.__BRIDGE__;
                    return bridge.rowVersions.it_projects[bridge.rowKeys.it_projects.indexOf(key)];
                }""", key)

            def field(key, name):
                return page.locator('[data-gk="' + name + '"][data-grk="' + key + '"]')

            def grid_ids():
                return page.locator('[data-gk="projectName"]').evaluate_all(
                    '(nodes) => nodes.map(node => node.dataset.grk)')

            def open_entry(entry):
                if entry == 'engineering':
                    open_engineering(page)
                else:
                    page.locator('#nav .nv[data-k="data"]').click()
                    page.get_by_text('IT工程底单', exact=True).click()
                expect(page.locator('#gsite')).to_have_value('')
                expect(page.locator('#gprogress')).to_have_value('')

            page.reload(wait_until='networkidle')
            for entry in ('engineering', 'data'):
                open_entry(entry)
                expect(page.locator('[data-gsort="sourceNo"], [data-gk="sourceNo"]')).to_have_count(0)
                expect(page.locator('#gridBody [data-gsort]')).to_have_count(15)
                page.locator('#gsite').select_option('成都')
                page.locator('#gprogress').select_option('lt100')
                expect(page.locator('#gcount')).to_have_text('共 55 行（筛选自 61 行）')
                assert set(grid_ids()).issubset({r['id'] for r in fixture[:55]})
                progress_sort = page.locator('[data-gsort="progressPct"]')
                if progress_sort.locator('..').get_attribute('aria-sort') != 'ascending':
                    progress_sort.click()
                page.locator('#gridBody .gpage').get_by_role('button', name='下一页 ›', exact=True).click()
                assert len(grid_ids()) == 5
                page.locator('#gsite').select_option('内江')
                expect(page.locator('#gcount')).to_have_text('共 2 行（筛选自 61 行）')
                assert set(grid_ids()) == {'VIEW-NJ-PAUSE', 'VIEW-NJ-STOP'}
                expect(page.locator('#gridBody td.gidx').first).to_have_text('1')
                page.locator('#gsite').select_option('成都')
                page.locator('#gq').fill('成都未完成-01')
                expect(page.locator('#gcount')).to_have_text('共 1 行（筛选自 61 行）')
                assert grid_ids() == ['VIEW-CD-01']
                page.locator('#gq').fill('')
                expect(page.locator('#gcount')).to_have_text('共 55 行（筛选自 61 行）')
                page.locator('#gprogress').select_option('100')
                assert grid_ids() == ['VIEW-CD-DONE']
                page.locator('#gprogress').select_option('')
                expect(page.locator('#gcount')).to_have_text('共 57 行（筛选自 61 行）')
                page.locator('#gprogress').select_option('lt100')
                # 尚未失焦的输入，在过滤掉该行后仍要按原标识和版本保存。
                target = 'VIEW-CD-00'
                before, version = records_by_id(), version_of(target)
                draft = '筛选隐藏草稿-' + entry
                field(target, 'remarks').focus()
                field(target, 'remarks').fill(draft)
                page.locator('#gsite').select_option('内江')
                assert target not in grid_ids()
                expect(page.locator('#gsave')).to_contain_text('1 处改动未保存')
                assert records_by_id() == before
                with page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as saved:
                    page.locator('#gsave button').filter(has_text='保存').click()
                assert saved.value.status == 200, saved.value.text()
                assert saved.value.request.post_data_json['changes'] == [{
                    'dataset': 'it_projects', 'rowKey': target, 'patch': {'remarks': draft}, 'version': version}]
                expect(page.locator('#gsave')).to_contain_text('改动会先攒着')
                after = records_by_id()
                assert after[target] == {**before[target], 'remarks': draft}
                assert all(after[k] == value for k, value in before.items() if k != target)
                # 服务端拒绝时，隐藏的草稿、版本和原数据都保留。
                page.locator('#gsite').select_option('成都')
                unchanged, version = records_by_id(), version_of(target)
                field(target, 'remarks').fill('筛选隐藏失败草稿-' + entry)
                page.locator('#gsite').select_option('内江')
                page.route('**/api/edits', lambda route: route.fulfill(status=503,
                    content_type='application/json', body='{"detail":"隐藏草稿验收失败"}'))
                with page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as failed:
                    page.locator('#gsave button').filter(has_text='保存').click()
                assert failed.value.status == 503
                expect(page.locator('#gsave')).to_contain_text('1 处改动未保存')
                page.unroute('**/api/edits')
                assert records_by_id() == unchanged
                page.locator('#gsite').select_option('成都')
                assert field(target, 'remarks').input_value() == '筛选隐藏失败草稿-' + entry
                assert version_of(target) == version
                page.once('dialog', lambda dialog: dialog.accept())
                page.get_by_role('button', name='放弃修改', exact=True).click()
                expect(page.locator('#gsave')).to_contain_text('改动会先攒着')

            # 实际Excel下载必须包含全部55条匹配，而不是当前50条；源序号与ID不丢。
            page.locator('#gsite').select_option('成都')
            page.locator('#gprogress').select_option('lt100')
            with page.expect_download(), page.expect_response(
                    lambda r: r.url.endswith('/api/files') and r.request.method == 'POST') as archived:
                page.get_by_role('button', name='⬇ 导出 Excel', exact=True).click()
            exported_id = archived.value.json()['fileId']
            response = context.request.get(BASE + '/api/files/' + str(exported_id) + '?fmt=xlsx')
            assert response.status == 200
            workbook = load_workbook(io.BytesIO(response.body()), data_only=True)
            exported = list(workbook.active.values)
            headers = exported[0]
            assert len(exported) == 56 and '序号' in headers and '记录标识' in headers
            exported_ids = {r[headers.index('记录标识')] for r in exported[1:]}
            assert exported_ids == {r['id'] for r in fixture[:55]}
            source_numbers = {r[headers.index('记录标识')]: str(r[headers.index('序号')]) for r in exported[1:]}
            assert source_numbers == {r['id']: r['sourceNo'] for r in fixture[:55]}
            workbook.close()

            # 50改100的草稿保存前仍在原筛选，保存成功才移出并能从100%找回。
            target = 'VIEW-CD-00'
            version = version_of(target)
            field(target, 'progressPct').fill('100')
            field(target, 'progressPct').blur()
            assert target in grid_ids()
            assert records_by_id()[target]['progressPct'] == 0
            with page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as saved:
                page.locator('#gsave button').filter(has_text='保存').click()
            assert saved.value.status == 200
            assert saved.value.request.post_data_json['changes'][0]['version'] == version
            page.wait_for_function("""key => !Array.from(document.querySelectorAll('[data-gk="projectName"]'))
                .some(node => node.dataset.grk === key)""", arg=target)
            page.locator('#gprogress').select_option('100')
            assert set(grid_ids()) == {target, 'VIEW-CD-DONE'}
            # 还原进度用于后续已逾期项目状态往返验证。
            field(target, 'progressPct').fill('0')
            field(target, 'progressPct').blur()
            with page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as saved:
                page.locator('#gsave button').filter(has_text='保存').click()
            assert saved.value.status == 200
            expect(page.locator('#gsave')).to_contain_text('改动会先攒着')

            def panel(title):
                return page.locator('.ito-panel').filter(has=page.get_by_role('heading', name=title, exact=True))

            def assert_overview(site):
                current = list(records_by_id().values())
                scoped = [r for r in current if not site or r.get('site', '').strip() == site]
                normal = [r for r in scoped if (r.get('projectStatus') or '正常') == '正常']
                paused = [r for r in scoped if r.get('projectStatus') == '项目暂停']
                stopped = [r for r in scoped if r.get('projectStatus') == '项目终止']
                valid = [r['progressPct'] for r in normal if type(r.get('progressPct')) in (int, float)
                         and math.isfinite(r['progressPct']) and 0 <= r['progressPct'] <= 100]
                due = datetime(2026, 10, 22)
                late = [r for r in normal if type(r.get('progressPct')) in (int, float)
                        and r['progressPct'] < 100 and datetime.strptime(r['dueText'], '%Y-%m-%d') < due]
                late_days = [(due - datetime.strptime(r['dueText'], '%Y-%m-%d')).days for r in late]
                expected = {'total': str(len(normal)), 'completed': str(sum(v == 100 for v in valid)),
                    'averageProgress': f'{sum(valid)/len(valid):.1f}%' if valid else '—',
                    'highPriority': str(sum(r.get('priority') == '高' for r in normal)),
                    'lateCount': str(len(late)), 'averageLate': f'{sum(late_days)/len(late_days):.1f}' if late_days else '0.0'}
                for key, value in expected.items():
                    expect(page.locator('[data-it-metric="' + key + '"]')).to_have_text(value)
                expect(page.locator('.ito-scope')).to_contain_text(
                    f'当前区域全部 {len(scoped)} 个项目：正常 {len(normal)}、暂停 {len(paused)}、终止 {len(stopped)}')
                expect(panel('项目进度全景').locator('.ito-project')).to_have_count(len(normal))
                expect(panel(f'暂停项目（{len(paused)}）').locator('.ito-project')).to_have_count(len(paused))
                expect(panel(f'终止项目（{len(stopped)}）').locator('.ito-project')).to_have_count(len(stopped))
                assert {node.get_attribute('data-it-project') for node in page.locator('.ito-project').all()} == {r['id'] for r in scoped}
                if scoped:
                    expect(page.locator('.ito-table tbody tr')).to_have_count(len(scoped))
                assert not page.locator('.it-overview').get_by_text('NaN', exact=True).count()
                assert page.evaluate('window.IT_VIEWS_XSS') is None
                for item in page.locator('.ito-independent').all():
                    expect(item.locator('.ito-days')).to_have_text('不纳入滞后统计')
                    title = item.locator('.ito-progress').get_attribute('title')
                    assert '不纳入滞后统计' in title and '滞后 24 天' not in title
                    color = item.locator('.ito-track > div').evaluate('(node) => getComputedStyle(node).backgroundColor')
                    assert color != 'rgb(185, 33, 39)'
                return scoped, normal

            # 工程筛选不带入总览，总览区域也不覆盖工程控件。
            page.get_by_role('button', name='IT项目总览', exact=True).click()
            expect(page.locator('#itOverviewSite')).to_have_value('')
            assert_overview('')
            before = records_by_id()
            page.locator('#itOverviewSite').select_option('内江')
            scoped, normal = assert_overview('内江')
            assert len(scoped) == 2 and not normal
            expect(page.locator('.ito-risk')).to_have_count(0)
            all_text = page.locator('.it-overview').text_content()
            titles = page.locator('[title]').evaluate_all('(nodes) => nodes.map(node => node.title).join("\\n")')
            assert 'CD_MONTH_SENTINEL' not in all_text + titles and '成都独有完成' not in all_text + titles
            assert records_by_id() == before
            open_engineering(page)
            expect(page.locator('#gsite')).to_have_value('')
            expect(page.locator('#gprogress')).to_have_value('')
            page.locator('#gsite').select_option('成都')
            page.get_by_role('button', name='IT项目总览', exact=True).click()
            expect(page.locator('#itOverviewSite')).to_have_value('内江')
            page.reload(wait_until='networkidle')
            expect(page.locator('#itOverviewSite')).to_have_value('')
            assert_overview('')
            page.locator('#itOverviewSite').select_option('成都')
            scoped, normal = assert_overview('成都')
            assert len(scoped) == 57 and len(normal) == 57
            all_text = page.locator('.it-overview').text_content()
            titles = page.locator('[title]').evaluate_all('(nodes) => nodes.map(node => node.title).join("\\n")')
            assert 'NJ_MONTH_SENTINEL' not in all_text + titles and 'NJ_PLAN_SENTINEL' not in all_text + titles
            for width in (1600, 1280, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                expect(page.locator('#itOverviewSite')).to_be_visible()
                item = page.locator('[data-it-project="VIEW-CD-00"]')
                title = item.locator('.ito-progress').get_attribute('title')
                assert '本月完成（2026-12）' in title and '次月计划（2027-01）' in title
                assert 'CD_MONTH_SENTINEL "<script>window.IT_VIEWS_XSS=1</script>\n第二行' in title
                assert 'CD_PLAN_SENTINEL "次月"\n完整原文' in title
                detail = page.locator('.ito-table tbody tr').filter(has_text='CD_MONTH_SENTINEL')
                detail.locator('summary').filter(has_text='查看原文与依据').focus()
                page.keyboard.press('Enter')
                expect(detail.locator('.ito-source').first).to_contain_text('第二行')
                expect(detail.locator('.ito-source').nth(1)).to_contain_text('完整原文')
                detail.locator('summary').filter(has_text='查看原文与依据').click()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                page.locator('.ito-heading').scroll_into_view_if_needed()
                page.screenshot(path=str(OUT / f'it-views-overview-{width}.png'), full_page=False)
            page.set_viewport_size({'width': 1600, 'height': 1000})

            # 保存项目状态往返后，统计与实际记录同步，其他业务字段及稳定身份不变。
            for status in ('项目暂停', '项目终止', '正常'):
                open_engineering(page)
                page.locator('#gq').fill('IT视图验收-同名项目')
                page.locator('#gsite').select_option('成都')
                before, version = records_by_id()[target], version_of(target)
                field(target, 'projectStatus').select_option(status)
                with page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as saved:
                    page.locator('#gsave button').filter(has_text='保存').click()
                assert saved.value.status == 200
                assert saved.value.request.post_data_json['changes'] == [{
                    'dataset': 'it_projects', 'rowKey': target, 'patch': {'projectStatus': status}, 'version': version}]
                assert records_by_id()[target] == {**before, 'projectStatus': status}
                page.get_by_role('button', name='IT项目总览', exact=True).click()
                page.locator('#itOverviewSite').select_option('成都')
                assert_overview('成都')
                selected = page.locator('[data-it-project="' + target + '"]')
                expect(selected.locator('small')).to_contain_text(status)
                if status != '正常':
                    expect(selected.locator('.ito-days')).to_have_text('不纳入滞后统计')
                else:
                    expect(selected.locator('.ito-days')).to_have_text('滞后 21 天')

            # 区域无匹配时仍可使用筛选恢复；刷新重置条件。
            for key, record, version in engine.fetch_dataset_rows_with_versions(('it_projects',))['it_projects']:
                if record.get('site') == '内江':
                    engine.soft_delete_row('it_projects', key, 'test', version=version)
            page.reload(wait_until='networkidle')
            page.locator('#itOverviewSite').select_option('内江')
            assert_overview('内江')
            expect(page.locator('.it-overview')).to_contain_text('当前区域暂无项目')
            page.locator('#itOverviewSite').select_option('')
            assert_overview('')
            page.locator('.ito-heading').scroll_into_view_if_needed()
            page.screenshot(path=str(OUT / 'it-views-final.png'), full_page=False)
            print('IT视图优化验收通过：双入口基地/进度/搜索交集、翻页复位、55条筛选全量xlsx与源序号/ID、隐藏焦点草稿正确写行版本、失败原文保留、保存后重算、区域全页联动与独立条件、正常/暂停/终止分组及状态恢复、空正常与空区域、2026-12跨年月度原文与转义、1600/1280/768/390布局；pageerror=0')

        def check_shared_permission(admin, it_context, it_page, row_key):
            label = 'IT项目（总览、工程）'
            manager = admin.new_page()
            manager.on('pageerror', lambda exc: errors.append(str(exc)))
            manager.goto(BASE + '/admin/permissions', wait_until='networkidle')
            meta = admin.request.get(BASE + '/api/admin/permissions/meta').json()
            assert meta['pages'].count('it') == 1
            assert 'it_overview' not in meta['pages']
            expect(manager.locator('#pages input')).to_have_count(len(meta['pages']))
            for item in manager.locator('#pages label').all():
                assert item.inner_text().strip() not in ('', 'undefined')
            manager.locator('#roles .role').filter(has_text='PMO').click()
            expect(manager.get_by_role('checkbox', name=label, exact=True)).to_be_disabled()
            manager.locator('#roles .role').filter(has_text='IT部').click()
            shared = manager.get_by_role('checkbox', name=label, exact=True)
            expect(shared).to_be_checked()
            expect(manager.locator('#pages input[value="data"]')).to_be_checked()
            expect(manager.locator('#members .person')).to_have_count(2)
            expect(manager.locator('#members')).to_contain_text('IT部1')
            expect(manager.locator('#members')).to_contain_text('IT部2')
            manager.screenshot(path=str(OUT / 'it-shared-permission-management.png'), full_page=True)

            def save_shared(checked):
                shared.set_checked(checked)
                with manager.expect_response(lambda r: '/api/admin/roles/' in r.url and
                        r.request.method == 'PUT') as saved:
                    manager.get_by_role('button', name='保存角色权限', exact=True).click()
                assert saved.value.status == 200, saved.value.text()
                body = saved.value.request.post_data_json
                assert ('it' in body['allowedPages']) == checked
                assert 'data' in body['allowedPages']
                expect(manager.locator('#save-role-dialog')).to_be_visible()
                manager.get_by_role('button', name='知道了', exact=True).click()
                manager.reload(wait_until='networkidle')
                manager.locator('#roles .role').filter(has_text='IT部').click()
                if checked:
                    expect(shared).to_be_checked()
                else:
                    expect(shared).not_to_be_checked()

            try:
                save_shared(False)
                for view in ('overview', 'engineering'):
                    engine.save_user_state('IT部1', {'page': 'it', 'f': {'itView': view}})
                    it_page.goto(BASE, wait_until='networkidle')
                    expect(it_page.locator('#itNavGroup')).to_have_count(0)
                    assert not it_page.evaluate('window.__DATA__.it_projects.length')
                    for field in ('rowKeys', 'rowVersions', 'datasetTokens'):
                        assert not it_page.evaluate('window.__BRIDGE__.' + field + '.it_projects || null')
                assert not it_context.request.get(BASE + '/api/datasets').json()['it_projects']
                assert it_context.request.get(BASE + '/api/it-projects/' + row_key + '/history').status == 403
                assert it_context.request.post(BASE + '/api/edits', data={'changes': [{
                    'dataset': 'it_projects', 'rowKey': row_key, 'version': 1,
                    'patch': {'remarks': '撤权后不应写入'}}]}).status == 403
                it_page.goto(BASE + '/whoami', wait_until='networkidle')
                expect(it_page.locator('#pages .perm').filter(has_text=label)).to_contain_text('不可见')
            finally:
                save_shared(True)
            it_page.goto(BASE + '/whoami', wait_until='networkidle')
            expect(it_page.locator('#pages .perm').filter(has_text=label)).to_contain_text('可见')
            names = it_page.locator('#pages .perm > span:first-child').all_text_contents()
            assert len(names) == len(meta['pages']) and not set(names).intersection(meta['pages'])
            it_page.goto(BASE, wait_until='networkidle')
            open_engineering(it_page)
            expect(it_page.locator('#pgTitle')).to_have_text('IT工程')
            it_page.get_by_role('button', name='IT项目总览', exact=True).click()
            expect(it_page.locator('#pgTitle')).to_have_text('IT项目总览')
            manager.close()
            print('IT共享权限验收通过：管理页和权限自检名称一致；单项勾选保存并刷新；撤权保留数据中心但总览/工程及IT数据同时失效，伪造两种视图及写入均拒绝；恢复后两页可用；pageerror=0')

        try:
            context, page = account("IT部")
            check_overview(page, context)
            check_status_and_stage(page, context)
            check_menu_drafts(page)
            open_engineering(page)
            expect(page.locator('#gridBody tbody tr')).to_have_count(23)
            layout = compact_layout(page)
            page.set_viewport_size({'width': 1280, 'height': 900})
            compact_layout(page)
            page.set_viewport_size({'width': 1600, 'height': 1000})
            print('IT紧凑布局：' + json.dumps(layout, ensure_ascii=False))
            expect(page.locator('#gcount')).not_to_contain_text('可改')
            expect(page.locator('#gridBody [data-gsort]')).to_have_count(15)
            expect(page.locator('[data-gsort="sourceNo"], [data-gk="sourceNo"]')).to_have_count(0)
            expect(page.locator('#gridBody th').nth(0)).to_have_text('#')
            expect(page.locator('#gridBody th').nth(1)).to_contain_text('所属基地')
            page.locator('[data-gsort="progressPct"]').click()
            values = [float(value) for value in page.locator('[data-gk="progressPct"]').evaluate_all(
                '(nodes) => nodes.map(node => node.value)') if value]
            assert values == sorted(values)
            expect(page.locator('th[aria-sort="ascending"]')).to_contain_text('整体进度')
            # 表头重画后键盘焦点保留，Enter可切换降序。
            page.keyboard.press('Enter')
            values = [float(value) for value in page.locator('[data-gk="progressPct"]').evaluate_all(
                '(nodes) => nodes.map(node => node.value)') if value]
            assert values == sorted(values, reverse=True)
            expect(page.locator('th[aria-sort="descending"]')).to_contain_text('整体进度')
            expect(page.locator('[data-gsort="sourceNo"]')).to_have_count(0)
            page.locator('#gq').fill('MES系统')
            expect(page.locator('#gridBody tbody tr')).to_have_count(1)
            page.locator('#gq').fill('')
            expect(page.locator('#gridBody tbody tr')).to_have_count(23)
            assert page.locator('[data-gk="remarks"][data-grk="' + rows[0]['id'] + '"]').input_value() == rows[0]["remarks"]
            assert page.locator('[data-gk="progressPct"][data-grk="' + rows[0]['id'] + '"]').input_value() == "80"
            page.screenshot(path=str(OUT / "it-engineering-desktop.png"), full_page=True)
            # 两个入口共享同一份记录。
            first = page.locator('[data-gk="remarks"][data-grk="' + rows[0]['id'] + '"]')
            first.fill("浏览器验收\n<script>window.IT_XSS=1</script>")
            page.locator('[data-gsort="projectName"]').click()
            first = page.locator('[data-gk="remarks"][data-grk="' + rows[0]['id'] + '"]')
            assert first.input_value() == "浏览器验收\n<script>window.IT_XSS=1</script>"
            page.locator('[data-gsort="projectName"]').click()
            with page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as saved, page.expect_response(
                    lambda r: r.url.endswith('/api/log') and r.request.method == 'POST') as logged:
                page.locator('#gsave button').filter(has_text='保存').click()
            assert saved.value.status == 200
            check_saved_log(logged.value, rows[0]['id'], '浏览器验收')
            assert saved.value.request.post_data_json['changes'][0]['rowKey'] == rows[0]['id']
            page.locator('#nav .nv[data-k="data"]').click()
            assert page.get_by_text('风险预警底单', exact=True).count() == 0
            page.get_by_text('IT工程底单', exact=True).click()
            edited_row = page.locator('[data-gk="remarks"][data-grk="' + rows[0]['id'] + '"]')
            assert edited_row.input_value().startswith('浏览器验收')
            # 历史完整、只读，业务文本按文本渲染。
            edited_row.locator('xpath=ancestor::tr').get_by_role('button', name='修改历史', exact=True).click()
            page.locator('#mask details').first.wait_for(state='visible', timeout=15000)
            page.locator('#mask details').first.locator('summary').click()
            expect(page.locator('#mask')).to_contain_text('<script>window.IT_XSS=1</script>')
            assert page.evaluate('window.IT_XSS') is None
            page.screenshot(path=str(OUT / "it-engineering-history.png"), full_page=True)
            page.evaluate('closeModal()')
            # 数据中心入口也必须保留实际字段差异。
            field = page.locator('[data-gk="remarks"][data-grk="' + rows[1]['id'] + '"]')
            field.fill('数据中心日志验收')
            field.blur()
            with page.expect_response(lambda r: r.url.endswith('/api/log') and r.request.method == 'POST') as logged:
                page.locator('#gsave button').filter(has_text='保存').click()
            check_saved_log(logged.value, rows[1]['id'], '数据中心日志验收')
            # 新增由服务端分配标识，跨年显示次月。
            page.get_by_role('button', name='+ 新增一行', exact=True).click()
            assert page.locator('#gn_id').count() == 0
            page.locator('#gn_site').fill('内江')
            page.locator('#gn_projectName').fill('浏览器新增IT项目')
            page.locator('#gn_reportYm').fill('2026-12')
            with page.expect_response(lambda r: r.url.endswith('/api/rows') and r.request.method == 'POST'):
                page.locator('#gNewGo').click()
            expect(page.locator('#gridBody tbody tr')).to_have_count(24)
            expect(page.locator('#gridBody')).to_contain_text('次月 2027-01')
            # 保存失败保留输入；新页面取新版本后可继续维护。
            uploads_before_failure = len(log_uploads)
            remark = page.locator('[data-gk="remarks"]').first
            remark.fill('服务端失败时保留的内容')
            remark.blur()
            page.route('**/api/edits', lambda route: route.fulfill(status=503,
                content_type='application/json', body='{"detail":"测试写入失败"}'))
            page.locator('#gsave button').filter(has_text='保存').click()
            expect(page.locator('#gsave')).to_contain_text('1 处改动未保存')
            assert page.locator('[data-gk="remarks"]').first.input_value() == '服务端失败时保留的内容'
            page.wait_for_load_state('networkidle')
            assert len(log_uploads) == uploads_before_failure
            page.unroute('**/api/edits')
            page.reload(wait_until='networkidle')
            open_engineering(page)
            # 导出真正xlsx，ID、百分比、换行完整；直接将标准CSV经真实前端回导。
            with page.expect_download() as download, page.expect_response(
                    lambda r: r.url.endswith('/api/files') and r.request.method == 'POST') as archived:
                page.get_by_role('button', name='⬇ 导出 Excel', exact=True).click()
            assert download.value.suggested_filename == '底单_IT工程底单_2026-10-22.xlsx'
            assert archived.value.request.post_data_json['filename'] == '底单_IT工程底单_2026-10-22.csv'
            assert download.value.failure() is None
            # 直接验证同一文件的HTTP字节，避免DLP把无扩展名下载临时文件视为密文。
            file_id = archived.value.json()['fileId']
            response = context.request.get(BASE + '/api/files/' + str(file_id) + '?fmt=xlsx')
            assert response.status == 200
            wb = load_workbook(io.BytesIO(response.body()), data_only=True)
            values = list(wb.active.values)
            assert len(values) == 25 and '记录标识' in values[0]
            assert str(values[1][values[0].index('整体进度(%)')]) == '80'
            assert values[1][values[0].index('项目状态')] == '项目暂停'
            wb.close()
            page.get_by_role('button', name='⬆ 导入 CSV', exact=True).click()
            csv = page.evaluate("csvForType('IT工程底单')")
            page.locator('#impText').fill(csv)
            with page.expect_response(lambda r: r.url.endswith('/api/datasets/it_projects')
                                      and r.request.method == 'PUT') as imported:
                page.get_by_role('button', name='合并导入', exact=True).click()
            assert imported.value.status == 200, imported.value.text()
            page.wait_for_load_state('networkidle')
            page.wait_for_function("((window.D || {}).it_projects || []).length === 24")
            current = context.request.get(BASE + '/api/datasets').json()['it_projects']
            assert len(current) == 24 and current[0]['progressPct'] == 80
            assert current[0]['remarks'] == '浏览器验收\n<script>window.IT_XSS=1</script>'
            # 软删仅本行，二次确认。
            open_engineering(page)
            page.get_by_role('button', name='删除', exact=True).last.click()
            page.locator('#gDelGo').click()
            expect(page.locator('#gridBody tbody tr')).to_have_count(23)
            admin, admin_page = account('Admin')
            admin_page.locator('#nav .nv[data-k="km"]').click()
            expect(admin_page.locator('#pgTitle')).to_have_text('关键指标')
            expect(admin_page.locator('#itNavGroup')).to_have_count(1)
            open_engineering(admin_page)
            expect(admin_page.locator('#gridBody tbody tr')).to_have_count(23)
            admin_page.locator('[data-gk="remarks"]').first.fill('Admin浏览器维护验证')
            admin_page.locator('[data-gk="remarks"]').first.blur()
            with admin_page.expect_response(lambda r: r.url.endswith('/api/edits') and r.request.method == 'POST') as saved, admin_page.expect_response(
                    lambda r: r.url.endswith('/api/log') and r.request.method == 'POST') as logged:
                admin_page.locator('#gsave button').filter(has_text='保存').click()
            assert saved.value.status == 200
            check_saved_log(logged.value, rows[0]['id'], 'Admin浏览器维护验证')
            admin_page.locator('#nav .nv[data-k="data"]').click()
            admin_page.get_by_text('IT工程底单', exact=True).click()
            compact_layout(admin_page)
            assert admin_page.locator('[data-gk="remarks"]').first.input_value() == 'Admin浏览器维护验证'
            assert admin.request.get(BASE + '/api/it-projects/' + rows[0]['id'] + '/history').status == 200
            assert admin.request.get(BASE + '/api/files/' + str(file_id)).status == 200
            admin_page.screenshot(path=str(OUT / 'it-engineering-admin.png'), full_page=True)
            field = admin_page.locator('[data-gk="remarks"][data-grk="' + rows[1]['id'] + '"]')
            field.fill('Admin数据中心日志验收')
            field.blur()
            with admin_page.expect_response(lambda r: r.url.endswith('/api/log') and r.request.method == 'POST') as logged:
                admin_page.locator('#gsave button').filter(has_text='保存').click()
            check_saved_log(logged.value, rows[1]['id'], 'Admin数据中心日志验收')
            admin_page.get_by_role('button', name='← 底单列表', exact=True).click()
            admin_page.get_by_text('问题闭环底单', exact=True).click()
            with admin_page.expect_download() as issue_download, admin_page.expect_response(
                    lambda r: r.url.endswith('/api/files') and r.request.method == 'POST') as issue_archive:
                admin_page.get_by_role('button', name='⬇ 导出 Excel', exact=True).click()
            assert issue_download.value.suggested_filename == '底单_问题闭环底单_2026-10-22.xlsx'
            assert issue_archive.value.request.post_data_json['filename'] == '底单_问题闭环底单_2026-10-22.csv'
            assert admin_page.locator('[data-gk="raiseYm"]').input_value() == '2026-08'
            print('导出命名验收通过：底单_问题闭环底单_2026-10-22.xlsx；IT导出同用当天日期，留档同名，问题提出月仍2026-08')
            check_log_page(admin_page, 'Admin')
            for role in ('PMO', '项目负责人'):
                other, denied = account(role)
                assert denied.locator('#itNavGroup').count() == 0
                assert denied.locator('#nav .nv[data-it-view="engineering"]').count() == 0
                assert not denied.evaluate('window.__DATA__.it_projects.length')
                assert other.request.get(BASE + '/api/it-projects/' + rows[0]['id'] + '/history').status == 403
                assert not denied.evaluate('window.__BRIDGE__.rowKeys.it_projects || []')
                if role == 'PMO':
                    check_log_page(denied, role)
                else:
                    assert denied.locator('#nav .nv[data-k="log"]').count() == 0
                    assert other.request.get(BASE + '/api/action-log').status == 403
                    assert rows[0]['id'] not in denied.content()
            check_shared_permission(admin, context, page, rows[0]['id'])
            check_it_views(page, context)
            (OUT / 'it-operation-log-uploads.json').write_text(
                json.dumps(verified_logs, ensure_ascii=False, indent=2), encoding='utf-8')
            print('IT日志浏览器验收通过：IT部/Admin × IT工程/数据中心四次修改，上传与入库保留明细，Admin/PMO查询、刷新与CSV导出一致，失败保存不新增日志，pageerror=0')
            assert not errors, errors
            print('IT浏览器验收通过：23条、双入口紧凑列宽行高与冻结列、表头排序与键盘、空值末尾、搜索、排序后编辑标识、双入口、编辑、历史转义、新增、跨年、失败保留、xlsx、标准回导、软删、Admin查看编辑与文件历史、2类无权角色隔离；pageerror=0')
        finally:
            for context in contexts:
                context.close()
            browser.close()


if __name__ == '__main__':
    if (not os.environ.get('PM_ACCESS_TEST_PORT') or MYSQL['db'] != 'pm_it_test' or
            MYSQL['host'] != '127.0.0.1' or MYSQL['port'] != int(os.environ['PM_ACCESS_TEST_PORT'])):
        raise RuntimeError('浏览器验收只允许本机pm_it_test隔离库，服务端与测试库端口必须一致')
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1', 18777)) == 0:
            raise RuntimeError('18777端口已被使用，请先关闭已有验收服务')
    # Windows的shell服务包装器可能遗留子进程；直接持有本次Python服务的进程句柄。
    server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'api.main:app', '--host',
        '127.0.0.1', '--port', '18777', '--no-access-log', '--log-level', 'error'],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        for _ in range(300):
            if server.poll() is not None:
                raise RuntimeError('验收服务启动失败')
            with socket.socket() as probe:
                if probe.connect_ex(('127.0.0.1', 18777)) == 0:
                    break
            time.sleep(0.1)
        else:
            raise RuntimeError('验收服务启动超时')
        main()
    finally:
        server.terminate()
        server.wait(timeout=10)
