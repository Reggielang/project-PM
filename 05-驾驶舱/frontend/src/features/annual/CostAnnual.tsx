import { useState } from 'react';
import { App, Button, Card, Flex, Input, InputNumber, Select } from 'antd';
import { useBoard } from '../../app/BoardProvider';
import { request } from '../../api/client';
import type { BusinessRow } from '../../api/types';
import { BarChart } from '../../components/BarChart';
import { ColumnChart } from '../../components/SvgCharts';
import { parseCSV } from '../../domain/imports';
import { officeOrder, AnnualData, Matrix, fmt, sum, unique, exportRows, type Scope } from './common';
import { breakdown, deviation, foldLines, type Lines, type Subject } from './budget';

type Actual={code:string;ym:string;amounts:Record<string,number>};
type CostData=Scope & {subjects:Subject[];approved:Record<string,{lines:Lines}>;actual:Actual[];monthly:{code:string;ym:string;amt:number}[]};
type Props={projects:BusinessRow[];open:(code:string)=>void};

export function CostAnnual(props:Props){
  return <AnnualData<CostData> page="cost">{(data,reload)=><Costs {...props} data={data} reload={reload}/>}</AnnualData>;
}

function Costs({data,reload,projects,open}:Props & {data:CostData;reload:()=>Promise<void>}){
  const {snapshot}=useBoard(),{message,modal}=App.useApp();
  const annual=snapshot!.context.annual!,year=data.year;
  const [code,pick]=useState(''),[period,setPeriod]=useState(2);
  const [text,setText]=useState(''),[token,setToken]=useState(''),[busy,setBusy]=useState(false);
  const selected=projects.filter(p=>!code||p.code===code),months=Array.from({length:12},(_,i)=>year+'-'+String(i+1).padStart(2,'0'));
  const actuals=data.monthly.filter(m=>selected.some(p=>m.code===p.code));
  const label=(code:string)=><Button type="link" size="small" onClick={()=>open(code)}>{code}</Button>;
  const template=['项目代码','年月','科目编号','金额（元）'];
  async function importData(){
    setBusy(true);
    try {
      const [header,...lines]=parseCSV(text.trim());
      if(header?.join()!==template.join())throw Error('请按模板填写列名');
      const rows=lines.map(([code,ym,subject,yuan])=>({code,ym,subject,yuan}));
      const result=await request<{token:string;count:number}>('/api/rd/actual',{method:'POST',body:{year,rows,action:token?'import':'preview',token}});
      if(token){setText('');setToken('');await reload();void message.success('已导入 '+result.count+' 笔拆分');}
      else {setToken(result.token);void message.success(result.count+' 个项目月份对账通过');}
    }catch(e){setToken('');void message.error((e as Error).message);}finally{setBusy(false);}
  }
  function pool(){
    let value=Number(snapshot?.data.meta.yearBudget??0);
    modal.confirm({title:year+' 年全所正式预算（万元）',content:<InputNumber min={0} precision={6} defaultValue={value} onChange={v=>{value=v??NaN;}}/>,
      onOk:async()=>{try{await request('/api/rd/finance',{method:'POST',body:{year,version:annual.poolVersion,amount:value}});await reload();}
      catch(e){void message.error((e as Error).message);throw e;}}});
  }
  function details(r:typeof data.monthly[number]){
    const detail=data.actual.find(v=>v.ym===r.ym&&v.code===r.code);
    return {detail,valid:detail&&sum(Object.values(detail.amounts))===Math.round(r.amt*1e6)};
  }
  const head=['项目','立项名次','年度预算','年度支出','全年使用率','立项余额'];
  const top=projects.filter(p=>p.yrR!=null).sort((a,b)=>Number(b.yrR)-Number(a.yrR)).slice(0,15);
  const exportData=top.map(p=>[p.code,p.prio??'未排名',p.yrB,p.yrS,fmt(Number(p.yrR))+'%',p.totB!=null&&p.totS!=null?fmt(Number(p.totB)-Number(p.totS)):'—']);
  const end=months[period*3-1];
  return <>
    <Card title={year+' 年费用执行（万元）'} size="small" extra={data.access.finance&&<Button onClick={pool}>维护全所预算</Button>}>
      <div className="table-hint">年度截止 {annual.annualAsOf||'暂无支出'} ｜ 累计截止 {annual.cumulativeAsOf||'暂无支出'} ｜ 原年度超支按全年预算超过 100% 判断</div>
      <Matrix headers={['科室','项目数','正式预算','支出','全年使用率']} rows={unique(projects.map(p=>p.dept)).sort(officeOrder).map(d=>{
        const rows=projects.filter(p=>p.dept===d);
        const total=(k:string)=>rows.some(p=>p[k]!=null)?sum(rows.map(p=>Number(p[k]??0))):null;
        const b=total('yrB'),s=total('yrS');
        return [String(d),rows.length,fmt(b,6),fmt(s),b&&s!=null?fmt(100*s/b)+'%':'—'];
      })}/>
    </Card>
    <div className="business-charts">
      <Card size="small" title="各科室年度预算执行率"><ColumnChart label="科室年度执行率（%）" decimals={1} items={unique(projects.map(p=>p.dept)).sort(officeOrder).flatMap(d=>{
        const rows=projects.filter(p=>p.dept===d);
        const budget=sum(rows.map(p=>Number(p.yrB??0)));
        return budget&&rows.some(p=>p.yrS!=null)?[{label:String(d).replace('化学研究',''),value:100*sum(rows.map(p=>Number(p.yrS??0)))/budget,onClick:()=>modal.info({
          title:String(d),width:720,content:<Matrix headers={['项目','正式预算','累计年度支出']} rows={rows.map(p=>[label(String(p.code)),fmt(p.yrB as number),fmt(p.yrS as number)])}/>})}]:[];
      })}/></Card>
      <Card size="small" title="年度预算执行率 TOP15"><BarChart label="年度预算执行率" decimals={1} items={top.map(p=>({label:String(p.code),value:Number(p.yrR),color:Number(p.yrR)>100?'#dc5353':'#2e75b6',onClick:()=>open(String(p.code))}))}/></Card>
    </div>
    <Card size="small" title="年度执行率前 15" extra={(snapshot?.context.bootstrap.flags.edit||import.meta.env.MODE==='offline')&&<Button onClick={()=>exportRows(year+'年度执行率-'+annual.annualAsOf,[head,...exportData])}>导出</Button>}>
      <Matrix limit={15} headers={head} rows={exportData.map(([c,...rest])=>[label(String(c)),...rest.map(v=>String(v??'—'))])}/>
    </Card>
    <Card size="small" title="月度投入与同期偏差" extra={<Flex gap="small" wrap>
      <Select aria-label="费用项目" style={{width:148}} value={code} onChange={pick} options={[{label:'全部项目',value:''},...projects.map(p=>({label:String(p.code),value:String(p.code)}))]}/>
      <Select aria-label="执行截止季度" value={period} onChange={setPeriod} options={[1,2,3,4].map(value=>({label:'截至 Q'+value,value}))}/></Flex>}>
      <Matrix limit={12} headers={['月份','已导项目','月度实际（万元）','科目核对']} rows={months.map(ym=>{
        const ms=actuals.filter(m=>m.ym===ym);
        return [ym,ms.length,ms.length&&ms.every(m=>m.amt!=null)?fmt(sum(ms.map(m=>m.amt))):'—',!ms.length?'待导入':ms.some(m=>m.amt==null)?'待核对':ms.some(m=>!details(m).detail)?'缺科目':ms.every(m=>details(m).valid)?'已对平':'待核对'];
      })}/>
      <Matrix headers={['项目','同期预算','同期支出','同期执行率','节点完成','偏差原因','全年使用率']} rows={selected.map(p=>{
        const k=String(p.code),rows=actuals.filter(m=>m.code===k&&m.ym<=end);
        const actual=months.slice(0,period*3).every(ym=>rows.some(m=>m.ym===ym&&m.amt!=null))?sum(rows.map(m=>m.amt)):null;
        const plan=data.approved[k]?.lines;
        const d=deviation(year,period,actual,plan?foldLines(breakdown(data.subjects,plan).filter(s=>s.no)):undefined,data.goals.filter(g=>g.code===k&&g.status!=='已取消'));
        return [label(k),fmt(d.allocation,6),fmt(actual),d.ratio==null?'—':fmt(d.ratio)+'%',d.hit+' / '+d.due,d.reason,p.yrR==null?'—':fmt(Number(p.yrR))+'%'];
      })}/>
      <div className="table-hint">只对完整月份与已审定的同期分配计算偏差。财务基数保留在全年口径，未拆分到月份的部分不推算。</div>
    </Card>
    <Card size="small" title="科目明细核对（元）">
      <Matrix headers={['项目','月份','编号','科目','实际金额','当季预算','当季差额']} rows={actuals.flatMap(m=>{
        const {detail,valid}=details(m);
        if(!detail||!valid)return [[label(m.code),m.ym,'—',detail?'待核对':'缺科目','—','—','—']];
        const q=Math.ceil(Number(m.ym.slice(5))/3)-1;
        return Object.entries(detail.amounts).map(([id,n])=>{
          const b=data.approved[m.code]?.lines[id]?.q[q];
          const ms=actuals.filter(x=>x.code===m.code&&Math.ceil(Number(x.ym.slice(5))/3)===q+1);
          const ok=ms.length===3&&ms.every(x=>details(x).valid);
          return [label(m.code),m.ym,id,data.subjects.find(s=>s.k===id)?.t,fmt(n/100),b==null?'—':fmt(b/100),
            ok&&b!=null?fmt((sum(ms.map(x=>details(x).detail!.amounts[id]??0))-b)/100):'—'];
        });
      })}/>
      {data.access.finance&&snapshot!.context.bootstrap.allowedPages.includes('data')&&<>
        <Flex wrap gap="small"><Button onClick={()=>exportRows('科目导入模板',[template])}>下载模板</Button>
          <Button onClick={()=>exportRows('科目编号',[['编号','科目','所属小计'],...data.subjects.filter(s=>s.kind==='in').map(s=>[s.k,s.t,s.pa])])}>科目编号</Button>
          <input aria-label="导入科目 CSV" type="file" accept=".csv" onChange={async e=>{setToken('');setText(await e.target.files?.[0]?.text()??'');}}/></Flex>
        <Input.TextArea rows={3} aria-label="科目导入明细" placeholder={template.join(',')} value={text} onChange={e=>{setToken('');setText(e.target.value);}}/>
        <Button disabled={!text} loading={busy} onClick={()=>void importData()}>{token?'确认导入':'金额预检'}</Button>
      </>}
    </Card>
  </>;
}
