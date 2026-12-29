const store='pm-v13-check.20261228.2';
const roleInput=document.getElementById('sample-role');
const yearKey=store+'.year';
const clone=structuredClone;
let state=JSON.parse(localStorage.getItem(store)||'null')||snapshot;
let role=localStorage.getItem(store+'.role')||'Admin';
let current=Number(sessionStorage.getItem(yearKey)||2026);
if(!state.years[current])current=2026;
roleInput.value=role;
const save=()=>localStorage.setItem(store,JSON.stringify(state));
roleInput.onchange=()=>{localStorage.setItem(store+'.role',roleInput.value);location.reload()};
document.getElementById('restart').onclick=()=>{if(confirm('仅清除本验证文件的模拟修改，恢复初始样例？')){
  localStorage.removeItem(store);localStorage.removeItem(store+'.role');sessionStorage.removeItem(yearKey);location.reload();}};
const globalRole=['Admin','PMO','所长','董事长'].includes(role);
const admin=['Admin','PMO'].includes(role),chief=['科室主任','科室副主任'].includes(role),owner=role==='项目负责人';
const grants={fill:admin||owner,allocate:admin,review:admin||chief,staff:admin||chief,finance:admin};
const boot=clone(state.context.bootstrap);
boot.scope=globalRole?'all':owner?'own':'dept';boot.role=role;boot.configuredRole=role;
boot.canManagePermissions=role==='Admin';boot.dept=globalRole?null:'化学研究一室';boot.person=owner?'张三1':null;
boot.displayName=owner?'张三1':'验证 · '+role;
boot.flags.edit=admin||chief||owner;boot.flags.projectAdmin=admin;boot.flags.viewAll=globalRole;
if(role!=='Admin')boot.allowedPages=boot.allowedPages.filter(p=>!['it','engineering','log'].includes(p)&&(!owner||p!=='capacity'));
const allowed=p=>globalRole||(owner?p.owner===boot.person:p.dept===boot.dept);
function readYear(year,report){
 const y=state.years[year],d=clone(state.data),c=clone(state.context);
 c.bootstrap=boot;
 d.projects=clone(y.projects.filter(allowed));
 const codes=new Set(d.projects.map(p=>p.code));
 const goals=yr=>(state.years[yr]?.goals||[]).filter(g=>codes.has(g.code)).map(g=>
   report && g.fin?.slice(0,7)>report?{...g,fin:null,status:'进行中',ontime:null}:g);
 d.goals=goals(year);
 const monthly=d.monthly.filter(m=>m.ym.startsWith(String(year))&&codes.has(m.code)&&(!report||m.ym<=report));
 d.monthly=monthly;
 if(report) for(const p of d.projects){const rows=monthly.filter(r=>r.code===p.code);p.yrS=rows.length?rows.reduce((t,r)=>t+r.amt,0):null;}
 d.meta.namedBudget=d.projects.reduce((n,p)=>n+(p.yrB||0),0);
 d.meta.yearBudget=globalRole?y.pool:d.meta.namedBudget;
 d.meta.otherBudget=d.meta.yearBudget-d.meta.namedBudget;
 d.meta.spendAll=d.meta.spendProj=d.projects.reduce((n,p)=>n+(p.yrS||0),0);
 d.meta.nonProj=0;
 for(const a of d.achieve)a.planN=d.goals.filter(g=>g.goal===a.goal&&g.big===a.big&&g.inKpi==='是'&&g.status!=='已取消').length;
 for(const name of ['issues','risks','nodes','tasks','deviation'])d[name]=d[name].filter(r=>!r.code||codes.has(r.code));
 if(!globalRole){
   d.people=d.people.filter(r=>owner?r.name===boot.person:r.dept===boot.dept);
   d.depts=d.depts.filter(r=>r.dept===boot.dept);
   d.staff_efficiency_depts=d.staff_efficiency_depts.filter(r=>r.dept==='一室');
   d.staff_efficiency_projects=d.staff_efficiency_projects.filter(r=>codes.has(r.sourceCode));
   d.staff_efficiency_summary=d.staff_efficiency_summary.filter(r=>r.dept==='一室');
 }
 for(const name of Object.keys(c.rowKeys)){
    if(!Array.isArray(d[name]))continue;
    c.rowKeys[name]=d[name].map((r,i)=>name==='projects'?r.code:name==='issues'?'I'+(i+1):name==='goals'?year+'|'+r.code+'|'+r.goal:c.rowKeys[name][i]||'D'+(i+1));
    c.rowVersions[name]=d[name].map(()=>1);
 }
 const actual=monthly.map(m=>m.ym).sort().at(-1)||'';
 d.meta.asOf=actual;c.defaultMonth=actual||year+'-01';
 if(!actual){d.meta.spendAll=null;d.meta.spendProj=null;}
 c.annual={year,years:[2025,2026,2027],annualAsOf:actual,cumulativeAsOf:'2026-06',poolVersion:y.poolVersion||1,
  previous:[2025,2026].filter(v=>v<year).flatMap(goals).filter(g=>!g.fin&&g.status!=='已取消'),
  neighbours:[year-1,year+1].map(yr=>({year:yr,asOf:yr===2026?'2026-06':'',goals:goals(yr),finance:Object.fromEntries((state.years[yr]?.projects||[]).filter(allowed).map(p=>[p.code,{yrB:p.yrB,yrS:p.yrS}]))}))};
 if(report)c.annual.reportGoals=[2025,2026,2027].flatMap(goals);
 if(!boot.flags.edit)c.writableDatasets=[];
 return {context:c,data:d};
}
const reply=(obj,status=200)=>new Response(JSON.stringify(obj),{status,headers:{'Content-Type':'application/json'}});
const fail=detail=>reply({detail},409);
document.addEventListener('click',e=>{
 const link=e.target.closest('a');
 if(link?.getAttribute('href')?.startsWith('/')){e.preventDefault();alert('离线验证不跳转至外部系统。');}
},true);
window.fetch=async(input,init={})=>{
 const url=new URL(typeof input==='string'?input:input.url,'https://offline.invalid');
 const path=url.pathname,method=init.method||'GET',body=init.body?JSON.parse(init.body):{};
 const report=url.searchParams.get('reportMonth'),year=Number(report?.slice(0,4)||body.year||url.searchParams.get('year')||current);
 if(path==='/api/bootstrap')return reply(boot);
 const y=state.years[year];
 if(!y)return fail('样例可查看 2025 至 2027 年');
 if(path==='/api/ui-context'){
   if(!report){current=year;sessionStorage.setItem(yearKey,year)}
   return reply(readYear(year,report));
 }
 const {data,context}=readYear(year),known=new Set(data.projects.map(p=>p.code));
 if(path==='/api/action-log')return reply({items:[{id:1,t:'2026-06-30',who:'模拟管理员',pg:'项目预算',act:'审定通过',det:'P1 · 模拟审定记录'}],page:1,total:1,pageSize:50});
 if(path==='/api/admin/permissions/meta')return reply({roles:[...roleInput.options].map(x=>x.value),permissions:['查看全部项目','查看本科室项目','查看本人项目','编辑/导出'],pages:boot.allPages,issueCategories:data.meta.issueCats});
 if(path==='/api/admin/roles')return reply({roles:[...roleInput.options].map(({value:r})=>({role:r,memberCount:1,version:1,
   permissions:[r==='项目负责人'?'查看本人项目':r.includes('主任')?'查看本科室项目':'查看全部项目',...(['所长','董事长'].includes(r)?[]:['编辑/导出'])],
   allowedPages:boot.allPages.filter(k=>r==='Admin'||(!['log','it','engineering'].includes(k)&&!(r==='项目负责人'&&k==='capacity'))),issueCategories:null}))});
 if(path.endsWith('/members'))return reply({members:[{userId:'sample',displayName:'示例成员',inRoster:true,departments:['化学研究一室'],grant:{role:decodeURIComponent(path.split('/').at(-2)),version:1,boardPersonName:'示例成员'}}]});
 if(path==='/api/km-attachments'&&method==='GET')return reply({files:[]});
 if(path==='/api/km/meta')return reply({modules:state.modules,projects:data.projects.filter(p=>state.moduleRows[p.code]),
   counts:Object.fromEntries(state.modules.map(m=>[m.key,Object.keys(state.moduleRows).filter(k=>known.has(k)).length])),scope:boot.scope,canEdit:false});
 if(path==='/api/km/templates/batches')return reply({batches:[]});
 if(path.startsWith('/api/km/')&&method==='GET'){
   const code=url.searchParams.get('code'),mod=state.modules.find(m=>m.key===path.split('/')[3]);
   if(mod&&known.has(code))return reply({code,module:mod,rows:state.moduleRows[code]?.[mod.key]||[]});
 }
 if(path.startsWith('/api/rd/')){
   const kind=path.split('/').pop();
   if(method==='GET'){
     const result={year,projects:data.projects,goals:data.goals,access:grants};
     if(kind==='budget')Object.assign(result,{subjects:state.subjects,departments:state.departments,permissions:Object.fromEntries(data.projects.map(p=>[p.code,grants])),
       applications:Object.fromEntries(Object.entries(y.apps).filter(([k])=>known.has(k)))});
     if(['staff','capacity'].includes(kind))Object.assign(result,{offices:data.staff_efficiency_depts,people:data.people,
       base:data.staff_efficiency_projects.map((p,i)=>({...p,key:'D'+p.sourceCode.slice(1),codes:[p.sourceCode]})),
       edits:Object.fromEntries(Object.entries(y.edits).filter(([k])=>globalRole||k==='一室'))});
     if(result.base)for(const [dept,edit] of Object.entries(result.edits))for(const [key,item] of Object.entries(edit.items))
       if(key.startsWith('extra:')&&known.has(item.code))result.base.push({key,dept,sourceCode:item.code,codes:[item.code],extra:true});
     if(kind==='cost')Object.assign(result,{subjects:state.subjects,monthly:data.monthly,actual:y.actual||[],
       approved:Object.fromEntries(y.projects.filter(p=>p.approved&&known.has(p.code)).map(p=>[p.code,p.approved]))});
     return reply(result);
   }
   if(kind==='budget'){
     const {code,action,version,reason}=body;
     const p=y.projects.find(p=>p.code===code),old=y.apps[code]||{version:0,lines:{},days:{},history:[]};
     if((['approve','return'].includes(action)&&old.status!=='已提交')||
        (action==='adjust'&&old.status!=='已审定')||
        (['save','submit'].includes(action)&&['已提交','已审定'].includes(old.status)))return fail('申请状态已改变');
     if(action!=='return'&&((p?.financeVersion||0)!==body.financeVersion||
        (action==='approve'&&old.financeVersion!==body.financeVersion)))return fail('正式预算已变化，请重新提交');
     if(!known.has(code)||old.version!==version||!(['approve','return'].includes(action)?grants.review:grants.fill))return fail('权限或版本不符');
     if(action==='return'&&!reason?.trim())return fail('请填写退回原因');
     const lines=body.lines||old.lines,days=body.days||old.days;
     const total=arr=>arr.reduce((a,v)=>a+v,0);
     let amount=0;
     for(const [k,line] of Object.entries(lines)){
       if(state.subjects.find(s=>s.k===k)?.kind==='sum')continue;
       if(['submit','approve'].includes(action)&&total(line.q)!==total(line.s))return fail('季度与阶段未对平');
       if(!state.subjects.some(s=>s.pa===k&&lines[s.k]&&total(lines[s.k].q)))amount+=total(line.q);
     }
     amount/=1000000;
     const status={save:'填报中',submit:'已提交',approve:'已审定',adjust:'填报中',return:'已退回'}[action];
     const support='support' in body?body.support:old.support;
      if(support!=null&&support>total(Object.entries(lines).filter(([k])=>state.subjects.some(s=>s.k===k&&s.grp==='direct'&&s.kind==='in')).map(([,v])=>total(v.q))))return fail('药理支持费用超出直接费用');
      const next={financeVersion:body.financeVersion,support,lines,days,amount,status,version:version+1,history:[...old.history,{name:boot.displayName,at:new Date().toLocaleString('sv-SE'),revision:version+1,status,reason,lines,days,amount,support}]};
     y.apps[code]=next;
     if(action==='approve')Object.assign(p,{yrB:amount,support,approved:{lines,support},financeVersion:p.financeVersion+1,financeSource:'项目预算审定'});
     save();return reply(next);
   }
   if(kind==='finance'&&admin){y.pool=body.amount;y.poolVersion=body.version+1;save();return reply({status:'saved'})}
   if(kind==='staff'&&grants.staff){y.edits[body.office]={...body.values,version:body.version+1};save();return reply({status:'saved'})}
   if(kind==='actual'&&admin){
     const grouped={};
     for(const {code,ym,subject,yuan} of body.rows){
       const rec=grouped[code+ym]??={code,ym,amounts:{}};
       if(rec.amounts[subject]!==undefined||!state.subjects.some(s=>s.k===subject&&s.kind==='in'))return fail('科目重复或无效');
       rec.amounts[subject]=Math.round(Number(yuan)*100);
     }
     const all=Object.values(grouped);
     for(const r of all)if(Object.values(r.amounts).reduce((t,n)=>t+n,0)!==data.monthly.find(m=>m.ym===r.ym&&m.code===r.code)?.amt*1e6)return fail('科目金额与当月总额不符');
     if(body.action==='import'){y.actual=[...(y.actual||[]).filter(r=>!grouped[r.code+r.ym]),...all];save()}
     return reply({count:all.length,token:'sample'});
   }
 }
 if(method==='PUT'&&path.startsWith('/api/datasets/')&&admin){
   const name=path.split('/').pop();
   if(!context.importableDatasets.includes(name)||!body.rows?.length)return fail('请核对文件与当前底单');
   if(name==='goals')y.goals=body.rows.map(row=>({...row,year}));
   else if(name==='projects')y.projects=body.rows;
   else state.data[name]=body.rows;
   save();return reply({rows:body.rows.length,token:'offline',dataset:name});
 }
 if(path==='/api/edits'&&boot.flags.edit){
   for(const c of body.changes){
    const i=context.rowKeys[c.dataset].indexOf(c.rowKey), r=data[c.dataset][i];
    if(!r)return fail('找不到样例行');
    const target=c.dataset==='goals'?y.goals.find(x=>x.code===r.code&&x.goal===r.goal):c.dataset==='projects'?y.projects.find(x=>x.code===r.code):state.data[c.dataset][i];
    Object.assign(target,c.patch);
   }
   save();return reply({saved:body.changes.length});
 }
 if(path==='/api/rows'&&boot.flags.edit){const target=body.dataset==='goals'?y.goals:state.data[body.dataset]; target.push({...body.payload,year});save();return reply({rowKey:'demo-'+target.length});}
 if(method==='DELETE'&&path.startsWith('/api/rows/')&&boot.flags.edit){
   const [, , ,name,key]=path.split('/');
   const index=context.rowKeys[name]?.indexOf(decodeURIComponent(key));
   if(index==null||index<0||!['issues','risks','goals'].includes(name))return fail('当前记录不可删除');
   const item=data[name][index];
   const rows=name==='goals'?y.goals:state.data[name];
   const pos=rows.findIndex(r=>JSON.stringify(r)===JSON.stringify(item));
   if(pos<0)return fail('记录已变化，请刷新');
   rows.splice(pos,1);save();return reply({deleted:true});
 }
 if(path==='/api/files'&&method==='POST'&&body.category==='report')return reply({fileId:'offline'});
 if(path==='/api/user-state')return reply({status:'saved'});
 if(path==='/api/alerts')return reply({alerts:[],counts:{}});
 if(path==='/api/log')return reply({saved:1});
 if(path==='/api/ai/analysis'&&method==='GET')return reply({});
 return fail('离线样例不连接服务器，请在测试环境验证此操作。');
};