# -*- coding: utf-8 -*-
"""本机固定隔离库的人效比浏览器验收，使用合成账号和会话。"""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from api import deps
from auth.identity import DepartmentResolver
from auth.session import Principal, SESSION_COOKIE_NAME, encode_session
from config import MYSQL
from data import staff_efficiency as staff
from db import engine
from tests.test_staff_efficiency_mysql import connect, seed, TEST_DATABASE

BASE = "http://127.0.0.1:18779"
OUT = Path("_work/staff-efficiency")


def guard():
    if (MYSQL["host"] != "127.0.0.1" or MYSQL["db"] != TEST_DATABASE or
            MYSQL["port"] != int(os.environ["PM_ACCESS_TEST_PORT"])):
        raise RuntimeError("只允许本机pm_staff_efficiency_test，禁止对业务库运行浏览器测试")


def serve():
    guard()
    deps.DEPARTMENTS = DepartmentResolver(resolver=lambda people:[
        {"department_name":"化学研究一室","lookup_status":"OK"}])
    import uvicorn
    uvicorn.run("api.main:app",host="127.0.0.1",port=18779,log_level="warning")


def policy(role,permissions,pages):
    with connect() as conn,conn.cursor() as cur:
        cur.execute("UPDATE board_role_policies SET permissions=%s,allowed_pages=%s,version=version+1 WHERE role=%s",
                    (json.dumps(permissions),json.dumps(pages),role))
        conn.commit()


def verify():
    contexts,errors=[],[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel="msedge",headless=True)
        def account(role):
            engine.save_user_state(role,{"page":"staff","f":{}})
            context=browser.new_context(viewport={"width":1440,"height":960})
            context.add_cookies([{"name":SESSION_COOKIE_NAME,"value":encode_session(
                Principal(role,role),secret="test-secret",max_age=3600),"url":BASE}])
            contexts.append(context)
            page=context.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
            response=page.goto(BASE,wait_until="networkidle")
            assert response.status==200,(role,response.status)
            page.get_by_role("button",name="人效比",exact=True).click()
            expect(page.locator('#pgTitle')).to_have_text('人员效率 · 人效比')
            return context,page
        def details(page):return page.locator('[data-tbl="staffRatioDetail"] tbody tr')
        def summary(page):return page.locator('[data-tbl="staffRatioSummary"] tbody tr')
        def project_row(page,code):return details(page).filter(has=page.get_by_text(code,exact=True))
        try:
            admin,page=account('Admin')
            expect(details(page)).to_have_count(66);expect(summary(page)).to_have_count(5)
            page.screenshot(path=str(OUT/'staff-ratio-desktop.png'))
            page.set_viewport_size({"width":390,"height":844})
            assert page.locator('#staff-ratio-summary .tw').evaluate('(n)=>n.scrollWidth>n.clientWidth')
            page.screenshot(path=str(OUT/'staff-ratio-mobile.png'))
            page.set_viewport_size({"width":1440,"height":960})
            summary(page).first.get_by_role('button',name='2.15',exact=True).click()
            expect(details(page)).to_have_count(25)
            summary(page).first.locator('td').nth(5).get_by_role('button').click()
            expect(details(page)).to_have_count(4)
            expect(page.locator('#staff-ratio-detail')).to_contain_text('当前定位：一室 · 发补')
            page.get_by_role('button',name='清除定位',exact=True).click()
            expect(details(page)).to_have_count(66)
            summary(page).first.get_by_role('button',name='一室',exact=True).click()
            page.locator('[data-tbl="staffRatioDetail"] th').filter(has_text='项目代码').click()
            project_row(page,'AB300').get_by_role('button',name='编辑',exact=True).click()
            expect(page.locator('#modal input,#modal textarea')).to_have_count(7)
            page.locator('#sr_workloadFactor').fill('1.2')
            page.locator('#sr_projectTotal').fill('4')
            page.locator('#sr_remark').fill('浏览器验收 <script>window.STAFF_XSS=1</script>')
            with page.expect_response(lambda r:r.url.endswith('/api/edits')) as response:
                page.locator('#sr_save').click()
            assert response.value.status==200,response.value.text()
            expect(details(page)).to_have_count(25)
            expect(summary(page).first.locator('td').nth(9)).to_have_text('23.0')
            expect(summary(page).first.locator('td').nth(10)).to_have_text('2.13')
            assert page.evaluate('window.STAFF_XSS') is None
            page.reload(wait_until='networkidle')
            expect(page.locator('#pgTitle')).to_have_text('人员效率 · 人效比')
            expect(project_row(page,'AB300')).to_contain_text('浏览器验收')
            project_row(page,'AB300').get_by_role('button',name='编辑',exact=True).click()
            page.locator('#sr_formulationPeople').fill('8')
            with page.expect_response(lambda r:r.url.endswith('/api/edits')) as response:page.locator('#sr_save').click()
            assert response.value.status==200
            data=admin.request.get(BASE+'/api/datasets').json()
            ab=next(r for r in data[staff.PROJECTS] if r['sourceCode']=='AB300')
            assert ab['projectTotal']==4 and ab['formulationPeople']==8
            project_row(page,'AB300').get_by_role('button',name='编辑',exact=True).click()
            page.locator('#sr_remark').fill('冲突后保留填写')
            updated=admin.request.post(BASE+'/api/edits',data={"changes":[{"dataset":staff.PROJECTS,
                "rowKey":"一室|AB300","version":3,"patch":{"remark":"其他人先改"}}]})
            assert updated.status==200,updated.text()
            with page.expect_response(lambda r:r.url.endswith('/api/edits')) as response:page.locator('#sr_save').click()
            assert response.value.status==409
            expect(page.locator('#sr_error')).to_be_visible()
            expect(page.locator('#sr_remark')).to_have_value('冲突后保留填写')
            page.get_by_role('button',name='取消',exact=True).click()
            page.locator('#staffNavChildren [data-staff-view="efficiency"]').click()
            expect(page.locator('#pgTitle')).to_have_text('人员效率')
            expect(page.locator('#staff-ratio')).to_have_count(0)
            print('管理员双表、科室/阶段定位、七字段编辑、稳定行键、重算、刷新、人工总人数与409输入保留通过',flush=True)

            director,dpage=account('科室主任')
            expect(details(dpage)).to_have_count(25);expect(summary(dpage)).to_have_count(2)
            assert dpage.evaluate('window.__DATA__.staff_efficiency_projects.every(r=>r.dept==="一室")')
            expect(dpage.get_by_role('button',name='编辑承接情况',exact=True)).to_have_count(1)
            dpage.get_by_role('button',name='编辑承接情况',exact=True).click()
            dpage.locator('#sr_capacityNote').fill('本室可承接1个改良项目')
            with dpage.expect_response(lambda r:r.url.endswith('/api/edits')) as response:dpage.locator('#sr_save').click()
            assert response.value.status==200,response.value.text()
            expect(summary(dpage).first).to_contain_text('本室可承接1个改良项目')
            assert director.request.post(BASE+'/api/edits',data={"changes":[{"dataset":staff.DEPTS,"rowKey":"二室","version":1,"patch":{"capacityNote":"越权"}}]}).status==403
            dpage.screenshot(path=str(OUT/'staff-ratio-director.png'))

            owner,opage=account('项目负责人')
            expect(details(opage)).to_have_count(1);expect(summary(opage)).to_have_count(2)
            expect(opage.locator('#staff-ratio')).to_contain_text('本人项目范围')
            expect(opage.get_by_role('button',name='编辑承接情况',exact=True)).to_have_count(0)
            assert opage.evaluate('JSON.stringify(window.__BRIDGE__.rowKeys.staff_efficiency_projects)')=='["一室|AB300"]'
            assert owner.request.post(BASE+'/api/edits',data={"changes":[{"dataset":staff.DEPTS,"rowKey":"一室","version":2,"patch":{"capacityNote":"越权"}}]}).status==403
            opage.screenshot(path=str(OUT/'staff-ratio-owner.png'))
            policy('项目负责人',['查看本人项目'],['staff','data'])
            opage.reload(wait_until='networkidle')
            expect(opage.get_by_role('button',name='编辑',exact=True)).to_have_count(0)
            assert owner.request.post(BASE+'/api/edits',data={"changes":[{"dataset":staff.PROJECTS,"rowKey":"一室|AB300","version":4,"patch":{"remark":"越权"}}]}).status==403
            policy('项目负责人',['查看本人项目','编辑/导出'],['data'])
            opage.reload(wait_until='networkidle')
            expect(opage.get_by_role('button',name='人效比',exact=True)).to_have_count(0)
            assert not opage.evaluate('window.__DATA__.staff_efficiency_projects.length')
            assert opage.evaluate('window.__BRIDGE__.rowKeys.staff_efficiency_projects') is None
            print('科室主任范围与承接说明、负责人项目范围与总表只读、编辑撤权及旧会话页面撤权通过',flush=True)
            assert not errors,errors
            result={"state":"PASS","sourceRows":66,"departmentRows":4,"pageErrors":len(errors),
                    "roles":["Admin","科室主任","项目负责人"],"expectedConflict":409,"screenshots":4}
            (OUT/'browser-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps(result,ensure_ascii=False),flush=True)
        finally:
            for context in contexts:context.close()
            browser.close()


def main():
    guard();engine.get_conn=connect;seed();engine.initialize_staff_efficiency(staff.read_workbook(staff.DEFAULT_SOURCE))
    OUT.mkdir(parents=True,exist_ok=True)
    with (OUT/'server.log').open('w',encoding='utf-8') as log:
        server=subprocess.Popen([sys.executable,'-m','tests.staff_efficiency_browser_check','--serve'],stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(80):
                try:
                    with socket.create_connection(('127.0.0.1',18779),timeout=0.2):break
                except OSError:
                    if server.poll() is not None:raise RuntimeError((OUT/'server.log').read_text(encoding='utf-8'))
                    time.sleep(0.25)
            else:raise RuntimeError('测试服务启动超时')
            verify()
        finally:server.terminate();server.wait(timeout=10)


if __name__=='__main__':
    if '--serve' in sys.argv:serve()
    else:main()
