"""Build a local review index from completed browser evidence, without publishing."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'output/ant-design-frontend'
report=json.loads((OUT/'preservation/result.json').read_text(encoding='utf-8'))
assert report.get('section')=='all' and not report['page_errors'] and not report['unexpected_requests'], 'Full visual run must pass first'
detail=json.loads((OUT/'preservation/detail-result.json').read_text(encoding='utf-8'))
assert not detail['page_errors'] and not detail['unexpected_requests']
labels={'overview':'项目总览','progress':'项目进度','cost':'成本分析','staff':'人员效率','issues':'问题闭环','risk':'风险预警','it-overview':'IT总览','it-grid':'IT工程','engineering':'工程部','data':'数据中心','log':'系统日志（空列表）','km':'关键指标','project-detail':'项目详情','project-editor':'编辑项目信息','deviation-editor':'编辑纠偏措施','staff-capacity':'科室承接情况编辑','staff-project':'人效比项目编辑','permissions':'权限管理','permission-member':'成员授权','permission-save':'角色保存反馈','login':'登录','denied':'拒绝访问','whoami':'权限自检','directives':'批示意见','directive-feedback':'落实反馈','monthly-report':'月度工作报告','ai-chat':'AI助手','alerts':'到期预警（空列表）','issue-detail':'问题详情','person-detail':'个人详情','goal-drill':'年度目标下钻','stability-limit':'稳定性指标限度','stability-point':'稳定性检测点','stability-analysis':'稳定性异常分析','import-missing-columns-confirm':'导入缺列确认','leave-with-draft-confirm':'未保存草稿离开确认','discard-pending-attachment':'放弃待提交附件确认','delete-attachment-confirm':'删除附件确认','delete-ledger-confirm':'删除台账确认','template-generate-confirm':'生成模板确认','stability-import-confirm':'稳定性导入确认','alerts-populated':'到期预警（有记录）','role-save-feedback':'角色权限保存反馈','revoke-member-confirm':'成员撤权确认','log-populated':'系统日志（有记录及翻页）'}
modules=dict(zip(['ref','bn','eq','mat','mth','frm','pv','nc','be','stb','dos','rp','dev','fda'],['参比制剂','项目预算','生产设备评估与建设','关键物料','方法开发验证转移','处方工艺开发','生产调试与验证','非临床研究','临床与BE','稳定性研究','申报资料撰写与审核','关键注册路径','器械验证','FDA迎检']))
datasets=dict(zip(['projects','goals','achieve','nodes','tasks','deviation','issues','risks','depts','people','monthly','it_projects','engineering_worklist'],['项目主数据','年度目标','年度目标达成汇总','关键节点','进度计划','纠偏措施','问题闭环','风险预警','科室编制','人员名册','月度累计支出','IT工程','工程部工作清单']))
def label(name):
    if name in labels:return labels[name]
    if name.startswith('km-'):
        parts=name.split('-');return modules[parts[1]]+({'editor':' · 编辑','new':' · 新增'}.get(parts[-1],' · 台账'))
    if name.startswith('business-editor-'):return name.removeprefix('business-editor-')+' · 编辑'
    if name.startswith('project-add-'):return '项目详情 · 新增'+name.removeprefix('project-add-')
    for prefix,title in [('history-expanded-','修改历史展开'),('history-','修改历史'),('grid-','底单'),('create-','新增'),('delete-','删除确认'),('import-','导入')]:
        if name.startswith(prefix):return datasets[name.removeprefix(prefix)]+' · '+title
    return name
entries=[]
for name in dict.fromkeys(report['visual_cases']+detail['visual_cases']):
    files={}
    for width in (1440,1280,768):
        for side in ('before','after'):
            path=f'preservation/{side}-{name}-{width}.png'
            assert (OUT/path).exists(),path
            files[f'{side}-{width}']=path
            bottom=f'preservation/{side}-{name}-{width}-bottom.png'
            if (OUT/bottom).exists() and (OUT/bottom).stat().st_mtime >= (OUT/path).stat().st_mtime:files[f'{side}-{width}-bottom']=bottom
    entries.append({'name':name,'label':label(name),'paired':True,'files':files})
for folder in ('preservation','foundation','km','permissions-log'):
    data=report if folder=='preservation' else json.loads((OUT/folder/'result.json').read_text(encoding='utf-8'))
    for name in data.get('confirmation_cases' if folder=='preservation' else 'visual_cases',[]):
        files={}
        for width in (1440,1280,768):
            path=f'{folder}/{name}-{width}.png';assert (OUT/path).exists(),path
            files[f'after-{width}']=path
        entries.append({'name':name,'label':label(name),'paired':False,'files':files})
body="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>原界面与 React + Ant Design 对照验收</title>
<style>body{margin:0;background:#eef3f8;font:14px 'Microsoft YaHei',sans-serif;color:#203349}header{position:sticky;top:0;background:white;padding:16px;border-bottom:1px solid #ccc;z-index:1}h1{font-size:18px;margin:0 0 10px}select,button{padding:6px;margin-right:10px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px;padding:12px}.pane{min-width:0}.pane img{width:100%;background:white}.caption{padding:8px;background:white}.note{font-size:12px;color:#60758a;margin-top:8px}a{color:#1768c8}pre{white-space:pre-wrap} @media(max-width:900px){.pair{grid-template-columns:1fr}}</style>
<header><h1>原界面与 React + Ant Design 对照验收</h1><select id="case"></select><select id="width"><option>1440</option><option>1280</option><option>768</option></select><label><input type="checkbox" id="bottom">弹窗底部</label><div class="note">基线：6f40aed 的页面与全部 14 个脚本；相同合成数据与日期。图片可点击查看原尺寸。确认弹窗替代浏览器原生确认框时，仅展示组件截图；原确认文字见<a href="preservation/result.json" target="_blank">结果记录</a>。</div></header>
<div class="pair"><div class="pane"><div class="caption">原界面</div><a id="oldlink" target="_blank"><img id="old"></a><pre id="oldnote"></pre></div><div class="pane"><div class="caption">React + Ant Design</div><a id="newlink" target="_blank"><img id="new"></a></div></div>
<script id="evidence" type="application/json">__DATA__</script><script>
const entries=JSON.parse(document.querySelector('#evidence').textContent),choose=document.querySelector('#case'),width=document.querySelector('#width'),bottom=document.querySelector('#bottom');
entries.forEach((entry,i)=>{const option=document.createElement('option');option.value=i;option.textContent=`${i+1}. ${entry.label}`;choose.append(option)});
function show(){const entry=entries[choose.value],suffix=bottom.checked?'-bottom':'';for(const [side,id] of [['before','old'],['after','new']]){const file=entry.files[`${side}-${width.value}${suffix}`]||entry.files[`${side}-${width.value}`],img=document.querySelector('#'+id);img.hidden=!file;if(file){img.src=file;document.querySelector('#'+id+'link').href=file}}document.querySelector('#oldnote').textContent=entry.paired?'':'此状态展示组件截图；对应操作、确认及请求验证见同目录 result.json。'}choose.onchange=width.onchange=bottom.onchange=show;show();
</script></html>"""
(OUT/'visual-index.html').write_text(body.replace('__DATA__',json.dumps(entries,ensure_ascii=False).replace('<','\\u003c')),encoding='utf-8')
manifest={'paired_states':sum(entry['paired'] for entry in entries),'component_states':sum(not entry['paired'] for entry in entries),'widths':[1440,1280,768],'entries':entries}
(OUT/'visual-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
print(f"Visual index: {manifest['paired_states']} paired states, {manifest['component_states']} component states, 3 widths")
print(OUT/'visual-index.html')
