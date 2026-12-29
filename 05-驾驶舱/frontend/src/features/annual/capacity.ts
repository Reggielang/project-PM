import { addMonth, names } from '../../domain/business';
import { staffStages } from '../../domain/staff';
import { unique, type Scope } from './common';

export const positions=['高级项目经理','项目经理','助理项目经理'];
export const quotas=positions.map((_,i)=>[i===2?1:2,1,1,1,1]);
export interface StaffItem { code?:string; projectName?:string; removed?:boolean; stageCategory?:string; manager?:string; position?:string;
  workloadFactor?:number|null;managerN?:number|null;otherN?:number|null }
export interface BaseItem extends StaffItem { key:string;dept:string;sourceCode:string;codes:string[];extra?:boolean;capacityOwner?:string;sourceStage?:string;stageFactor?:number }
export interface Office {dept:string;headcount?:number;actualHeadcount?:number;director?:string;deputy?:string}
export type StaffEdit=Partial<Office> & {items:Record<string,StaffItem>;version?:number};
export type StaffData=Scope & {base:BaseItem[]; offices:Office[]; edits:Record<string,StaffEdit>;people:{name:string;no:string;dept:string;pos?:string}[]};
export function memberList(data:StaffData,edits=data.edits){
  return data.base.map(b=>({...b,...edits[b.dept]?.items[b.key]})).filter(b=>!b.removed);
}
export function managerOptions(data:StaffData,row:BaseItem){
  const project=data.projects.find(p=>p.code===row.codes[0]);
  return unique([...names(row.capacityOwner),...names(project?.owner)]);
}
export function assignment(data:StaffData,row:BaseItem){
  const project=data.projects.find(p=>p.code===row.codes[0]);
  const owners=names(row.capacityOwner||project?.owner);
  const name=row.manager||(owners.length===1?owners[0]:'');
  const matches=data.people.filter(p=>p.name===name);
  const local=matches.filter(p=>p.dept?.endsWith(row.dept));
  const person=matches.length===1?matches[0]:local.length===1?local[0]:undefined;
  const title=person?.pos?.trim();
  const position=row.position||(title?positions[title.includes('高级')?0:title.includes('助理')?2:1]:'');
  return {name,person,title,position};
}
export function forecast(data:StaffData,reference:string,limits=quotas){
  const pending:string[]=[];
  const jobs=new Map<string,{name:string;dept:string;position:string;title:string;stage:string;code:string}[]>();
  const unassigned:string[]=[];
  const used=new Set<string>();
  for (const row of memberList(data)){
    const fail=(reason:string)=>{unassigned.push(row.sourceCode);pending.push([row.dept,row.sourceCode,row.projectName,reason].filter(Boolean).join(' · '));};
    const project=data.projects.find(p=>p.code===row.codes[0]);
    if(row.codes.length!==1||!project){fail('项目未唯一关联');continue;}
    const {name,person,position,title}=assignment(data,row);
    if(!name||!managerOptions(data,row).includes(name)){fail('负责人缺失或多人负责，须确认占用人');continue;}
    if(!person){fail('名册无唯一匹配');continue;}
    const dept=person.dept?.replace('化学研究','')||row.dept;
    const id=dept+'|'+name;
    if(!positions.includes(position)||!row.stageCategory||!staffStages.includes(row.stageCategory)){fail('缺岗位或阶段');continue;}
    if(used.has(project.code)){fail('同一项目已计入，需核对拆分');continue;}
    used.add(project.code);
    const list=jobs.get(id)??[];
    list.push({name,dept,title:title||position,position,code:project.code,stage:row.stageCategory});
    jobs.set(id,list);
  }
  const releases:{code:string;name:string;dept:string;title:string;finish:string;end:string;start:string;status:string}[]=[];
  const managers=[...jobs].flatMap(([,list])=>{
    const {name,dept,position,title}=list[0];
    if(unique(list.map(x=>x.position)).length!==1){unassigned.push(...list.map(x=>x.code));pending.push(name+' · 岗位冲突，请统一岗位');return [];}
    const cap=limits[positions.indexOf(position)];
    const load=staffStages.map(stage=>list.filter(p=>p.stage===stage).length);
    const remaining=Math.max(0,cap[0]-load[0]);
    for(const job of list.filter(j=>j.stage==='在研')){
      const open=data.goals.filter(g=>g.code===job.code&&!g.fin&&g.status!=='已取消'&&!['已完成','滞后完成'].includes(g.status??''));
      if(!open.length||open.some(g=>!g.planLast)){pending.push(job.code+' · 缺有效末次计划日期');continue;}
      const finish=open.map(g=>g.planLast!).sort().at(-1)!;
      const end=finish.slice(0,7);
      const start=addMonth(end,-3);
      releases.push({code:job.code,name,dept,title,finish,end,start,status:end<reference?'已失效':start<=reference?'预告中':'未到预告月'});
    }
    return [{name,dept,position,title,cap,load,stages:list.map(x=>x.stage),now:load[0]?remaining:0,confirm:load[0]?0:remaining,codes:list.map(j=>j.code)}];
  });
  return {managers:managers.sort((a,b)=>b.codes.length-a.codes.length),unassigned,pending,releases:releases.sort((a,b)=>a.finish.localeCompare(b.finish))};
}
