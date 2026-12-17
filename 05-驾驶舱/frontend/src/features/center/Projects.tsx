import { ProjectViews } from './ProjectViews';
import { Panel } from './Workspace';
import { useState } from 'react';
import { App, Button, Drawer, Empty, Input, Progress, Select, Space, Table, Tag } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { api } from './Portal';
import { labels } from './menu';

type Row = Record<string,any>;
type Props = { asOf:string;setAsOf:(s:string)=>void; rows: Row[]; links: Row[]; page: 'overview'|'progress'; busy: boolean; manage:boolean; refresh: () => void };
const done = (row: Row) => !!row.fin || ['已完成','滞后完成','关闭','已关闭','已处理'].includes(row.status);
const active = (rows: Row[]) => rows.filter(r => r.status !== '已取消');
const date = (s?: string, precision?:string) => precision === '月' ? s?.slice(0,7) : s?.slice(0,10);
const ref = (row: Row, book:string) => '#' + book + '/' + encodeURIComponent(row.id);
const category = (row:Row) => labels[row.book as keyof typeof labels];
const details: Record<string,string> = {goals:'年度目标',tasks:'项目任务',nodes:'关键节点'};
const types = ['meetings','construction','zeyu'];
function linked(row:Row,links:Row[]) {
  return links.filter(x=>x.codes?.includes(row.code));
}
function Details({row,links}: {row:Row;links:Row[]}) {
  return <div className="pm-detail">
    <Space wrap><Tag color="blue">{row.code}</Tag>{row.stage}　{row.dept}　{String(row.owner || '')}</Space>
    <h3>关联事项与工程 <small>{links.length} 条</small></h3>
    {!links.length && <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无已关联且可见的记录"/>}
    {links.map(item=><article key={item.book+item.id}>
      <div><Tag color={item.book==='meetings'?'blue':'cyan'}>{category(item)}</Tag>
        {item.status || '未填状态'}　{item.linkSource || '人工关联'}<a href={ref(item,item.book)}>查看原记录 →</a></div>
      <h4>{item.title}</h4>
      <small>{item.source || item.area}　{item.names}　{item.due && '计划 '+item.due}</small>
      {item.feedback && <p>{item.feedback}</p>}{item.bottleneck && <p className="pm-block">瓶颈　{item.bottleneck}</p>}
    </article>)}
    {Object.entries(details).map(([key,title])=>row[key] && <section key={key}>
      <h3>{title} <small>{row[key].length} 项</small></h3>
      <Table<Row> size="small" pagination={false} rowKey={(_,i)=>String(i)} dataSource={row[key]} columns={[
        {title:'内容',render:(_,r)=><>{r.node||r.goal||r.work}<small style={{display:'block'}}>{[r.ms,r.owner,r.ontime].filter(Boolean).join(' · ')}</small></>},
        {title:key==='nodes'?'开始 / 结束':'计划 / 完成',width:205,render:(_,r)=>key==='nodes'?
          [date(r.st,r.stp),date(r.en,r.enp)].join(' — '):[r.latest||r.planLast||r.plan||'待定',r.fin||'未完成'].join(' / ')},
        {title:'状态',width:100,render:(_,r)=>r.status || '—'},
      ]}/>
    </section>)}
  </div>;
}

function Connect({row,links,refresh}:{row:Row;links:Row[];refresh:()=>void}) {
  const {message}=App.useApp();
  const [book,setBook]=useState('construction');
  const [ids,setIds]=useState<string[]>([]);
  const [saving,setSaving]=useState(false);
  const choices=links.filter(item=>item.book===book&&!item.codes?.includes(row.code));
  async function attach() {
    setSaving(true);
    try {
      await api('/save',choices.filter(r=>ids.includes(r.id)).map(r=>({book,id:r.id,version:r.version,
        patch:{codes:[...new Set([...(r.codes || []),row.code])],linkSource:'人工关联'}})));
      setIds([]);refresh();message.success('已关联到 '+row.code);
    } catch(e) {message.error((e as Error).message);} finally {setSaving(false);}
  }
  return <div style={{paddingTop:14}}>
    <Space.Compact style={{width:'100%'}}>
      <Select style={{width:165}} value={book} options={types.map(k=>({value:k,label:labels[k as keyof typeof labels]}))}
        onChange={v=>{setBook(v);setIds([]);}}/>
      <Select mode="multiple" value={ids} style={{flex:1,minWidth:0}} onChange={setIds} maxTagCount={1} optionFilterProp="label"
        placeholder="按工作表、事项或责任人搜索" popupMatchSelectWidth={490}
        options={choices.map(r=>({value:r.id,label:[r.source||r.area,r.names,r.title].filter(Boolean).join(' · ')}))}/>
      <Button disabled={!ids.length} type="primary" loading={saving} onClick={attach}>确认关联</Button>
    </Space.Compact>
  </div>;
}

export default function Projects({asOf,setAsOf,rows,links,page,busy,manage,refresh}:Props) {
  const [selection,select]=useState<{codes:string[];label:string}>();
  const [query,setQuery]=useState(''), [filter,setFilter]=useState('all'),[dept,setDept]=useState<string>();
  const [current,setCurrent]=useState(() => decodeURIComponent(location.hash.split('/')[1] || ''));
  const progress=page==='progress';
  const data=rows.map(r=>{
    const items=active(progress?r.tasks:r.goals);
    const references=linked(r,links);
    return {...r, items, finished:items.filter(done).length, references,
      meetings:references.filter(l=>l.book==='meetings').length,
      engineering:references.filter(l=>['construction','zeyu'].includes(l.book)).length} as Row;
  });
  const selected=data.find(r=>r.code===current);
  const shown=data.filter(r=>(!selection||selection.codes.includes(r.code)) && (!dept||dept===r.dept) && [r.code,r.name,r.owner,r.stage].join(' ').toLowerCase().includes(query.toLowerCase())
    && (filter==='all'||(filter==='both'?r.meetings&&r.engineering:filter==='none'?!r.references.length:r[filter])));
  const cols: ColumnsType<Row>=[
    {title:'项目编号 / 名称',fixed:'left',width:210,render:(_,r)=><div><a onClick={()=>setCurrent(r.code)}>{r.code}</a><div>{r.name}</div></div>},
    {title:'优先级',width:88,dataIndex:'prio',sorter:(a,b)=>String(a.prio||'').localeCompare(String(b.prio||''),'zh',{numeric:true})},
    {title:'科室',width:115,dataIndex:'dept'},{title:'项目类别',width:130,render:(_,r)=>[r.big,r.sub].filter(Boolean).join(' / ')},
    {title:'阶段',width:148,dataIndex:'stage'},{title:'负责人',width:110,render:(_,r)=>String(r.owner||'—')},
    {title:progress?'任务完成':'目标完成',width:160,render:(_,r)=>r.items.length?<div>{r.finished} / {r.items.length}<Progress percent={Math.round(r.finished/r.items.length*100)} showInfo={false} size="small"/></div>:'—'},
    ...(progress?[{title:'节点数',width:75,render:(_:unknown,r:Row)=>r.nodes.length}]:[]),
    ...types.map((key,i)=>({title:['会议','三期工程','泽宇'][i],width:86,sorter:(a:Row,b:Row)=>a.references.filter((l:Row)=>l.book===key).length-b.references.filter((l:Row)=>l.book===key).length,
      render:(_:unknown,r:Row)=>{const n=r.references.filter((l:Row)=>l.book===key).length;return n?<a onClick={()=>setCurrent(r.code)}>{n} 条</a>:'—';}})),
    {title:'操作',width:80,fixed:'right',render:(_,r)=><Button type="link" onClick={()=>setCurrent(r.code)}>详情</Button>},
  ];
  return <>
    <ProjectViews rows={data} scope={links} progress={progress} asOf={asOf} setAsOf={setAsOf} open={setCurrent} refresh={refresh}
      setCodes={(codes,label)=>{select({codes,label});setQuery('');setDept(undefined);setFilter('all');}}/>
    <div id="cc-list"><Panel title="研发项目清单" extra={selection?<Tag closable onClose={()=>select(undefined)}>{selection.label}</Tag>:shown.length+' 个项目'}>
    <div className="center-tools">
      <Input value={query} allowClear placeholder="项目编号、名称、负责人" style={{width:240}} onChange={e=>setQuery(e.target.value.trim())}/>
      <Select value={dept} allowClear placeholder="全部部门" style={{width:170}} onChange={setDept} options={Array.from(new Set(rows.map(r=>r.dept).filter(Boolean))).map(value=>({value}))}/>
      <Select value={filter} style={{width:190}} onChange={setFilter} options={Object.entries({all:'全部关联状态',meetings:'有会议事项',engineering:'有工程进度',both:'同时有会议和工程',none:'未关联'}).map(([value,label])=>({value,label}))}/>
      <Button onClick={refresh}>刷新</Button>
    </div>
    <Table<Row> loading={busy} size="small" rowKey="code" scroll={{x:1380}} dataSource={shown} columns={cols}
      pagination={{showSizeChanger:true,showTotal:n=>'共 '+n+' 个项目'}}/>
    </Panel></div>
    <Drawer size={760} open={!!selected} title={selected?.name} onClose={()=>{setCurrent('');history.replaceState(null,'','#'+page);}}>
      {selected && manage && <Connect key={selected.code} row={selected} links={links} refresh={refresh}/>}
      {selected && <Details row={selected} links={selected.references}/>}
    </Drawer>
  </>;
}
