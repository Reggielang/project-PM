# -*- coding: utf-8 -*-
"""认证页面真实浏览器检查，SDK、登录交换及退出均为本地响应桩。"""
import json
from playwright.sync_api import sync_playwright, expect
from ant_business_browser_check import BASE, ROOT, fixture


def main():
    console_errors = []
    output = ROOT / 'output/ant-design-frontend/auth'
    output.mkdir(parents=True, exist_ok=True)
    source = fixture()
    source['context']['bootstrap']['allPages'] = list(source['context']['bootstrap']['allowedPages'])
    errors, calls = [], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge', headless=True)
        def open_mode(mode, sdk=False):
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('console', lambda message: console_errors.append(message.text) if message.type == 'error' else None)
            if sdk:
                page.add_init_script("window.__sdkCalls=[];window.dd={ready:cb=>cb(),runtime:{permission:{requestAuthCode(opts){window.__sdkCalls.push({clientId:opts.clientId,corpId:opts.corpId});opts.onSuccess({code:'synthetic-code'});opts.success({code:'synthetic-code'})}}}};")
            def html(route):
                response = route.fetch()
                entry = json.dumps(mode, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e')
                route.fulfill(response=response, body=response.text().replace('</head>', '<script id="pm-entry" type="application/json">' + entry + '</script></head>'))
            page.route(BASE, html)
            page.route('https://g.alicdn.com/**', lambda route: route.fulfill(body='', content_type='text/javascript'))
            def auth(route):
                calls.append((route.request.method, route.request.url.split('/auth/')[1], route.request.post_data_json))
                route.fulfill(status=503, json={'detail': '合成登录失败，输入未重试'})
            page.route('**/auth/dingtalk/login', auth)
            page.route('**/auth/logout', lambda route: (calls.append((route.request.method, 'logout', None)), route.fulfill(json={'ok': True})))
            page.goto(BASE, wait_until='networkidle')
            return page
        login = open_mode({'kind': 'login', 'clientId': 'synthetic-client', 'corpId': 'synthetic-corp'}, True)
        expect(login.get_by_text('合成登录失败，输入未重试', exact=True)).to_be_visible()
        assert login.evaluate('window.__sdkCalls') == [{'clientId': 'synthetic-client', 'corpId': 'synthetic-corp'}]
        assert calls == [('POST', 'dingtalk/login', {'authCode': 'synthetic-code'})]
        expect(login.get_by_role('link', name='普通浏览器使用钉钉登录')).to_have_attribute('href', '/auth/dingtalk/start')
        login.screenshot(path=str(output / 'login.png'))
        denied = open_mode({'kind': 'denied', 'displayName': '<img src=x onerror=alert(1)>'})
        expect(denied.get_by_text('暂无驾驶舱访问权限', exact=True)).to_be_visible()
        assert denied.locator('img').count() == 0
        denied.screenshot(path=str(output / 'denied.png'))
        whoami = open_mode({'kind': 'whoami', 'bootstrap': source['context']['bootstrap']})
        expect(whoami.get_by_text('驾驶舱权限自检', exact=True)).to_be_visible()
        expect(whoami.get_by_text('IT项目（总览、工程）', exact=True)).to_be_visible()
        expect(whoami.get_by_role('link', name='权限管理', exact=True)).to_have_attribute('href', '/admin/permissions')
        whoami.screenshot(path=str(output / 'whoami.png'), full_page=True)
        for status in (200, 503):
            leaving = open_mode({'kind': 'whoami', 'bootstrap': source['context']['bootstrap']})
            leaving.route('http://127.0.0.1:5196/', lambda route: route.fulfill(body='<main>退出后首页</main>', content_type='text/html; charset=utf-8'))
            leaving.route('**/auth/logout', lambda route: (calls.append(('POST', 'logout', status)), route.fulfill(status=status, json={'detail': 'synthetic logout result'})))
            leaving.get_by_role('button', name='退出登录', exact=True).click()
            expect(leaving.get_by_text('退出后首页', exact=True)).to_be_visible()
        assert not errors, errors
        browser.close()
    result = {'checks': ['真实React登录页与SDK参数', '双SDK回调仅交换一次授权码', '503不自动重试', 'OAuth链接', '拒绝页安全文本', '权限自检及IT双子页', '退出成功与503均返回首页'], 'synthetic_auth_requests': calls, 'page_errors': errors, 'console_errors': console_errors}
    (output / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Ant Design auth browser checks: PASS')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__': main()
