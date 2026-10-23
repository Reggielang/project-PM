# -*- coding: utf-8 -*-
"""真实页面与Edge；合成数据接管所有网络，不能写业务库。"""
import sys
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect
BOARD=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BOARD))
from tests.monthly_report_browser_check import fixture
from data.board_html import render_board,read_static
from data.projects import with_team,clean_new_project
from data import km
from api.routes_board import build_bootstrap
from auth.permissions import BoardGrant,PERM_VIEW_OWN,PERM_EDIT_EXPORT
from auth.session import Principal


def main():
    output=BOARD/"_work"/"project-owners-check"
    output.mkdir(parents=True,exist_ok=True)
    data,bridge=fixture()
    data["monthly"]=[]
    bridge["rowKeys"]["monthly"]=[]; bridge["rowVersions"]["monthly"]=[]
    requests,errors=[],[]
    rows={m.key:[dict(code="P1",rowKey=m.key+"-1",batch_no="原批号",exp_date="2027-01-31")] for m in km.MODULES}
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,channel="msedge")
        try:
            page=browser.new_page(viewport={"width":1600,"height":950})
            page.set_default_timeout(7000)
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("dialog",lambda d:d.accept())
            def route_handler(route):
                req=route.request; path=urlparse(req.url).path
                body=req.post_data_json if req.method not in ["GET","HEAD"] else None
                requests.append(dict(path=path,method=req.method,body=body))
                if path=="/": route.fulfill(content_type="text/html",body=render_board(data,bridge))
                elif path.startswith("/static/"):
                    source=read_static(path.rsplit("/",1)[-1]); assert source,path
                    route.fulfill(content_type=source[1],body=source[0])
                elif path=="/api/edits":
                    for change in body["changes"]:
                        i=bridge["rowKeys"][change["dataset"]].index(change["rowKey"])
                        row=data[change["dataset"]][i]
                        row.update(change["patch"])
                        if change["dataset"]=="projects": row.update(with_team(row))
                        bridge["rowVersions"][change["dataset"]][i]+=1
                    route.fulfill(json={"payload":{"data":data,"rowKeys":bridge["rowKeys"],"rowVersions":bridge["rowVersions"]}})
                elif path=="/api/projects" and req.method=="POST":
                    row=clean_new_project(body["payload"]); data["projects"].append(row)
                    bridge["rowKeys"]["projects"].append(row["code"]); bridge["rowVersions"]["projects"].append(1)
                    route.fulfill(json={"code":row["code"]})
                elif path=="/api/km/meta":
                    route.fulfill(json={"modules":[km.module_meta(m) for m in km.MODULES],
                        "projects":[{"code":"P1","name":"合成验证项目","owner":data["projects"][0]["owner"]}],
                        "counts":{},"scope":"own","canEdit":bridge["bootstrap"]["flags"]["edit"]})
                elif path=="/api/alerts": route.fulfill(json={"alerts":[],"counts":{}})
                elif path.startswith("/api/km/templates"): route.fulfill(json={"batches":[]})
                elif path.startswith("/api/km/"):
                    module=path.split("/")[3]
                    if req.method=="PATCH":
                        rows[module][0].update(body["values"]); route.fulfill(json={"rowKey":rows[module][0]["rowKey"],"row":rows[module][0]})
                    else: route.fulfill(json={"rows":rows[module]})
                elif path.startswith("/api/km-attachments"): route.fulfill(json={"files":[]})
                elif path.startswith("/api/ai/analysis"): route.fulfill(json={"content":None})
                else: route.fulfill(json={"items":[],"total":0,"files":[]})
            page.route("**/*",route_handler)
            page.goto("http://pm-owners.test/",wait_until="networkidle")
            page.locator("a.glink").filter(has_text="项目主数据底单").click()
            widget=page.locator('[data-gk="owner"]').first.locator("..")
            widget.get_by_role("button").click()
            widget.locator("label.mrow").filter(has_text="李四").get_by_role("checkbox").check()
            expect(page.locator(".gstat")).to_contain_text("1 处改动未保存")
            assert not [r for r in requests if r["path"]=="/api/edits"]
            page.screenshot(path=str(output/"owner-grid-before-save.png"))
            page.locator("#gsave button").last.click()
            expect(page.locator('[data-gk="owner"]').first).to_have_value("张三、李四")
            assert data["projects"][0]["team"]==["张三","李四"]
            print("grid owner multi-select / explicit save / team dedup: PASS",flush=True)

            page.locator('#nav .nv[data-k="staff"]').click()
            for name in ["张三","李四"]:
                person=page.locator('.tw[data-tbl="ppl"] tbody tr').filter(has=page.get_by_text(name,exact=True))
                expect(person.locator("td").nth(5)).to_have_text("2")
            page.locator('#nav .nv[data-k="data"]').click()
            page.locator("a.glink").filter(has_text="项目主数据底单").click()
            print("each co-owner retains personal goal counts: PASS",flush=True)

            page.locator(".gtbl tbody tr").first.get_by_role("button",name="编辑",exact=True).click()
            picker=page.locator("#ep_owner").locator("..")
            picker.get_by_role("button").click()
            picker.locator("label.mrow").filter(has_text="李四").get_by_role("checkbox").uncheck()
            expect(page.locator("#ep_owner")).to_have_value("张三")
            page.locator("#modal").get_by_role("button",name="取消",exact=True).click()
            assert data["projects"][0]["owner"]=="张三、李四"
            page.get_by_role("button",name="+ 新增项目",exact=True).click()
            page.locator("#gn_code").fill("CO-NEW"); page.locator("#gn_name").fill("多人负责项目")
            page.locator("#gn_dept").select_option(label="化学研究一室")
            picker=page.locator("#gn_owner").locator("..")
            picker.get_by_role("button").click()
            for person in ["张三","李四"]:
                picker.locator("label.mrow").filter(has_text=person).get_by_role("checkbox").check()
            with page.expect_navigation(wait_until="networkidle"):
                page.locator("#modal").get_by_role("button",name="新增",exact=True).click()
            assert data["projects"][1]["owner"]=="张三、李四"
            print("edit form cancel / create multi-owner / reload persisted selections: PASS",flush=True)

            # 原项目总览编辑入口仍使用原表单保存，验证渲染前的团队计算。
            page.evaluate("editProject('P1')")
            picker=page.locator("#ep_owner").locator("..")
            picker.get_by_role("button").click()
            picker.locator("label.mrow").filter(has_text="李四").get_by_role("checkbox").uncheck()
            picker.locator("label.mrow").filter(has_text="王五").get_by_role("checkbox").check()
            page.locator("#modal").get_by_role("button",name="保存",exact=True).click()
            page.wait_for_load_state("networkidle")
            assert page.evaluate("D.projects[0].team")==["张三","王五","李四"]
            # 李四仍是工艺人员，不能因为移除负责人就取消其原有团队可见范围。
            page.evaluate("D.projects[0].owner='张三、李四';D.projects[0].team=[];__PMB__.FLAGS.viewAll=false;S.role='项目负责人';S.person='李四';render()")
            assert page.evaluate("visProjects().map(p=>p.code)")==["P1","CO-NEW"]
            print("native editor team / second owner own-scope visibility without team cache: PASS",flush=True)

            data["projects"][0].update(owner="张三、李四",team=[])
            grant=BoardGrant(user_id="owner-second",display_name="李四",role="项目负责人",board_role="项目负责人",
                             permissions=frozenset([PERM_VIEW_OWN,PERM_EDIT_EXPORT]))
            bridge["bootstrap"]=build_bootstrap(Principal("owner-second","李四"),grant)
            bridge["state"].update(page="km")
            page.reload(wait_until="networkidle")
            assert page.evaluate("S.role")=="项目负责人" and page.evaluate("S.person")=="李四"
            expect(page.locator("#kmLedger .kmrow")).to_have_count(1)
            for module in [m.key for m in km.MODULES]:
                page.locator('#kmMatrix .kmc[data-k="'+module+'"]').click()
                expect(page.locator("#kmLedger .kmrow")).to_have_count(1)
                page.locator("#kmLedger .km-edit").first.click()
                expect(page.locator("#kmSave")).to_be_visible()
                page.evaluate("closeModal()")
            page.locator('#kmMatrix .kmc[data-k="ref"]').click()
            page.locator("#kmLedger .km-edit").first.click()
            page.locator('#modal [data-f="batch_no"]').fill("负责人更新批号")
            page.locator("#kmSave").click()
            expect(page.locator("#kmLedger")).to_contain_text("负责人更新批号")
            assert len([r for r in requests if r["method"]=="PATCH" and r["path"]=="/api/km/ref/ref-1"])==1
            page.screenshot(path=str(output/"km-owner-edit-button.png"),full_page=True)
            print("project owner: all 14 ledger edit buttons / one-click open / save and refresh: PASS",flush=True)
            grant=BoardGrant(user_id="owner-readonly",display_name="李四",role="项目负责人",board_role="项目负责人",
                             permissions=frozenset([PERM_VIEW_OWN]))
            bridge["bootstrap"]=build_bootstrap(Principal("owner-readonly","李四"),grant)
            page.reload(wait_until="networkidle")
            expect(page.locator("#kmLedger .kmrow")).to_have_count(1)
            assert page.locator("#kmLedger .km-edit").count()==0
            assert page.locator("#kmAdd").count()==0
            page.locator("#kmLedger .kmrow").first.click()
            assert page.locator("#kmSave").count()==0
            assert not errors,errors
            print("read-only hides write controls / no unexpected page errors: PASS",flush=True)
        finally: browser.close()


if __name__=="__main__": main()
