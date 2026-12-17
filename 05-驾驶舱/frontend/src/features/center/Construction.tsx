import { useState } from 'react';
import { App, Button, Input, Progress, Select, Space, Table, Tag } from 'antd';
import { Panel, scrollToList } from './Workspace';
import { Analysis } from './TaskViews';
import { api } from './Portal';
import { Modal, Tabs } from 'antd';

type Row = Record<string,any>;
const complete = (r:Row)=>['已完成','完成','已关闭','已处理','按时完成','延期完成','已解决','已验收'].includes(r.status);
const iso = (s:string)=>/^\d{4}-\d{2}-\d{2}$/.test(s) && Number.isFinite(Date.parse(s));
const short=(v:string)=>v?.replace('WMS系统-（立库&平库）-','WMS ');
const marks=(r:Row,overdue:(r:Row)=>boolean)=> <Space wrap>{r.star && <Tag color="gold">重点</Tag>}{overdue(r)&&<Tag color="red">滞后</Tag>}{r.bottleneck&&<Tag color="orange">瓶颈</Tag>}<Tag color={complete(r)?'green':'default'}>{r.status || '待确认'}</Tag></Space>;

function Timeline({rows,open,overdue}:{overdue:(r:Row)=>boolean;rows:Row[];open:(r:Row)=>void}) {
  const timed=rows.filter(r=>iso(r.start)&&iso(r.due)&&r.due>=r.start);
  const first=Math.min(...timed.map(r=>Date.parse(r.start))),last=Math.max(...timed.map(r=>Date.parse(r.due)));
  const pos=(s:string)=>(Date.parse(s)-first)/Math.max(86400000,last-first)*100;
  return <div className="pm-gantt"><p>显示起止日期齐全的记录 · {timed.length} / {rows.length}</p>
    {timed.length>0 && <div><b>项目阶段</b><span style={{display:'flex',justifyContent:'space-between'}}>{[0,.25,.5,.75,1].map(t=><small key={t}>{new Date(first+(last-first)*t).toISOString().slice(0,10)}</small>)}</span></div>}
    {timed.map(r=><div key={r.id}><a onClick={()=>open(r)}>{r.title}</a><div className="pm-track" title={r.start+' 至 '+r.due}>
      <button aria-label={r.title} onClick={()=>open(r)} style={{left:pos(r.start)+'%',width:Math.max(.5,pos(r.due)-pos(r.start))+'%',background:complete(r)?'#17846a':overdue(r)?'#d57a36':'#3479b6'}}/>
    </div></div>)}
  </div>;
}

export function Weekly({rows,book,editable,refresh,date}:{rows:Row[];book:string;editable:boolean;refresh:()=>void;date:string}){
  const [record,setRecord]=useState<Row>(),[draft,setDraft]=useState<Row>({}),[saving,setSaving]=useState(false);
  const {message}=App.useApp();
  const sheets=Array.from(new Set(rows.map(r=>r.source||'泽宇工程建设进度表')));
  const fields={date:'汇报日期',due:'预计整体完成',progress:'本周进展',next:'下周计划',issue:'瓶颈与需协调事项'};
  async function submit(){
    if(!record||!draft.date||!draft.progress?.trim())return message.warning('请填写汇报日期和本周进展');
    setSaving(true);
    try{
      await api('/save',[{book,id:record.id,version:record.version,patch:{weekly:{...record.weekly,[draft.date]:draft}}}]);
      setRecord(undefined);refresh();message.success('周报已保存');
    }catch(e){message.error((e as Error).message);}finally{setSaving(false);}
  }
  return <Panel title="工程周报" extra={date}>
    {sheets.map(name=>{
      const group=rows.filter(r=>(r.source||'泽宇工程建设进度表')===name);
      const row=group.find(r=>r.weekly)||group[0];
      const latest=Object.keys(row.weekly||{}).sort().pop();
      return <button className="cc-line" key={name} onClick={()=>{setRecord(row);setDraft(latest?row.weekly[latest]:{date});}}>
        <div>{name}<small>{latest?latest+' · '+row.weekly[latest].progress:'暂无周报'}</small></div><span>{editable?'填写 / 查看':'查看周报'}</span></button>;
    })}
    <Modal title={record?.source||'泽宇工程周报'} open={!!record} onCancel={()=>setRecord(undefined)} confirmLoading={saving} okText="保存周报" okButtonProps={{disabled:!editable}} onOk={submit}>
      <Space wrap>{Object.keys(record?.weekly||{}).sort().reverse().map(d=><Button key={d} onClick={()=>setDraft(record?.weekly[d])}>{d}</Button>)}
      {editable&&<Button onClick={()=>setDraft(record?.weekly?.[date]||{date})}>本期周报</Button>}</Space>
      {Object.entries(fields).map(([k,label])=><div key={k} style={{marginTop:12}}>{label}
        {['date','due'].includes(k)?<Input disabled={!editable} type="date" value={draft[k]||''} onChange={e=>setDraft(k==='date'&&record?.weekly?.[e.target.value]||{...draft,[k]:e.target.value})}/>:
        <Input.TextArea aria-label={label} disabled={!editable} value={draft[k]||''} onChange={e=>setDraft({...draft,[k]:e.target.value})}/>}</div>)}
    </Modal>
  </Panel>;
}

export default function Construction({rows,busy,open,editable,manager,refresh,upload,asOf:today}:{asOf:string;
  rows:Row[];busy:boolean;open:(r:Row)=>void;editable:boolean;manager:boolean;refresh:()=>void;upload:(f:File)=>Promise<void>;
}) {
  const [owner,setOwner]=useState('');
  const [sheet,setSheet]=useState(''),[query,setQuery]=useState(''),[filter,setFilter]=useState('all');
  const [mode,setMode]=useState('list');
  const {message}=App.useApp();
  const sources=Array.from(new Set(rows.map(r=>r.source)));
  const selected=rows.filter(r=>String(r.names||'').includes(owner)&&(!sheet||sheet===r.source)&&[r.title,r.names,r.area,r.codes,r.feedback,r.bottleneck].join(' ').toLowerCase().includes(query.toLowerCase()));
  const overdue=(r:Row)=>!complete(r)&&iso(r.due)&&r.due<today;
  const filtered=selected.filter(r=>({all:true,open:!complete(r),late:overdue(r),blocked:!!r.bottleneck,focus:r.star,missing:!iso(r.due)&&!complete(r),unlinked:!r.codes?.length})[filter]);
  const groups=sources.map(source=>({name:source,items:rows.filter(r=>r.source===source)}));
  const drill=(name:string,key:string)=>{setSheet(name);setOwner('');setFilter(key);setQuery('');setMode('list');scrollToList();};
  async function download(){
    try {
      const resp=await fetch('/api/center/construction/export',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(filtered.map(r=>r.id))});
      if(!resp.ok) throw Error('导出失败，请检查工程权限');
      const url=URL.createObjectURL(await resp.blob());
      const a=document.createElement('a');a.href=url;a.download='工程建设进度_'+today+'.xlsx';a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
    } catch(e){message.error((e as Error).message);}
  }
  return <>
    <Panel title="工程建设周会速览" extra={'统计截至 '+today}>
      <Tabs className="cc-week" items={[['待解瓶颈',rows.filter(r=>r.bottleneck)],['标星重点',rows.filter(r=>r.star)],['其他滞后',rows.filter(r=>overdue(r)&&!r.star&&!r.bottleneck)]].map(([name,list])=>{
        const items=list as Row[];
        return {key:String(name),label:name+' '+items.length,children:items.length?<div style={{maxHeight:200,overflow:'auto'}}>{items.map(r=><button className="cc-line" key={r.id} onClick={()=>open(r)}><div>{r.title}<small>{r.bottleneck || r.feedback}</small></div><span>{r.due}</span></button>)}</div>:<p>暂无{String(name)}事项，可在节点详情中更新。</p>};
      })}/>
    </Panel>
    <Weekly rows={rows} editable={editable} book="construction" date={today} refresh={refresh}/>
    <Plans groups={groups} asOf={today} drill={drill}/>
    <section className="cc-panel" id="cc-list">
    {sheet&&<header><strong>{short(sheet)} · 详细计划</strong><Button onClick={()=>{drill('','all');window.scrollTo(0,0);}}>返回项目总览</Button></header>}
    <Tabs style={{paddingInline:18}} activeKey={sheet} onChange={key=>drill(key,'all')} items={['',...sources].map(key=>({key,label:(key?short(key):'全部计划')+' · '+rows.filter(r=>!key||r.source===key).length}))}/>
    <div className="center-tools">
      <Input allowClear value={query} style={{width:210}} onChange={e=>setQuery(e.target.value.trim())} placeholder="搜索事项、人员、项目编号"/>
      <Input allowClear placeholder="负责人姓名关键词" style={{width:170}} value={owner} onChange={e=>setOwner(e.target.value)}/>
      <Select value={sheet} style={{width:200}} onChange={key=>drill(key,'all')} options={[{value:'',label:'全部工作表'},...sources.map(value=>({value,label:short(value)}))]}/>
      <Select style={{width:120}} value={filter} onChange={setFilter} options={Object.entries({all:'全部状态',open:'未完成',late:'滞后',blocked:'有瓶颈',focus:'周会重点',missing:'日期待核',unlinked:'待关联'}).map(([value,label])=>({value,label}))}/>
      <Button onClick={()=>setMode(mode==='list'?'gantt':'list')}>{mode==='list'?'甘特图':'进度表'}</Button>
      <Button onClick={refresh}>刷新</Button>
      {editable&&<Button type="primary" onClick={()=>open({source:sheet||sources[0],status:'未启动'})}>新增节点</Button>}
      {manager&&<label className="pm-import">导入工作簿<input hidden type="file" accept=".xlsx" onChange={e=>{const f=e.target.files?.[0]; if(f) upload(f).catch(err=>message.error(err.message));e.target.value='';}}/></label>}
      <Button disabled={!filtered.length} onClick={download}>导出筛选结果</Button>
    </div>
    {mode==='gantt'?<Timeline overdue={overdue} rows={filtered} open={open}/>:<Table<Row> rowKey="id" loading={busy} size="small" scroll={{x:1300}} dataSource={filtered}
      pagination={{showSizeChanger:true,showTotal:n=>'共 '+n+' 条'}} columns={[
        {title:'工程 / 工作内容',width:280,fixed:'left',render:(_,r)=><><small>{short(r.source)}　{r.area}</small><div><a onClick={()=>open(r)}>{r.title}</a></div></>},
        {title:'计划开始',dataIndex:'start',width:118},{title:'实际完成',width:118,render:(_,r)=>r.finishedAt||r.original?.['实际完成时间']||'—'},
        {title:'责任人',dataIndex:'names',width:105},{title:'计划完成',dataIndex:'due',width:124,sorter:(a,b)=>String(a.due).localeCompare(String(b.due))},
        {title:'状态',width:145,render:(_,r)=>marks(r,overdue)},
        {title:'最新反馈',width:255,dataIndex:'feedback',render:v=><span style={{whiteSpace:'pre-wrap'}}>{v}</span>},
        {title:'瓶颈',dataIndex:'bottleneck',width:130},{title:'研发项目',width:145,render:(_,r)=>r.codes?.join('、')||'未关联'},
        {title:'操作',width:92,fixed:'right',render:(_,r)=><Button type="link" onClick={()=>open(r)}>{editable?'跟进':'查看'}</Button>},
      ]}/>}
    </section>
  </>;
}

type Group={name:string;items:Row[]};
function Plans({groups,asOf,drill}:{groups:Group[];asOf:string;drill:(name:string,key:string)=>void}){
  const late=(r:Row)=>!complete(r)&&iso(r.due)&&r.due<asOf;
  return <Panel title="项目进度总览" extra={'截至 '+asOf}>
    <div className="cc-counts"><Tag color="blue">项目 / 计划　{groups.length}</Tag><Tag color="red">有滞后　{groups.filter(g=>g.items.some(late)).length}</Tag>
      <Tag color="gold">有瓶颈　{groups.filter(g=>g.items.some(r=>r.bottleneck)).length}</Tag></div>
    <div className="pm-sheets">{groups.map(({name,items})=>{
      const n=items.filter(complete).length, value=Math.round(100*n/Math.max(items.length,1)), delayed=items.filter(late), missing=items.filter(r=>!complete(r)&&!iso(r.due)).length;
      const last=items.map(r=>r.due).filter(iso).sort().pop();
      return <article key={name} className={delayed.length?'cc-red':''}>
        <h3><span>{short(name)}</span><strong>{value}%</strong></h3>
        <Progress percent={value} size="small" showInfo={false} strokeColor="#20805b"/>
        <small>已完成 {n} / {items.length} 个节点{missing>0&&' · '+missing+' 项待确认日期'}</small>
        <p>最晚计划日期　{last||'待确认'}</p>
        <Space wrap size={4}><Tag color="red">滞后 {delayed.length}</Tag><Tag color="gold">瓶颈 {items.filter(r=>r.bottleneck).length}</Tag>
          <Button size="small" onClick={()=>drill(name,'all')}>查看详细计划</Button>
          {groups.length>2&&<Button size="small" type="primary" onClick={()=>drill(name,'focus')}>周会重点</Button>}</Space>
      </article>;
    })}</div>
    <p className="cc-note">进度按已完成节点数计算，滞后和瓶颈可能涉及同一节点。</p>
  </Panel>;
}

export function Zeyu({rows,asOf,refresh,choose}:{rows:Row[];asOf:string;refresh:()=>void;choose:(key:string)=>void}){
  const civil=rows.filter(r=>r.civil);
  const groups=[{name:'泽宇工程建设进度表',items:rows.filter(r=>!r.civil)},...(civil.length?[{name:'土建验收计划',items:civil}]:[])];
  return <><Plans groups={groups} asOf={asOf} drill={name=>{
    choose(name==='土建验收计划'?'civil':'main');scrollToList();
  }}/><Analysis asOf={asOf} groups={groups} refresh={refresh}/></>;
}
