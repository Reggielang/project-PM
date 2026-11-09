# -*- coding: utf-8 -*-
"""Supplemental paired checks for issue/person detail and KPI drill dialogs."""
import json
import re
from playwright.sync_api import sync_playwright, expect
from ant_ui_preservation_browser_check import historical, SCRIPTS, km
from ant_business_browser_check import fixture, ROOT, BASE

OUT=ROOT/'output/ant-design-frontend/preservation'

def main():
    source=fixture();source['data']['cost']=[];source['context']['defaultMonth']='2026-11';source['data']['meta']['asOf']='2026-11'
    source['context']['bootstrap']['allPages']=source['context']['bootstrap']['allowedPages']
    legacy=historical('board.html');at=legacy.index('window.__DATA__=');head=legacy.rfind('<script>',0,at);tail=legacy.index('\n',at)
    dump=lambda value:json.dumps(value,ensure_ascii=False).replace('<','\\u003c')
    legacy=legacy[:head]+'<script>window.__BRIDGE__='+dump(source['context'])+';</script>'+''.join('<script src="/static/'+name+'"></script>' for name in SCRIPTS)+'<script>window.__DATA__='+dump(source['data'])+';'+legacy[tail:]
    scripts={name:historical(name) for name in SCRIPTS};errors=[];unexpected=[];cases=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=True)
        context=browser.new_context(viewport={'width':1440,'height':1000},timezone_id='Asia/Shanghai')
        old=context.new_page();new=context.new_page()
        for page in [old,new]:page.on('pageerror',lambda error:errors.append(str(error)))
        def api(route):
            path=route.request.url.split('/api/',1)[1].split('?',1)[0]
            if path=='bootstrap':data=source['context']['bootstrap']
            elif path=='ui-context':data=source
            elif path=='km/meta':data={'modules':[km.module_meta(module) for module in km.MODULES],'projects':[],'counts':{},'scope':'all','canEdit':False}
            elif path=='alerts':data={'alerts':[],'counts':{}}
            elif path=='ai/analysis':data={}
            elif path in ['user-state','log']:data={'saved':1}
            else:unexpected.append((route.request.method,path));route.fulfill(status=500,json={'detail':'Unconfigured synthetic API'});return
            route.fulfill(json=data)
        def baseline(route):
            path=route.request.url.split('http://baseline.local',1)[1]
            if path=='/':route.fulfill(body=legacy,content_type='text/html')
            elif path.startswith('/static/'):route.fulfill(body=scripts[path.split('/')[-1]],content_type='text/javascript')
            elif '/api/' in path:api(route)
            else:route.fulfill(status=404)
        old.route('http://baseline.local/**',baseline);new.route('http://127.0.0.1:5196/api/**',api)
        try:
            for name,key,title in [('issue-detail','issues','问题台账'),('person-detail','staff','个人负荷与产出'),('goal-drill','overview',''),('project-detail','cost','')]:
                old.goto('http://baseline.local/',wait_until='networkidle');old.evaluate('key=>{S.page=key;window.render()}',key)
                new.goto(BASE+'#/'+key,wait_until='networkidle')
                if name=='project-detail':
                    old.evaluate("window.projModal('P1')");new.get_by_role('img',name='预算使用率TOP15').get_by_role('button').click()
                    expect(new.locator('.ant-descriptions-row').filter(has_text='预计完成').get_by_role('button')).to_have_count(0)
                    for _ in range(2):
                        old.locator('#modal').get_by_role('columnheader',name=re.compile('^年度目标')).click()
                        new.get_by_role('dialog').get_by_role('columnheader',name='年度目标',exact=True).click()
                        expect(new.get_by_role('dialog')).to_be_visible();expect(old.locator('#modal')).to_be_visible()
                elif title:
                    old.locator('.sec').filter(has=old.locator('h3',has_text=title)).locator('tbody tr').first.click()
                    new.locator('.ant-card').filter(has=new.locator('.ant-card-head-title',has_text=title)).locator('tbody tr.ant-table-row').first.click()
                else:
                    old.locator('.kpi').nth(1).click();new.locator('.business-kpis>.ant-card').nth(1).click()
                expect(new.get_by_role('dialog')).to_be_visible();expect(old.locator('#modal')).to_be_visible()
                cases.append(name)
                for width in [1440,1280,768]:
                    for label,page in [('before',old),('after',new)]:
                        page.set_viewport_size({'width':width,'height':1000});page.screenshot(path=str(OUT/f'{label}-{name}-{width}.png'),full_page=True,animations='disabled')
                        if name=='project-detail':
                            for scroll in page.locator('#modal' if label=='before' else '.ant-modal-container,.ant-modal-body').all():
                                if scroll.is_visible() and scroll.evaluate('e=>e.scrollHeight>e.clientHeight+2'):
                                    scroll.evaluate('e=>e.scrollTop=e.scrollHeight');page.screenshot(path=str(OUT/f'{label}-{name}-{width}-bottom.png'),full_page=True,animations='disabled');scroll.evaluate('e=>e.scrollTop=0')
                for page in [old,new]:page.set_viewport_size({'width':1440,'height':1000})
            assert not errors and not unexpected,(errors,unexpected)
            result={'baseline':'6f40aed','visual_cases':cases,'page_errors':errors,'unexpected_requests':unexpected}
            (OUT/'detail-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print('Detail dialog visual checks: PASS');print(json.dumps(result,ensure_ascii=False))
        except Exception:
            new.screenshot(path=str(OUT/'detail-failure.png'),full_page=True);raise
        finally:browser.close()

if __name__=='__main__':main()
