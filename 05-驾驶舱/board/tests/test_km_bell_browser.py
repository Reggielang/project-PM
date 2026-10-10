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
    meta = {
        "projects": projects, "scope": "all", "modules": [{
            "key": "ref", "title": "Equipment", "icon": "x", "enabled": True,
            "fields": [], "chain": [], "anchorLabel": "Date", "anchorField": "date",
        }],
    }
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content(
            '<style>body{margin:0;font:14px Arial}'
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
              path === '/api/alerts' ? {alerts:alerts,counts:{badge:90}} : {rows:[]};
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
        page.locator(".kmal[data-a]").click()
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


if __name__ == "__main__":
    main()
