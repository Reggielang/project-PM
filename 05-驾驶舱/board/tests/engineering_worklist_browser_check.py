# -*- coding: utf-8 -*-
"""工程部单轮浏览器验收；只使用本机pm_engineering_test和合成会话。"""
import io
import json
import os
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from playwright.sync_api import expect, sync_playwright

from auth.session import Principal, SESSION_COOKIE_NAME, encode_session
from config import MYSQL
from db import engine
from scripts.load_engineering_worklist import DEFAULT_SOURCE, parse_workbook
from tests.test_engineering_worklist_mysql import connect, seed


BASE = "http://127.0.0.1:18778"
OUT = Path("_work/engineering-worklist")
DATASET = "engineering_worklist"


def set_policy(permissions, pages):
    with connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET permissions=%s,allowed_pages=%s,version=version+1 WHERE role='工程部'",
                    (json.dumps(permissions),json.dumps(pages)))
        conn.commit()


def verify():
    errors, contexts = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge",headless=True)
        def account(role,suffix="1"):
            uid = role + suffix
            engine.save_user_state(uid,{"page":"engineering"})
            context = browser.new_context(viewport={"width":1440,"height":960})
            context.add_cookies([{"name":SESSION_COOKIE_NAME,"value":encode_session(
                Principal(uid,uid),secret="test-secret",max_age=3600),"url":BASE}])
            contexts.append(context)
            page = context.new_page()
            page.clock.install(time=datetime.fromisoformat("2026-10-26T12:00:00+08:00"))
            page.on("pageerror",lambda exc:errors.append(str(exc)))
            page.on("dialog",lambda dialog:dialog.accept())
            response = page.goto(BASE,wait_until="networkidle")
            assert response.status == 200,(role,response.status)
            return context,page
        try:
            context,page = account("工程部")
            expect(page.locator('#pgTitle')).to_have_text('工程部')
            expect(page.locator('#gridBody tbody tr')).to_have_count(3)
            assert page.locator('[data-gk="owner"]').first.evaluate('(node)=>node.tagName') == 'INPUT'
            assert page.locator('[data-gk="workItem"]').first.evaluate('(node)=>node.tagName') == 'TEXTAREA'
            assert page.locator('[data-gk="dueText"]').nth(1).input_value() == '2025.04.30（TBD）'
            page.screenshot(path=str(OUT/'engineering-desktop.png'),full_page=True)
            page.set_viewport_size({"width":390,"height":844})
            assert page.locator('#gridBox .gwrap').evaluate('(n)=>n.scrollWidth>n.clientWidth')
            page.screenshot(path=str(OUT/'engineering-mobile.png'),full_page=True)
            page.set_viewport_size({"width":1440,"height":960})
            print('工程页、源表原文、长文本控件与窄屏横向滚动通过',flush=True)

            field = page.locator('[data-gk="progressNote"]').first
            key = field.get_attribute('data-grk')
            field.fill('浏览器验收\n<script>window.ENGINEERING_XSS=1</script>')
            field.blur()
            with page.expect_response(lambda r:r.url.endswith('/api/edits') and r.request.method=='POST') as saved:
                page.locator('#gsave button').filter(has_text='保存').click()
            assert saved.value.status == 200,saved.value.text()
            expect(page.locator('#gsave')).not_to_contain_text('处改动未保存')
            assert page.evaluate('window.ENGINEERING_XSS') is None
            page.get_by_role('button',name='修改历史',exact=True).first.click()
            expect(page.locator('.engineering-history-entry')).not_to_have_count(0)
            page.evaluate('closeModal()')
            page.get_by_role('button',name='+ 新增一行',exact=True).click()
            expect(page.locator('#gn_id')).to_have_count(0)
            page.locator('#gn_workItem').fill('浏览器新增工作项')
            with page.expect_response(lambda r:r.url.endswith('/api/rows') and r.request.method=='POST') as created:
                page.locator('#gNewGo').click()
            assert created.value.status == 200,created.value.text()
            expect(page.locator('#gridBody tbody tr')).to_have_count(4)
            new_key = created.value.json()['rowKey']
            page.reload(wait_until='networkidle')
            assert page.locator('[data-grk="'+new_key+'"] [data-gk="id"]').count() == 0

            with page.expect_download(), page.expect_response(lambda r:r.url.endswith('/api/files') and r.request.method=='POST') as exported:
                page.get_by_role('button',name='⬇ 导出 Excel',exact=True).click()
            assert exported.value.status == 200,exported.value.text()
            file_id = exported.value.json()['fileId']
            assert exported.value.request.post_data_json['filename'] == '底单_工程部工作清单_2026-10-26.csv'
            response = context.request.get(BASE+f'/api/files/{file_id}?fmt=xlsx')
            workbook = load_workbook(io.BytesIO(response.body()),data_only=True)
            values = list(workbook.active.values)
            assert len(values)==5 and len(values[0])==11 and '记录标识' in values[0]
            assert float(values[1][values[0].index('完成比例(%)')]) == 50
            workbook.close()
            csv = context.request.get(BASE+f'/api/files/{file_id}?fmt=csv').body().decode('utf-8-sig')
            page.get_by_role('button',name='⬆ 导入 CSV',exact=True).click()
            page.locator('#impText').fill(csv)
            with page.expect_response(lambda r:r.url.endswith('/api/datasets/'+DATASET) and r.request.method=='PUT') as imported:
                page.get_by_role('button',name='合并导入',exact=True).click()
            assert imported.value.status == 200,imported.value.text()
            page.wait_for_load_state('networkidle')
            expect(page.locator('#gridBody tbody tr')).to_have_count(4)
            assert context.request.get(BASE+'/api/datasets').json()[DATASET][0]['progressPct']==50
            duplicate = page.evaluate("csvForType('工程部工作清单',[D.engineering_worklist[0],D.engineering_worklist[0]])")
            page.get_by_role('button',name='⬆ 导入 CSV',exact=True).click()
            page.locator('#impText').fill(duplicate)
            with page.expect_response(lambda r:r.url.endswith('/api/datasets/'+DATASET) and r.request.method=='PUT') as rejected:
                page.get_by_role('button',name='合并导入',exact=True).click()
            assert rejected.value.status == 422,rejected.value.text()
            assert len(context.request.get(BASE+'/api/datasets').json()[DATASET])==4
            page.evaluate('closeModal()')
            page.get_by_role('button',name='删除',exact=True).last.click()
            page.get_by_role('button',name='取消',exact=True).click()
            expect(page.locator('#gridBody tbody tr')).to_have_count(4)
            page.get_by_role('button',name='删除',exact=True).last.click()
            page.locator('#gDelGo').click()
            expect(page.locator('#gridBody tbody tr')).to_have_count(3)
            print('新增、保存、历史、真实xlsx往返、重复ID拒绝及软删确认通过',flush=True)

            _,admin_page = account('Admin')
            admin_page.locator('#nav .nv[data-k="data"]').click()
            admin_page.get_by_text('工程部工作清单',exact=True).click()
            expect(admin_page.locator('#gridBody tbody tr')).to_have_count(3)
            assert admin_page.locator('[data-gk="progressNote"]').first.input_value().startswith('浏览器验收')
            admin_page.goto(BASE+'/admin/permissions',wait_until='networkidle')
            admin_page.locator('#roles button').filter(has_text='工程部').click()
            expect(admin_page.locator('#role-title')).to_have_text('工程部')
            checkbox = admin_page.locator('input[name="page"][value="engineering"]')
            expect(checkbox).to_be_checked()
            admin_page.locator('#save-role').click()
            expect(admin_page.locator('#save-role-dialog')).to_be_visible()
            admin_page.get_by_role('button',name='知道了',exact=True).click()
            admin_page.reload(wait_until='networkidle')
            admin_page.locator('#roles button').filter(has_text='工程部').click()
            expect(admin_page.locator('#role-title')).to_have_text('工程部')
            expect(admin_page.locator('input[name="page"][value="engineering"]')).to_be_checked()
            admin_page.screenshot(path=str(OUT/'engineering-permissions.png'),full_page=True)
            for role in ('IT部','PMO'):
                denied,denied_page = account(role)
                expect(denied_page.locator('#nav .nv[data-k="engineering"]')).to_have_count(0)
                assert not denied_page.evaluate('window.__DATA__.engineering_worklist.length')
                assert denied.request.get(BASE+f'/api/engineering-worklist/{key}/history').status==403
                assert denied.request.get(BASE+f'/api/files/{file_id}').status==404
            set_policy(['查看本人项目'],['engineering','data'])
            readonly,readonly_page = account('工程部','2')
            expect(readonly_page.locator('#gridBody tbody tr')).to_have_count(3)
            expect(readonly_page.locator('#gridBody input,#gridBody textarea')).to_have_count(0)
            assert readonly.request.post(BASE+'/api/rows',data={"dataset":DATASET,"payload":{"workItem":"越权"}}).status==403
            set_policy(['查看本人项目','编辑/导出'],['data'])
            assert context.request.get(BASE+f'/api/engineering-worklist/{key}/history').status==403
            assert context.request.get(BASE+f'/api/files/{file_id}').status==404
            page.reload(wait_until='networkidle')
            expect(page.locator('#nav .nv[data-k="engineering"]')).to_have_count(0)
            logs = engine.fetch_action_log('',everyone=True)
            assert any(r.get('act')=='底单网格编辑' and '进度说明' in r.get('det','') and key in r.get('det','') for r in logs)
            assert not errors,errors
            result={"state":"PASS","sourceRows":3,"standardColumns":11,"pageerror":len(errors),
                    "checked":"双入口、填报、历史、导入导出、取消/确认删除、管理保存回显、独立权限、只读及旧会话撤权"}
            (OUT/'browser-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps(result,ensure_ascii=False),flush=True)
        finally:
            for context in contexts:
                context.close()
            browser.close()


def main():
    if (not os.environ.get('PM_ACCESS_TEST_PORT') or MYSQL['db']!='pm_engineering_test' or
            MYSQL['host']!='127.0.0.1' or MYSQL['port']!=int(os.environ['PM_ACCESS_TEST_PORT'])):
        raise RuntimeError('只允许本机pm_engineering_test，服务与隔离库端口必须一致')
    engine.get_conn=connect
    seed()
    rows,_=parse_workbook(DEFAULT_SOURCE)
    engine.initialize_engineering_worklist(rows)
    engine.create_dataset_row('meta','meta',{'asOf':'2026-10','msName':{},'subtypes':{'制剂':[],'原料药':[]},'issueCats':[],'directors':{}},'test')
    OUT.mkdir(parents=True,exist_ok=True)
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',18778))==0:
            raise RuntimeError('18778端口已被使用')
    with (OUT/'browser-server.log').open('w',encoding='utf-8') as log:
        server=subprocess.Popen([sys.executable,'-m','uvicorn','api.main:app','--host','127.0.0.1','--port','18778','--no-access-log'],
                                stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            for _ in range(300):
                if server.poll() is not None:
                    raise RuntimeError('验收服务启动失败，查看browser-server.log')
                with socket.socket() as probe:
                    if probe.connect_ex(('127.0.0.1',18778))==0:
                        break
                time.sleep(0.1)
            else:
                raise RuntimeError('验收服务启动超时')
            verify()
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__=='__main__':
    main()
