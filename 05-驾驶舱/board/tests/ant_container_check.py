# -*- coding: utf-8 -*-
"""验证本地最终镜像的同源入口；临时容器不接业务库、不发钉钉请求。"""
import json
from pathlib import Path
import re
import subprocess
import time
import uuid

import httpx
from playwright.sync_api import sync_playwright, expect


ROOT = Path(__file__).resolve().parents[3]
IMAGE = 'pm-board-ant-design:verification-20261107'


def docker(*args):
    return subprocess.run(['docker', *args], check=True, capture_output=True, text=True).stdout.strip()


def main():
    name = 'pm-ant-runtime-' + uuid.uuid4().hex[:10]
    container_id = None
    try:
        container_id = docker('run', '-d', '--name', name, '--label', 'codex.task=refactor-frontend-ant-design',
            '-p', '127.0.0.1::8000', '-e', 'BOARD_SESSION_SECRET=synthetic-verification-secret', '-e', 'BOARD_SESSION_SECURE=false',
            '-e', 'DINGTALK_SSO_APP_KEY=synthetic-client', '-e', 'DINGTALK_SSO_APP_SECRET=synthetic-secret',
            '-e', 'DINGTALK_CORP_ID=synthetic-corp', '-e', 'DINGTALK_SSO_REDIRECT_URI=http://127.0.0.1/callback', IMAGE)
        info = json.loads(docker('inspect', name))[0]
        assert info['Id'] == container_id and info['Config']['Labels']['codex.task'] == 'refactor-frontend-ant-design'
        binding = info['NetworkSettings']['Ports']['8000/tcp'][0]
        assert binding['HostIp'] == '127.0.0.1'
        base = 'http://127.0.0.1:' + binding['HostPort']
        for _ in range(30):
            try:
                if httpx.get(base + '/healthz', timeout=2).status_code == 200: break
            except httpx.HTTPError: pass
            time.sleep(1)
        response = httpx.get(base + '/')
        assert response.status_code == 200 and response.headers['Cache-Control'] == 'no-store'
        assert '"kind":"login"' in response.text and 'synthetic-secret' not in response.text
        paths = re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', response.text)
        assert paths and all(path.startswith('/static/ui/assets/') for path in paths)
        assets = []
        for path in paths:
            asset = httpx.get(base + path)
            assert asset.status_code == 200 and 'immutable' in asset.headers['Cache-Control']
            asset.content.decode('utf-8', errors='strict')
            assert not asset.content.startswith(b'\xff\xfe')
            assert b'synthetic-secret' not in asset.content and b'__BRIDGE__' not in asset.content and b'__PMB__' not in asset.content
            assets.append({'path': path, 'bytes': len(asset.content), 'cache': asset.headers['Cache-Control']})
        for path in ['/static/board.html', '/static/bridge-core.js', '/static/km.js', '/static/permissions.html',
                     '/static/ui/.vite/manifest.json', '/static/ui/index.html', '/static/ui/assets/../index.html']:
            assert httpx.get(base + path).status_code == 404, path
        assert httpx.get(base + '/admin/permissions').status_code == 401
        assert httpx.get(base + '/api/ui-context').status_code == 401
        oauth = httpx.get(base + '/auth/dingtalk/start', follow_redirects=False)
        assert oauth.status_code in (302, 303, 307) and oauth.headers['location'].startswith('https://login.dingtalk.com/')
        assert httpx.post(base + '/auth/logout').status_code == 200
        runtime = docker('exec', name, 'python', '-c', "import shutil;assert shutil.which('node') is None;print('Python runtime; no Node executable')")
        errors, failed = [], []
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel='msedge', headless=True)
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('requestfailed', lambda request: failed.append(request.url))
            page.route('https://g.alicdn.com/**', lambda route: route.fulfill(body='', content_type='text/javascript'))
            page.goto(base, wait_until='networkidle')
            expect(page.get_by_role('button', name='钉钉免登', exact=True)).to_be_visible()
            expect(page.get_by_role('link', name='普通浏览器使用钉钉登录')).to_have_attribute('href', '/auth/dingtalk/start')
            output = ROOT / 'output/ant-design-frontend/container'
            output.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(output / 'login.png'))
            assert not errors and not failed, (errors, failed)
            browser.close()
        result = {'image': info['Image'], 'assets': assets, 'runtime': runtime, 'checks': ['Linux产物可解码', '真实生产包浏览器渲染', '同源静态资源', 'HTML no-store/哈希资源immutable', '旧V6入口404', '匿名管理及快照401', 'OAuth只检查跳转不访问钉钉', '无Node运行服务'], 'page_errors': errors, 'failed_requests': failed}
        (output / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print('Ant Design final container checks: PASS')
        print(json.dumps(result, ensure_ascii=False))
    finally:
        if container_id:
            info = json.loads(docker('inspect', name))[0]
            assert info['Id'] == container_id and info['Config']['Labels']['codex.task'] == 'refactor-frontend-ant-design'
            docker('rm', '-f', name)
            print('本次运行验证容器已移除。')


if __name__ == '__main__': main()
