# -*- coding: utf-8 -*-
"""Compare actual pre-migration SVGs and interactions with React using one synthetic snapshot.

Run with Vite on 127.0.0.1:5196. Historical files are read from Git into ignored output;
no legacy runtime is packaged with the app. All API requests are intercepted.
"""
from __future__ import annotations
import copy
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse, unquote
from playwright.sync_api import expect, sync_playwright
from ant_business_browser_check import fixture, ROOT, BASE
from ant_visual_capture import capture_state, visual_cases as confirmation_cases

OUT = ROOT / 'output/ant-design-frontend/preservation'
sys.path.insert(0,str(ROOT / '05-驾驶舱/board'))
from data import km, datasets as dataset_rules, projects as project_rules
from data.km_stability import curves
from ant_km_browser_check import initial_rows

REFERENCE = '6f40aed'
SCRIPTS = ['bridge-core.js','bridge-ai.js','bridge-import.js','bridge-projects.js','bridge-ui.js','bridge-log.js','bridge-grid.js','bridge-it-overview.js','bridge-it.js','bridge-engineering.js','bridge-staff-efficiency.js','km.js','km-extra.js','bridge-permissions.js']


def historical(name):
    return subprocess.check_output(['git','show',f'{REFERENCE}:05-驾驶舱/board/static/{name}'], cwd=ROOT).decode('utf-8')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--section',choices=['all','base','km','data','aux','confirmations'],default='all');section=parser.parse_args().section
    OUT.mkdir(parents=True, exist_ok=True)
    source = fixture()
    historical_capacity = '历史全所承接说明'
    for dept in ['二室', '三室', '四室']:
        source['data']['staff_efficiency_depts'].append({'dept': dept, 'capacityNote': dept+'承接说明'})
        source['data']['staff_efficiency_summary'].insert(-1, {
            **source['data']['staff_efficiency_summary'][0], 'dept': dept, 'headcount': 2,
            'actualHeadcount': 2, 'researchN': 0, 'totalN': 0, 'weightedProjects': 0,
            'ratio': None, 'capacityNote': dept+'承接说明'})
    source['data']['staff_efficiency_depts'].append({'dept': '__all__', 'capacityNote': historical_capacity})
    source['data']['staff_efficiency_summary'][-1].update(
        headcount=11, actualHeadcount=9, ratio=7.5, capacityNote=historical_capacity)
    source['data']['staff_efficiency_owner_views'][0]['summary'][-1]['capacityNote'] = historical_capacity
    source['context']['rowKeys']['staff_efficiency_depts'] = ['一室', '二室', '三室', '四室', '__all__']
    source['context']['rowVersions']['staff_efficiency_depts'] = [4] * 5
    source['data'].setdefault('cost',[])
    for dataset in source['context']['allowedDatasets']:
        if dataset in dataset_rules.DATASET_NAMES:
            source['context']['createFields'][dataset]=sorted(dataset_rules.creatable_fields_for(dataset,with_locked=True))
            source['context']['editableFields'][dataset]=sorted(dataset_rules.editable_fields_for(dataset,with_locked=True))
    source['context']['createFields']['projects']=list(project_rules.CREATE_FIELDS)
    source['context']['fieldRules'].update(dataset_rules.FIELD_RULES)
    source['context']['importableDatasets']=['issues','monthly','it_projects','engineering_worklist']
    source['context']['bootstrap']['flags'].update(viewLog=True, exportMonthly=True, direct=True)
    source['context']['defaultMonth'] = '2026-11'
    source['data']['meta']['asOf'] = '2026-11'
    source['data']['risks'][0]['impact'] = 65
    source['context']['fieldRules']['impact']['max'] = 100
    source['data']['it_projects'] += [
        {'id':'IT3','site':'成都','projectName':'合成已完成项目','requestDept':'研发','progressPct':100,'dueText':'2026-11-01'},
        {'id':'IT4','site':'成都','projectName':'合成进行中项目','requestDept':'研发','progressPct':30,'dueText':'2026-12-01'},
        {'id':'IT5','site':'成都','projectName':'合成未启动项目','requestDept':'生产','progressPct':0,'dueText':'2026-12-01'},
        {'id':'IT6','site':'成都','projectName':'合成进度待补项目','requestDept':'生产','progressPct':None,'dueText':'2026-12-01'},
    ]
    source['context']['rowKeys']['it_projects'] = [row['id'] for row in source['data']['it_projects']]
    source['context']['rowVersions']['it_projects'] = [4] * len(source['data']['it_projects'])
    legacy = historical('board.html'); at = legacy.index('window.__DATA__='); head = legacy.rfind('<script>',0,at); tail = legacy.index('\n',at)
    dump = lambda value: json.dumps(value,ensure_ascii=False).replace('<','\\u003c')
    legacy = legacy[:head] + '<script>window.__BRIDGE__=' + dump(source['context']) + ';</script>' + ''.join('<script src="/static/'+name+'"></script>' for name in SCRIPTS) + '<script>window.__DATA__=' + dump(source['data']) + ';' + legacy[tail:]
    scripts = {name: historical(name) for name in SCRIPTS}
    source['context']['directives'] = [{'code':'P1','txt':'合成批示：核对项目进度','by':'合成用户','date':'2026-11-01','to':'张三','fb':'','fbBy':'','st':'待落实'}]
    source['context']['bootstrap']['allPages'] = source['context']['bootstrap']['allowedPages']
    bridge_start=legacy.index('window.__BRIDGE__=');bridge_end=legacy.index(';</script>',bridge_start)
    legacy=legacy[:bridge_start]+'window.__BRIDGE__='+dump(source['context'])+legacy[bridge_end:]
    old_pages = {}
    exec(subprocess.check_output(['git','show',f'{REFERENCE}:05-驾驶舱/board/api/pages.py'],cwd=ROOT).decode('utf-8'),old_pages)
    formula = {'form_type':'简单制剂','synthesis_route':'合成路线','formulation':{'拟定处方组成':'合成处方'},'issues':['合成研发问题'],'steps':[{'rowKey':'step-1','equation':'A → B','mechanism':'合成机理','process':'合成工艺','control_method':'合成中控','risk':'合成风险'}]}
    fda = {'inspection_type':'PAI 批准前检查','status':'准备中','notify_date':'2026-11-01','insp_date':'2026-12-01','actual_date':'','inspector':'合成检查团队','contact':'合成联络人','scope':'合成场地','note':'合成检查范围'}
    limits = [{'metric':'含量','unit':'%','warning_lower':'90','warning_upper':'110','shelf_lower':'85','shelf_upper':'115','basis':'合成限度'}]
    points = [{'condition_key':'P1-stb-1','batch':'B1','metric':'含量','unit':'%','month':str(month),'value':str(value),'standard_lower':'85','standard_upper':'115'} for month,value in [(0,100),(3,111),(6,116)]]
    stability = {'limits':limits,'points':points,'analyses':[],'curves':curves(points,limits,[])}
    roles=[{'role':name,'memberCount':2,'version':7,'permissions':['查看全部项目','编辑/导出'],'allowedPages':['overview','issues','it','engineering','log'],'issueCategories':None} for name in ['Admin','IT部','项目管理员(PMO)']]
    person={'userId':'synth-user','displayName':'合成成员','inRoster':True,'departments':['合成科室'],'grant':{'role':'Admin','version':8,'boardPersonName':'合成成员(2)'}}
    errors, writes, unexpected, checks = [], [], [], []
    cases=[];native_confirmations=[]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge',headless=True)
        context = browser.new_context(viewport={'width':1440,'height':1000},timezone_id='Asia/Shanghai')
        context.add_init_script("""{ const NativeDate=Date; const now=NativeDate.parse('2026-11-09T08:00:00Z'); window.Date=class extends NativeDate { constructor(...args) { super(...(args.length?args:[now])); } static now(){return now;} }; }""")
        old = context.new_page(); new = context.new_page()
        for page in [old,new]: page.on('pageerror',lambda e:errors.append(str(e)))
        def api(route):
            request=route.request; path=request.url.split('/api/',1)[1].split('?',1)[0]
            if path=='bootstrap': result=source['context']['bootstrap']
            elif path=='ui-context': result=source
            elif path=='alerts': result={'alerts':[],'counts':{}}
            elif path=='ai/analysis': result={}
            elif path=='km/meta': result={'modules':[km.module_meta(module) for module in km.MODULES],'projects':[{'code':row['code'],'name':row['name'],'dept':row.get('dept',''),'owner':row.get('owner',''),'parent':''} for row in source['data']['projects']],'counts':{module.key:2 for module in km.MODULES},'scope':'all','canEdit':True}
            elif path=='km-extra/formula': result=formula
            elif path=='km-extra/fda': result=fda
            elif path=='km-extra/stability': result=stability
            elif path=='km/templates/preview': result={'existing':1,'new':3,'etag':'synthetic','templateVersion':'synthetic','rows':[]}
            elif path.startswith('km/templates/batches'): result={'batches':[]}
            elif path=='km-attachments': result={'files':[]}
            elif path.startswith('km/') and path[3:] in km.MODULES_BY_KEY:
                result={'rows':initial_rows('P1',km.MODULES_BY_KEY[path[3:]]),'code':'P1','module':km.module_meta(km.MODULES_BY_KEY[path[3:]])}
            elif path=='admin/permissions/meta':result={'roles':[r['role'] for r in roles],'pages':source['context']['bootstrap']['allowedPages'],'permissions':[],'issueCategories':['IT','AI相关']}
            elif path=='admin/roles':result={'roles':roles}
            elif path.startswith('admin/roles/') and path.endswith('/members'):result={'members':[person]}
            elif path=='admin/permissions':result={'people':[person]}
            elif path=='admin/permissions/synth-user':result=person
            elif path.startswith('admin/roles/') and request.method=='PUT':result={'role':roles[0]}
            elif path=='projects/impact':result={'delete':{'projects':1,'goals':2},'km':{'ref':2},'keep':{'monthly':1}}
            elif path.endswith('/history'):result={'items':[{'id':1,'actor':'合成历史操作人','createdAt':'2026-11-01','before':{'currentDone':'修改前原文','progressNote':'修改前工程原文'},'after':{'currentDone':'修改后原文','progressNote':'修改后工程原文'}}],'total':1,'page':1,'pageSize':50}
            elif path=='action-log': result={'items':[],'total':0,'page':1,'pageSize':50}
            elif path=='user-state': result={'saved':True}
            elif path=='log': result={'saved':1}
            elif path=='edits':
                body=request.post_data_json; writes.append(copy.deepcopy(body))
                for change in body['changes']:
                    dataset=change['dataset']; index=source['context']['rowKeys'][dataset].index(change['rowKey'])
                    assert change['version']==source['context']['rowVersions'][dataset][index]
                    source['data'][dataset][index].update(change['patch']);source['context']['rowVersions'][dataset][index]+=1
                result={'ok':True}
            else:
                unexpected.append((request.method,path));route.fulfill(status=500,json={'detail':'Unconfigured synthetic API'});return
            route.fulfill(json=result)
        def baseline(route):
            path=route.request.url.split('http://baseline.local',1)[1].split('?',1)[0]
            if path=='/': route.fulfill(body=legacy,content_type='text/html')
            elif path=='/permissions':route.fulfill(body=historical('permissions.html'),content_type='text/html')
            elif path=='/login':route.fulfill(body=old_pages['render_auth_page']('synthetic-client','synthetic-corp'),content_type='text/html')
            elif path=='/denied':route.fulfill(body=old_pages['render_denied_page']('合成用户'),content_type='text/html')
            elif path=='/whoami':route.fulfill(body=old_pages['render_whoami_page'](source['context']['bootstrap']),content_type='text/html')
            elif path.startswith('/static/'):route.fulfill(body=scripts[path.split('/')[-1]],content_type='text/javascript')
            elif '/api/' in path:api(route)
            else:route.fulfill(status=404)
        old.route('http://baseline.local/**',baseline);new.route('http://127.0.0.1:5196/api/**',api)
        old.route('https://g.alicdn.com/**',lambda route:route.fulfill(body='',content_type='text/javascript'))
        new.route('https://g.alicdn.com/**',lambda route:route.fulfill(body='',content_type='text/javascript'))
        inventory={}
        def open_pair(key):
            old.goto('http://baseline.local/',wait_until='networkidle')
            old.evaluate("key=>{S.page=key.startsWith('it/')?'it':key;S.f.itView=key==='it/grid'?'engineering':'overview';window.render()}",key)
            new.goto('about:blank');new.goto(BASE+'#/'+('it/engineering' if key=='it/grid' else key),wait_until='networkidle')
        def capture_pair(name):
            cases.append(name)
            print('Visual case: '+name,flush=True)
            for width in [1440,1280,768]:
                for label,page in [('before',old),('after',new)]:
                    page.set_viewport_size({'width':width,'height':1000});page.evaluate('window.scrollTo(0,0)');page.mouse.move(0,0)
                    page.screenshot(path=str(OUT/f'{label}-{name}-{width}.png'),full_page=True)
                    for scroll in page.locator('#modal' if label=='before' else '.ant-modal-container,.ant-modal-body').all():
                        if scroll.is_visible() and scroll.evaluate('e=>e.scrollHeight>e.clientHeight+2'):
                            scroll.evaluate('e=>e.scrollTop=e.scrollHeight');page.screenshot(path=str(OUT/f'{label}-{name}-{width}-bottom.png'),full_page=True);scroll.evaluate('e=>e.scrollTop=0')
            for page in [old,new]:page.set_viewport_size({'width':1440,'height':1000})
        def staff_total_rows(expected):
            table = new.locator('.staff-ratio .ant-card').first.locator('table')
            rows = table.locator('tbody tr.ant-table-row')
            assert rows.count() == expected
            total = rows.last
            assert total.locator('td').nth(11).inner_text().strip() == ''
            assert total.locator('td').nth(12).inner_text().strip() == ''
            assert total.get_by_role('button',name='编辑承接情况').count() == 0
            return rows, total
        try:
            for key in (['overview','progress','cost','staff','issues','risk','it/overview','it/grid','engineering','data','log','km'] if section in ['all','base'] else []):
                open_pair(key)
                print('Visual page: '+key,flush=True)
                cases.append(key.replace('/','-'))
                inventory[key]={'old_sections':old.locator('#wrap h3, #wrap h2').all_text_contents(), 'new_sections':new.locator('.ant-card-head-title').all_text_contents()}
                for width in [1440,1280,768]:
                    for label,page in [('before',old),('after',new)]:
                        page.set_viewport_size({'width':width,'height':1000})
                        page.mouse.move(0,0)
                        page.screenshot(path=str(OUT/f'{label}-{key.replace("/","-")}-{width}.png'),full_page=True)
                    assert new.evaluate('document.documentElement.scrollWidth<=innerWidth'),f'{key} overflow at {width}'
                    if key=='overview' and width==768:
                        donuts=new.locator('.donut-pair [data-chart="donut"]')
                        assert donuts.nth(1).bounding_box()['y'] > donuts.first.bounding_box()['y']+100
                    if key=='cost':
                        expect(new.get_by_role('columnheader',name='年度预算使用率',exact=True)).to_be_visible()
                    if key=='staff' and width>=1280:
                        for title in ['科室效率明细','个人负荷与产出']:
                            table=new.locator('.ant-card').filter(has=new.locator('.ant-card-head-title',has_text=title)).locator('.ant-table-content')
                            assert table.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),f'{title} hides original columns at {width}'
                        expect(new.get_by_text('单击行看详情 ｜ 双击行可编辑',exact=True)).to_be_visible()
                    if key=='log':
                        expect(new.get_by_role('button',name='下一页',exact=True)).to_be_disabled()
                        expect(new.get_by_role('columnheader')).to_have_count(0)
                old.set_viewport_size({'width':1440,'height':1000});new.set_viewport_size({'width':1440,'height':1000})
                if key=='overview':
                    assert new.locator('[data-chart="donut"]').count()==3
                    assert new.locator('[data-chart="column"]').count()==2
                    for title,label in [('年度目标达成（实际 / 计划）','年度目标达成'),('里程碑分布（年度目标所处阶段）','里程碑分布')]:
                        before=old.locator('.sec').filter(has=old.locator('h3',has_text=title)).locator('svg').first
                        current=new.get_by_role('img',name=label,exact=True)
                        expected=before.locator('rect').evaluate_all('es=>es.map(e=>[e.getAttribute("x"),e.getAttribute("y"),e.getAttribute("height"),e.getAttribute("fill")])')
                        actual=current.locator('rect').evaluate_all('es=>es.map(e=>[e.getAttribute("x"),e.getAttribute("y"),e.getAttribute("height"),e.getAttribute("fill")])')
                        assert actual==expected,(title,expected,actual)
                    segment = new.get_by_role('img',name='大类构成').get_by_role('button',name='制剂：1',exact=True).locator('path')
                    box = segment.bounding_box()
                    segment.click(position={'x':box['width']*.8,'y':box['height']*.5})
                    dialog=new.get_by_role('dialog').last
                    expect(dialog.get_by_text('P1',exact=True)).to_be_visible();expect(dialog.get_by_text('P2',exact=True)).to_have_count(0)
                    checks.append('总览原柱图几何、三张环图及扇区下钻')
                elif key=='progress':
                    chart=new.get_by_role('img',name='进度时间轴',exact=True)
                    assert chart.locator('circle').count()==1
                    assert chart.locator('circle').get_attribute('fill')=='#fff'
                    expect(new.get_by_text('目标、进度计划、关键节点与纠偏维护',exact=True)).to_have_count(0)
                    checks.append('原甘特计划竖线、实际圆点、图例；无新增维护区')
                elif key=='staff':
                    rows,total=staff_total_rows(5)
                    assert all(rows.nth(i).get_by_role('button',name='编辑承接情况').count()==1 for i in range(4))
                    assert rows.first.locator('td').nth(11).inner_text().strip()=='手工承接说明'
                    expect(new.get_by_role('img',name='科室在研项目数')).to_be_visible()
                    expect(new.get_by_role('img',name='科室人效比')).to_be_visible()
                    total.locator('td').nth(8).get_by_role('button').click()
                    assert new.locator('.staff-ratio .ant-card').nth(1).locator('tbody tr.ant-table-row').count()==1
                    new.get_by_role('combobox',name='项目负责人').click()
                    new.locator('.ant-select-dropdown:visible .ant-select-item-option').filter(has_text='张三').click()
                    staff_total_rows(2)
                    expect(new.get_by_text('筛选范围合计',exact=True)).to_be_visible()
                    new.screenshot(path=str(OUT/'after-staff-total-owner.png'),full_page=True)
                    full_source=copy.deepcopy(source)
                    source['data']['staff_efficiency_depts']=source['data']['staff_efficiency_depts'][:1]
                    source['data']['staff_efficiency_summary']=[source['data']['staff_efficiency_summary'][0],
                        {**source['data']['staff_efficiency_owner_views'][0]['summary'][-1],
                         'capacityNote': historical_capacity}]
                    source['context']['rowKeys']['staff_efficiency_depts']=['一室']
                    source['context']['rowVersions']['staff_efficiency_depts']=[4]
                    source['context']['bootstrap']['scope']='dept'
                    new.goto('about:blank');new.goto(BASE+'#/staff',wait_until='networkidle')
                    rows,_=staff_total_rows(2)
                    assert rows.first.get_by_role('button',name='编辑承接情况').count()==1
                    expect(new.get_by_text('当前范围合计',exact=True)).to_be_visible()
                    new.screenshot(path=str(OUT/'after-staff-total-dept.png'),full_page=True)
                    source.clear();source.update(full_source)
                    checks.append('合计承接与操作单元格三种范围留空；四室编辑、合计定位及两图保留')
                elif key=='risk':
                    expected=old.locator('.sec').filter(has=old.locator('h3',has_text='风险矩阵')).locator('circle').get_attribute('cy')
                    actual=new.get_by_role('img',name='风险矩阵',exact=True).locator('circle').get_attribute('cy')
                    assert actual==expected,(expected,actual)
                    checks.append('风险影响轴仍为0–100，气泡位置与原版相同')
                elif key=='it/overview':
                    assert new.locator('[data-chart="stacked"] .ito-stack > span').count()==5
                    assert new.locator('[data-chart="donut"] g circle').count()==4
                    checks.append('IT四种状态环图、含待补齐的部门堆叠条')
            for module in (km.MODULES if section in ['all','km'] else []):
                open_pair('km')
                old.locator(f'#kmMatrix [data-k="{module.key}"]').click()
                new.goto(BASE+f'#/km?code=P1&module={module.key}',wait_until='networkidle')
                expect(old.locator('#kmLedger .km-edit').first).to_be_visible()
                expect(new.locator('.ant-table-row').first).to_be_visible()
                capture_pair('km-'+module.key)
                old.locator('#kmLedger .km-edit').first.click()
                new.get_by_role('button',name=re.compile(r'^编\s*辑$')).first.click()
                capture_pair('km-'+module.key+'-editor')
                assert writes==[], writes
                old.evaluate('window.closeModal()');new.get_by_role('dialog').last.locator('.ant-modal-close').click()
                old.locator('#kmAdd').click();new.get_by_role('button',name=re.compile('新增.*行')).first.click();capture_pair('km-'+module.key+'-new')
                old.evaluate('window.closeModal()');new.get_by_role('dialog').last.locator('.ant-modal-close').click()
                if module.key=='stb':
                    for name, selector, label in [('limit','#kmxAddLimit','维护指标限度'),('point','#kmxAddPoint','＋ 录入检测点'),('analysis','#kmxAnalysis','记录异常、原因与处置')]:
                        old.locator(selector).click();new.get_by_role('button',name=label,exact=True).click();capture_pair('stability-'+name)
                        old.evaluate('window.closeModal()');new.get_by_role('dialog').last.locator('.ant-modal-close').click()
            if section in ['all','km']:checks.append('十四专项和十四个编辑弹窗的三宽度对照；查看零写入')
            # 数据中心各底单及所有新增/删除/导入/历史入口。
            for dataset in ([key for key in source['context']['allowedDatasets'] if not key.startswith('staff_efficiency_')] if section in ['all','data'] else ['issues'] if section=='confirmations' else []):
                open_pair('data');old.evaluate('key=>window.__PMB__.grid.open(key)',dataset)
                new.goto(BASE+'#/data/'+dataset,wait_until='networkidle')
                capture_pair('grid-'+dataset)
                for action, old_name, new_name in [('create',r'^\+ 新增',r'^\+ 新增'),('import',r'导入',r'导入'),('delete',r'^删除$',r'^删\s*除$')]:
                    if section=='confirmations' and action!='import':continue
                    before=old.locator('#gridBox').get_by_role('button',name=re.compile(old_name)).first
                    after=new.locator('.dataset-grid').get_by_role('button',name=re.compile(new_name)).first
                    if not after.count():after=new.locator('main').get_by_role('button',name=re.compile(new_name)).first
                    assert bool(before.count()) == bool(after.count()), (dataset,action,before.count(),after.count())
                    if before.count():
                        before.click();after.click();expect(new.get_by_role('dialog').last).to_be_visible()
                        capture_pair(action+'-'+dataset)
                        if action == 'import' and dataset == 'issues':
                            csv='项目代码,问题类别,问题描述\nP1,IT,合成问题'
                            old.locator('#impText').fill(csv)
                            old.once('dialog',lambda dialog:(native_confirmations.append({'case':'import-missing-columns-confirm','message':dialog.message}),dialog.dismiss()))
                            old.get_by_role('button',name='合并导入',exact=True).click()
                            new.get_by_role('textbox',name='CSV内容').fill(csv)
                            new.get_by_role('button',name='合并导入',exact=True).click()
                            confirm=new.get_by_role('dialog',name='确定继续导入吗？');expect(confirm).to_be_visible()
                            capture_state(new,OUT,'import-missing-columns-confirm')
                            confirm.get_by_role('button',name=re.compile(r'取\s*消')).click()
                            assert not writes,writes
                        old.evaluate('window.closeModal()');new.get_by_role('dialog').last.locator('.ant-modal-close').click()
                if dataset in ['it_projects','engineering_worklist']:
                    old.locator('#gridBox').get_by_role('button',name='修改历史').first.click();new.get_by_role('button',name='修改历史').first.click()
                    expect(new.get_by_text(re.compile('合成历史操作人'))).to_be_visible();capture_pair('history-'+dataset)
                    old.locator('details summary').click();new.locator('details summary').click();capture_pair('history-expanded-'+dataset)
                    old.evaluate('window.closeModal()');new.get_by_role('dialog').last.locator('.ant-modal-close').click()
            if section=='confirmations':checks.append('缺列导入原确认文字、组件最终显示及取消零写入')
            if section in ['all','data']:checks.append('全部获准底单及新增/导入/删除/历史弹窗三宽度对照；新旧入口成对存在')
            if section in ['all','aux']:
                # 业务表单使用原入口，取消不保存。
                for key, title, expression in [('progress','滞后清单','window.editGoal(D.goals[0])'),('issues','问题台账','window.editIssue(D.issues[0])'),('risk','风险台账','window.editRisk(D.risks[0])'),('staff','科室效率明细','window.editDept(D.depts[0])'),('staff','个人负荷与产出','window.editPerson(D.people[0])')]:
                    open_pair(key);old.evaluate(expression)
                    new.locator('.ant-card').filter(has=new.locator('.ant-card-head-title',has_text=title)).locator('tbody tr.ant-table-row').first.dblclick()
                    capture_pair('business-editor-'+title)
                for name, label in [('staff-capacity','编辑承接情况'),('staff-project','编辑')]:
                    open_pair('staff');old.get_by_role('button',name=label,exact=True).first.click();new.get_by_role('button',name=re.compile(r'^'+(r'编\s*辑' if label=='编辑' else label)+r'$'),exact=True).first.click();capture_pair(name)
                # 项目详情与其中编辑和新增入口。
                open_pair('cost');old.evaluate("window.projModal('P1')");new.get_by_role('img',name='预算使用率TOP15').get_by_role('button').click();capture_pair('project-detail')
                for name, expression, button in [('project-editor',"window.editProject('P1')",'✎ 编辑项目信息'),('deviation-editor',"window.editDev('P1')",'✎ 编辑')]:
                    old.evaluate(expression);new.get_by_role('dialog').get_by_role('button',name=button,exact=True).click();capture_pair(name)
                    new.get_by_role('dialog').last.locator('.ant-modal-close').click();old.evaluate("window.projModal('P1')")
                for name in ['关键节点','年度目标','问题']:
                    old.locator('#modal').get_by_text('+ 新增'+name,exact=True).click();new.get_by_role('dialog').get_by_role('button',name='+ 新增'+name,exact=True).click();capture_pair('project-add-'+name)
                    new.get_by_role('dialog').last.locator('.ant-modal-close').click();old.evaluate("window.projModal('P1')")
                # 独立权限页、人员表单、保存成功提示。
                old.goto('http://baseline.local/permissions',wait_until='networkidle');new.goto('about:blank');new.goto(BASE+'#/permissions',wait_until='networkidle');capture_pair('permissions')
                old.get_by_role('button',name=re.compile('合成成员')).first.click();new.get_by_role('button',name='合成成员 · synth-user',exact=True).first.click();capture_pair('permission-member')
                old.locator('#cancel').click();new.get_by_role('region',name='成员授权 · 合成成员').get_by_role('button',name=re.compile(r'取\s*消')).click()
                old.get_by_role('button',name='保存角色权限').click();new.get_by_role('button',name='保存角色权限').click();expect(new.get_by_role('dialog',name='角色权限已保存')).to_be_visible();capture_pair('permission-save')
                checks.append('业务编辑、项目详情和嵌套新增、权限成员及保存反馈三宽度对照')
                for mode in ['login','denied','whoami']:
                    entry={'kind':mode,'clientId':'synthetic-client','corpId':'synthetic-corp','displayName':'合成用户','bootstrap':source['context']['bootstrap']}
                    def mode_html(route):
                        response=route.fetch()
                        route.fulfill(response=response,body=response.text().replace('</head>','<script id="pm-entry" type="application/json">'+dump(entry)+'</script></head>'))
                    new.route(BASE,mode_html)
                    old.goto('http://baseline.local/'+mode,wait_until='networkidle');new.goto(BASE,wait_until='networkidle')
                    capture_pair(mode)
                    new.unroute(BASE,mode_html)
                for name, old_selector, new_selector in [
                    ('directives','#btnDv','批示意见'),('monthly-report','#btnExp','月度报告'),('ai-chat','#btnAI','AI 助手'),('alerts','#kmBell','到期预警')]:
                    open_pair('overview');old.locator(old_selector).click();new.get_by_role('button',name=new_selector,exact=True).click()
                    capture_pair(name)
                    if name=='directives':
                        old.evaluate('window.feedback(0)');new.get_by_role('button',name='回填落实反馈',exact=True).click()
                        capture_pair('directive-feedback')
                checks.append('登录、拒绝、权限自检、批示和反馈、月报、AI抽屉及预警浮层三宽度对照')
                open_pair('cost')
                new.get_by_role('img',name='预算使用率TOP15').get_by_role('button').click()
                dialog=new.get_by_role('dialog').last
                expect(dialog.get_by_text('项目详情 · P1',exact=True)).to_be_visible()
                expect(new.locator('.ant-drawer')).to_have_count(0)
                expect(dialog.get_by_role('img',name='项目总进度时间轴')).to_be_visible()
                expect(dialog.get_by_text('关键节点（1）',exact=False)).to_be_visible()
                new.screenshot(path=str(OUT/'after-project-detail.png'),full_page=True)
                checks.append('原项目详情居中弹窗、时间轴和连续区块')
                assert writes==[],writes
                new.goto(BASE+'#/issues',wait_until='networkidle')
                new.get_by_role('img',name='闭环进度分布').get_by_role('button',name='滞后：1',exact=True).click()
                dialog=new.get_by_role('dialog').last
                dialog.locator('tbody tr.ant-table-row').first.dblclick()
                editor=new.get_by_role('dialog',name='编辑问题反馈进度',exact=True)
                field=editor.get_by_role('textbox',name='进度 I1',exact=True)
                field.fill('30')
                editor.locator('.ant-modal-close').click()
                assert writes==[],writes
                dialog=new.get_by_role('dialog').last;dialog.locator('tbody tr.ant-table-row').first.dblclick()
                editor=new.get_by_role('dialog',name='编辑问题反馈进度',exact=True);editor.get_by_role('textbox',name='进度 I1',exact=True).fill('30')
                editor.get_by_role('button',name=re.compile(r'保\s*存')).click()
                expect(editor).not_to_be_visible()
                assert writes==[{'changes':[{'dataset':'issues','rowKey':'I1','version':4,'patch':{'prog':30}}]}],writes
                checks.append('原双击编辑，取消零写入，保存一次且稳定行键/版本正确')
            assert errors==[],errors
            assert unexpected==[],unexpected
            report={'baseline':REFERENCE,'section':section,'checks':checks,'page_errors':errors,'unexpected_requests':unexpected,'synthetic_writes':writes,'inventory':inventory,'visual_cases':cases,'widths':[1440,1280,768],'confirmation_cases':confirmation_cases,'native_confirmations':native_confirmations}
            (OUT/('result.json' if section=='all' else section+'-result.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            print('UI preservation browser checks: PASS')
            print(json.dumps({key:report[key] for key in ['baseline','checks','page_errors','unexpected_requests','synthetic_writes']},ensure_ascii=False))
        except Exception:
            new.screenshot(path=str(OUT/'failure.png'),full_page=True)
            print(json.dumps({'errors':errors,'unexpected':unexpected,'writes':writes},ensure_ascii=False))
            raise
        finally:browser.close()

if __name__=='__main__':main()
