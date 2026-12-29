import { officeOrder, sum, type Goal, type Project, type Rights, type Scope } from './common';
export type Subject={ k:string; t:string; no:string; by:string; grp:'direct'|'alloc'; kind:'in'|'sum'; pa?:string };
export type Line={q:number[];s:number[]};
export type Lines=Record<string,Line>;
export type Proposal={support?:number|null;lines:Lines;days:Record<string,number>;status:string;version:number;amount?:number;financeVersion?:number;
  history:{name:string;status:string;at:string;revision:number;reason:string;amount:number;support?:number|null;lines?:Lines;days?:Record<string,number>}[]};
export type BudgetData=Scope & {ledger?:WorkbookLedger;subjects:Subject[];departments:string[];permissions:Record<string,Rights>;applications:Record<string,Proposal>};
export const phases=['S1 处方工艺/路线','S2 创新药 PCC','S3 非临床/IND','S4 临床研究','S5.1 中试/毒理批','S5.2 技转/BE','S6 申报/核查发补'];
export const quarters=['Q1','Q2','Q3','Q4'];
export const emptyLine=():Line=>({q:Array(4).fill(0),s:Array(7).fill(0)});
export function foldLines(lines:Line[]) {
  const total=emptyLine();
  for (const row of lines) for (const side of ['s','q'] as const) row[side].forEach((amount,i)=>{total[side][i]+=amount;});
  return total;
}
export function breakdown(subjects:Subject[],lines:Lines) {
  return subjects.map(item=>{
    const children=subjects.filter(s=>s.pa===item.k).map(s=>lines[s.k]).filter(Boolean);
    const split=children.some(x=>sum(x.q)+sum(x.s)>0);
    const raw=lines[item.k]??emptyLine();
    const row=split?foldLines(children):raw;
    const cents=sum(row.q),diff=cents-sum(row.s);
    const unsplit=item.kind==='sum'&&!split&&!!(cents+sum(row.s));
    return {...item,...row,cents,diff,unsplit,raw,issue:unsplit?'待拆分':item.kind==='in'&&diff?'差额 '+(diff/100).toFixed(2)+' 元':''};
  });
}
export function stageOf(goal:string){
  if (/工艺验证/.test(goal)) return [4,5];
  if (/临床研究/.test(goal)) return [3];
  if (/中试|预试/.test(goal)) return [4];
  if (/样品|备案|BE/.test(goal)) return [5];
  if (/申报|发补|批件/.test(goal)) return [6];
  if (/工艺开发|路线|处方/.test(goal)) return [0,1];
  if (/PCC/.test(goal)) return [1];
  if (/非临床|IND/.test(goal)) return [2];
  return [];
}
export function inspect(project:Project,goals:Goal[],amount:number|undefined,plan:Line|undefined,year:number){
  const issues:string[]=[];
  if (amount==null) issues.push('有目标无预算');
  if (!goals.length) issues.push('有预算无目标');
  const stages=new Set(goals.flatMap(g=>targetStages[g.group??'']??stageOf(g.goal)));
  const missing=[...stages].filter(i=>!plan?.s[i]||plan.s[i]<=50000);
  const extra=phases.filter((_,i)=>plan?.s[i]&&!stages.has(i));
  const dates=goals.map(g=>g.planLast).filter(d=>d?.startsWith(String(year))).map(d=>Math.ceil(Number(d!.slice(5,7))/3));
  if (plan && goals.length) {
    if (missing.length) issues.push('目标阶段缺预算 '+missing.map(i=>phases[i].split(' ')[0]).join('、'));
    const weight=sum(plan.q);
    if (weight && dates.length===goals.length) {
      const offset=Math.abs(sum(plan.q.map((n,i)=>n*(i+1)))/weight-sum(dates)/dates.length);
      if(offset>=1) issues.push('季度重心相差 '+offset.toFixed(2));
    } else issues.push('日期或季度金额待核');
    if (goals.some(g=>!(targetStages[g.group??'']??stageOf(g.goal)).length)) issues.push('阶段映射待核');
    else if(extra.length) issues.push('有预算无阶段目标 '+extra.map(x=>x.split(' ')[0]).join('、'));
  } else if (!plan && amount!=null) issues.push('缺少分配明细');
  const left=project.totB!=null&&project.totS!=null?project.totB-project.totS:null;
  const balance=left==null?'缺立项或支出':left<0?'立项已超支':amount==null?'缺年度预算':amount>left?'超出余额':
    Math.round(amount*1e6)*5>=Math.round(left*1e6)*4?'达到余额 80%':'充足';
  return {issues:issues.length?issues.join(' ｜ '):'匹配',left,balance};
}
export function budgetScope(data:BudgetData) {
  return data.projects.map(p=>{
    const app=data.applications[p.code], goals=data.goals.filter(g=>g.code===p.code&&g.status!=='已取消');
    const entries=app?breakdown(data.subjects,app.lines).filter(row=>row.no):[];
    const plan=app?foldLines(entries):undefined;
    const amount=app?app.amount:p.yrB;
    const ref=sum(entries.filter(r=>/参比/.test(r.t)&&!r.t.includes('不含')).map(r=>r.cents))/1e6;
    const ext=sum(entries.filter(r=>r.k==='s400').map(r=>r.cents))/1e6;
    return {p,app,entries,goals,amount,ref,ext,plan,...inspect(p,goals,amount,plan,data.year)};
  });
}
export function deviation(year:number,period:number,actual:number|null,line:Line|undefined,goals:Goal[]) {
  const allocation=line?sum(line.q.slice(0,period))/1e6:0;
  const due=goals.filter(g=>g.planLast?.startsWith(String(year))&&Number(g.planLast.slice(5,7))<=period*3);
  const hit=due.filter(g=>g.fin&&g.fin.slice(0,7)<=year+'-'+String(period*3).padStart(2,'0')).length;
  const ratio=actual!=null && allocation>0?actual/allocation*100:null;
  const reason=actual==null?'缺同期实际':!allocation?'缺同期预算':Math.round(actual*1e6)*100>Math.round(allocation*1e6)*105?'同期超支':Math.round(actual*1e6)*100>=Math.round(allocation*1e6)*70?'正常':
    !due.length||goals.some(g=>!g.planLast)?'缺有效节点':period===2&&allocation*2>=sum(line!.q)/1e6&&due.length/goals.length<.3?'节奏错配':
    hit/due.length<.7?'节点滞后':'节约';
  return {allocation:line?allocation:null,hit,due:due.length,ratio,reason};
}
export type WorkbookLedger={
  sources:Record<string,string[]>;equipment:(string|number|null)[][];pending:(string|number|null)[][];
  audit:[string,string,number,number][];totals:[string,number,number][];
};
const targetStages:Record<string,number[]>={
  '工艺开发':[0,1],'中试':[4],'预试生产':[4],'临床与非临床样品':[5],'临床研究':[3],
  '备案与BE':[5],'工艺验证':[4,5],'申报与发补':[6],'获得批件':[6],
};
export function formCheck(goals:Goal[],plan?:Line){
  if(!plan)return goals.length?'无预算型':'—';
  if(!goals.length)return '无 KPI 型';
  const need=new Set(goals.flatMap(g=>targetStages[g.group??'']??stageOf(g.goal)));
  if([...need].some(i=>plan.s[i]<=50000))return '阶段缺预算型';
  const qs=goals.map(g=>Math.ceil(Number(g.planLast?.slice(5,7))/3)).filter(Boolean);
  const center=sum(plan.q.map((n,i)=>n*(i+1)))/(sum(plan.q)||1);
  if(qs.length&&Math.abs(center-sum(qs)/qs.length)>=1)return '节奏错配型';
  if(plan.s.some((v,i)=>v>50000&&!need.has(i)))return '预算空挂型';
  return '对得上';
}

export function budgetRollup(rows:ReturnType<typeof budgetScope>,dimension:string) {
  const filled=rows.filter(r=>r.plan);
  const total=sum(filled.map(r=>sum(r.plan!.q)));
  const departments=new Set(filled.map(r=>r.p.dept||'待分配'));
  const research=departments.size===4?'研究室（一/二/三/四室）':'研究室', support='药理室（支持，不归属项目）';
  function office(label:string,items:typeof filled,pharm=false) {
    const q=foldLines(items.map(r=>r.plan!)).q;
    const cents=pharm?sum(items.map(r=>r.app.support??0)):sum(q);
    return {label,cents,q:pharm?[]:q,pharm,codes:new Set(items.map(r=>r.p.code)),goals:pharm?0:sum(items.map(r=>r.goals.length))};
  }
  const combined=office('合计',filled);
  const groups:typeof combined[]=[];
  if(dimension==='科室'){
    for(const d of [...departments].sort(officeOrder)){
      groups.push(office(d,filled.filter(r=>(r.p.dept||'待分配')===d)));
    }
  }else if(dimension==='部门'&&filled.length){
    groups.push(office(research,filled));
    const supported=filled.filter(r=>r.app.support!=null);
    if(supported.length)groups.push(office(support,supported.filter(r=>r.app.support),true));
  }else if(dimension==='科目'){
    const subjects=new Map<string,typeof combined>();
    for(const r of filled)for(const entry of r.entries){
      if(!entry.cents)continue;
      const label=entry.no+' '+entry.t;
      const g=subjects.get(label)??office(label,[]);
      g.cents+=entry.cents;
      entry.q.forEach((v,i)=>g.q[i]+=v);
      g.codes.add(r.p.code);
      subjects.set(label,g);
    }
    groups.push(...[...subjects.values()].sort((a,b)=>b.cents-a.cents));
  }else if(filled.length){
    const stage=dimension==='研发阶段',side=stage?'s':'q';
    (stage?phases:quarters).forEach((label,i)=>{
      const items=filled.filter(r=>r.plan![side][i]);
      const goals=sum(filled.map(r=>r.goals.filter(g=>stage?(targetStages[g.group??'']??stageOf(g.goal)).includes(i):
        Math.ceil(Number(g.planLast?.slice(5,7))/3)===i+1).length));
      groups.push({...office(label,items),goals,cents:sum(items.map(r=>r.plan![side][i]))});
    });
  }
  return {groups,total,combined,departments};
}
