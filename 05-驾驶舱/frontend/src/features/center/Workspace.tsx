import { useEffect, useRef, useState, type ReactNode } from 'react';
import { AutoComplete, Avatar, Badge, Button, ConfigProvider, DatePicker, Drawer, Empty, Input, Layout, Menu, Space, Tag, Tooltip, Typography } from 'antd';
import { AppstoreOutlined, ApartmentOutlined, ArrowLeftOutlined, BarChartOutlined, BellOutlined, BuildOutlined, CalendarOutlined, CarryOutOutlined, CheckCircleOutlined, ClockCircleOutlined, ContainerOutlined, FolderOpenOutlined, HistoryOutlined, LineChartOutlined, ProjectOutlined, SearchOutlined, SettingOutlined, WarningOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { api, type Context } from './Portal';
import { centerMenu, labels, type Page } from './menu';

export type Row = Record<string,any>;
export const nowDay = () => new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Shanghai'}).format(new Date());
export const complete = (r:Row) => !!r.fin || ['已完成','完成','已关闭','关闭','已处理','按时完成','延期完成','滞后完成','已解决','已验收'].includes(r.status);
export const validDay = (value:string) => /^\d{4}-\d\d-\d\d$/.test(value) && dayjs(value).isValid() && dayjs(value).format('YYYY-MM-DD')===value;
export const late = (r:Row,asOf:string) => !complete(r) && validDay(r.due) && r.due < asOf;
export const percent = (v:number,n:number) => n ? Math.round(1000*v/n)/10+'%' : '—';
export function Panel({title,extra,children}:{title:string; extra?:ReactNode; children:ReactNode}) {
  return <section className="cc-panel"><header><strong>{title}</strong><span>{extra}</span></header>{children}</section>;
}
const icons=[AppstoreOutlined,LineChartOutlined,CarryOutOutlined,CalendarOutlined,BuildOutlined,ApartmentOutlined,ProjectOutlined,BarChartOutlined];
const factIcons=[FolderOpenOutlined,CheckCircleOutlined,WarningOutlined,ContainerOutlined,ClockCircleOutlined];
export function Facts({items}:{items:[string,ReactNode,ReactNode,()=>void,number][]}) {
  return <div className="cc-facts">{items.map(([label,value,note,click,tone])=>{
    const Icon=factIcons[tone];
    return <button key={label} className={'tone-'+tone} onClick={click}>
      <span>{label}<Icon/></span><strong>{value}</strong><small>{note}</small>
    </button>;
  })}</div>;
}
export const scrollToList=()=>requestAnimationFrame(()=>document.getElementById('cc-list')?.scrollIntoView({behavior:'smooth',block:'start'}));
export function Workspace({ctx,page,children,revision}:{ctx:Context;page:Page|"permissions"|"log";children:ReactNode;revision:number}) {
  const entered=useRef(false);
  useEffect(()=>{
    if(entered.current||ctx.localPreview||ctx.previewName)return;
    entered.current=true;
    void api('/visit',{}).catch(()=>console.warn('统筹中心访问日志未写入'));
  },[]);
  const [records,setRecords]=useState<Row[]>([]);
  const [warnings,setWarnings]=useState(false);
  const [query,setQuery]=useState('');
  const [error,setError]=useState(false);
  useEffect(()=>{
    let current=true;
    const sources=ctx.pages.filter(k=>['meetings','daily','construction','zeyu'].includes(k));
    if(ctx.pages.includes('overview')) sources.push('overview');
    else if(ctx.pages.includes('progress')) sources.push('progress');
    Promise.all(sources.map(async book=>(await api<Row[]>('/rows/'+book)).map(r=>({
      book, id:r.code||r.id, name:[r.code,r.name,r.title,r.names,r.area].filter(Boolean).join(' · '),
      risk:r.risk, status:r.status,due:r.due,
    })))).then(data=>{if(current){setRecords(data.flat());setError(false);}}).catch(()=>{if(current)setError(true);});
    return ()=>{current=false;};
  },[revision]);
  const url=(r:Row)=>'#'+r.book+'/'+encodeURIComponent(r.id);
  const alerts=records.filter(r=>r.risk).sort((a,b)=>a.due.localeCompare(b.due));
  const items=centerMenu(ctx.pages).map(({key,label})=>{
    const Icon=icons[Object.keys(labels).indexOf(key)];
    return {key,icon:<Icon/>,label:<span>{label}{['meetings','daily'].includes(key)&&<b>{records.filter(r=>r.book===key&&!complete(r)).length}</b>}</span>};
  });
  const isLocal=ctx.localPreview;
  const navigation=ctx.viewLog&&!ctx.previewName?[...items,{key:'log',icon:<HistoryOutlined/>,label:<span>系统日志</span>}]:items;
  const name=ctx.previewName||ctx.displayName||ctx.uid;
  const roles=[...new Set([...(ctx.manager?['项目管理部']:ctx.spaceAdmin?['门户超级管理员']:[]),...(ctx.roleNames||[])])];
  const roleLabel=roles.join('、')||'个人授权';
  return <ConfigProvider theme={{token:{colorPrimary:'#167754',colorText:'#193b40',colorBorder:'#cddce2',borderRadius:6,controlHeight:34,fontSize:13},components:{
    Table:{headerBg:'#b9e0ce',headerColor:'#173e38',cellPaddingBlockSM:12,cellPaddingInlineSM:11,rowHoverBg:'#eaf6ef'},
    Menu:{itemHeight:42,itemMarginBlock:4,itemMarginInline:0,itemBorderRadius:6},
  }}}>
    <Layout className="center-app">
      <Layout.Sider width={216} breakpoint="lg" collapsedWidth={0} className="cc-sidebar">
        <div className="cc-logo"><ApartmentOutlined/><div>项目统筹中心<small>PROJECT COORDINATION CENTER</small></div></div>
        <div className="cc-caption">工作空间 / WORKSPACE</div>
        <Menu mode="inline" items={navigation} selectedKeys={[page]} onClick={({key}) => {location.hash=key; window.scrollTo(0,0);}}/>
        <div className="cc-side-end"><Badge color="#63e6b3"/> {isLocal?'本地预览 · 单机保存':'项目管理统筹中心'}{isLocal&&<small> 快照 {ctx.asOf}</small>}
          {ctx.manager&&<a className="cc-admin-link" aria-current={page==='permissions'?'page':undefined} href="#permissions"><SettingOutlined/> 权限配置中心</a>}</div>
      </Layout.Sider>
      <Layout className="cc-main">
        <div className="cc-bar"><span>工作空间　›　{page==='permissions'?'权限配置中心':page==='log'?'系统日志':labels[page]}</span>
          <Button className="cc-return" type="primary" icon={<ArrowLeftOutlined/>} href="/portal?choose=1">返回门户</Button>
          <AutoComplete value={query} onSearch={setQuery} onChange={setQuery} popupMatchSelectWidth={365} options={query.trim()?records.filter(r=>r.name.toLowerCase().includes(query.toLowerCase())).slice(0,25).map(r=>({value:url(r),label:labels[r.book as Page]+' · '+r.name.slice(0,30)})):[]}
            onSelect={value=>{location.hash=value;setQuery('');}}><Input placeholder="搜索项目或事项" prefix={<SearchOutlined/>} allowClear/></AutoComplete>
          <Badge count={alerts.length} size="small"><Button type="text" icon={<BellOutlined/>} aria-label="查看预警" onClick={()=>setWarnings(true)}/></Badge>
          <Tooltip title={name+' · '+roleLabel}>
            <div className="cc-identity"><Avatar>{Array.from(name)[0]}</Avatar>
              <div><span>{name}</span><small>{roleLabel}</small></div>
            </div>
          </Tooltip>
        </div>
        <Layout.Content>{error&&<Tag color="error">搜索与提醒数据未加载，请刷新重试</Tag>}{children}</Layout.Content>
      </Layout>
    </Layout>
    <Drawer title="事项预警" open={warnings} onClose={()=>setWarnings(false)}>
      {!alerts.length&&<Empty description="暂无临期或超期事项"/>}
      {alerts.map(r=><p key={url(r)}><Tag color={r.risk==='严重'?'red':'gold'}>{r.risk}风险</Tag>{r.due}<br/><a href={url(r)} onClick={()=>setWarnings(false)}>{r.name}</a></p>)}
    </Drawer>
  </ConfigProvider>;
}
const notes:Record<string,string>={
  overview:'查看年度目标达成情况、近期关键节点及待跟进事项。',progress:'按科室、项目类型和年度目标查看研发进度。',
  daily:'集中跟进日常指令与协调事项，保留每一次进展。',construction:'汇总工程建设进度，跟进瓶颈和滞后事项。',
  zeyu:'查看泽宇工程建设及土建验收进度。',meetings:'跟进会议决议、责任分工和完成情况。',
};
export function Heading({title,book,asOf,setAsOf,children}:{title:string;book:string;asOf:string;setAsOf:(day:string)=>void;children?:ReactNode}){
  return <div className="cc-heading"><div><small>PROJECT COORDINATION / 项目统筹中心</small><Typography.Title level={2}>{title}</Typography.Title>
    {notes[book]&&<p>{notes[book]}</p>}</div><Space wrap>
    {notes[book]&&<DatePicker allowClear={false} aria-label="统计日期" format="YYYY/MM/DD" value={dayjs(asOf)} onChange={v=>v&&setAsOf(v.format('YYYY-MM-DD'))}/>}
    {children}
  </Space></div>;
}

export function exportRows(name:string,rows:Row[],fields:Record<string,string>){
  const cell=(value:unknown)=>{
    const raw=String(value??'');
    return '"'+(/^[=+@\-\t\r]/.test(raw)?"'":'')+raw.replaceAll('"','""')+'"';
  };
  const data=[Object.values(fields).join(','),...rows.map(r=>Object.keys(fields).map(k=>cell(r[k])).join(','))].join('\r\n');
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob(['\ufeff',data],{type:'text/csv;charset=utf-8'}));a.download=name+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),500);
}
