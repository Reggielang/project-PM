"""本地构建、合成接口，不接入真实数据。"""
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from playwright.sync_api import expect, sync_playwright
from ant_business_browser_check import ROOT, fixture

ui = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT / 'outputs/center-project-ui'
out = ui.parent / 'unified-browser' if len(sys.argv)>1 else ROOT / 'outputs/center-check'
base = 'http://pm-check.test:5196'
snapshot = fixture()
calls = []
errors = []
manager = {'manager':True,'viewLog':True, 'pages':['overview','progress','meetings','daily','construction','zeyu','launch','optimization'], 'uid':'m','board':True}
admin = False
entry_context = None
space_writes = []
center_writes = []
meeting = dict(id='1', version=1, title='合成事项', owners=['u'], names='甲', department='资料组', codes=['P1','P2'],
               source='研发月例会', assessment='是', due='2026-12-21', category='资料复核', priority='2',
               status='进行中', progress='0.4', feedback='待更新')
member_access = dict(id='u',name='甲',departments=['研发'],version=0,center=False,portalDisabled=False,
                     directManager=False,roles=[],pages=[],inherited=[],modules=dict(version=0,pages=[]))


def serve(route):
    path = urlsplit(route.request.url).path
    if path in ('/', '/portal'):
        return route.fulfill(path=ui / 'index.html')
    if path.startswith('/static/ui/assets/'):
        return route.fulfill(path=ui / 'assets' / path.split('/')[-1])
    if path == '/api/center/action-log':
        query=parse_qs(urlsplit(route.request.url).query)
        actor=query.get('actor',[''])[0]
        number=int(query['page'][0])
        item=dict(id=number,t='2026-12-17 10:30:00',who='测试甲' if number==1 else '测试乙',ip='127.0.0.1',
                  pg='会议事项跟进',act='反馈进度',det='资料核对 · 反馈')
        return route.fulfill(json=dict(items=[item] if not actor or actor in item['who'] else [],
                                       pageSize=50,total=0 if actor else 51,page=number))
    if path == '/api/center/save':
        calls.append(route.request.post_data_json)
        for item in calls[-1]:
            if item['book']=='meetings' and item['id']==meeting['id']:
                assert item['version']==meeting['version']
                meeting.update(item['patch'],version=meeting['version']+1)
    data = {'/api/alerts': {'alerts':[], 'counts':{}}, '/api/center': dict(board=True,uid='u',manager=False,pages=['meetings'],
                    displayName='测试成员长姓名', roleNames=['会议责任人','研发项目查看','工程建设项目进度维护']),
            '/api/center/rows/meetings': [] if meeting.get('removed') else [meeting],
            '/api/bootstrap':snapshot['context']['bootstrap'],'/api/ui-context':snapshot}
    if admin:
        if path == '/api/center/space-access' and route.request.method == 'POST':
            body = route.request.post_data_json
            center_writes.append(body)
            member_access.update(center=body['center'],version=member_access['version']+1)
            if 'modules' in body:
                member_access.update(modules=dict(version=1,pages=body['modules']['pages']),pages=body['modules']['pages'])
            return route.fulfill(json={'ok':True})
        data['/api/center/space-access'] = [member_access,dict(member_access,id='b',name='乙',portalDisabled=True,center=False),
                                              dict(member_access,id='m',name='丙',center=True,directManager=True)]
        data['/api/center/rows/roles'] = []
        data.update({'/api/center':manager, '/api/center/people':[dict(id='u',name='甲',departments=['研发'])],
                     '/api/center/rows/overview':[dict(code='P1',name='LA114',goals=[])],
                     '/api/center/recycle/meetings':[meeting] if meeting.get('removed') else [], '/api/center/rows/minutes':[], '/api/center/rows/daily':[], '/api/center/rows/construction':[],
                     '/api/center/rows/zeyu':[dict(id='z',title='关联建设', codes=['P1'])],
                     '/api/center/draft':dict(minutes='测试纪要',items=[dict(title='复核材料',names='甲')])})
    if entry_context is not None:
        if path == '/api/center/spaces' and route.request.method == 'POST':
            space_writes.append(route.request.post_data_json)
            return route.fulfill(json={'ok': True})
        member = dict(directManager=False,id='u', name='门户测试员', departments=['研发'], reader=True, board=True,
                      center=True, pages=[], roles=[], version=2, inherited=[],
                      modules=dict(version=0, pages=[], codes=[], limited=False))
        data.update({'/api/center':entry_context,'/api/center/spaces':[member],
                     '/api/center/spaces/projects':['P1'],
                     '/api/center/administrators':dict(current='u',version=1,admins=[member],candidates=[member],events=[],readonly=False),
                     '/api/center/roster':dict(total=1544,updated='2026-12-17T02:00:00Z',running=False,failed=False)})
    route.fulfill(json=data.get(path, {'ok':True}))


def check_engineering_http(browser):
    import base64
    from io import BytesIO
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = '注射剂车间（XIV）项目'
    sheet['E3'], sheet['H3'] = '事项', '最新进度反馈'
    sheet['E6'], sheet['H6'] = '施工图审核', '初版方案审批通过'
    stream = BytesIO()
    workbook.save(stream)
    node = dict(id='n1', title='设计', planned='', forecast='', actual='', state='进行中',
                note='', owner='', targetNode=False)
    project = dict(id='p1', name='测试车间', short='车间', roles='', source='', targetLabel='目标',
                   target='', targetName='', progress='', owner='', focus='', plan='', impact='', nodes=[node], issues=[])
    model = dict(meta=dict(revision=1), engineeringBoard=dict(date='2026-12-21', revision=0, projects=[project]),
                 progressBooks={'8':dict(name='测试.xlsx', base64=base64.b64encode(stream.getvalue()).decode())})
    user = dict(uid='u', manager=False, editConstruction=True, pages=['construction'])
    writes = []

    def engineering(route):
        if route.request.method == 'GET':
            return route.fulfill(json=model)
        data = route.request.post_data_json
        writes.append(data)
        if data['version'] != model['meta']['revision']:
            return route.fulfill(status=409, json={'detail':'工程数据已更新，请刷新后重试'})
        model.update(data['changes'])
        model['meta']['revision'] += 1
        route.fulfill(json=model['meta'])

    page = browser.new_page()
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.route('**/*', serve)
    page.route('**/api/center', lambda r:r.fulfill(json=user))
    page.route('**/api/center/rows/construction', lambda r:r.fulfill(json=[]))
    page.route('**/api/center/engineering45', engineering)
    page.goto(base+'/portal#construction')
    assert page.evaluate('!isSecureContext && typeof crypto.randomUUID === "undefined"')
    page.get_by_text('详细计划', exact=True).click()
    page.get_by_text('查看详细计划', exact=True).click()
    page.locator('.progressBookTable .inlineTaskValue').filter(has_text='初版方案审批通过').click()
    editor = page.locator('.inlineTaskEditor')
    editor.locator('textarea').fill('施工图已确认')
    editor.get_by_text('保存', exact=True).click()
    expect(page.locator('.progressBookTable')).to_contain_text('施工图已确认')
    assert writes[0]['changes']['progressEdits']['8'][sheet.title]['H6'] == '施工图已确认'
    page.get_by_text('进度看板', exact=True).click()
    page.locator('.enCard').click()
    page.get_by_text('新增节点', exact=True).click()
    page.locator('input[name=title]').fill('设备进场')
    page.get_by_text('保存节点', exact=True).click()
    expect(page.get_by_text('设备进场', exact=True).first).to_be_visible()
    added = model['engineeringBoard']['projects'][0]['nodes'][-1]
    assert len({added['id'], *(entry['id'] for entry in model['logs'])}) == 3
    model['meta']['revision'] += 1
    page.get_by_text('新增节点', exact=True).click()
    page.locator('input[name=title]').fill('冲突节点')
    page.get_by_text('保存节点', exact=True).click()
    expect(page.get_by_text('工程数据已更新，请刷新后重试')).to_be_visible()
    assert [w['version'] for w in writes] == [1, 2, 3]
    user['editConstruction'] = False
    page.reload()
    page.get_by_text('详细计划', exact=True).click()
    page.get_by_text('查看详细计划', exact=True).click()
    expect(page.locator('.progressBookTable')).to_contain_text('施工图已确认')
    expect(page.locator('.progressBookTable .inlineTaskValue')).to_have_count(0)
    page.close()
    print('PASS engineering HTTP / plan save / node creation / 409 / read-only')


def check_daily(browser):
    page = browser.new_page(viewport={'width':1536,'height':820})
    page.set_default_timeout(8000)
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.route('**/*',serve)
    user = dict(board=True,uid='m',manager=True,pages=['daily'],displayName='项管测试')
    page.route('**/api/center',lambda r:r.fulfill(json=user))
    page.route('**/api/center/people',lambda r:r.fulfill(json=[]))
    note = '已收集进展，待周四复核。\n第二批样品已交接。\n下周确认排期。\n保留第四行。'
    rows = [dict(meeting,id='d'+str(i),title='日常事项'+str(i),source='2026.08.18 例会邮件',
                 original={'序号':str(i)},category='设备维护',owners=['u']) for i in range(1,7)]
    rows[0].update(status=note,feedback='',original={'序号':'1','完成情况':note})
    rows[1].update(source='研发群消息',status='已完成',feedback='',original={'序号':'2','完成情况':'已完成'})
    rows[2].update(source='日常跟进内容.xlsx / 事项跟进')
    writes=[]
    def write(route):
        entry,=route.request.post_data_json
        writes.append(entry)
        item=next(r for r in rows if r['id']==entry['id'])
        if item['version']!=entry['version']:
            return route.fulfill(status=409,json={'detail':'版本冲突，未保存'})
        item.update(entry['patch'],version=item['version']+1)
        item.setdefault('history',[]).append(dict(actor='测试',time='2026-12-21',old={},new=entry['patch']))
        route.fulfill(json={'ok':True})
    page.route('**/api/center/rows/daily',lambda r:r.fulfill(json=[v for v in rows if not v.get('removed')]))
    page.route('**/api/center/recycle/daily',lambda r:r.fulfill(json=[v for v in rows if v.get('removed')]))
    page.route('**/api/center/save',write)
    page.goto(base+'/portal#daily')
    owner=page.get_by_placeholder('我是谁',exact=True)
    expect(owner).to_have_value('')
    table=page.locator('.cc-task-list')
    body=table.locator('.ant-table-body')
    cells=body.locator('.cc-current-feedback')
    expect(cells).to_have_count(5)
    expect(body).to_contain_text('2026-08-18')
    expect(body).to_contain_text('#1 · 设备维护')
    expect(body).not_to_contain_text('.xlsx')
    owner.fill('不存在的人员')
    expect(cells).to_have_count(0)
    owner.fill('甲')
    expect(cells).to_have_count(5)
    owner.clear()
    expect(body).not_to_contain_text('P1')
    expect(cells.first).to_have_text(note)
    expect(body.locator('.ant-table-row').nth(1)).to_contain_text('已完成')
    for width in (1280,1366,1536):
        page.set_viewport_size({'width':width,'height':820})
        assert body.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
        assert cells.first.evaluate('e=>e.scrollHeight<=e.clientHeight+1')
    table.locator('.ant-pagination-item-2').click()
    expect(cells).to_have_count(1)
    cells.first.dblclick()
    editor=table.locator('.cc-feedback-editor')
    editor.locator('textarea').fill('取消测试')
    editor.get_by_role('button',name=re.compile(r'取\s*消')).click()
    assert not writes
    cells.first.dblclick()
    editor.locator('textarea').fill('已核对')
    editor.locator('textarea').select_text()
    editor.get_by_role('button',name=re.compile(r'加\s*粗')).click()
    editor.get_by_label('文字颜色').select_option('green')
    editor.get_by_role('button',name=re.compile(r'保\s*存')).click()
    expect(cells.first).to_have_text('已核对')
    expect(cells).to_have_count(1)
    assert writes==[dict(book='daily',id='d6',version=1,patch=dict(feedback='已核对',
                    feedbackStyles=[dict(start=0,end=3,bold=True,color='green')]))]
    body.get_by_text('更新历史（1）').click()
    dialog=page.get_by_role('dialog').last
    expect(dialog.get_by_text('事项详情与进度反馈')).to_be_visible()
    expect(dialog.get_by_text('会议日期')).to_have_count(0)
    expect(dialog.get_by_text('PPT 展示')).to_have_count(0)
    expect(dialog.get_by_title('点击编辑最新反馈')).to_have_text('已核对')
    expect(dialog.get_by_text('P1',exact=True).first).to_be_visible()
    dialog.get_by_label('责任人',exact=True).fill('测试乙')
    dialog.get_by_role('button',name='保存更新').click()
    expect(body).to_contain_text('测试乙')
    assert writes[-1]==dict(book='daily',id='d6',version=2,patch={'names':'测试乙'})
    body.get_by_text('删除',exact=True).click()
    page.get_by_text('确认删除',exact=True).click()
    expect(cells).to_have_count(5)
    assert writes[-1]['patch']=={'removed':True}
    page.get_by_text('回收站',exact=True).click()
    dialog.get_by_role('button',name=re.compile(r'恢\s*复')).click()
    expect(table.locator('.ant-pagination-item-2')).to_be_visible()
    assert writes[-1]['patch']=={'removed':False}
    page.get_by_role('button',name=re.compile('群消息')).click()
    expect(cells).to_have_count(1)
    expect(body).to_contain_text('日常事项2')
    page.get_by_role('button',name=re.compile('全部事项')).click()
    expect(cells).to_have_count(5)
    cells.first.dblclick()
    expect(editor.locator('textarea')).to_have_value(note)
    editor.locator('textarea').fill('待核实的修改')
    rows[0]['version']+=1
    editor.get_by_role('button',name=re.compile(r'保\s*存')).click()
    expect(page.get_by_text('版本冲突，未保存')).to_be_visible()
    expect(editor.locator('textarea')).to_have_value('待核实的修改')
    page.close()
    print('PASS daily 5+1 / source / feedback / manager edit / history / delete+restore / filters / 409')


def check_meeting_and_progress(browser):
    page = browser.new_page(viewport={'width':1536,'height':790})
    page.set_default_timeout(6500)
    page.on('pageerror', lambda exc: errors.append(str(exc)))
    page.route('**/*', serve)
    user = dict(board=True,uid='u',manager=False,pages=['meetings','progress'],displayName='测试成员')
    page.route('**/api/center',lambda r:r.fulfill(json=user))
    notes='已完成三批样品复核，记录均已整理。\n下一步由质量组确认变更范围，周五前汇总评审意见。\n请重点核对第二批的补充资料。\n本次不调整预计完成日期。'
    rows=[dict(meeting,id=str(i),title='事项'+str(i)+' · 核对批次记录并更新进展',
               original={'序号':str(i)},source='研发月例会任务项.xlsx / 往期会议任务项',
               meetingDate='2026-04',owners=['other'] if i==2 else ['u'],
               feedback=notes if i==1 else '待更新') for i in range(1,7)]
    rows[2].update(source='生产月例会 · 2026-12-03 · 讨论',meetingDate='2026-12-03')
    writes=[]
    def write(route):
        entry,=route.request.post_data_json
        writes.append(entry)
        if entry['version']!=rows[0]['version']:
            return route.fulfill(status=409,json={'detail':'版本冲突，未保存'})
        rows[0].update(entry['patch'],version=entry['version']+1)
        route.fulfill(json={'ok':True})
    page.route('**/api/center/rows/meetings',lambda r:r.fulfill(json=rows))
    page.route('**/api/center/save',write)
    projects=[dict(code='P'+str(i),name='测试研发'+str(i),big=big,tasks=[],nodes=[],goals=[dict(goal=goal)])
              for i,(goal,big) in enumerate([('获得批件','制剂'),('获得批件','原料药'),('提交申请','制剂')])]
    page.route('**/api/center/rows/progress',lambda r:r.fulfill(json=projects))
    page.goto(base+'/portal#meetings/tasks')
    owner=page.get_by_placeholder('我是谁',exact=True)
    expect(owner).to_have_value('')
    table=page.locator('.cc-task-list')
    body=table.locator('.ant-table-body')
    cells=body.locator('.cc-current-feedback')
    expect(cells).to_have_count(5)
    expect(body).not_to_contain_text('.xlsx')
    expect(body).to_contain_text('2026 / 4')
    expect(body).to_contain_text('2026-12-03')
    expect(body).to_contain_text('#1 · 资料复核')
    expect(cells.first).to_have_text(notes)
    assert cells.first.evaluate('e=>e.scrollHeight<=e.clientHeight+1')
    assert table.locator('thead th').evaluate_all('cells=>cells.every(el=>el.clientHeight<50)')
    assert body.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),body.evaluate('e=>[e.scrollWidth,e.clientWidth]')
    expect(page.locator('.cc-return')).to_have_attribute('href','/portal?choose=1')
    page.locator('#cc-list').screenshot(path=out/'meeting-compact.png',animations='disabled')
    for width in (1280,1366,1536):
        page.set_viewport_size({'width':width,'height':790})
        assert body.evaluate('e=>e.scrollWidth<=e.clientWidth+1')
    table.locator('.ant-pagination-item-2').click()
    expect(cells).to_have_count(1)
    table.locator('.ant-pagination-item-1').click()
    expect(cells).to_have_count(5)
    cells.nth(1).dblclick()
    expect(table.locator('textarea')).to_have_count(0)
    cells.first.dblclick()
    editor=table.locator('.cc-feedback-editor')
    editor.locator('textarea').fill('取消测试')
    page.locator('#cc-list').screenshot(path=out/'meeting-inline.png',animations='disabled')
    editor.get_by_role('button',name=re.compile(r'取\s*消')).click()
    assert not writes
    cells.first.dblclick()
    expect(editor.locator('textarea')).to_have_value(notes)
    editor.locator('textarea').fill('进展已确认')
    editor.get_by_role('button',name=re.compile(r'保\s*存')).click()
    expect(cells.first).to_have_text('进展已确认')
    assert writes==[dict(book='meetings',id='1',version=1,patch=dict(feedback='进展已确认'))]
    cells.first.dblclick()
    editor.locator('textarea').fill('冲突草稿')
    rows[0].update(version=3,feedback='其他人的更新')
    editor.get_by_role('button',name=re.compile(r'保\s*存')).click()
    expect(page.get_by_text('版本冲突，未保存')).to_be_visible()
    expect(editor.locator('textarea')).to_have_value('冲突草稿')
    assert writes[-1]['version']==2 and rows[0]['feedback']=='其他人的更新'
    print('PASS meetings 5+1 / date / category / full feedback / read-only / cancel / owner save / 409')
    page.goto(base+'/portal#progress')
    summary=page.locator('.cc-panel').filter(has_text='年度目标达成汇总')
    expect(summary.locator('.ant-table-row')).to_have_count(3)
    for i,label in enumerate(('获得批件','制剂')):
        summary.locator('.ant-table-filter-trigger').nth(i).click()
        dropdown=page.locator('.ant-table-filter-dropdown:visible').filter(has=page.get_by_text(label,exact=True))
        dropdown.get_by_text(label,exact=True).click()
        dropdown.locator('.ant-btn-primary').click()
        expect(summary.locator('.ant-table-row')).to_have_count(2-i)
        expect(page.locator('.cc-facts strong').first).to_have_text(str(2-i))
    summary.screenshot(path=out/'progress-filters.png',animations='disabled')
    summary.locator('.ant-table-row').first.click()
    expect(page.get_by_role('dialog').get_by_text('测试研发0')).to_be_visible()
    page.keyboard.press('Escape')
    page.get_by_role('button',name=re.compile(r'重\s*置')).first.click()
    expect(summary.locator('.ant-table-row')).to_have_count(3)
    print('PASS annual goal + category filters / counts / drilldown / reset')
    page.close()


if __name__ == '__main__':
    out.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel='msedge',headless=True)
        page = browser.new_page(viewport={'width':1440,'height':900})
        page.route('**/*', serve)
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        check_engineering_http(browser)
        check_daily(browser)
        check_meeting_and_progress(browser)
        for board,pages,superuser,label in [
                (True,[],True,'空间权限管理'), (True,[],False,'返回门户'),
                (False,['meetings'],False,'合成事项'), (False,[],False,'暂无访问权限')]:
            entry_context=dict(board=board,pages=pages,spaceAdmin=superuser,uid='u',manager=False)
            page.goto(base + '/', wait_until='commit')
            expect(page.get_by_text(label,exact=True).first).to_be_visible(timeout=12000)
            if superuser:
                page.get_by_text(label,exact=True).click()
                expect(page.get_by_text('同步钉钉通讯录')).to_be_visible()
                admins=page.get_by_role('tab', name='超级管理员')
                members=page.get_by_role('tab', name='人员空间授权')
                admins.click()
                expect(page.get_by_text('添加超级管理员',exact=True)).to_be_visible()
                expect(page).to_have_url(base+'/portal#spaces/admins')
                page.go_back()
                expect(members).to_have_attribute('aria-selected','true')
                page.go_forward()
                expect(admins).to_have_attribute('aria-selected','true')
                page.goto(base+'/portal#spaces')
                expect(members).to_have_attribute('aria-selected','true')
                page.goto(base+'/portal#spaces/admins')
                expect(admins).to_have_attribute('aria-selected','true')
                page.reload()
                expect(admins).to_have_attribute('aria-selected','true')
                members.click()
                expect(page).to_have_url(base+'/portal#spaces')
                print('PASS space tabs / direct links / back forward / reload')
                page.get_by_role('button', name='配置', exact=True).click(timeout=5000)
                page.get_by_role('checkbox', name='项目总览').check()
                page.get_by_role('checkbox', name='仅查看指定研发项目').check()
                page.get_by_role('combobox', name='研发项目范围').click()
                page.get_by_text('P1', exact=True).last.click()
                page.get_by_role('button', name='保存授权').click()
                expect(page.get_by_text('空间授权已保存')).to_be_visible()
                assert space_writes == [dict(id='u', board=True, center=True, version=2,
                    modules=dict(version=0, pages=['overview'], codes=['P1'], limited=True))]
                print('PASS portal self modules and project scope')
                page.get_by_role('button', name='配置', exact=True).click()
                page.get_by_role('switch', name='项目管理部管理权限').click()
                expect(page.get_by_text('日常事项跟进',exact=True)).to_be_visible()
                page.get_by_role('button', name='保存授权').click()
                expect(page.get_by_text('已授予个人项管管理权')).to_be_visible()
                assert space_writes[-1] == dict(id='u', board=True, center=True, version=2,
                                               modules=dict(version=0, manager=True))
                print('PASS portal self manager grant')
            if board and not superuser:
                page.get_by_text(label,exact=True).click()
                expect(page.get_by_text('进入驾驶舱')).to_be_visible()
        print('PASS portal admin / board only / center only / denied / roster')
        entry_context=dict(board=False,pages=[],spaceAdmin=True,viewLog=True,uid='s',manager=False)
        page.goto(base+'/portal')
        page.get_by_text('进入统筹中心').click(timeout=6000)
        expect(page).to_have_url(base+'/portal#log')
        expect(page.get_by_role('menuitem')).to_have_count(1)
        expect(page.get_by_text('测试甲',exact=True)).to_be_visible()
        expect(page.locator('.cc-admin-link')).to_have_count(0)
        page.get_by_text('下一页 ›',exact=True).click()
        expect(page.get_by_text('测试乙',exact=True)).to_be_visible()
        page.get_by_role('textbox',name='操作人',exact=True).fill('无匹配')
        page.get_by_role('textbox',name='操作人',exact=True).press('Enter')
        expect(page.get_by_text('无符合条件的日志')).to_be_visible()
        page.get_by_role('button',name=re.compile(r'重\s*置')).click(timeout=5000)
        expect(page.get_by_text('测试甲',exact=True)).to_be_visible()
        with page.expect_request(lambda req:'sort=who' in req.url,timeout=6000):
            page.get_by_role('columnheader',name='操作人').first.click()
        expect(page.get_by_text('测试甲',exact=True)).to_be_visible()
        with page.expect_download(timeout=6000) as download:
            page.get_by_role('button',name='导出日志').click()
        assert '统筹中心系统日志' in download.value.suggested_filename
        print('PASS portal admin log-only access / pagination / search / reset / sorting / export')
        entry_context=None
        page.goto(base + '/', wait_until='commit')
        expect(page.get_by_text('进入驾驶舱')).to_be_visible()
        expect(page.get_by_text('工程建设、IT、上市筹备等项目总览、瓶颈；会议决议落地',exact=True)).to_be_visible()
        page.screenshot(path=out / 'portal.png')
        page.get_by_text('进入统筹中心').click()
        bar = page.locator('.cc-bar')
        expect(page.locator('.cc-notice')).to_have_count(0)
        expect(page.locator('.cc-side-end')).not_to_contain_text('钉钉登录')
        expect(bar.get_by_text('返回门户')).to_be_visible()
        expect(bar.get_by_text('测试成员长姓名')).to_be_visible()
        expect(bar.locator('.cc-identity small')).to_have_text('会议责任人、研发项目查看、工程建设项目进度维护')
        for width in (1440, 390, 320):
            page.set_viewport_size({'width':width, 'height':900})
            page.wait_for_timeout(400)
            assert bar.evaluate('el=>el.scrollWidth<=el.clientWidth')
            assert bar.locator('.cc-identity small').bounding_box()['width'] > 0
            bar.screenshot(path=out / f'bar-{width}.png')
        page.set_viewport_size({'width':1440, 'height':900})
        print('PASS identity / roles / header 1440, 390, 320')
        page.get_by_text('详情',exact=True).click()
        dialog = page.get_by_role('dialog').last
        expect(dialog.get_by_text('事项详情与进度反馈')).to_be_visible()
        expect(page.get_by_text('删除',exact=True)).to_have_count(0)
        expect(dialog.get_by_label('事项内容')).to_have_count(0)
        expect(page.get_by_text('P1',exact=True).first).to_be_visible()
        dialog.get_by_title('点击编辑最新反馈').click()
        page.get_by_label('最新反馈').fill('已跟进')
        page.screenshot(path=out / 'feedback.png', animations='disabled')
        page.get_by_role('button',name='保 存').click(timeout=4000)
        expect(page.get_by_text('已保存')).to_be_visible()
        assert calls[0][0]['patch'] == {'feedback':'已跟进'}, calls
        expect(page.locator('.cc-admin-link')).to_have_count(0)
        for fragment in ('permissions', 'individual', 'space-access', 'log'):
            page.goto(base + '/portal#' + fragment)
            expect(page.get_by_text('无权查看该板块')).to_be_visible()
        print('PASS member denied permissions / individual / space-access')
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
        expect(page.get_by_text('返回门户')).to_be_visible()
        expect(page.get_by_text('AI 助手',exact=False).first).to_be_visible()
        page.screenshot(path=out / 'direct.png')
        admin = True
        page.goto(base + '/portal#spaces')
        expect(page.get_by_text('无权查看该板块')).to_be_visible()
        page.goto(base + '/portal#permissions')
        page.get_by_text('统筹空间访问',exact=True).click()
        expect(page.get_by_text('空间权限管理',exact=True)).to_have_count(0)
        expect(page.get_by_role('row').filter(has_text='门户禁用').get_by_role('button')).to_be_disabled()
        expect(page.get_by_role('row').filter(has_text='丙').get_by_text('本人')).to_be_visible()
        row = page.get_by_role('row').filter(has_text='甲')
        row.get_by_role('button').click()
        dialog = page.get_by_role('dialog').last
        dialog.get_by_role('switch').click()
        save_access = dialog.get_by_role('button',name='保存授权')
        expect(save_access).to_be_disabled()
        dialog.get_by_role('checkbox',name='项目进度',exact=True).check()
        page.screenshot(path=out / 'center-access.png',animations='disabled')
        save_access.click()
        expect(row.get_by_text('已开通')).to_be_visible()
        assert center_writes == [dict(id='u',version=0,center=True,modules=dict(version=0,pages=['progress']))]
        row.get_by_role('button').click()
        dialog.get_by_role('switch').click()
        save_access.click()
        expect(row.get_by_text('项管关闭')).to_be_visible()
        assert center_writes[-1] == dict(id='u',version=1,center=False)
        print('PASS PM center access, page grant, disable, portal lock and self protection')
        page.goto(base + '/portal#overview')
        expect(page.get_by_role('menuitem')).to_have_count(9)
        page.get_by_role('menuitem',name='系统日志').click()
        expect(page.get_by_text('资料核对 · 反馈')).to_be_visible()
        expect(page.locator('.ant-message-notice')).to_have_count(0)
        page.screenshot(path=out / 'center-system-log.png',animations='disabled')
        page.get_by_role('menuitem',name='项目总览').click()
        print('PASS PM log sidebar / ordinary user denied deep link')
        page.get_by_text('详情',exact=True).click()
        expect(page.get_by_text('关联建设')).to_be_visible()
        page.goto(base + '/portal#meetings/tasks')
        expect(page.get_by_role('columnheader',name='研发项目编号')).to_have_count(0)
        expect(page.locator('.cc-task-list .cc-current-feedback')).to_have_text('已跟进')
        expect(page.locator('.ant-message-notice')).to_have_count(0)
        page.screenshot(path=out / 'meeting-list.png',animations='disabled')
        page.get_by_text('详情',exact=True).click()
        dialog = page.get_by_role('dialog').last
        expect(dialog.get_by_text('当前进度反馈')).to_be_visible()
        for code in ('P1','P2'):
            expect(dialog.get_by_role('link',name=code,exact=True)).to_have_attribute('href','#overview/'+code)
        expect(dialog.get_by_text('编辑信息与进度')).to_be_visible()
        expect(dialog.get_by_text('研发项目编号',exact=True)).to_be_visible()
        expect(dialog.get_by_text('手动关联',exact=False)).to_have_count(0)
        expect(dialog.get_by_text('40%',exact=True)).to_be_visible()
        dialog.screenshot(path=out / 'meeting-detail.png',animations='disabled')
        page.set_viewport_size({'width':390,'height':840})
        page.wait_for_timeout(350)
        assert dialog.locator('.ant-drawer-body').evaluate('el=>el.scrollWidth<=el.clientWidth')
        page.set_viewport_size({'width':1440,'height':900})
        dialog.get_by_title('点击编辑最新反馈').click()
        dialog.get_by_label('最新反馈').select_text()
        dialog.get_by_role('button',name=re.compile(r'加\s*粗')).click(timeout=4000)
        dialog.get_by_label('文字颜色').select_option('red')
        expect(dialog.get_by_label('格式预览')).to_have_text('已跟进')
        dialog.get_by_role('button',name='保 存',exact=True).click()
        expect(page.get_by_role('dialog')).to_have_count(0)
        assert calls[-1][0]['patch']==dict(feedback='已跟进',feedbackStyles=[dict(start=0,end=3,bold=True,color='red')])
        page.get_by_text('详情',exact=True).click()
        expect(dialog.get_by_title('点击编辑最新反馈').locator('span span')).to_have_css('font-weight','700')
        dialog.get_by_label('事项内容',exact=True).fill('合成事项修订')
        dialog.get_by_role('button',name='保存更新').click()
        expect(page.get_by_text('合成事项修订',exact=True).first).to_be_visible()
        assert calls[-1][0]['patch']=={'title':'合成事项修订'}, calls[-1]
        before = len(calls)
        delete = page.get_by_text('删除',exact=True).first
        delete.click()
        page.locator('.ant-popconfirm').get_by_text('取 消').click()
        assert len(calls)==before
        delete.click()
        page.get_by_text('确认删除',exact=True).click()
        expect(page.get_by_text('合成事项修订',exact=True)).to_have_count(0)
        assert calls[-1][0]['patch']=={'removed':True}
        page.get_by_text('回收站',exact=True).click()
        page.get_by_role('dialog').get_by_text('恢 复',exact=True).click()
        expect(page.get_by_text('合成事项修订',exact=True).first).to_be_visible()
        assert calls[-1][0]['patch']=={'removed':False}
        print('PASS meeting drawer / mobile / codes / scoped edit / cancel delete / recycle / restore')
        page.get_by_role('button', name='新增事项').click(timeout=6000)
        page.get_by_label('事项具体内容1',exact=True).fill('新建绑定测试')
        page.get_by_label('责任人1',exact=True).fill('甲')
        page.get_by_role('button',name='核对事项').click()
        dialog = page.get_by_role('dialog').last
        dialog.get_by_role('checkbox').last.check()
        dialog.get_by_role('button', name='确 定').click(timeout=4000)
        expect(page.get_by_text('已保存').first).to_be_visible()
        assert calls[-1][0]['book']=='meetings' and calls[-1][0]['patch']['owners']==['u']
        print('PASS HTTP manual task owner binding')
        page.goto(base + '/portal#meetings')
        expect(page.get_by_text('进度分析',exact=True)).to_be_visible()
        expect(page.get_by_text('本地规则',exact=False)).to_have_count(0)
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
