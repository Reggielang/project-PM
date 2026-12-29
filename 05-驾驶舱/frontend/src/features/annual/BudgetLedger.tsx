import { useState } from 'react';
import { Button, Card, Tag, Select } from 'antd';
import { AnnualTable, fmt, Matrix, officeOrder, sum } from './common';
import { formCheck, type budgetScope, type WorkbookLedger } from './budget';

type BudgetRow=ReturnType<typeof budgetScope>[number];
function mark(label:string){
  const color=['立项已超支','超出剩余额度','无 KPI 型','无预算型'].includes(label)?'red':
    ['对得上','额度充足','已审定'].includes(label)?'green':label==='填报中'?'blue':label==='未填报'||label==='—'?undefined:'orange';
  return <Tag style={{margin:0,whiteSpace:'normal'}} color={color}>{label}</Tag>;
}

export function BudgetLedger({year,rows,select}:{year:number;rows:BudgetRow[];select:(code:string)=>void}){
  const list=[...rows].sort((a,b)=>(b.amount??-1)-(a.amount??-1));
  const checked=list.filter(r=>r.p.totB!=null&&r.p.totB>0&&r.amount!=null);
  const link=(r:BudgetRow)=><Button type="link" size="small" style={{height:'auto',whiteSpace:'normal',padding:0,overflowWrap:'anywhere'}} onClick={()=>select(r.p.code)}>{r.p.code}</Button>;
  return <>
    <AnnualTable<BudgetRow> className="rd-ledger" size="small" rowKey={r=>r.p.code} tableLayout="fixed" dataSource={list}
      scroll={{y:410}} columns={[
        {title:'项目代码 / 项目名称',width:'17%',render:(_,r)=><>{link(r)}<div>{r.p.name}</div></>},
        {title:'科室 / 负责人',sorter:(a,b)=>officeOrder(a.p.dept,b.p.dept),width:'10%',render:(_,r)=><>{r.p.dept?.replace('化学研究','')}<div>{r.p.owner}</div></>},
        {title:year+' 年度预算（万元）',width:'11%',sorter:(a,b)=>(a.amount??-1)-(b.amount??-1),render:(_,r)=><b>{fmt(r.app?.amount,6)}</b>},
        {title:'Q1 / Q2',render:(_,r)=>r.plan?<>{fmt(r.plan.q[0]/1e6)}<br/>{fmt(r.plan.q[1]/1e6)}</>:'—'},
        {title:'Q3 / Q4',render:(_,r)=>r.plan?<>{fmt(r.plan.q[2]/1e6)}<br/>{fmt(r.plan.q[3]/1e6)}</>:'—'},
        {title:'参比 / 外检',render:(_,r)=>r.plan?<>{fmt(r.ref)}<br/>{fmt(r.ext)}</>:'—'},
        {title:'年度目标',width:'6%',render:(_,r)=>r.goals.length},
        {title:'填报自查',width:'11%',sorter:(a,b)=>formCheck(a.goals,a.plan).localeCompare(formCheck(b.goals,b.plan)),render:(_,r)=>mark(formCheck(r.goals,r.plan))},
        {title:'填报状态',width:'9%',sorter:(a,b)=>(a.app?.status??'').localeCompare(b.app?.status??''),render:(_,r)=>mark(r.app?.status??'未填报')},
        {title:'操作',width:'7%',render:(_,r)=><Button type="link" size="small" style={{padding:0}} onClick={()=>select(r.p.code)}>填报表</Button>},
      ]} expandable={{expandedRowRender:r=><span>正式预算 {fmt(r.p.yrB,6)} 万元　来源 {r.p.financeSource||'—'}　内含药理支持费 {r.app?.support==null?'—':fmt(r.app.support/1e6,6)} 万元　填报版本 {r.app?.version??'—'}　{r.issues}</span>}}/>
    <div className="table-hint">年度预算显示本次编制额，展开行可查正式预算和版本。填报自查按年度目标分组匹配阶段，阶段预算超过 500 元计入，季度重心相差至少一季提示节奏错配。</div>
    <Card size="small" title={'立项预算 × '+year+' 年度预算对照（'+checked.length+' 个项目）'} extra="单位　万元">
      <AnnualTable<BudgetRow> className="rd-ledger" size="small" tableLayout="fixed" rowKey={r=>r.p.code} dataSource={checked}
        scroll={{y:410}} columns={[
          {title:'项目代码',render:(_,r)=>link(r)},{title:'项目名称',width:'18%',render:(_,r)=>r.p.name},
          {title:'科室',sorter:(a,b)=>officeOrder(a.p.dept,b.p.dept),width:'7%',render:(_,r)=>r.p.dept?.replace('化学研究','')},
          {title:'立项总预算',render:(_,r)=>fmt(r.p.totB)},{title:'累计已支出',render:(_,r)=>fmt(r.p.totS)},
          {title:'立项剩余额度',render:(_,r)=>fmt(r.left)},{title:year+' 年度预算',render:(_,r)=>fmt(r.amount)},
          {title:'占剩余额度',render:(_,r)=>r.left&&r.left>0?fmt(r.amount!/r.left*100,1)+'%':'—'},
          {title:'核对',width:'13%',sorter:(a,b)=>a.balance.localeCompare(b.balance),render:(_,r)=>mark(({'超出余额':'超出剩余额度','达到余额 80%':'接近剩余额度','充足':'额度充足'} as Record<string,string>)[r.balance]??r.balance)},
        ]}/>
      <div className="table-hint">立项剩余额度按立项总预算扣减累计支出计算。年度预算超过剩余额度标红，达到 80% 标橙。</div>
    </Card>
  </>;
}

export function SourceLedger({book,dept}:{book:WorkbookLedger;dept?:string}){
  const [unit,setUnit]=useState('化药所');
  const room=dept?.replace('化学研究','');
  const equipment=book.equipment.filter(r=>(!unit||r[0]===unit)&&(!room||r[1]==='一所'+room)).sort((a,b)=>officeOrder(a[1],b[1]));
  return <>
    <Card size="small" title="项目预算原表核对（元）">
      <div className="table-hint">原表按阶段汇总，药理支持费用按项目并入一次。以下未归属金额和分摊差额单列，未计入项目草稿。</div>
      <Matrix headers={['科室','原表阶段合计','已归属项目','待归属']} rows={book.totals.map(([d,a,b])=>[d,fmt(a),fmt(b),fmt(a-b)])}/>
      <Matrix headers={['科室','原表项目','金额','Q1','Q2','Q3','Q4','未计入原因']} rows={book.pending.map(r=>r.map(v=>typeof v==='number'?fmt(v):v))}/>
      <div className="table-hint">这 5 张项目表的季度合计行与科目明细不一致。草稿采用能与阶段合计核平的科目明细。</div>
      <Matrix headers={['科室','项目','阶段合计 / 科目明细','原表季度合计行','差额']} rows={book.audit.map(([d,c,a,b])=>[d,c,fmt(a),fmt(b),fmt(a-b)])}/>
    </Card>
    <Card size="small" title={'设备预算（'+equipment.length+' 项）'} extra={<Select aria-label="设备预算范围" style={{width:200}} value={unit}
      options={['','化药所','小分子创新药物研究所','临床部'].map(value=>({value,label:value||'全部研究所'}))} onChange={setUnit}/>}>
      <div className="table-hint">预计金额合计 {fmt(sum(equipment.map(x=>Number(x[8]))))} 元，设备表单独展示，不再累加到项目预算。</div>
      <Matrix headers={['研究所','科室','研发项目','合同具体事项','研发阶段','支付季度','单价（元）','数量','预计金额（元）']} rows={equipment.map(r=>r.map(v=>typeof v==='number'?fmt(v):v))}/>
    </Card>
  </>;
}
