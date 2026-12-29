import { useEffect, useState, type ReactNode } from 'react';
import { Alert, Card, Select, Spin, Table, type TableProps } from 'antd';
import { request } from '../../api/client';
import { downloadBlob } from '../../api/files';
import type { BusinessRow } from '../../api/types';
import { useBoard } from '../../app/BoardProvider';

export type Project = { code: string; name: string; dept: string; owner: string; yrB?: number; yrS?: number;
  support?: number | null; totB?: number; totS?: number; team?: string[]; prio?: number; financeVersion?: number; financeSource?: string };
export type Goal = {code:string;goal:string;group?:string;planLast?:string;status?:string;fin?:string;inKpi?:string;dept?:string;owner?:string};
export type Rights = {fill:boolean;allocate:boolean;review:boolean;staff:boolean;finance:boolean};
export type Scope = {year:number;projects:Project[];goals:Goal[];access:Rights};
export const fmt = (v?:number|null,d=2) => v == null || !Number.isFinite(v) ? '—' : Number(v.toFixed(d)).toLocaleString('zh-CN',{maximumFractionDigits:d});
export const sum = (values:number[]) => values.reduce((a,b)=>a+b,0);
export const unique = <T,>(values:T[]) => [...new Set(values.filter(Boolean))];
export function officeOrder(a:unknown,b:unknown) {
  const rank=(name:unknown)=>['一室','二室','三室','四室','药理室'].findIndex(d=>String(name).endsWith(d));
  const x=rank(a),y=rank(b);
  return (x<0?5:x)-(y<0?5:y);
}
export const options = (values:string[]) => unique(values).map(value=>({value,label:value}));
export function exportRows(name:string, rows:unknown[][]) {
  const data=rows.map(row=>row.map(value=>{
    const text=String(value??'');
    return '"' + ((typeof value==='string' && /^\s*[=+@-]/.test(text)?"'":'')+text).replaceAll('"','""') + '"';
  }).join(',')).join('\r\n');
  downloadBlob(new Blob(['\uFEFF',data],{type:'text/csv;charset=utf-8'}),name+'.csv');
}

export function AnnualData<T extends Scope>({page,children}:{page:string;children:(value:T,reload:()=>Promise<void>)=>ReactNode}) {
  const {snapshot,refresh}=useBoard();
  const year=snapshot?.context.annual?.year;
  const [data,setData]=useState<T>();
  const [error,setError]=useState('');
  useEffect(()=>{
    if (!year) return;
    const controller=new AbortController();
    setError('');
    void request<T>('/api/rd/'+page+'?year='+year,{signal:controller.signal}).then(value=>{
      if (!controller.signal.aborted && value.year===year) setData(value);
    }).catch(e=>{if(!controller.signal.aborted){setData(undefined);setError(e.message);}});
    return ()=>controller.abort();
  },[year,page,snapshot]);
  if (!year) return <Alert type="warning" title="尚未启用年度管理" />;
  if (error) return <Alert type="error" title={error}/>;
  return data?.year===year ? children(data,()=>refresh()) : <Spin/>;
}

export function AnnualTable<T extends object>({limit=10,...props}:TableProps<T>&{limit?:number}){
  const [mode,setMode]=useState('滚动显示');
  const count=props.dataSource?.length??0;
  return <>
    {count>limit&&<div style={{textAlign:'right',marginBottom:6}}>
      <span className="table-hint">共 {count} 行　</span>
      <Select aria-label="表格显示方式" size="small" style={{width:112}} value={mode}
        options={options(['滚动显示','展开全部'])} onChange={setMode}/>
    </div>}
    <Table<T> {...props} pagination={false} scroll={count>limit&&mode==='展开全部'?{x:props.scroll?.x}:props.scroll}/>
  </>;
}
export function Matrix({headers,rows,limit=10}:{headers:string[];rows:ReactNode[][];limit?:number}) {
  return <AnnualTable<{i:number;r:ReactNode[]}> limit={limit} size="small" scroll={{x:'max-content',y:Math.min(limit,12)*41}}
    rowKey="i" dataSource={rows.map((r,i)=>({i,r}))} columns={headers.map((title,i)=>({title,key:i,render:(_,item)=>item.r[i]??'—'}))}/>;
}
export function AnnualDetail({project}:{project:BusinessRow}) {
  const {snapshot}=useBoard(), a=snapshot?.context.annual;
  if (!a) return null;
  return <Card size="small" title="项目年度对照（万元）"><Matrix headers={['年度','目标','正式预算','年度支出','截止月']}
    rows={[...a.neighbours,{year:a.year,goals:snapshot?.data.goals as BusinessRow[],finance:{[String(project.code)]:project},asOf:a.annualAsOf}]
      .sort((l,r)=>l.year-r.year).map(y=>{
        const f=y.finance[String(project.code)];
        return [y.year,y.goals.filter(g=>g.code===project.code).map(g=>String(g.goal)).join('、')||'—',fmt(f?.yrB as number,6),fmt(f?.yrS as number),y.asOf||'—'];
      })}/></Card>;
}
