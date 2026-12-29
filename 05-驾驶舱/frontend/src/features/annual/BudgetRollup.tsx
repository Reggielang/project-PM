import { Button } from 'antd';
import { useBoard } from '../../app/BoardProvider';
import { rowsOf } from '../../domain/fields';
import { BarChart } from '../../components/BarChart';
import { ColumnChart } from '../../components/SvgCharts';
import { Matrix, fmt, sum } from './common';
import { quarters, type budgetRollup } from './budget';

type Summary=ReturnType<typeof budgetRollup>;
export function BudgetRollup({summary,dim,active,toggle}:{summary:Summary;dim:string;active:string;toggle:(key:string)=>void}){
  const {snapshot}=useBoard();
  const roster=snapshot?rowsOf(snapshot,'depts'):[];
  const {groups,combined,total}=summary;
  const byOffice=dim==='科室'||dim==='部门',bySubject=dim==='科目';
  const percent=(a:number,b:number)=>!b?'—':a>0&&a/b<.001?'<0.1%':fmt(a/b*100,1)+'%';
  const amount=(cents:number)=>fmt(cents/1e6,6);
  const headers=byOffice?[dim,'负责人','人数','项目数','年度目标','年度预算（万元）',...quarters,'上半年占比','人均预算']:
    bySubject?['预算科目','年度预算（万元）','占比',...quarters,'上半年占比']: [dim,'项目数','编制金额（万元）','占比','对应年度目标'];
  const list=dim==='科室'&&groups.length?[...groups,combined]:groups;
  const units=roster.filter(d=>summary.departments.has(String(d.dept)));
  const headcount=units.length===summary.departments.size?sum(units.map(d=>Number(d.n))):null;
  const rows=list.map(g=>{
    const q=g.q.length?[...g.q.map(amount),percent(g.q[0]+g.q[1],g.cents)]:['—','—','—','—','—'];
    const unit=roster.find(d=>d.dept===(g.pharm?'药理室':g.label));
    const count=g===combined||dim==='部门'&&!g.pharm?headcount:Number(unit?.n);
    const link=g!==combined&&g.codes.size>0?<Button size="small" onClick={()=>toggle(g.label)}>{active===g.label?'取消筛选':'项目明细'}</Button>:null;
    if(byOffice)return [g.label,String(unit?.director||'—'),count||'—',g.pharm?0:g.codes.size,g.goals,amount(g.cents),...q,count?fmt(g.cents/1e6/count):'—',link];
    if(bySubject)return [g.label,amount(g.cents),percent(g.cents,total),...q,link];
    return [g.label,g.codes.size,amount(g.cents),percent(g.cents,total),g.goals,link];
  });
  const items=groups.map(g=>({
    label:g.pharm?'药理室（支持）':dim==='部门'?'研究室':bySubject?g.label:
      g.label.replace('化学研究','').split(' ')[0],
    title:g.label+' · '+amount(g.cents)+' 万元',value:g.cents/1e6,onClick:g.codes.size?()=>toggle(g.label):undefined
  }));
  return <>
    {bySubject?<BarChart label="预算科目金额（万元）" items={items.slice(0,15)} labelWidth={236} rowHeight={22} decimals={1}/>:
      <ColumnChart decimals={1} label={dim+'编制金额'} items={items}/>}
    <div className="table-hint">按当前填报版本汇总，合计 {groups.length?amount(total):'—'} 万元。
      {dim==='部门'?'药理室支持费已计入项目，不重复加总。':bySubject?'共 '+groups.length+' 个有金额的科目，按金额从高到低排列。'+(groups.length>15?'图中展示前 15 项。':''):''}
      点击图形或项目明细筛选下方台账。</div>
    <Matrix headers={[...headers,'查看']} rows={rows}/>
  </>;
}
