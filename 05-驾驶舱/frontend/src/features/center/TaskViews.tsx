import { Button, Input, Popconfirm, Progress, Select, Table, Tag } from 'antd';
import { CalendarOutlined, ContainerOutlined, DownloadOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { inlinePosition } from './inlinePosition';
import { FeedbackEditor, FeedbackText, useFeedback } from './MeetingFeedback';
import { Facts, Heading, Panel, complete, exportRows, late, percent, scrollToList, validDay, type Row } from './Workspace';
export const meetingType=(r:Row)=>/研发月例会/.test(r.source)?'研发月例会':/生产月例会/.test(r.source)?'生产月例会':'项目专项会议';
export const sourceType=(r:Row)=>/邮件/.test(r.source)?'邮件':/群/.test(r.source)?'群消息':/沟通|口头|电话/.test(r.source)?'单独沟通':'其他来源';
export function Analysis({groups,asOf,refresh}:{groups:{name:string;items:Row[]}[];asOf:string;refresh:()=>void}){
  const data=groups.map(({name,items})=>{
    const n=items.length,finished=items.filter(complete).length;
    const pending=items.filter(r=>!complete(r)),due=pending.filter(r=>validDay(r.due)),lag=due.filter(r=>late(r,asOf)).length;
    return {name,n,finished,lag,due:due.length,missing:pending.length-due.length,blocked:pending.filter(r=>r.bottleneck).length};
  });
  const lateN=data.reduce((n,r)=>n+r.lag,0),missing=data.reduce((n,r)=>n+r.missing,0);
  return <Panel title="进度分析" extra={<Button size="small" icon={<ReloadOutlined/>} onClick={refresh}>重新分析</Button>}>
    <div className="cc-analysis"><Table<Row> rowKey="name" dataSource={data} pagination={false} size="small" scroll={{x:700}} columns={[
      {title:'分析范围',dataIndex:'name'},{title:'总数',dataIndex:'n'},
      {title:'完成率',render:(_,r)=>percent(r.finished,r.n)+' （'+r.finished+'/'+r.n+'）'},
      {title:'当前滞后率',render:(_,r)=><span style={{color:r.lag?'#af3439':''}}>{percent(r.lag,r.due)} （{r.lag}/{r.due}）</span>},
      {title:'有瓶颈',dataIndex:'blocked'},{title:'未完成待补日期',dataIndex:'missing'}
    ]}/>
    <p><b>跟进重点</b>　截至 {asOf}，有 {lateN} 项超过计划日期仍未完成，另有 {missing} 项需要确认完成日期。</p></div>
  </Panel>;
}

export function MeetingHome({rows,minutes,asOf,manage,refresh,go}:{rows:Row[];minutes:number;asOf:string;manage:boolean;refresh:()=>void;go:(minutes:boolean)=>void}){
  return <>
    <div className="cc-choice">
      {manage&&<section><ContainerOutlined/><h2>会议纪要整理</h2><p>录入会议内容或导入 Word 纪要，复核草稿并选择需要跟进的事项。</p>
        <p><b>{minutes}</b> 已保存纪要</p><Button type="primary" onClick={()=>go(true)}>进入纪要整理　›</Button></section>}
      <section><CalendarOutlined/><h2>会议事项跟进</h2><p>查看研发月例会、生产月例会及项目专项会议，跟进责任人反馈和完成情况。</p>
        <p><b>{rows.length}</b> 会议事项　 <b>{rows.filter(r=>!complete(r)).length}</b> 未完成　 <b>{rows.filter(r=>late(r,asOf)).length}</b> 已延期</p>
        <Button type="primary" onClick={()=>go(false)}>进入事项跟进　›</Button></section>
    </div>
    <Analysis groups={['研发月例会','生产月例会','项目专项会议'].map(name=>({name,items:rows.filter(r=>meetingType(r)===name)}))} refresh={refresh} asOf={asOf}/>
  </>;
}
type InlineProps={
  busy:boolean; canFeedback:(row:Row)=>boolean;
  saveFeedback:(row:Row,patch:Row,done:()=>void)=>Promise<void>;
};
type Person = { id:string; name:string; departments?:string[] };
type SaveRow = (row:Row, patch:Row, done:()=>void)=>Promise<void>;
type EditorCtx = { value:any; setValue:(value:any)=>void; commit:()=>void; cancel:()=>void };
function Inline({value,display,hint,disabled,onClick,busy,onSave,editor,width=180}:{
  value:any; display:React.ReactNode; hint:string; disabled:boolean; onClick?:()=>void; busy:boolean; width?:number;
  onSave:(next:any,done:()=>void)=>void; editor:(ctx:EditorCtx)=>React.ReactNode;
}){
  const [editing,setEditing]=useState(false),[draft,setDraft]=useState<any>(value),timer=useRef<number|undefined>(undefined);
  const [pos,setPos]=useState<{left:number;top:number;width:number}>();
  const cell=useRef<HTMLDivElement|null>(null),panel=useRef<HTMLDivElement|null>(null);
  const click=()=>{ if(!onClick)return; if(disabled){onClick();return;} clearTimeout(timer.current); timer.current=window.setTimeout(onClick,220); };
  const dbl=()=>{ clearTimeout(timer.current); if(disabled)return;
    const rect=cell.current?.getBoundingClientRect(); if(!rect)return;
    setDraft(value);
    setPos(inlinePosition(rect,width,0,window.innerWidth,window.innerHeight));
    setEditing(true);
  };
  useLayoutEffect(()=>{
    if(!editing){ setPos(undefined); return; }
    const place=()=>{
      const rect=cell.current?.getBoundingClientRect();
      if(!rect)return;
      if(rect.bottom<0||rect.top>window.innerHeight||rect.right<0||rect.left>window.innerWidth){setEditing(false);return;}
      const next=inlinePosition(rect,width,panel.current?.offsetHeight??96,window.innerWidth,window.innerHeight);
      setPos(old=>old&&old.left===next.left&&old.top===next.top&&old.width===next.width?old:next);
    };
    place();
    window.addEventListener('resize',place);
    window.addEventListener('scroll',place,true);
    return ()=>{window.removeEventListener('resize',place);window.removeEventListener('scroll',place,true);};
  },[editing,width]);
  if(!editing)return <div ref={cell} className={'cc-inline-cell'+(disabled?'':' editable')} title={disabled?undefined:'双击编辑'+hint} onClick={click} onDoubleClick={dbl}>{display}</div>;
  const commit=()=>{ if(JSON.stringify(draft)===JSON.stringify(value)){setEditing(false);return;} onSave(draft,()=>setEditing(false)); };
  const ctx:EditorCtx={value:draft,setValue:setDraft,commit,cancel:()=>setEditing(false)};
  return <>
    <div ref={cell} className="cc-inline-cell editing">{display}</div>
    {pos&&createPortal(<div ref={panel} className="cc-inline-editor" style={{left:pos.left,top:pos.top,width:pos.width}}>
      {editor(ctx)}<span className="cc-inline-actions">
        <Button size="small" type="primary" loading={busy} onClick={commit}>保存</Button>
        <Button size="small" disabled={busy} onClick={ctx.cancel}>取消</Button></span></div>,document.body)}
  </>;
}
const textEditor=(multiline=false,placeholder?:string)=>(ctx:EditorCtx)=>multiline
  ?<Input.TextArea autoFocus size="small" autoSize={{minRows:2,maxRows:8}} value={ctx.value} onChange={e=>ctx.setValue(e.target.value)}
    onKeyDown={e=>{if(e.key==='Escape')ctx.cancel();if(e.key==='Enter'&&(e.ctrlKey||e.metaKey))ctx.commit();}}/>
  :<Input autoFocus size="small" placeholder={placeholder} value={ctx.value} onChange={e=>ctx.setValue(e.target.value)}
    onKeyDown={e=>{if(e.key==='Escape')ctx.cancel();if(e.key==='Enter')ctx.commit();}}/>;
const selectEditor=(options:{value:string;label:string}[])=>(ctx:EditorCtx)=>
  <Select size="small" autoFocus defaultOpen style={{width:'100%'}} value={ctx.value} options={options} onChange={value=>ctx.setValue(value??'')}/>;
function TaskFeedbackCell({row,busy,canFeedback,saveFeedback}:InlineProps&{row:Row}){
  const {editing,edit,editor,patch}=useFeedback(row);
  const text=<FeedbackText text={row.feedback||'暂无反馈'} marks={row.feedbackStyles}/>;
  if(!canFeedback(row))return <div className="cc-current-feedback">{text}</div>;
  if(editing)return <FeedbackEditor {...editor} busy={busy} save={()=>void saveFeedback(row,patch,editor.cancel)}/>;
  return <button type="button" className="cc-current-feedback" title="双击编辑最新反馈" disabled={busy}
    onDoubleClick={edit} onKeyDown={e=>{if(e.key==='Enter')edit();}}>{text}</button>;
}

// 日常底单把状态和进展说明都放在“完成情况”。仅在展示时拆开，保留原始数据和手工反馈。
export function dailyItem(row:Row):Row{
  const original=row.original||{};
  const note=original.完成情况;
  const isNote=note&&!complete({status:note})&&!['待反馈','未完成','未启动','进行中','受阻','暂停','开放','持续进行'].includes(note);
  const date=String(row.source||'').match(/(?:^|\D)(20\d{2})[./年-](\d{1,2})[./月-](\d{1,2})(?!\d)/);
  const sourceDate=date&&[date[1],date[2].padStart(2,'0'),date[3].padStart(2,'0')].join('-');
  const edited=row.history?.some((h:Row)=>h.old?.feedback||h.new?.feedback);
  return {...row,sourceDate:sourceDate&&validDay(sourceDate)?sourceDate:'',
    status:isNote&&row.status===note?'':row.status,
    feedback:isNote&&!edited&&!row.feedback?note:row.feedback};
}

export function Tasks({daily,rows,asOf,setAsOf,open,actions,remove,canEdit,saveRow,people,...inline}:{
  busy:boolean; daily:boolean; rows:Row[]; asOf:string; setAsOf:(s:string)=>void;
  open:(r:Row)=>void; actions:React.ReactNode; remove?:(r:Row)=>Promise<void>;
  canEdit:(row:Row,field:string)=>boolean; saveRow:SaveRow; people:Person[];
}){
  const [query,setQuery]=useState(''),[owner,setOwner]=useState(''),[source,setSource]=useState(''),[state,setState]=useState('');
  const sourceOf=daily?sourceType:meetingType;
  const sources=daily?['邮件','群消息','单独沟通','其他来源']:['研发月例会','生产月例会','项目专项会议'];
  const [, ,kind,encoded]=location.hash.split('/');
  const id=decodeURIComponent(encoded||'');
  const matches=rows.filter(r=>(!id||(kind==='project'?r.codes?.includes(id):r.minutesId===id||r.id.startsWith(id+'-')))&&(!source||sourceOf(r)===source)&&String(r.names||'').includes(owner)&&[r.title,r.codes,r.names,r.source,r.feedback,r.category,daily?r.sourceDate:r.meetingDate].join(' ').toLowerCase().includes(query.toLowerCase()));
  const subset=(r:Row,k:string)=>!k||({open:!complete(r),late:late(r,asOf),assessed:r.assessment==='是',done:complete(r),star:r.star,risk:r.risk,review:r.review==='待复核'})[k];
  const [conditions,setConditions]=useState<Record<string,{op:string;value:string}>>({});
  const [current,setCurrent]=useState(1);
  useEffect(()=>setCurrent(1),[query,owner,source,state,conditions]);
  const [column,setColumn]=useState('title'),[operator,setOperator]=useState('包含关键词'),[keyword,setKeyword]=useState('');
  const fields:Record<string,string>={source:'来源',priority:'级别',title:'事项',category:'类别',...(daily?{sourceDate:'来源日期'}:{meetingDate:'会议日期'}),department:'责任部门',names:'责任人',due:'预计完成',status:'状态',progress:'进度',feedback:'最新反馈',assessment:'绩效考核'};
  const filterBy=(key:string)=>({filterSearch:true,filters:Array.from(new Set(matches.map(r=>String(r[key]||'未填写')))).map(value=>({text:value,value})),onFilter:(value:React.Key|boolean,r:Row)=>String(r[key]||'未填写')===value});
  const filtered=matches.filter(r=>subset(r,state)&&Object.entries(conditions).every(([key,{op,value}])=>{
    const v=String(r[key]??'').trim();
    return op==='为空'?!v:op==='非空'?!!v:op==='等于'?v===value:v.includes(value);
  }));
  const name=daily?'日常事项':'会议事项';
  const pick=(key:string)=>{setState(key);scrollToList();};
  const reset=()=>{setQuery('');setOwner('');setSource('');setState('');setConditions({});setKeyword('');};
  const count=(key:string)=>matches.filter(r=>subset(r,key)).length;
  return <>
    <Heading book={daily?'daily':'meetings'} title={name+'跟进'} asOf={asOf} setAsOf={setAsOf}>
      {actions}<Button icon={<DownloadOutlined/>} onClick={()=>exportRows(name,filtered,{source:'来源',priority:'重要级别',title:'事项',department:'责任部门',names:'责任人',due:'预计完成',status:'状态',progress:'进度',feedback:'最新反馈',codes:daily?'项目编号':'研发项目编号'})}>导出事项</Button>
    </Heading>
    {id&&<div className="cc-panel center-tools"><strong>{kind==='project'?id+' · 项目事项':'本场会议事项'}　{matches.length} 条</strong><Button href="#meetings/minutes">返回会议纪要</Button><Button href="#meetings/tasks">查看全部事项</Button></div>}
    <Facts items={[[name+'总数',matches.length,'当前筛选范围',()=>pick(''),0],['未完成事项',count('open'),'点击切换未完成筛选',()=>pick('open'),4],
      ['已延期',count('late'),'按计划日期计算',()=>pick('late'),2],['纳入绩效考核',count('assessed'),'沿用原表标记',()=>pick('assessed'),1]]}/>
    <section id="cc-list" className="cc-panel">
      <div className="cc-source">{['',...sources].map(s=><Button key={s} type={source===s?'primary':'default'} onClick={()=>setSource(s)}>{s||'全部事项'}　{rows.filter(r=>!s||sourceOf(r)===s).length}</Button>)}
        <Button danger onClick={()=>pick('risk')}>临期预警　{count('risk')}</Button></div>
      <div className="center-tools"><Input placeholder="搜索事项内容、编号或反馈…" allowClear style={{width:300}} value={query} onChange={e=>setQuery(e.target.value)}/>
        <Input aria-label="按责任人筛选" placeholder="我是谁" allowClear style={{width:170}} value={owner} onChange={e=>setOwner(e.target.value)}/>
        <Select value={state} style={{width:140}} onChange={setState} options={Object.entries({'':'全部状态',open:'未完成',late:'已延期',done:'已完成',assessed:'纳入考核',risk:'临期预警',star:'标星重点',review:'待复核'}).map(([value,label])=>({value,label}))}/>
        <Button icon={<ReloadOutlined/>} onClick={reset}>重置</Button><small>匹配 {filtered.length} 条</small></div>
      <details className="cc-multifilter"><summary>多列筛选 · {Object.keys(conditions).length} 项</summary><div className="center-tools">
        <Select value={column} style={{width:140}} options={Object.entries(fields).map(([value,label])=>({value,label}))} onChange={setColumn}/>
        <Select value={operator} style={{width:130}} options={['包含关键词','等于','为空','非空'].map(value=>({value}))} onChange={setOperator}/>
        {['包含关键词','等于'].includes(operator)&&<Input style={{width:185}} placeholder="输入筛选值" value={keyword} onChange={e=>setKeyword(e.target.value)}/>}
        <Button onClick={()=>setConditions({...conditions,[column]:{op:operator,value:['为空','非空'].includes(operator)?'':keyword.trim()}})}>应用筛选</Button>
        <Button onClick={()=>setConditions({})}>清除筛选</Button>
      </div></details>
      {Object.entries(conditions).map(([key,v])=><Tag key={key} closable onClose={()=>{const next={...conditions};delete next[key];setConditions(next);}}>{fields[key]} {v.op} {v.value}</Tag>)}
      <Table<Row> size="small" rowKey="id" className="cc-task-list"
        scroll={{x:984,y:'min(54vh, 520px)'}} dataSource={filtered}
        pagination={{current,onChange:setCurrent,pageSize:5,showSizeChanger:false,showQuickJumper:true,showTotal:n=>'共 '+n+' 条'}} columns={[
        {title:'来源',width:95,render:(_,r)=>{
          const date=daily?r.sourceDate:String(r.meetingDate||'日期未填').replace(/^(\d{4})-0?(\d{1,2})$/,'$1 / $2');
          const content=<><Tag color="blue" title={daily?r.source:undefined}>{!daily&&r.source?.startsWith('其他会议')?'其他会议':sourceOf(r)}</Tag>
            {date&&<small className="cc-task-meta">{date}</small>}</>;
          return daily?<Inline value={r.source||''} hint="来源" width={220} disabled={!canEdit(r,'source')} busy={inline.busy}
            display={content} onSave={(next,done)=>saveRow(r,{source:next},done)} editor={textEditor(false,'来源')}/>:content;
        }},
        {title:'级别',width:63,render:(_,r)=><Inline value={r.priority||''} hint="级别" width={140} disabled={!canEdit(r,'priority')} busy={inline.busy}
          display={r.priority||'—'} onSave={(next,done)=>saveRow(r,{priority:next},done)}
          editor={selectEditor(['','1','2','3'].map(value=>({value,label:value||'未标记'})))}/>,sorter:(a,b)=>+a.priority-+b.priority},
        {title:'事项',width:'18%',render:(_,r)=><>
          <Inline value={r.title||''} hint="事项" width={340} disabled={!canEdit(r,'title')} busy={inline.busy} onClick={()=>open(r)}
            display={<a className="cc-task-title">{r.star?'★ ':''}{r.title}</a>} onSave={(next,done)=>saveRow(r,{title:next},done)} editor={textEditor(true)}/>
          <Inline value={r.category||''} hint="事项分类" width={200} disabled={!canEdit(r,'category')} busy={inline.busy}
            display={<small className="cc-task-meta">{r.original?.序号&&'#'+r.original.序号+' · '}{r.category||'未分类'}</small>}
            onSave={(next,done)=>saveRow(r,{category:next},done)} editor={textEditor(false,'分类 / 主题')}/>
        </>},
        {title:'责任部门',width:86,render:(_,r)=><Inline value={r.department||''} hint="责任部门" width={200} disabled={!canEdit(r,'department')} busy={inline.busy}
          display={r.department||'—'} onSave={(next,done)=>saveRow(r,{department:next},done)} editor={textEditor(false,'责任部门')}/>,...filterBy('department')},
        {title:'责任人',width:76,render:(_,r)=>daily
          ?<Inline value={r.names||''} hint="责任人" width={180} disabled={!canEdit(r,'names')} busy={inline.busy}
            display={r.names||'—'} onSave={(next,done)=>saveRow(r,{names:next},done)} editor={textEditor(false,'责任人')}/>
          :<Inline value={r.owners||[]} hint="责任人" width={300} disabled={!canEdit(r,'names')} busy={inline.busy} display={r.names||'—'}
            onSave={(next,done)=>saveRow(r,{owners:next,names:next.map((id:string)=>people.find(p=>p.id===id)?.name||id).join('、')},done)}
            editor={ctx=><Select mode="multiple" size="small" autoFocus defaultOpen showSearch optionFilterProp="label" style={{width:'100%'}}
              value={ctx.value} options={people.map(p=>({value:p.id,label:[p.name,...(p.departments||[]),p.id].join(' · ')}))} onChange={value=>ctx.setValue(value)}/>}/>,
          ...filterBy('names')},
        {title:'预计完成',width:94,render:(_,r)=><Inline value={r.due||''} hint="预计完成" width={170} disabled={!canEdit(r,'due')} busy={inline.busy}
          display={<span style={{color:late(r,asOf)?'#ba3939':''}}>{r.due||'待补充'}</span>}
          onSave={(next,done)=>saveRow(r,{due:next},done)} editor={textEditor(false,'YYYY-MM-DD')}/>,sorter:(a,b)=>String(a.due).localeCompare(String(b.due))},
        {title:'状态 / 进度',...filterBy('status'),width:103,render:(_,r)=>{
          const raw=String(r.progress??'').replace(/%$/,'');
          const numeric=raw!==''&&Number.isFinite(+raw);
          const percent=numeric?Math.min(100,Math.max(0,Math.round(+raw*(!String(r.progress).includes('%')&&+raw<=1?100:1)))):null;
          const statuses=Array.from(new Set(['待反馈','未启动','进行中','受阻','暂停','已完成','已关闭','关闭',r.status].filter(Boolean)));
          const progressPatch=(next:string)=>numeric||raw===''?(next===''||!Number.isFinite(+next)?'':String(Math.max(0,Math.min(100,+next))/100)):String(next);
          return <>
            <Inline value={r.status||''} hint="状态" width={140} disabled={!canEdit(r,'status')} busy={inline.busy}
              display={<Tag color={complete(r)?'green':'gold'}>{r.status||(daily&&r.feedback?'未标记':'待反馈')}</Tag>}
              onSave={(next,done)=>saveRow(r,{status:next},done)} editor={selectEditor(statuses.map(value=>({value,label:value})))}/>
            <Inline value={numeric||raw===''?(percent===null?'':String(percent)):String(r.progress)} hint="进度" width={150} disabled={!canEdit(r,'progress')} busy={inline.busy}
              display={r.progress?(numeric?<Progress size="small" percent={percent??0}/>:<div>{r.progress}</div>):<span className="cc-inline-empty">—</span>}
              onSave={(next,done)=>saveRow(r,{progress:progressPatch(next)},done)}
              editor={ctx=>numeric||raw===''?<Input autoFocus size="small" type="number" min={0} max={100} value={ctx.value} onChange={e=>ctx.setValue(e.target.value)}
                onKeyDown={e=>{if(e.key==='Escape')ctx.cancel();if(e.key==='Enter')ctx.commit();}}/>:<Input autoFocus size="small" value={ctx.value}
                onChange={e=>ctx.setValue(e.target.value)} onKeyDown={e=>{if(e.key==='Escape')ctx.cancel();if(e.key==='Enter')ctx.commit();}}/>}/>
          </>;
        }},
        {title:'最新反馈',render:(_,r)=><><TaskFeedbackCell key={r.version} row={r} busy={inline.busy} canFeedback={row=>canEdit(row,'feedback')} saveFeedback={saveRow}/>
          {!!r.history?.length&&<button className="cc-task-history" onClick={()=>open(r)}>更新历史（{r.history.length}）</button>}</>},
        {title:'绩效考核',width:92,render:(_,r)=><Inline value={r.assessment||''} hint="绩效考核" width={140} disabled={!canEdit(r,'assessment')} busy={inline.busy}
          display={r.assessment||'—'} onSave={(next,done)=>saveRow(r,{assessment:next},done)}
          editor={selectEditor(['','是','否'].map(value=>({value,label:value||'未标记'})))}/>,...filterBy('assessment')},
        {title:'操作',fixed:'right',width:58,align:'center',render:(_,r)=><div className="cc-task-actions">
          <Button type="link" size="small" onClick={()=>open(r)}>详情</Button>
          {remove&&<Popconfirm title={'将这条'+name+'移入回收站？'} description="移入后停止提醒，可从回收站恢复。" okText="确认删除" cancelText="取消"
            okButtonProps={{danger:true}} onConfirm={()=>remove(r)}><Button type="link" size="small" danger>删除</Button></Popconfirm>}
        </div>},
      ]}/>
    </section>
  </>;
}
