import { useState } from 'react';
import { ColumnChart, DonutChart } from '../../components/SvgCharts';
import { App, Button, Card, Flex, Select, Space } from 'antd';
import { useNavigate } from 'react-router';
import { useBoard } from '../../app/BoardProvider';
import type { BusinessRow,UiSnapshot } from '../../api/types';
import { rowsOf } from '../../domain/fields';
import { cancelled, done, names, sum } from '../../domain/business';
import { projectMatches, type ProjectFilters } from '../../domain/projectViews';
import { officeOrder, Matrix, fmt, unique, options, exportRows } from './common';

export const duePeriod = (value:unknown,year:number) => {
  if (!value) return '缺日期';
  const date=String(value);
  return Number(date.slice(0,4))===year?'Q'+Math.ceil(Number(date.slice(5,7))/3):'跨年';
};
export function Planned({source,overview,open,goals}:{source:UiSnapshot;overview:boolean;open:(c:string)=>void;goals:BusinessRow[]}) {
  const a=source.context.annual!,{refresh}=useBoard(),navigate=useNavigate();
  const [filters,setFilters]=useState<ProjectFilters>({}),[range,setRange]=useState('全部'),[group,setGroup]=useState<string>();
  const [period,setPeriod]=useState<string>();
  const {modal}=App.useApp();
  const projects=rowsOf(source,'projects'), master=new Map(projects.map(p=>[p.code,p]));
  const eligible=projects.filter(p=>projectMatches(p,filters));
  const previous=a.neighbours.find(x=>x.year===a.year-1);
  const then=new Set([...(previous?.goals??[]).filter(g=>!cancelled(g)).map(g=>g.code),...Object.entries(previous?.finance??{}).filter(([,v])=>v.yrB!=null).map(([k])=>k)]);
  const effective=goals.filter(g=>!cancelled(g));
  const current=new Set([...effective.map(g=>g.code),...projects.filter(p=>p.yrB!=null).map(p=>p.code)]);
  const kind=(p:BusinessRow)=>current.has(p.code)?then.has(p.code)?'连续在研':'本年新增':'仅上年';
  const scoped=eligible.filter(p=>current.has(p.code)||then.has(p.code));
  const selected=scoped.filter(p=>range==='全部'?current.has(p.code):kind(p)===range);
  const codes=new Set((overview?selected:projects).map(p=>p.code));
  const rows=(overview && range==='仅上年'?previous?.goals??[]:goals).filter(g=>codes.has(g.code));
  const year=range==='仅上年'?a.year-1:a.year;
  const dated=rows.filter(g=>!cancelled(g));
  const list=rows.filter(g=>(!group||g.group===group)&&(!period||!cancelled(g)&&duePeriod(g.planLast,year)===period));
  const link=(code:unknown)=><Button type="link" size="small" onClick={()=>open(String(code))}>{String(code)}</Button>;
  const columns=['项目','项目名称','来源编号','立项名次','目标','KPI分组','纳入KPI','牵头科室','责任人','最早计划','最晚计划','实际完成','状态'];
  const details=list.map(g=>[g.code,g.name,g.sourceId,master.get(g.code)?.prio??'未排名',g.goal,g.group,g.inKpi,g.dept,g.owner,g.planFirst,g.planLast,g.fin,g.status]);
  const activeYear=(p:BusinessRow)=>range==='仅上年'?previous?.finance[String(p.code)]?.yrB:p.yrB;
  const count=(n:number)=>dated.filter(g=>duePeriod(g.planLast,year)==='Q'+n).length;
  const kpis=dated.filter(g=>g.inKpi==='是');
  const show=(title:string,items:BusinessRow[])=>modal.info({title,width:890,content:<Matrix headers={['项目代码','项目名称','年度目标','计划完成','实际完成','状态']}
    rows={items.map(g=>[link(g.code),String(g.name??''),String(g.goal),String(g.planLast||'—'),String(g.fin||'—'),String(g.status||'—')])}/>});
  const projectsByDept=unique(selected.map(p=>p.dept)).sort(officeOrder).map(d=>{
    const items=selected.filter(p=>p.dept===d&&activeYear(p)!=null);
    return {label:String(d||'未分配'),value:sum(items.map(p=>({v:activeYear(p)})),'v'),onClick:()=>modal.info({
      title:String(d)+' · 正式预算（万元）',width:680,content:<Matrix headers={['代码','项目','正式年度预算']} rows={items.map(p=>[link(p.code),String(p.name),fmt(Number(activeYear(p)),6)])}/>})};
  }).filter(d=>d.value>0);
  return <>
    {overview&&<div className="business-charts">
      <Card size="small" title={year+' 年度 KPI 目标分布（按 KPI 分组）'} extra="点柱子查看目标">
        <ColumnChart label="年度 KPI 分组" items={unique(kpis.map(g=>g.group||'未分组')).map(k=>{
          const items=kpis.filter(g=>(g.group||'未分组')===k),rate=items.filter(done).length/items.length;
          return {label:String(k).replace(/^(.{4})(.+)$/,'$1\n$2'),value:items.length,color:!kpis.some(done)?'#2e75b6':rate>=.7?'#28a36b':rate>=.45?'#ef9d32':'#dc5353',onClick:()=>show(String(k),items)};
        })}/>
      </Card>
      <Card size="small" title="年度目标计划完成时间分布"><ColumnChart label="按季度计划完成" items={[1,2,3,4].map(q=>({
        label:'Q'+q,value:count(q),onClick:()=>show('Q'+q,dated.filter(g=>duePeriod(g.planLast,year)==='Q'+q))}))}/></Card>
      <Card size="small" title={year+' 年度预算结构（按科室，万元）'}>{projectsByDept.length?<DonutChart items={projectsByDept} label="正式年度预算" sub="正式年度预算"/>:<div className="chart-empty">暂无正式年度预算</div>}</Card>
    </div>}
    {overview && <Card size="small" title={a.year+' 年度项目与科室对照'}>
      <Flex gap="small" wrap align="center">{(['dept','big','sub'] as const).map((field,i)=><Select key={field}
        style={{minWidth:125}} placeholder={['科室','大类','子类'][i]} allowClear options={options(field==='dept'?projects.map(p=>String(p.dept??'')).sort(officeOrder):projects.map(p=>String(p[field]??'')))}
        onChange={value=>setFilters({...filters,[field]:value?[value]:[]})}/>)}
        {['全部','连续在研','本年新增','仅上年'].map(label=><Button key={label} disabled={!previous&&label!=='全部'} type={range===label?'primary':'default'} onClick={()=>setRange(label)}>
          {label} {!previous&&label!=='全部'?'—':scoped.filter(p=>label==='全部'?current.has(p.code):kind(p)===label).length}</Button>)}
      </Flex>
      <div className="table-hint">目标项目 {unique(dated.map(g=>g.code)).length} 个 ｜ 正式预算项目 {selected.filter(p=>activeYear(p)!=null).length} 个 ｜ 金额单位 万元</div>
      <Matrix headers={['科室','负责人','团队人数','项目数','连续数','目标数','年度预算','人均预算','预算占比','项目明细']} rows={unique(selected.map(p=>p.dept)).sort(officeOrder).map(dept=>{
        const set=selected.filter(p=>p.dept===dept), people=unique(set.flatMap(p=>names(p.team)));
        const total=(rows:BusinessRow[])=>rows.some(p=>activeYear(p)!=null)?sum(rows.map(p=>({v:activeYear(p)})),'v'):null;
        const b=total(set),all=total(selected);
        return [String(dept),unique(set.flatMap(p=>names(p.owner))).join('、'),people.length||'—',set.length,previous?set.filter(p=>kind(p)==='连续在研').length:'—',
          dated.filter(g=>set.some(p=>p.code===g.code)).length,fmt(b,6),people.length&&b!=null?fmt(b/people.length):'—',
          all&&b!=null?fmt(b/all*100,1)+'%':'—',<Space wrap style={{maxWidth:360}}>{set.map(p=><span key={String(p.code)}>{link(p.code)}</span>)}</Space>];
      })}/>
    </Card>}
    <Card size="small" title={year+' 年目标计划'} extra={(source.context.bootstrap.flags.edit||import.meta.env.MODE==='offline') && <Button onClick={()=>exportRows(year+'年度目标',[columns,...details])}>导出计划</Button>}>
      <Flex gap="small" wrap align="center">有效目标 {dated.length} ｜ 纳入 KPI {dated.filter(g=>g.inKpi==='是').length} ｜ 未纳入 {dated.filter(g=>g.inKpi!=='是').length} ｜ 已取消 {rows.length-dated.length} ｜ 上半年 {count(1)+count(2)} ｜ 下半年 {count(3)+count(4)}
      {['Q1','Q2','Q3','Q4','跨年','缺日期'].map(text=><Button key={text} type={period===text?'primary':'default'} onClick={()=>setPeriod(period===text?undefined:text)}>{text} {dated.filter(g=>duePeriod(g.planLast,year)===text).length}</Button>)}
      <Select allowClear style={{minWidth:148}} placeholder="全部 KPI 分组" options={options(dated.map(g=>String(g.group??'')))} onChange={setGroup}/></Flex>
      <div className="table-hint">{unique(dated.map(g=>g.group)).map(group=>{const related=dated.filter(g=>g.group===group);return String(group)+' 完成 '+related.filter(done).length+'/'+related.length;}).join(' ｜ ')}</div>
      <div className="table-hint">立项管理部发布的前十名项目　{unique(list.map(g=>g.code)).filter(c=>Number(master.get(c)?.prio)>0&&Number(master.get(c)?.prio)<=10)
        .sort((a,b)=>Number(master.get(a)?.prio)-Number(master.get(b)?.prio)).map(c=>String(master.get(c)?.prio)+' · '+c).join('　')||'无'}</div>
      <Matrix headers={columns} rows={details.map(([code,...values])=>[link(code),...values.map(v=>String(v??'—'))])}/>
    </Card>
    {!!a.previous.length && <Card size="small" title="往年未完成目标"><Matrix headers={['归属年度','项目','年度目标','计划完成','跟进']} rows={a.previous.map(g=>[String(g.year),link(g.code),String(g.goal),String(g.planLast??'—'),
      <Button onClick={async()=>{await refresh(Number(g.year));await navigate(source.context.bootstrap.allowedPages.includes('data')?'/data/goals':'/progress');}}>回原年跟进</Button>])}/></Card>}
  </>;
}
