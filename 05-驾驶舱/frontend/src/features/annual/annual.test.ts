import { describe, expect, it } from 'vitest';
import { budgetRollup, formCheck, breakdown, budgetScope, deviation, emptyLine, foldLines, inspect, type BudgetData, type Subject } from './budget';
import { forecast, quotas, type StaffData } from './capacity';
import type { Project, Rights } from './common';

const project:Project={code:'A',name:'示例',owner:'甲',dept:'一室',totB:180,totS:80};
const goal={code:'A',goal:'申报',planLast:'2026-01-01'};
const access:Rights={fill:false,allocate:false,review:false,staff:false,finance:false};

describe('项目预算口径',()=>{
  it('填报自查按分组判断，并区分阶段缺预算、季度错配及预算空挂',()=>{
    const gs=[{...goal,group:'申报与发补'}];
    const plan=emptyLine();
    expect(formCheck(gs)).toBe('无预算型');
    expect(formCheck([],plan)).toBe('无 KPI 型');
    plan.s[6]=50000;
    expect(formCheck(gs,plan)).toBe('阶段缺预算型');
    plan.s[6]=60000;plan.q[1]=60000;
    expect(formCheck(gs,plan)).toBe('节奏错配型');
    plan.q=[60000,0,0,0];
    expect(formCheck(gs,plan)).toBe('对得上');
    plan.s[2]=60000;plan.q[0]+=60000;
    expect(formCheck(gs,plan)).toBe('预算空挂型');
  });
  it('季度和阶段分列到分，子项对冲、未拆分和双计金额可识别',()=>{
    const header:Subject={k:'a',kind:'sum',t:'小计',no:'1',by:'部门',grp:'direct'};
    const child:Subject={...header,pa:'a',kind:'in',k:'b',no:''};
    const list=[header,child,{...child,k:'c'}],line=emptyLine();
    line.q[0]=500;line.s[0]=500;
    expect(breakdown(list,{a:line})[0].issue).toBe('待拆分');
    const rows=breakdown(list,{a:line,b:{...line,s:[499,0,0,0,0,0,0]},c:{...line,s:[501,0,0,0,0,0,0]}});
    expect(rows.map(r=>r.diff)).toEqual([0,1,-1]);
    expect(foldLines(rows.filter(r=>r.no)).q[0]).toBe(1000);
  });
  it('科室按序，部门支持费已含，科目按金额排序且小计不重复',()=>{
    const projects=['四室','二室','一室','三室'].map((dept,i)=>({...project,code:'P'+i,dept:'化学研究'+dept}));
    const sub:Subject={k:'a',kind:'sum',t:'小计',no:'1',by:'填报部门',grp:'direct'};
    const subjects:Subject[]=[sub,{...sub,k:'b',kind:'in',no:'',pa:'a'},{...sub,k:'c',kind:'in',no:'2',t:'材料'}];
    const line={q:[0,0,5,0],s:[5,0,0,0,0,0,0]};
    const applications=Object.fromEntries(projects.map(p=>[p.code,{status:'填报中',days:{},version:1,history:[],support:3,
      lines:{a:line,b:line,c:{...line,q:[5,5,0,0]}}}]));
    const rows=budgetScope({year:2027,projects,applications,subjects,departments:[],permissions:{},access,goals:[]});
    expect(budgetRollup(rows,'科室').groups.map(g=>g.label.slice(-2))).toEqual(['一室','二室','三室','四室']);
    const dept=budgetRollup(rows,'部门');
    expect(dept.total).toBe(60);
    expect(dept.groups.map(g=>g.cents)).toEqual([60,12]);
    expect(budgetRollup(rows,'科目').groups.map(g=>g.q)).toEqual([[20,20,0,0],[0,0,20,0]]);
  });
  it('53 共同、10 仅目标、23 仅预算，按项目计算两个范围',()=>{
    const projects=Array.from({length:86},(_,i)=>({...project,code:'P'+i,yrB:i<53||i>=63?100:undefined}));
    const goals=projects.slice(0,63).map(p=>({...goal,code:p.code}));
    const data:BudgetData={year:2026,projects,goals,subjects:[],departments:[],applications:{},permissions:{},access};
    const rows=budgetScope(data);
    expect(rows.filter(r=>r.amount!=null)).toHaveLength(76);
    expect(rows.filter(r=>r.goals.length||r.amount!=null)).toHaveLength(86);
    expect(rows.filter(r=>r.issues.includes('有预算无目标'))).toHaveLength(23);
    expect(rows.filter(r=>r.issues.includes('有目标无预算'))).toHaveLength(10);
    expect(inspect(project,[goal],80,undefined,2026).balance).toBe('达到余额 80%');
    expect(inspect(project,[goal],79.999999,undefined,2026).balance).toBe('充足');
    const plan=emptyLine();plan.q[3]=100;plan.s[0]=100;
    expect(inspect(project,[goal],90,plan,2026).issues).toMatch(/目标阶段缺预算.*季度重心相差.*有预算无阶段目标/);
  });
  it('按匹配期间的审定季度判断，缺源不按零，70% 和 105% 均为正常',()=>{
    const line=emptyLine();line.q=[25e6,25e6,25e6,25e6];
    const at=(n:number|null)=>deviation(2026,2,n,line,[goal]);
    expect(at(54)).toMatchObject({ratio:108,allocation:50,reason:'同期超支'});
    for(const n of [35,50,52.5])expect(at(n).reason).toBe('正常');
    expect(at(null).reason).toBe('缺同期实际');
    expect(at(0).reason).toBe('节点滞后');
    expect(deviation(2026,2,10,line,[]).reason).toBe('缺有效节点');
    expect(deviation(2026,2,10,undefined,[]).reason).toBe('缺同期预算');
  });
});

describe('承接预测',()=>{
  const base={key:'1',dept:'一室',codes:['A'],sourceCode:'A',position:'项目经理',stageCategory:'在研'};
  const data:StaffData={year:2026,access,projects:[project],goals:[goal],base:[base],offices:[],edits:{},people:[{name:'甲',no:'1',dept:'一室'}]};
  it('跨年预告及过期都不提前释放，推演后原配额不变',()=>{
    expect(forecast(data,'2026-01').releases[0]).toMatchObject({start:'2025-10',status:'预告中'});
    const late=forecast(data,'2026-02');
    expect(late.releases[0].status).toBe('已失效');
    expect(late.managers[0].now).toBe(1);
    expect(forecast(data,'2026-02',quotas.map(()=>[0,0,0,0,0])).managers[0].now).toBe(0);
    expect(quotas[1][0]).toBe(2);
    expect(forecast({...data,base:[{...base,stageCategory:'申报'}]},'2026-03').managers[0]).toMatchObject({now:0,confirm:2});
  });
  it('多人和缺日期不猜测，延期按最后节点重算，取消不参与',()=>{
    expect(forecast({...data,projects:[{...project,owner:'甲、乙'}]},'2026-01').managers).toHaveLength(0);
    expect(forecast({...data,goals:[{...goal,planLast:''}]},'2026-01').pending[0]).toContain('缺有效');
    expect(forecast({...data,goals:[goal,{...goal,planLast:'2026-09-30'},{...goal,planLast:'2026-12-01',status:'已取消'}]},'2026-01').releases[0].end).toBe('2026-09');
  });
});

it('名册岗位自动匹配，优先年度责任人，精确到日，切参考月和配额即时重算',()=>{
  const data:StaffData={year:2027,access,projects:[project],offices:[],edits:{},people:[{name:'乙',dept:'化学研究二室',pos:'助理质量项目经理',no:'B'}],
    goals:[{...goal,planLast:'2027-05-31'}],base:[{key:'a',dept:'一室',codes:['A'],sourceCode:'A',capacityOwner:'乙',stageCategory:'在研'}]};
  expect(forecast(data,'2027-01').releases[0]).toMatchObject({finish:'2027-05-31',start:'2027-02',status:'未到预告月'});
  const next=forecast(data,'2027-02');
  expect(next.releases[0].status).toBe('预告中');
  expect(next.managers[0]).toMatchObject({name:'乙',dept:'二室',position:'助理项目经理',now:0});
  expect(forecast(data,'2027-02',quotas.map(()=>[3,1,1,1,1])).managers[0].now).toBe(2);
  data.edits['一室']={items:{a:{removed:true}}};
  expect(forecast(data,'2027-02').managers).toHaveLength(0);
});

it('有多个来源的年度目标按各自编号更新', async()=>{
  const {mergeImported}=await import('../../domain/imports');
  const before=['G-1','G-2'].map(sourceId=>({...goal,sourceId}));
  const after=mergeImported('goals',before,[{...goal,sourceId:'G-2',planLast:'2027-09-30'}]);
  expect(after.updated).toBe(1);
  expect(after.rows[0].planLast).toBe('2026-01-01');
  expect(after.rows[1].planLast).toBe('2027-09-30');
});
