import { useState } from 'react';
import { Drawer, Typography, Button, Empty, Input, Progress, Select, Table } from 'antd';
import { DownloadOutlined, FileTextOutlined, ReloadOutlined } from '@ant-design/icons';
import { complete, exportRows, Facts, Heading, late, Panel, percent, scrollToList, validDay, type Row } from './Workspace';

const category=(g:Row)=>g.goal==='获得批件'?'获得批件':g.goal.includes('工艺验证')?'工艺验证':/递交|发补/.test(g.goal)?'申报与发补':'其他目标';
const groups=['获得批件','其他目标','申报与发补','工艺验证'];
const show=(rows:Row[],key:string)=>Array.from(new Set(rows.map(r=>r[key]).filter(Boolean))).map(value=>({value,label:value}));
const notLate=(g:Row)=>complete(g)&&g.ontime==='按期';
function GoalChart({goals,choose}:{goals:Row[];choose:(title:string)=>void}){
  const items=groups.map(name=>{const list=goals.filter(g=>category(g)===name);return {name,n:list.length,fin:list.filter(complete).length};});
  const max=Math.max(...items.map(r=>r.n),1);
  return <Panel title="年度目标达成" extra="实际完成 / 计划数量"><div className="cc-bars">
    {items.map(r=><button key={r.name} onClick={()=>choose(r.name)}>
      <div>{[r.n,r.fin].map((n,i)=><i key={i} style={{height:Math.max(1,132*n/max)}}><span>{n}</span></i>)}</div>{r.name}
    </button>)}
  </div><div className="cc-legend"><i/>计划数量　 <i/>实际完成</div></Panel>;
}
function Donut({projects,choose}:{projects:Row[];choose:(type:string)=>void}){
  const colors=['#187c58','#5bc494','#e9a341','#307ca5'];
  let offset=0;
  const series=Array.from(new Set(projects.map(r=>r.big||'其他'))).map((key,i)=>{
    const n=projects.filter(r=>(r.big||'其他')===key).length;
    const from=offset;offset+=n/projects.length*100;
    return {key,n,color:colors[i%4],from,to:offset};
  });
  return <Panel title="研发项目类型构成" extra="按项目代码统计"><div className="cc-donut">
    <div style={{background:series.length?'conic-gradient('+series.map(s=>s.color+' '+s.from+'% '+s.to+'%').join(',')+')':'#eee'}}>
      <div><b>{projects.length}</b>管理中项目</div>
    </div><section>{series.map(r=><button key={r.key} onClick={()=>choose(r.key)}><i style={{background:r.color}}/>{r.key}<strong>{r.n}</strong></button>)}</section>
  </div><div className="cc-legend">点击分类查看对应项目清单</div></Panel>;
}

type Props={rows:Row[];scope:Row[];progress:boolean;asOf:string;setAsOf:(s:string)=>void;open:(code:string)=>void;
  setCodes:(codes:string[],label:string)=>void;refresh:()=>void};
export function ProjectViews({rows,scope,progress,asOf,setAsOf,open,setCodes,refresh}:Props){
  const [detail,setDetail]=useState<{title:string;items:Row[]}>();
  const [sort,setSort]=useState('priority');
  const [report,setReport]=useState(false);
  const [owner,setOwner]=useState(''),[dept,setDept]=useState(''),[big,setBig]=useState(''),[sub,setSub]=useState(''),[goal,setGoal]=useState('');
  const summaryFilter=(key:'goal'|'big',selected:string)=>({
    filters:show(key==='goal'?rows.flatMap(r=>r.goals||[]):rows,key).map(({value})=>({text:value,value})),
    filteredValue:selected?[selected]:null,filterMultiple:false,filterSearch:true,
  });
  const [unfinished,setUnfinished]=useState(false),[q,setQ]=useState('');
  const filtered=rows.filter(r=>(!progress||((!dept||dept===r.dept)&&(!big||r.big===big)&&(!sub||r.sub===sub)&&String(r.owner||'').includes(owner)
    &&[r.name,r.code,r.owner].join(' ').toLowerCase().includes(q.toLowerCase()))));
  const goals:Row[]=filtered.flatMap(r=>(r.goals||[]).filter((g:Row)=>g.status!=='已取消'&&(!progress||((!goal||goal===g.goal)&&(!unfinished||!complete(g)))))
    .map((g:Row)=>({...g,code:r.code,name:r.name,big:r.big,prio:r.prio,owner:r.owner,due:g.planLast})));
  const completed=goals.filter(complete),delayed=goals.filter(g=>late(g,asOf)),timely=goals.filter(notLate);
  const focus=(list:Row[],label:string)=>{
    if(progress){
      setDetail({title:label,items:[...list].sort((a,b)=>sort==='priority'?
        String(a.prio||'末').localeCompare(String(b.prio||'末'),'zh',{numeric:true}):String(a.due||'9999').localeCompare(String(b.due||'9999')))});
      return;
    }
    setCodes([...new Set(list.map(r=>r.code))],label);scrollToList();};
  const meetings=scope.filter(r=>r.book==='meetings'&&!complete(r)),daily=scope.filter(r=>r.book==='daily'&&!complete(r));
  const upcoming=goals.filter(g=>!complete(g)&&validDay(g.due)&&g.due>=asOf).sort((a,b)=>a.due.localeCompare(b.due));
  const groupRows=Array.from(new Set(goals.map(g=>[g.goal,g.big].join('|')))).map(key=>{
    const items=goals.filter(g=>[g.goal,g.big].join('|')===key);
    const fin=items.filter(complete).length, on=items.filter(notLate).length;
    return {key,items,goal:items[0].goal,big:items[0].big,n:items.length,fin,on,lag:items.filter(g=>g.ontime==='逾期'&&complete(g)).length};
  });
  const build=scope.filter(r=>['construction','zeyu'].includes(r.book));
  const summary=['项目进度简报　'+asOf,'统计范围为当前筛选的 '+(progress&&(goal||unfinished)?new Set(goals.map(g=>g.code)).size:filtered.length)+' 个研发项目，事项和工程按当前账号可见范围汇总。',
    '一、目标执行','年度目标 '+goals.length+' 项，已完成 '+completed.length+' 项，完成率 '+percent(completed.length,goals.length)+'。其中按期完成 '+timely.length+' 项，逾期完成 '+completed.filter(g=>g.ontime==='逾期').length+' 项，延期未完成 '+delayed.length+' 项。',
    '二、事项跟进','待办会议事项 '+meetings.length+' 项，日常事项 '+daily.length+' 项，合计逾期未关闭 '+[...meetings,...daily].filter(r=>late(r,asOf)).length+' 项。',
    '三、工程进度','可见工程节点 '+build.length+' 项，完成 '+build.filter(complete).length+' 项，未完成且有瓶颈 '+build.filter(r=>r.bottleneck&&!complete(r)).length+' 项。',
    '四、延期目标与协调事项',...delayed.map(g=>[g.code,g.goal,'计划 '+g.due,'延期 '+Math.round((Date.parse(asOf)-Date.parse(g.due))/86400000)+' 天',g.owner||'负责人待补'].join(' · ')),
    '五、数据完整性',filtered.filter(r=>!r.prio).length+' 个项目待补优先级，'+goals.filter(g=>!validDay(g.due)).length+' 项目标缺少完整计划日期。',
    '六、近期计划',...upcoming.slice(0,10).map(g=>[g.code,g.name,g.goal,g.owner,g.due].join(' · '))
  ].join('\n\n');
  const saveReport=()=>{
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob(['\ufeff',summary],{type:'text/plain;charset=utf-8'}));
    a.download='项目进度简报-'+asOf+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),500);
  };
  const download=()=>exportRows('年度目标',goals,{code:'项目编号',name:'项目名称',owner:'负责人',goal:'年度目标',due:'计划完成',fin:'实际完成',status:'状态',ontime:'按期情况'});
  return <>
    <Heading title={progress?'项目进度':'项目总览'} book={progress?'progress':'overview'} asOf={asOf} setAsOf={setAsOf}>
      <Button icon={<DownloadOutlined/>} onClick={download}>导出目标</Button>
      <Button icon={<FileTextOutlined/>} type="primary" onClick={()=>setReport(true)}>进度简报</Button>
    </Heading>
    <Drawer title="项目进度简报" size={730} open={report} onClose={()=>setReport(false)} footer={<Button type="primary" icon={<DownloadOutlined/>} onClick={saveReport}>下载简报</Button>}>
      <Typography.Paragraph copyable style={{whiteSpace:'pre-wrap',lineHeight:2}}>{summary}</Typography.Paragraph>
    </Drawer>
    <Drawer size={920} title={detail?.title+' · '+detail?.items.length+' 项'} open={!!detail} onClose={()=>setDetail(undefined)}>
      <Table<Row> size="small" scroll={{x:810}} rowKey={(_,i)=>String(i)} dataSource={detail?.items} columns={[
        {title:'项目编号',render:(_,r)=><a onClick={()=>{setDetail(undefined);open(r.code);}}>{r.code}</a>},
        {title:'项目名称',dataIndex:'name'},{title:'年度目标',dataIndex:'goal'},{title:'优先级',dataIndex:'prio'},
        {title:'责任人',dataIndex:'owner'},{title:'计划完成',dataIndex:'due'},{title:'实际完成',dataIndex:'fin'},{title:'状态',dataIndex:'status'}]}/>
    </Drawer>
    {progress&&<div className="cc-panel center-tools">
      <Select style={{width:180}} value={sort} onChange={setSort} options={[{value:'priority',label:'年度目标 → 优先顺序'},{value:'due',label:'年度目标 → 计划日期'}]}/>
      <Input value={q} onChange={e=>setQ(e.target.value)} allowClear style={{width:260}} placeholder="搜索项目编号、名称或责任人…"/>
      <Input value={owner} onChange={e=>setOwner(e.target.value)} style={{width:158}} placeholder="责任人姓名关键词"/>
      {([['全部科室',dept,setDept,show(rows,'dept')],['全部大类',big,setBig,show(rows,'big')],['全部子类',sub,setSub,show(rows,'sub')],['全部年度目标',goal,setGoal,show(rows.flatMap(r=>r.goals||[]),'goal')]] as const).map(([label,value,update,options])=>
        <Select key={label} style={{minWidth:126}} value={value} onChange={update} options={[{value:'',label},...options]} popupMatchSelectWidth={200}/>)}
      <Button icon={<ReloadOutlined/>} onClick={()=>{setOwner('');setDept('');setBig('');setSub('');setGoal('');setQ('');setUnfinished(false);refresh();}}>重置</Button>
      <Button type={unfinished?'primary':'default'} onClick={()=>setUnfinished(!unfinished)}>仅看未完成</Button>
      <small>已匹配 {goals.length} 项 · 未完成 {goals.length-completed.length} 项</small>
    </div>}
    <Facts items={progress?[
      ['年度计划目标',goals.length,'当前筛选范围',()=>focus(goals,'年度计划目标'),0],
      ['已完成',completed.length,'点击查看已完成目标',()=>focus(completed,'已完成'),1],
      ['按期完成',timely.length,'点击查看按期完成目标',()=>focus(timely,'按期完成'),1],
      ['延期未完成',delayed.length,'点击查看延期未完成目标',()=>focus(delayed,'延期未完成'),2]
    ]:[
      ['纳入管理的研发项目',<>{rows.length}<em> 个</em></>,goals.length+' 项年度目标 · 按项目代码去重',()=>focus(rows,'全部项目'),0],
      ['年度目标已完成',<>{completed.length}<em> / {goals.length}</em></>,'完成率 '+percent(completed.length,goals.length),()=>focus(completed,'已完成'),1],
      ['当前延期目标',<>{delayed.length}<em> 项</em></>, '另有 '+completed.filter(g=>g.ontime==='逾期').length+' 项延期完成',()=>focus(delayed,'延期未完成'),2],
      ['待跟进协同事项',<>{meetings.length+daily.length}<em> 条</em></>, '会议 '+meetings.length+' · 日常 '+daily.length,()=>location.hash=meetings.length?'meetings/tasks':'daily',3],
    ]}/>
    {progress?<Panel title="年度目标达成汇总" extra="点击目标查看项目，再点项目查看完整详情">
      <Table<Row> rowKey="key" dataSource={groupRows} size="small" pagination={false} scroll={{x:980}}
        onChange={(_,filters)=>{setGoal(String(filters.goal?.[0]??''));setBig(String(filters.big?.[0]??''));}}
        onRow={r=>({onClick:()=>focus(r.items,r.goal+' · '+r.big),style:{cursor:'pointer'}})} columns={[
          {title:'年度目标',dataIndex:'goal',...summaryFilter('goal',goal),render:v=><a>{v}</a>},{title:'大类',dataIndex:'big',...summaryFilter('big',big)},{title:'计划',dataIndex:'n'},
          {title:'实际完成',dataIndex:'fin'},{title:'其中按期',dataIndex:'on'},{title:'其中延期完成',dataIndex:'lag'},
          {title:'未完成',render:(_,r)=>r.n-r.fin},{title:'完成率',width:135,render:(_,r)=><Progress size="small" percent={Math.round(r.fin*100/r.n)}/>},
          {title:'按期率',render:(_,r)=>percent(r.on,r.fin)},{title:'KPI 分组',render:(_,r)=>category(r)},
        ]}/>
    </Panel>:<>
      <div className="cc-charts">
        <GoalChart goals={goals} choose={key=>focus(goals.filter(g=>category(g)===key),key)}/>
        <Donut projects={rows} choose={key=>focus(rows.filter(r=>(r.big||'其他')===key),key)}/>
      </div>
      <div className="cc-charts">
        <Panel title="近期关键节点" extra={<a href="#progress">查看全部 →</a>}>
          {!upcoming.length&&<Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无明确日期的后续目标"/>}
          {upcoming.slice(0,5).map((g,i)=><button className="cc-line" key={i} onClick={()=>open(g.code)}><b>0{i+1}</b><div>{g.code} · {g.goal}<small>{g.name} · {String(g.owner||'')}</small></div><span>{g.due}</span></button>)}
        </Panel>
        <Panel title="需要关注" extra="数据与进度">
          <button className="cc-line" onClick={()=>focus(delayed,'延期未完成')}><div>延期未完成目标</div><span>{delayed.length} 项</span></button>
          <button className="cc-line" onClick={()=>focus(goals.filter(g=>!validDay(g.due)&&!complete(g)),'待补日期')}><div>待补充计划日期</div><span>{goals.filter(g=>!validDay(g.due)&&!complete(g)).length} 项</span></button>
          <button className="cc-line" onClick={()=>focus(rows.filter(r=>r.meetings&&r.engineering),'同时有会议和工程')}><div>同时关联会议与工程</div><span>{rows.filter(r=>r.meetings&&r.engineering).length} 个项目</span></button>
          <button className="cc-line" onClick={()=>focus(rows.filter(r=>r.engineering),'已关联工程')}><div>已关联工程进度</div><span>{rows.filter(r=>r.engineering).length} 个项目</span></button>
        </Panel>
      </div>
    </>}
  </>;
}
