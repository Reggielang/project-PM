"""本地构建、合成接口，不接入真实数据。"""
from urllib.parse import urlsplit
from playwright.sync_api import expect, sync_playwright
from ant_business_browser_check import ROOT, fixture

out = ROOT / 'outputs/center-check'
ui = ROOT / 'outputs/center-project-ui'
base = 'http://127.0.0.1:5196'
snapshot = fixture()
calls = []
errors = []
manager = {'manager':True, 'pages':['overview','progress','meetings','daily','construction','zeyu','launch','optimization'], 'uid':'m','board':True}
admin = False


def serve(route):
    path = urlsplit(route.request.url).path
    if path in ('/', '/portal'):
        return route.fulfill(path=ui / 'index.html')
    if path.startswith('/static/ui/assets/'):
        return route.fulfill(path=ui / 'assets' / path.split('/')[-1])
    if path == '/api/center/save':
        calls.append(route.request.post_data_json)
    data = {'/api/alerts': {'alerts':[], 'counts':{}}, '/api/center': dict(board=True,uid='u',manager=False,pages=['meetings']),
            '/api/center/rows/meetings': [dict(id='1',version=1,title='合成事项',owners=['u'],feedback='待更新')],
            '/api/bootstrap':snapshot['context']['bootstrap'],'/api/ui-context':snapshot}
    if admin:
        data.update({'/api/center':manager, '/api/center/people':[dict(id='u',name='甲',departments=['研发'])],
                     '/api/center/rows/overview':[dict(code='P1',name='LA114',goals=[])],
                     '/api/center/recycle/meetings':[], '/api/center/rows/minutes':[], '/api/center/rows/daily':[], '/api/center/rows/construction':[],
                     '/api/center/rows/zeyu':[dict(id='z',title='关联建设', codes=['P1'])],
                     '/api/center/draft':dict(minutes='测试纪要',items=[dict(title='复核材料',names='甲')])})
    route.fulfill(json=data.get(path, {'ok':True}))


if __name__ == '__main__':
    out.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel='msedge',headless=True)
        page = browser.new_page(viewport={'width':1440,'height':900})
        page.route('**/*', serve)
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.goto(base + '/portal')
        expect(page.get_by_text('进入驾驶舱')).to_be_visible()
        page.screenshot(path=out / 'portal.png')
        page.get_by_text('进入统筹中心').click()
        page.get_by_text('详情',exact=True).click()
        page.get_by_label('最新反馈').fill('已跟进')
        page.screenshot(path=out / 'feedback.png', animations='disabled')
        page.get_by_role('button',name='保 存').click(timeout=4000)
        expect(page.get_by_text('已保存')).to_be_visible()
        assert calls[0][0]['patch'] == {'feedback':'已跟进'}, calls
        expect(page.locator('.cc-admin-link')).to_have_count(0)
        for fragment in ('permissions', 'individual'):
            page.goto(base + '/portal#' + fragment)
            expect(page.get_by_text('无权查看该板块')).to_be_visible()
        print('PASS member denied permissions / individual')
        page.goto(base + '/portal#daily')
        expect(page.get_by_text('无权查看该板块')).to_be_visible()
        page.goto(base + '/portal')
        page.get_by_text('进入驾驶舱').click()
        expect(page.get_by_text('返回门户')).to_be_visible()
        page.screenshot(path=out / 'from-portal.png')
        page.get_by_text('返回门户').click()
        expect(page.get_by_text('进入驾驶舱')).to_be_visible()
        page.evaluate('sessionStorage.clear()')
        page.goto(base + '/#/overview', wait_until='networkidle')
        expect(page.get_by_text('返回门户')).to_have_count(0)
        expect(page.get_by_text('AI 助手',exact=False).first).to_be_visible()
        page.screenshot(path=out / 'direct.png')
        admin = True
        page.goto(base + '/portal#overview')
        expect(page.get_by_role('menuitem')).to_have_count(8)
        page.get_by_text('详情',exact=True).click()
        expect(page.get_by_text('关联建设')).to_be_visible()
        page.goto(base + '/portal#meetings')
        page.get_by_text('进入纪要整理',exact=False).click()
        page.get_by_role('button', name='整理纪要').click(timeout=5000)
        page.get_by_label('会议标题').fill('LA114')
        page.get_by_label('会议原文').fill('甲复核材料')
        page.get_by_text('生成纪要草稿').click()
        expect(page.get_by_label('纪要草稿',exact=True)).to_have_value('测试纪要')
        page.get_by_role('button',name='选择跟进事项').click()
        dialog = page.get_by_role('dialog').last
        dialog.get_by_role('checkbox').last.check()
        dialog.get_by_role('button', name='确 定').click(timeout=4000)
        expect(page.get_by_text('已保存').first).to_be_visible()
        assert [c['book'] for c in calls[-1]] == ['minutes','meetings'], calls
        assert calls[-1][1]['patch']['owners'] == ['u']
        print('PASS eight pages / project links / draft / selected task')
        assert not errors, errors
        print('PASS portal / feedback / denied / board / direct')
        browser.close()
