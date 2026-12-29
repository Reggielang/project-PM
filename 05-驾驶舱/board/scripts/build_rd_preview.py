"""将候选构建与脱敏样例打入独立验收文件。只由开发者在本地执行。"""
import json,re,sys
from pathlib import Path as P
board=P(__file__).resolve().parents[1]
dest=board.parents[1]/'output'/'integrate-rd-dashboard-v13'
dist=dest/'candidate'
ht=dest/'驾驶舱验证.html'
def read(path):
 return path.read_text(encoding="utf-8-sig")
sys.path[:0]=[str(board/'tests'),str(board)]
from ant_business_browser_check import fixture
from data import datasets as rules
s=fixture()
from data import km
s["modules"]=[km.module_meta(m) for m in km.MODULES]
from ant_km_browser_check import initial_rows
s["moduleRows"]={code:{m.key:initial_rows(code,m) for m in km.MODULES} for code in ("P1","P2")}
c=s['context']
depts=['汇宇制药-药物研究院-化学药物研究所','质量部','汇宇制药-药物研究院-化学药物研究所-化学研究一室','汇宇制药-药物研究院-立项管理部','内江生产基地','国内注册部','汇宇制药-药物研究院-化学药物研究所-工艺一部']
names=['张一','李二','王小明','陈四','钱五','陈小六','周七','赵八']
seq=[[0],[2,3],[1,3,5],[4,2,3],[6,2],[2,6],[3],[2],[0,3,1,6],[3,1],[3],[1,2],[2,1,3],[1,3],[2,3,4]]
ns=[2,3,4,2,3,1,1,1,4,1,4,1,4,1,2]
s['data']['issues']=[dict(s['data']['issues'][0],cat='项目相关',desc='第%d项模拟事项'%(i+1),respDept='、'.join(depts[x] for x in seq[i%15]),resp='、'.join(names[i%4:i%4+ns[i%15]]),detail='反馈记录') for i in range(80)]
c['rowKeys']['issues']=['I'+str(i+1) for i in range(80)]
c['rowVersions']['issues']=[1]*80
c['fieldRules'].update(rules.FIELD_RULES)
c['issueDepartments']={'paths':[d.split('-') for d in depts],'aliases':{}}
c['editableFields']['issues']=list(s['data']['issues'][0])
c['createFields']['issues']=c['editableFields']['issues']
c['bootstrap']['displayName']='离线验证'
c['importableDatasets']=['issues']
s['data']['meta']['issueCats']=['项目相关','AI相关','质量管理']
s['data']['risks'][0].update(prob=60,impact=50)
for i,row in enumerate(s['data']['issues']):
 done=i%5==4
 row.update(prio=['高','中','低'][i%3],cat=['项目相关','AI相关','质量管理'][i%3],code='P1' if i%2==0 else 'P2',raiseYm='2026-08' if i<30 else '2026-09',targetYm=['2026-10','2026-08','2026-11'][i%3],prog=100 if done else (20+i*10)%100,status='已闭环' if done else '进行中',inPerf='是' if i%2==0 else '否',detail='完成复核' if done else '等待责任人确认',desc='模拟事项 %02d · '%(i+1)+['核对项目计划节点与责任分工','整理会议纪要和反馈','补充阶段验收记录'][i%3])

from data.rd import SUBJECTS,DAYS
from data.staff_efficiency import summarize
s['subjects']=SUBJECTS
s['departments']=DAYS
d=s['data']
c['bootstrap']['flags'].update(exportMonthly=True,direct=True,viewLog=True)
c['bootstrap']['allowedPages']=['overview','progress','budget','cost','staff','capacity','issues','risk','km','it','engineering','data','log']
c['bootstrap']['allPages']=c['bootstrap']['allowedPages']
c['importableDatasets']+=['monthly','goals','projects']
c['datasetTokens']={key:'offline' for key in c['importableDatasets']}
c['deletableDatasets']=list(dict.fromkeys(c['deletableDatasets']+['issues','risks']))
c['deletableDatasets']+=['goals']
c['editableFields']['goals']=['planLast','fin','status','ontime']
c['createFields']['goals']=['code','goal','planFirst','planLast','group','inKpi','status','fin']
c['requiredFields']['goals']=['code','goal']
c['defaultMonth']='2026-06'
d['meta'].update(asOf='2026-06',yearBudget=1200)
d['projects']=[]
d['goals']=[]
d['people']=[]
d['monthly']=[]
d['staff_efficiency_projects']=[]
d['staff_efficiency_depts']=[]
s['edits']={}
for idx,office in enumerate(['一室','二室','三室','四室']):
 dept='化学研究'+office
 d['staff_efficiency_depts'].append(dict(dept=office,headcount=6,actualHeadcount=4,capacityNote='手工承接说明'))
 s['edits'][office]=dict(code=office,version=1,director='主任'+str(idx+1),items={})
 for j in range(4):
  n=idx*4+j+1
  name=['张三','李四','王五','赵六'][j]+str(idx+1)
  d['people'].append(dict(name=name,no='Y'+str(n),dept=dept,projs=['P'+str(n)]))
  code='P'+str(n)
  d['projects'].append(dict(code=code,name=['缓释制剂','口服制剂','注射剂','原料药'][j]+'研究 '+str(n).zfill(2),
    dept=dept,owner=name,team=[name,'研究员'+str(idx+1)],teamN=2,stage='实验室研究',big='制剂' if j!=3 else '原料药',sub='复杂制剂' if j!=3 else '原料药',
    prio=None if n in (5,15) else 10 if n==11 else n,prioCat='在研',pw=10,totB=184 if n==1 else 240,totS=84 if n==1 else 17+n,yrB=100 if n==1 else (20+n if n<14 else None),yrS=54 if n==1 else n,financeVersion=1,financeSource='年度财务'))
  for m in range(6):
   d['monthly'].append(dict(code=code,ym='2026-0'+str(m+1),amt=9 if n==1 else (n if m==0 else 0)))
  if n!=16:
   k='D'+str(n)
   d['staff_efficiency_projects'].append(dict(dept=office,stageCategory='在研' if j!=1 else '申报',sourceCode=code,projectName=d['projects'][-1]['name'],
     sourceStage='阶段说明',stageFactor=1,difficultyFactor=1,workloadFactor=1,formulationPeople=1,qualityPeople=1,projectTotal=2,remark=''))
   s['edits'][office]['items'][k]=dict(manager=name,position=['项目经理','高级项目经理','助理项目经理','项目经理'][j],managerN=1,otherN=1)
d['staff_efficiency_summary']=summarize(d['staff_efficiency_depts'],d['staff_efficiency_projects'],'all')
d['staff_efficiency_owner_views']=[]
d['depts']=[dict(dept='化学研究'+x,n=4,inEff=True) for x in ['一室','二室','三室','四室']]
# 按原达成底单的“年度目标 + 项目大类”建样例。明细由不同项目承接，不能把序号写进目标名。
for n in range(17,41):
 idx=(n-17)%16
 template=d['projects'][idx]
 code='P'+str(n)
 d['people'][idx]['projs'].append(code)
 d['projects'].append(dict(template,code=code,name=template['name'][:-2]+str(n),prio=n,
   yrB=None,yrS=None,totS=None,financeVersion=0,financeSource=''))

categories=[
 ('获得批件','制剂','获得批件',18,2),
 ('递交申报','制剂','申报与发补',26,13),
 ('递交CTD资料','原料药','申报与发补',9,7),
 ('完成发补(制剂)','制剂','申报与发补',24,5),
 ('完成发补(原料药)','原料药','申报与发补',9,5),
 ('完成工艺验证(制剂)','制剂','工艺验证',30,4),
 ('完成工艺验证(原料药)','原料药','工艺验证',9,2),
]
d['achieve']=[]
for goal,big,group,planned,finished in categories:
 d['achieve'].append(dict(goal=goal,big=big,group=group,planN=planned))
 projects=[p for p in d['projects'] if p['big']==big and p['code']!='P16']
 for i,p in enumerate(projects[:planned]):
  done=i<finished
  m=(1 if done else 7)+len(d['goals'])%6
  date=f'2026-{m:02d}-18'
  d['goals'].append(dict(year=2026,code=p['code'],name=p['name'],dept=p['dept'],owner=p['owner'],goal=goal,big=big,sub=p['sub'],group=group,
    inKpi='是',planFirst=date,planLast=date,fin=date if done else '',ontime='按期' if done else '',status='已完成' if done else '进行中'))
for i,goal in enumerate(['完成预试生产','完成预BE备案']):
 d['goals'].append(dict(d['goals'][i],goal=goal,group='预试生产' if i==0 else '备案与BE',
   inKpi='否',planFirst='',planLast='',fin='',ontime='',status='进行中'))
assert len({(g['code'],g['goal']) for g in d['goals']})==len(d['goals'])==127
assert sum(a['planN'] for a in d['achieve'])==125 and sum(bool(g['fin']) for g in d['goals'])==38
for dataset in ['projects','goals','monthly','people','achieve','depts','staff_efficiency_depts','staff_efficiency_projects']:
 rows=d[dataset];c['rowVersions'][dataset]=[1]*len(rows)
 c['rowKeys'][dataset]=[r['code'] if dataset=='projects' else 'D'+str(i+1) for i,r in enumerate(rows)]
s['years']={}
examples=[next(g for g in d['goals'] if g['goal']==a['goal']) for a in d['achieve']]
for year in [2025,2026,2027]:
 goals=[dict(g,year=year,fin='',status='进行中',planLast=f'{year}-01-18',planFirst=f'{year}-01-12') for g in examples[:6]] if year!=2026 else d['goals']
 if year==2025:goals.append(dict(goals[0],**{k:d['projects'][15][k] for k in ['code','name','big','sub','dept','owner']},goal=examples[6]['goal'],group=examples[6]['group']))
 s['years'][year]=dict(goals=goals,apps={},edits=s['edits'] if year==2026 else {},pool=1200,
  projects=[p if year==2026 else dict(p,yrB=(30+year-2025 if i<6 else None),yrS=None,financeVersion=0) for i,p in enumerate(d['projects'])])
s['years'][2026]['apps']['P2']=dict(lines={'s210':dict(q=[1000000,1000000,0,0],s=[2000000]+[0]*6),'s400':dict(q=[1000000,0,0,0],s=[1000000]+[0]*6)},days={},amount=3,version=1,status='填报中',history=[])
s['years'][2026]['apps']['P1']=dict(lines={'s100':dict(q=[25000000]*4,s=[100000000]+[0]*6)},days={},amount=100,version=1,status='已审定',history=[])

s['years'][2026]['projects'][0]['approved']={'lines':s['years'][2026]['apps']['P1']['lines']}
s['years'][2026]['actual']=[dict(code='P1',ym=f'2026-0{i}',amounts={'s100':9000000}) for i in range(1,7)]
def make_html():
 index=read(dist/'index.html')
 js=read(dist/re.search(r'/static/ui/([^\x22]+\.js)',index)[1])
 css=read(dist/re.search(r'/static/ui/([^\x22]+\.css)',index)[1])
 sample=json.dumps(s,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
 head="""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'">
<title>研发项目管理驾驶舱 · 年度整合验证</title>
<style>"""+css+"""
#preview-note{display:flex;align-items:center;flex-wrap:wrap;gap:8px 16px;font:13px/1.6 "Microsoft YaHei",sans-serif;background:#edf4fc;color:#0f3865;padding:6px 16px;border-bottom:1px solid #cadbec}
@media(min-width:761px){#preview-note{margin-left:196px}}
#preview-note a{color:#174d85;text-decoration:underline;text-underline-offset:3px;}
#preview-note a[aria-current="page"]{font-weight:bold;color:#08284a}
#preview-note span{margin-left:auto}
</style></head><body>
<nav id="preview-note"><strong>离线验证</strong><a href="#/issues">问题台账</a><a href="#/data/issues">问题闭环底单</a><a href="#/risk">风险预警对照</a><label>模拟身份 <select id="sample-role" aria-label="模拟身份"><option>Admin</option><option>PMO</option><option>项目负责人</option><option>科室主任</option><option>科室副主任</option><option>所长</option><option>董事长</option></select></label><button id="restart">重置样例</button><span>仅本机模拟 · 不连接生产系统</span></nav>
<div id="root"></div>
<script>
if (!location.hash) location.hash='/overview';
function mark(){document.querySelectorAll('#preview-note a').forEach(a=>a.setAttribute('aria-current',a.hash===location.hash?'page':'false'))}
window.addEventListener('hashchange',mark);mark();
const snapshot="""+sample+""";
"""+read(board/'tests/rd_preview.js')+"""</script><script type="module">"""
 html=head+js.replace('</script','<\\/script')+'</script></body></html>'
 ht.write_text(html,encoding='utf-8')
 print(ht,len(html.encode()),"bytes",len(s['data']['issues']),"rows")
make_html()