# -*- coding: utf-8 -*-
"""关键指标真实浏览器验收。元数据取真实定义，所有HTTP业务响应为内存合成数据。"""
import base64
import copy
from ant_visual_capture import capture_state, visual_cases
from io import BytesIO
import json
import re
import sys
from urllib.parse import urlparse, parse_qs, unquote

from openpyxl import Workbook, load_workbook
from playwright.sync_api import expect, sync_playwright
from ant_business_browser_check import fixture, BASE, ROOT

sys.path.insert(0, str(ROOT / '05-驾驶舱/board'))
from data import km

OUT = ROOT / 'output/ant-design-frontend/km'


def initial_rows(code, module):
    row = {'rowKey': f'{code}-{module.key}-1', 'code': code}
    for field in module.fields:
        row[field.key] = (['2026-01-01'] + [''] * (len(module.chain) - 1) if field.kind == 'chain' else [] if field.kind == 'attach'
            else next((item for item in field.options if item), '') if field.kind == 'enum'
            else '2026-12-31' if field.kind == 'date' else '2026-12' if field.kind == 'month'
            else '0' if field.kind == 'num' else f'合成{field.label}')
    if module.key == 'stb': row.update(type='长期试验', spec='10mg', points='0,3,6', batches='B1', attrs='含量')
    return [row]


def main():
    console_errors = []
    OUT.mkdir(parents=True, exist_ok=True)
    source = fixture(); source['context']['bootstrap']['allowedPages'] = ['km']; source['context']['bootstrap']['canManagePermissions'] = False
    modules = [km.module_meta(module) for module in km.MODULES]
    rows = {(code, module.key): initial_rows(code, module) for code in ['P1', 'P2'] for module in km.MODULES}
    meta = {'modules': modules, 'projects': [{'code': code, 'name': f'合成项目{code}', 'dept': '合成科室', 'owner': '合成负责人', 'parent': ''} for code in ['P1', 'P2']],
            'counts': {module.key: 2 for module in km.MODULES}, 'scope': 'all', 'canEdit': True}
    profiles = {code: {'form_type': '简单制剂', 'synthesis_route': '原合成路线', 'formulation': {}, 'issues': ['原研发问题'],
        'steps': [{'rowKey': f'{code}-step-{i}', 'equation': f'反应{i}', 'mechanism': '', 'process': '', 'control_method': '', 'risk': ''} for i in [1, 2]], 'updated_by': '合成用户', 'updated_at': '2026-11-01'} for code in ['P1', 'P2']}
    fda = {code: {'inspection_type': 'PAI 批准前检查', 'status': '准备中', 'notify_date': '', 'insp_date': '2026-12-01', 'actual_date': '', 'inspector': '', 'contact': '', 'scope': '', 'note': ''} for code in ['P1', 'P2']}
    stability = {code: {'limits': [{'metric': '含量', 'unit': '%', 'warning_lower': '0', 'warning_upper': '10', 'shelf_lower': '0', 'shelf_upper': '12', 'basis': '合成限度'}],
        'points': [{'condition_key': f'{code}-stb-1', 'batch': 'B1', 'metric': '含量', 'unit': '%', 'month': '0', 'value': '0', 'standard_lower': '0', 'standard_upper': '12'},
                   {'condition_key': f'{code}-stb-1', 'batch': 'B1', 'metric': '含量', 'unit': '%', 'month': '3', 'value': '11', 'standard_lower': '0', 'standard_upper': '12'}], 'analyses': []} for code in ['P1', 'P2']}
    files, removed, calls, writes, errors, unexpected, batches, previews = [], {}, [], [], [], [], {}, {}
    alerts = [{'code': code, 'module': 'ref', 'moduleTitle': '参比制剂', 'rowKey': f'{code}-ref-1', 'title': f'{code}合成预警', 'detail': '合成日期预警', 'level': level,
        'reasons': [{'level': level, 'title': '合成日期原因', 'detail': '原始依据'}, {'level': level, 'title': '合成进度原因', 'detail': '完整原因'}]} for code, level in [('P1', 'bad'), ('P2', 'warn')]]

    def stability_data(code):
        from data.km_stability import curves
        value = stability[code]
        return {**value, 'curves': curves(value['points'], value['limits'], value['analyses'])}

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('console', lambda message: console_errors.append(message.text) if message.type == 'error' else None)

        def api(route):
            request = route.request; parsed = urlparse(request.url); path = unquote(parsed.path); query = {key: values[0] for key, values in parse_qs(parsed.query, keep_blank_values=True).items()}
            calls.append((request.method, path, copy.deepcopy(query)))
            payload = request.post_data_json if request.method in ('POST', 'PUT', 'PATCH') else None
            if request.method not in ('GET', 'HEAD'): writes.append((request.method, path, copy.deepcopy(payload)))
            result = {}; status = 200
            if path == '/api/bootstrap': result = source['context']['bootstrap']
            elif path == '/api/ui-context': result = source
            elif path == '/api/user-state': result = {'saved': True}
            elif path == '/api/alerts': result = {'alerts': alerts, 'counts': {'bad': 1, 'warn': 1}}
            elif path == '/api/km/meta': result = meta
            elif path == '/api/km/templates/batches': result = {'batches': list(batches.get((query['code'], query['module'], query.get('market', '')), []))}
            elif path == '/api/km/templates/preview':
                key = (query['code'], query['module'], query.get('market', '')); draft = copy.deepcopy(rows[(key[0], key[1])][0]); draft.pop('rowKey', None)
                result = {'existing': len(rows[(key[0], key[1])]), 'new': 3, 'etag': 'synth-etag', 'templateVersion': 'synth-v1', 'rows': [draft] * 3}; previews[key] = copy.deepcopy(result)
            elif path == '/api/km/templates/generate':
                key = (payload['code'], payload['module'], payload['market']); assert payload['etag'] == previews[key]['etag']
                previous = copy.deepcopy(rows[(key[0], key[1])]); rows[(key[0], key[1])] = [dict(item, rowKey=f'{key[0]}-{key[1]}-generated-{i}') for i, item in enumerate(previews[key]['rows'])]
                batch = {'batchId': 1, 'actor': '合成用户', 'createdAt': '2026-11-07', 'restored': False, 'existing': len(previous), 'new': 3, '_before': previous}
                batches[key] = [batch]; result = {key: value for key, value in batch.items() if not key.startswith('_')}
            elif path.startswith('/api/km/templates/restore/'):
                target = next((key, batch) for key, values in batches.items() for batch in values if batch['batchId'] == int(path.rsplit('/', 1)[1]))
                key, batch = target; assert payload['code'] == key[0]; rows[(key[0], key[1])] = copy.deepcopy(batch['_before']); batch['restored'] = True; result = {'restored': True}
            elif path == '/api/km-extra/formula':
                code = query.get('code') or payload['code']
                if request.method == 'PUT':
                    value = copy.deepcopy(payload['values'])
                    for i, step in enumerate(value['steps']): step['rowKey'] = step.get('rowKey') or f'{code}-new-step-{i}'
                    profiles[code] = dict(value, updated_by='合成用户', updated_at='2026-11-07')
                result = profiles[code]
            elif path == '/api/km-extra/fda':
                code = query.get('code') or payload['code']
                if request.method == 'PUT': fda[code] = copy.deepcopy(payload['values'])
                result = fda[code]
            elif path == '/api/km-extra/stability': result = stability_data(query['code'])
            elif path == '/api/km-extra/stability/limit':
                value = payload['values']; code = payload['code']; stability[code]['limits'] = [item for item in stability[code]['limits'] if item['metric'] != value['metric']] + [value]; result = value
            elif path == '/api/km-extra/stability/points':
                stability[payload['code']]['points'].extend(payload['items']); result = {'created': len(payload['items']), 'updated': 0}
            elif path == '/api/km-extra/stability/analysis':
                value = payload['values']; stability[payload['code']]['analyses'] = [dict(value, updated_by='合成用户', updated_at='2026-11-07')]; result = value
            elif path in ['/api/km-extra/stability/import-preview', '/api/km-extra/stability/import']:
                wb = load_workbook(BytesIO(base64.b64decode(payload['content'])), read_only=True, data_only=True)
                raw = list(wb.active.values)[1]; wb.close()
                value = dict(zip(['condition_key', 'batch', 'metric', 'unit', 'month', 'value', 'standard_lower', 'standard_upper'], raw))
                value['condition_key'] = f"{payload['code']}-stb-1"
                value = {key: '' if val is None else str(val) for key, val in value.items()}
                if path.endswith('/import'): stability[payload['code']]['points'].append(value)
                result = {'created': 1, 'updated': 0, 'items': [value]}
            elif path == '/api/km-attachments':
                if request.method == 'POST':
                    item = {**payload, 'id': len(files) + len(removed) + 1, 'uploadedBy': '合成用户', 'uploadedAt': '2026-11-07', 'size': len(base64.b64decode(payload['content']))}
                    assert item['rowKey'] or item['sectionKey'] or item['module'] in [module.key for module in km.MODULES]
                    files.append(item); result = item
                else: result = {'files': [item for item in files if all(item.get(key, '') == query.get(key, '') for key in ['code', 'module', 'rowKey', 'sectionKey'])]}
            elif path.startswith('/api/km-attachments/'):
                file_id = int(path.split('/')[3])
                if path.endswith('/restore'): files.append(removed.pop(file_id)); result = {'restored': True}
                elif request.method == 'DELETE': item = next(item for item in files if item['id'] == file_id); files.remove(item); removed[file_id] = item; result = {'deleted': True}
                elif path.endswith('/download'):
                    item = next(item for item in files if item['id'] == file_id); route.fulfill(body=base64.b64decode(item['content']), content_type=item['mime']); return
            elif path.startswith('/api/km/'):
                parts = path.split('/'); module_key = parts[3]; assert module_key in km.MODULES_BY_KEY
                code = query.get('code') or (payload or {}).get('code')
                if request.method == 'GET': result = {'rows': rows[(code, module_key)], 'code': code, 'module': km.module_meta(km.MODULES_BY_KEY[module_key])}
                elif request.method in ['POST', 'PATCH']:
                    if request.method == 'POST':
                        row = dict(payload['values'], code=code, rowKey=f'{code}-{module_key}-new'); rows[(code, module_key)].append(row)
                    else: row = next(item for item in rows[(code, module_key)] if item['rowKey'] == parts[4]); row.update(payload['values'])
                    result = {'rowKey': row['rowKey'], 'row': row}
                elif request.method == 'DELETE':
                    for key, values in rows.items():
                        if key[1] == module_key: rows[key] = [item for item in values if item['rowKey'] != parts[4]]
                    result = {'deleted': True}
            else: unexpected.append((request.method, path)); status = 500; result = {'detail': '未配置合成响应'}
            route.fulfill(status=status, json=result)

        page.route('http://127.0.0.1:5196/api/**', api)
        def go(module_key):
            page.goto(BASE + f'#/km?code=P1&module={module_key}')
            title = km.MODULES_BY_KEY[module_key].title
            expect(page.get_by_role('button', name=f'专项：{title}', exact=True)).to_have_attribute('aria-pressed', 'true')
            expect(page.get_by_role('button', name='＋ 新增一行', exact=True)).to_be_enabled()
        try:
            page.goto(BASE + '#/km?code=P1&module=ref')
            expect(page.get_by_role('button', name='＋ 新增一行', exact=True)).to_be_enabled()
            expect(page.get_by_role('button', name=re.compile(r'^编\s*辑$')).first).to_be_visible()
            ledger_reads = [path for method, path, query in calls if method == 'GET' and re.fullmatch(r'/api/km/[a-z]+', path) and path != '/api/km/meta']
            assert ledger_reads == ['/api/km/ref'], ledger_reads
            assert not writes
            for module in meta['modules']:
                if not module['enabled']: continue
                page.get_by_role('button', name=f"专项：{module['title']}", exact=True).click()
                expect(page.get_by_role('button', name=f"专项：{module['title']}", exact=True)).to_have_attribute('aria-pressed', 'true')
                expect(page.get_by_role('button', name=re.compile(r'^编\s*辑$')).first).to_be_visible()
                page.get_by_role('button', name=re.compile(r'^编\s*辑$')).first.click()
                dialog = page.get_by_role('dialog', name=f"{module['icon']} {module['title']} · P1", exact=True)
                expect(dialog).to_be_visible()
                for field in module['fields']:
                    if field['kind'] in ['attach', 'chain']: continue
                    expect(dialog.get_by_label(field['label'], exact=True)).to_be_visible()
                dialog.get_by_role('button', name=re.compile(r'关\s*闭')).last.click()
            for module_key in ['frm', 'fda', 'stb']:
                go(module_key)
                for width in [1440, 1280, 768]:
                    page.set_viewport_size({'width': width, 'height': 1000}); page.screenshot(path=str(OUT / f'{module_key}-{width}.png'), full_page=True)
            page.set_viewport_size({'width': 1440, 'height': 1000})
            go('ref')
            page.get_by_role('button', name='＋ 新增一行', exact=True).click()
            dialog = page.get_by_role('dialog', name='新增 · 🎯 参比制剂 · P1', exact=True)
            dialog.get_by_label('选择本行待提交附件').set_input_files({'name': '合成附件.txt', 'mimeType': 'text/plain', 'buffer': b'new synthetic content'})
            dialog.get_by_role('button', name=re.compile(r'关\s*闭')).last.click()
            capture_state(page, OUT, 'discard-pending-attachment')
            page.get_by_role('button', name='放弃修改', exact=True).click()
            assert not any(path == '/api/km-attachments' and method == 'POST' for method, path, body in writes)
            go('bn')
            page.get_by_role('button', name='＋ 新增一行', exact=True).click()
            dialog = page.get_by_role('dialog', name=f'新增 · {km.MODULES_BY_KEY["bn"].icon} 项目瓶颈 · P1', exact=True)
            for label, value in [('瓶颈标题', '浏览器新增瓶颈'), ('牵头人', '合成负责人'), ('目标解决日', '2026-12-31')]:
                dialog.get_by_label(label, exact=True).fill(value)
            dialog.get_by_role('combobox', name='状态', exact=True).click()
            page.locator('.ant-select-dropdown:visible .ant-select-item-option-content').filter(has_text=re.compile('^未解决$')).click()
            dialog.get_by_label('选择本行待提交附件').set_input_files({'name': '瓶颈附件.txt', 'mimeType': 'text/plain', 'buffer': b'new row attachment'})
            count = len(writes)
            dialog.get_by_role('button', name='保存台账', exact=True).click()
            expect(page.get_by_text('台账已新增。', exact=True)).to_be_visible()
            assert [path for method, path, body in writes[count:]] == ['/api/km/bn', '/api/km-attachments']
            assert files[-1]['rowKey'] == 'P1-bn-new'
            row = page.get_by_role('row').filter(has_text='浏览器新增瓶颈')
            row.get_by_role('button', name=re.compile(r'^编\s*辑$')).click()
            dialog = page.get_by_role('dialog', name=f'{km.MODULES_BY_KEY["bn"].icon} 项目瓶颈 · P1', exact=True)
            expect(dialog.get_by_text('📎 瓶颈附件.txt', exact=True)).to_be_visible()
            with page.expect_download() as download:
                dialog.get_by_role('button', name='下载附件 瓶颈附件.txt', exact=True).click()
            assert download.value.suggested_filename == '瓶颈附件.txt'
            dialog.get_by_role('button', name='删除附件 瓶颈附件.txt', exact=True).click()
            confirm = page.get_by_role('dialog', name='删除附件“瓶颈附件.txt”？', exact=True)
            capture_state(page, OUT, 'delete-attachment-confirm')
            confirm.get_by_role('button', name='删除附件', exact=True).click()
            expect(dialog.get_by_text('📎 瓶颈附件.txt', exact=True)).not_to_be_visible()
            assert not any(item['rowKey'] == 'P1-bn-new' for item in files)
            dialog.get_by_role('textbox', name='牵头人', exact=True).fill('更新负责人')
            dialog.get_by_role('button', name='保存台账', exact=True).click()
            expect(page.get_by_text('台账已保存。', exact=True)).to_be_visible()
            assert next(item for item in rows[('P1', 'bn')] if item['rowKey'] == 'P1-bn-new')['owner'] == '更新负责人'
            row.get_by_role('button', name=re.compile(r'^编\s*辑$')).click()
            dialog = page.get_by_role('dialog', name=f'{km.MODULES_BY_KEY["bn"].icon} 项目瓶颈 · P1', exact=True)
            dialog.get_by_role('button', name='删除本行', exact=True).click()
            confirm = page.get_by_role('dialog', name='删除这一行？', exact=True)
            capture_state(page, OUT, 'delete-ledger-confirm')
            count = len(writes)
            confirm.get_by_role('button', name=re.compile(r'取\s*消')).click()
            assert len(writes) == count
            dialog.get_by_role('button', name='删除本行', exact=True).click()
            page.get_by_role('dialog', name='删除这一行？', exact=True).get_by_role('button', name='删除本行', exact=True).click()
            expect(row).not_to_be_visible()
            assert not any(item['rowKey'] == 'P1-bn-new' for item in rows[('P1', 'bn')])
            go('frm')
            expect(page.get_by_role('button', name='保存处方档案')).to_be_visible()
            page.get_by_role('button', name='移除反应步骤', exact=True).first.click()
            page.get_by_role('button', name='保存处方档案', exact=True).click()
            expect(page.get_by_text('处方档案已保存。', exact=True)).to_be_visible()
            assert [step['rowKey'] for step in profiles['P1']['steps']] == ['P1-step-2']
            page.get_by_label('本步骤附件上传').set_input_files({'name': '步骤附件.txt', 'mimeType': 'text/plain', 'buffer': b'step 2 only'})
            expect(page.get_by_text('📎 步骤附件.txt', exact=True)).to_be_visible()
            assert files[-1]['sectionKey'] == 'step:P1-step-2'
            page.get_by_role('button', name='生成标准清单', exact=True).click()
            preview = page.get_by_role('dialog', name='生成标准清单', exact=True)
            expect(preview).to_contain_text('将生成 3 条标准清单，替换当前 1 条记录')
            capture_state(page, OUT, 'template-generate-confirm')
            preview.get_by_role('button', name=re.compile(r'取\s*消')).click()
            expect(preview).not_to_be_visible()
            assert not any(path == '/api/km/templates/generate' for method, path, body in writes)
            page.get_by_role('button', name='生成标准清单', exact=True).click()
            page.get_by_role('dialog', name='生成标准清单').get_by_role('button', name='确认生成', exact=True).click()
            expect(page.get_by_text('标准清单已生成。', exact=True)).to_be_visible()
            assert len(rows[('P1', 'frm')]) == 3
            expect(page.get_by_text('批次 1', exact=False)).to_be_visible()
            expect(page.get_by_role('button', name='恢复生成前清单', exact=True)).to_have_count(0)
            go('fda')
            date_field = page.get_by_label('预计检查日', exact=True)
            expect(date_field).to_have_attribute('type','date')
            try: date_field.fill('2026-02-31')
            except Exception as failure:
                assert 'Malformed value' in str(failure), failure
            assert date_field.input_value() != '2026-02-31'
            assert not any(path == '/api/km-extra/fda' and method == 'PUT' for method, path, body in writes)
            date_field.fill('2026-12-12')
            page.get_by_role('button', name='保存检查信息', exact=True).click()
            expect(page.get_by_text('检查信息已保存。', exact=True)).to_be_visible()
            assert fda['P1']['insp_date'] == '2026-12-12'
            go('stb')
            expect(page.get_by_role('img', name='含量稳定性趋势')).to_be_visible()
            assert page.get_by_role('img', name='含量稳定性趋势').locator('circle').count() == 2
            page.get_by_role('button', name='记录异常、原因与处置').click()
            analysis = page.get_by_role('dialog', name='趋势异常与原因分析')
            analysis.get_by_role('textbox', name='异常现象').fill('<script>合成异常</script>')
            analysis.get_by_role('button', name=re.compile(r'^保\s*存$')).click()
            expect(page.get_by_text(re.compile('异常：<script>合成异常</script>'))).to_be_visible()
            assert page.locator('main script').count() == 0
            wb = Workbook(); ws = wb.active; ws.append(['试验条件', '批号', '指标', '单位', '时间点(月)', '数值', '标准下限', '标准上限']); ws.append(['长期试验 / 10mg', 'B1', '含量', '%', 6, 7, 0, 12]); buffer = BytesIO(); wb.save(buffer)
            payload = {'name': '合成稳定性.xlsx', 'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'buffer': buffer.getvalue()}
            page.get_by_label('导入稳定性Excel').set_input_files(payload)
            preview = page.get_by_role('dialog', name='确认导入检测数据')
            expect(preview).to_contain_text('预检通过：新增 1 点，更新 0 点')
            capture_state(page, OUT, 'stability-import-confirm')
            preview.get_by_role('button', name='取消导入', exact=True).click()
            assert not any(path == '/api/km-extra/stability/import' for method, path, body in writes)
            page.get_by_label('导入稳定性Excel').set_input_files(payload)
            page.get_by_role('dialog', name='确认导入检测数据').get_by_role('button', name='确认导入检测数据').click()
            expect(page.get_by_role('img', name='含量稳定性趋势').locator('circle')).to_have_count(3)
            page.get_by_role('button', name='到期预警', exact=True).click()
            drawer = page.get_by_role('dialog', name='到期与超期事项')
            drawer.get_by_role('button',name=re.compile(r'^全部项目 \d+$')).click()
            expect(drawer.get_by_role('button',name=re.compile(r'^全部项目 \d+$'))).to_have_class(re.compile('ant-btn-primary'))
            drawer.get_by_text(re.compile('P2.*已逾期0.*临期1')).click()
            capture_state(page, OUT, 'alerts-populated')
            drawer.get_by_role('button', name='定位台账', exact=True).last.click()
            expect(page.locator('tr.km-highlighted-row')).to_have_attribute('data-km-row', 'P2-ref-1')
            assert not errors and not unexpected, (errors, unexpected)
            assert not any('/internal/' in path or '/api/ai/' in path for method, path, query in calls)
            result = {'checks': ['真实十四专项元数据字段', '台账按需读取', '零自动业务写入', '新行待附件取消零上传', '台账新增修改删除与取消零写入', '附件原预览下载和删除', '步骤删除后附件稳定绑定', '模板预览取消零生成', '清单生成和批次记录', 'FDA日期控件拒绝无效日期', '稳定性曲线含零点', '分析安全文本', 'Excel预检取消零导入', '检测点导入后曲线刷新', '预警跨项目定位', '三种宽度'],
                      'visual_cases':visual_cases,'synthetic_writes': len(writes), 'page_errors': errors, 'console_errors': console_errors, 'unexpected_requests': unexpected}
            (OUT / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
            print('Ant Design key metrics browser checks: PASS'); print(json.dumps(result, ensure_ascii=False))
        except Exception:
            page.screenshot(path=str(OUT / 'failure.png'), full_page=True)
            print(json.dumps({'page_errors': errors, 'console_errors': console_errors, 'unexpected': unexpected}, ensure_ascii=False)); raise
        finally: browser.close()


if __name__ == '__main__': main()
