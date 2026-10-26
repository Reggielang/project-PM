"""Standalone browser check for the global alert bell; no database needed."""
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    script = Path(__file__).resolve().parents[1] / "static" / "km.js"
    projects = [{"code": f"P{i:02d}", "name": f"Project{i:02d}"} for i in range(45)]
    alerts = [
        {
            "code": project["code"], "level": level, "module": "ref",
            "moduleTitle": "Equipment", "title": project["code"] + level,
            "detail": "fixture", "icon": "x",
        }
        for project in projects for level in ("bad", "warn")
    ]
    alerts.append({
        "code": "P12", "level": "gray", "module": "ref",
        "moduleTitle": "Equipment", "title": "P12 missing date",
        "detail": "fixture", "icon": "x",
    })
    alerts[24]["rowKey"] = "equipment-12"
    alerts[24]["reasons"] = [
        {"level": "bad", "title": "Delivery overdue", "detail": "Need date 2026-09-30"},
        {"level": "warn", "title": "<img src=x onerror=alert(1)>",
         "detail": "Latest step 2026-06-30; next: payment"},
    ]
    meta = {
        "projects": projects, "scope": "all", "modules": [{
            "key": "ref", "title": "Equipment", "icon": "x", "enabled": True,
            "fields": [{"key": "batch_no", "label": "Batch", "kind": "text"}], "chain": [], "anchorLabel": "Date", "anchorField": "date",
        }],
    }
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content(
            '<style>:root{--blue:#2674bd;--line:#d5e5f4;--bad:#dc5656;--warn:#ef9b22;--mut:#718399;--gray:#91a4ba;--txt:#25364b;--xlblue:#edf5fc}body{margin:0;font:14px Arial}'
            '#top{display:flex;align-items:center;justify-content:flex-end;'
            'height:56px;gap:8px;padding:0 20px}</style>'
            '<div id="top"><button id="btnDv">Actions</button></div>'
            '<div id="nav"></div><div id="pgTitle"></div><div id="wrap"></div>'
        )
        page.evaluate("""([meta, alerts]) => {
          window.NAV = [{k:'overview',t:'Overview',i:'o'}, {k:'data',t:'Data',i:'o'}];
          window.S = {page:'overview'};
          window.render = function(){ document.querySelector('#wrap').textContent = 'Overview'; };
          window.fetch = function(path){
            var payload = path === '/api/km/meta' ? meta :
              path === '/api/alerts' ? {alerts:alerts,counts:{badge:90}} : {rows:[
                 {rowKey:'other',batch_no:'Other row'},
                 {rowKey:'equipment-12',batch_no:'Target row'}
               ]};
            return Promise.resolve({ok:true,json:()=>Promise.resolve(payload)});
          };
        }""", [meta, alerts])
        page.add_script_tag(path=str(script))
        page.wait_for_function("document.querySelector('#kmBellCnt').textContent === '90'")

        page.locator("#kmBell").click()
        assert page.locator("#kmAlertSearch").count() == 1
        assert page.locator(".kmag").count() == 45
        assert page.locator(".kmal[data-a]").count() == 0
        print("overview: 90 alerts grouped into 45 collapsed projects")

        page.locator("#kmAlertSearch").fill("Project12")
        assert page.locator(".kmag").count() == 1
        assert page.locator('[data-level="all"]').inner_text().endswith("2")
        page.locator("#kmGrayToggle").click()
        page.locator(".kmag").click()
        assert page.locator(".kmal[data-a]").count() == 3
        page.locator(".kmag").click()
        page.locator('[data-level="bad"]').click()
        assert page.locator(".kmag").count() == 1
        page.locator(".kmag").click()
        assert page.locator(".kmal[data-a]").count() == 1
        assert page.locator(".km-reasons").count() == 1
        page.locator(".km-reasons summary").click()
        assert "Latest step 2026-06-30; next: payment" in page.locator(".km-reasons").inner_text()
        assert page.locator(".km-reasons img").count() == 0
        assert page.locator("#kmPanel").is_visible()
        output = Path("_work/km-alert-completion")
        output.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(output / "merged-reasons.png"))
        page.locator(".kmal[data-a]").click()
        page.wait_for_selector(".km-alert-row")
        assert page.locator(".km-alert-row").inner_text() == "Target row"
        assert page.locator("#kmPanel").is_hidden()
        assert page.locator("#kmProjInput").input_value().startswith("P12")
        print("project search, severity filter, expand, navigation: passed")

        page.locator("#kmBell").click()
        assert page.locator('[data-scope="current"]').get_attribute("aria-pressed") == "true"
        assert page.locator('[data-level="all"]').inner_text().endswith("2")
        assert page.locator(".kmal[data-a]").count() == 2
        assert page.locator("#kmBellCnt").inner_text() == "90"
        print("KM page: current project 2 alerts, global badge 90")

        page.locator('[data-scope="all"]').click()
        assert page.locator(".kmag").count() == 45
        assert not errors, errors
        print("all-project switch: 45 groups; page_errors 0")
        browser.close()
        check_save_refresh(playwright, script)


def check_save_refresh(playwright, script):
    """浏览器提交实际完成日后必须重新拉预警；返回值由真实服务端规则生成。"""
    import datetime as dt
    from data import alerts as rules, km

    rows = [
        dict(rowKey=key, code="AB300", task=title, plan="2020-01-01",
             actual="", status="撰写中")
        for key, title in [("complete-this", "DHF A"), ("keep-open", "DHF B")]
    ]
    def alert_payload(values):
        items = rules.build_alerts({"km_device": [(r["rowKey"], r) for r in values]},
                                   today=dt.date(2026, 10, 26))
        return {"alerts": items, "counts": rules.counts(items)}
    before = alert_payload(rows)
    after = alert_payload([dict(rows[0], actual="2026-10-20"), rows[1]])
    meta = {"projects": [{"code": "AB300", "name": "Test"}], "scope": "all",
            "modules": [km.module_meta(km.MODULES_BY_KEY["dev"])]}
    browser = playwright.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1280, "height": 800})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_content(
        '<style>:root{--blue:#2674bd;--line:#d5e5f4;--bad:#dc5656;--warn:#ef9b22;--mut:#718399;--gray:#91a4ba;--txt:#25364b;--xlblue:#edf5fc}body{margin:0;font:14px Arial}#top{display:flex;justify-content:flex-end;'
        'height:56px;gap:8px;padding:0 20px}#mask{position:fixed;inset:0;background:white;'
        'overflow:auto;z-index:100}#modal{padding:20px}</style>'
        '<div id="top"><button id="btnDv">Actions</button></div>'
        '<div id="nav"></div><div id="pgTitle"></div><div id="wrap"></div>'
    )
    page.evaluate("""([meta,rows,before,after]) => {
      window.NAV=[{k:'overview',t:'Overview',i:'o'},{k:'data',t:'Data',i:'o'}];
      window.S={page:'overview'};
      window.__BRIDGE__={bootstrap:{flags:{edit:true}}};
      window.render=()=>{document.querySelector('#wrap').textContent='Overview'};
      window.modal=(title,body)=>{
        document.body.insertAdjacentHTML('beforeend','<div id="mask" class="on"><div id="modal">'+body+'</div></div>');
      };
      window.closeModal=()=>document.querySelector('#mask').remove();
      window.requests=[];
      var saved=false;
      window.fetch=(path,options)=>{
        window.requests.push({path:path,method:(options||{}).method||'GET',body:(options||{}).body});
        var payload;
        if((options||{}).method==='PATCH'){
          var values=JSON.parse(options.body).values;
          if(path!=='/api/km/dev/complete-this'||values.actual!=='2026-10-20')
            throw new Error('Unexpected write');
          rows[0]=Object.assign({},rows[0],values);
          saved=true; payload={rowKey:rows[0].rowKey};
        }else if(path==='/api/km/meta') payload=meta;
        else if(path==='/api/alerts') payload=saved?after:before;
        else payload={rows:rows};
        return Promise.resolve({ok:true,json:()=>Promise.resolve(payload)});
      };
    }""", [meta, rows, before, after])
    page.add_script_tag(path=str(script))
    page.wait_for_function("document.querySelector('#kmBellCnt').textContent==='2'")
    page.locator("#kmBell").click()
    page.locator(".kmag").click()
    page.locator(".kmal[data-a]").first.click()
    page.wait_for_selector(".km-alert-row")
    assert page.evaluate("requests.every(r=>r.method==='GET')")
    page.locator(".km-alert-row .km-edit").click()
    page.locator('#modal [data-f="actual"]').fill("2026-10-20")
    page.locator("#kmSave").click()
    page.wait_for_function("document.querySelector('#kmBellCnt').textContent==='1'")
    assert page.locator("#mask").count() == 0
    page.locator("#kmBell").click()
    assert page.locator(".kmal[data-a]").count() == 1
    assert "DHF B" in page.locator(".kmal[data-a]").inner_text()
    assert page.evaluate("requests.filter(r=>r.method==='PATCH').length") == 1
    assert page.evaluate("requests.filter(r=>r.path==='/api/alerts').length") >= 2
    assert not errors, errors
    page.screenshot(path="_work/km-alert-completion/save-refresh.png")
    print("save actual completion: badge 2 -> 1; other row retained; 1 PATCH; page_errors 0")
    browser.close()


if __name__ == "__main__":
    main()
