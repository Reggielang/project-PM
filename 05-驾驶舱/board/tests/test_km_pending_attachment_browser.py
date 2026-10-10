"""Browser check for selecting a new row's files before saving it."""
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    static = Path(__file__).resolve().parents[1] / "static"
    meta = {
        "projects": [{"code": "AB300", "name": "Browser test"}],
        "modules": [{
            "key": "bn", "title": "Bottleneck", "icon": "x", "enabled": True,
            "fields": [{"key": "title", "label": "Title", "kind": "text", "required": True}],
            "chain": [], "anchorLabel": "Date", "anchorField": "date",
        }],
        "scope": "all",
    }
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 850})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_content(
            '<style>#top{display:flex;align-items:center;height:50px}'
            '#mask:not(.on){display:none}</style>'
            '<div id="top"><button id="btnDv">Actions</button></div>'
            '<div id="nav"></div><div id="pgTitle"></div><div id="wrap"></div>'
            '<div id="mask"><div id="modal"></div></div>'
        )
        page.evaluate("""meta => {
          window.__BRIDGE__ = {bootstrap:{flags:{edit:true}}};
          window.NAV = [{k:'overview',t:'Overview',i:'o'}, {k:'data',t:'Data',i:'o'}];
          window.S = {page:'overview'};
          window.render = function(){ document.querySelector('#wrap').textContent = 'Overview'; };
          window.modal = function(title, html){
            document.querySelector('#modal').innerHTML = '<h2>' + title + '</h2>' + html;
            document.querySelector('#mask').classList.add('on');
          };
          window.closeModal = function(){ document.querySelector('#mask').classList.remove('on'); };
          window.__test = {rows:[], files:[], writes:[], failUploadOnce:false, messages:[]};
          window.toast = function(message){ window.__test.messages.push(message); };
          window.fetch = function(path, options){
            options = options || {};
            var method = options.method || 'GET', body = options.body && JSON.parse(options.body);
            var test = window.__test, result = {}, status = 200;
            if (method !== 'GET') test.writes.push({path:path,method:method,body:body});
            if (path === '/api/km/meta') result = meta;
            else if (path === '/api/alerts') result = {alerts:[],counts:{badge:0}};
            else if (path.indexOf('/api/km/bn?') === 0) result = {rows:test.rows};
            else if (path === '/api/km/bn' && method === 'POST') {
              var rowKey = 'rk' + (test.rows.length + 1);
              var row = Object.assign({rowKey:rowKey,code:body.code},body.values);
              test.rows.push(row); result = {rowKey:rowKey,row:row};
            } else if (path.indexOf('/api/km/bn/') === 0 && method === 'PATCH') {
              result = {rowKey:path.split('/').pop()};
            } else if (path.indexOf('/api/km-attachments?') === 0) {
              var params = new URLSearchParams(path.split('?')[1]);
              result = {files:test.files.filter(f => f.rowKey === params.get('rowKey'))};
            } else if (path === '/api/km-attachments' && method === 'POST') {
              if (test.failUploadOnce) {
                test.failUploadOnce = false; status = 503; result = {detail:'simulated upload failure'};
              } else {
                test.files.push({id:test.files.length+1,rowKey:body.rowKey,filename:body.filename,
                  mime:body.mime,size:10,uploadedBy:'Tester',uploadedAt:'now'});
                result = {id:test.files.length};
              }
            }
            return Promise.resolve({ok:status===200,status:status,json:()=>Promise.resolve(result)});
          };
        }""", meta)
        page.add_script_tag(path=str(static / "km-extra.js"))
        page.add_script_tag(path=str(static / "km.js"))
        page.locator('#nav .nv[data-k="km"]').click()
        page.locator('#kmMatrix .kmc[data-k="bn"]').click()
        page.locator("#kmAdd").click()
        assert page.locator("#modal .kmx-att-pending input[type=file]").count() == 1
        assert page.get_by_text("保存本行后可上传附件。").count() == 0
        assert page.get_by_text("保存即写入服务器并留痕").count() == 0
        page.locator('#modal [data-f="title"]').fill("First row")
        page.locator('#modal .kmx-att-pending input[type=file]').set_input_files({
            "name": "evidence.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4\nfixture"
        })
        assert page.locator("#kmxPendingFiles").get_by_text("evidence.pdf").count() == 1
        assert page.evaluate("window.__test.writes.length") == 0
        page.locator("#kmSave").click()
        page.wait_for_function("window.__test.files.length === 1")
        page.locator("#mask").wait_for(state="hidden")
        assert page.evaluate("window.__test.files[0].rowKey") == "rk1"
        assert page.evaluate("window.__test.writes.map(w => w.path)") == [
            "/api/km/bn", "/api/km-attachments"
        ]
        page.locator("#kmLedger .kmrow").first.click()
        page.locator("#modal .kmx-file-list").get_by_text("evidence.pdf").wait_for()
        page.evaluate("window.closeModal()")
        print("new row: file selected before save, then uploaded to row rk1")

        page.locator("#kmAdd").click()
        page.locator('#modal [data-f="title"]').fill("Retry row")
        page.locator('#modal .kmx-att-pending input[type=file]').set_input_files({
            "name": "retry.pdf", "mimeType": "application/pdf", "buffer": b"%PDF-1.4\nfixture"
        })
        page.evaluate("window.__test.failUploadOnce = true")
        page.locator("#kmSave").click()
        page.locator("#kmUploadError:not([hidden])").wait_for()
        assert page.locator("#kmxPendingFiles").get_by_text("retry.pdf").count() == 1
        assert page.evaluate("window.__test.rows.length") == 2
        assert page.locator("#kmSave").is_enabled()
        page.locator("#kmSave").click()
        page.wait_for_function("window.__test.files.length === 2")
        page.locator("#mask").wait_for(state="hidden")
        assert page.evaluate("window.__test.files[1].rowKey") == "rk2"
        assert page.evaluate("window.__test.writes.filter(w => w.path === '/api/km/bn').length") == 2
        assert page.evaluate("window.__test.writes.filter(w => w.method === 'PATCH').length") == 1
        assert not errors, errors
        print("upload failure: file retained; retry used PATCH, no duplicate row; page_errors 0")
        browser.close()


if __name__ == "__main__":
    main()
