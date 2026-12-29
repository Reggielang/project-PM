import { useEffect, useState, type RefObject } from 'react';
import { App, Button, Card, Flex, Form, Input, InputNumber, Modal, Select, Statistic, Table } from 'antd';
import { request } from '../../api/client';
import { names } from '../../domain/business';
import { staffStages, type StaffFilter } from '../../domain/staff';
import { officeOrder, AnnualTable, AnnualData, exportRows, fmt, options, sum, unique } from './common';
import { type BaseItem, type StaffData, type StaffEdit, type StaffItem } from './capacity';
import { useBoard } from '../../app/BoardProvider';
import { ColumnChart } from '../../components/SvgCharts';
import { BarChart } from '../../components/BarChart';
import './workload.css';

type Props={filter:StaffFilter;locate:(dept:string,stage?:string)=>void;onDirty:(v:boolean)=>void;
  summaryRef:RefObject<HTMLDivElement|null>;detailRef:RefObject<HTMLDivElement|null>};
export function WorkloadTables(props:Props){
  return <AnnualData<StaffData> page="staff">{(data,reload)=><Workload key={data.year} {...props} data={data} reload={reload}/>}</AnnualData>;
}
function Workload({filter,locate,onDirty,summaryRef,detailRef,data,reload}:Props & {data:StaffData;reload:()=>Promise<void>}){
  const offline=import.meta.env.MODE==='offline';
  const {snapshot}=useBoard();
  const canExport=offline||snapshot?.context.bootstrap.flags.edit;
  const locked=!data.access.staff;
  const {message,modal}=App.useApp();
  const [draft,setDraft]=useState<Record<string,StaffEdit>>({});
  const [adding,setAdding]=useState(false),[busy,setBusy]=useState(false);
  const [form]=Form.useForm();
  const dirty=Object.keys(draft).length>0;
  useEffect(()=>{onDirty(dirty);return ()=>onDirty(false);},[dirty,onDirty]);
  const edits={...data.edits,...draft};
  const depts=data.offices.map(d=>({...d,...edits[d.dept]})).sort((a,b)=>officeOrder(a.dept,b.dept));
  const base=data.base.slice();
  for(const [dept,v] of Object.entries(draft))for(const [key,item] of Object.entries(v.items)){
    if(key.startsWith('extra:')&&item.code&&!base.some(b=>b.dept===dept&&b.key===key))
      base.unshift({key,dept,sourceCode:item.code,codes:[item.code],extra:true,sourceStage:'手工新增'});
  }
  const projects=(r:BaseItem)=>data.projects.filter(p=>r.codes.includes(p.code));
  const all=base.map(b=>({...b,...edits[b.dept]?.items[b.key]}));
  const removed=all.filter(r=>r.removed);
  const active=all.filter(r=>!r.removed&&(!filter.owner||projects(r).some(p=>names(p.owner).includes(filter.owner))));
  const visible=active.filter(r=>(!filter.dept||filter.dept===r.dept)&&(!filter.stage||filter.stage===r.stageCategory)).sort((a,b)=>officeOrder(a.dept,b.dept));
  const offices=depts.filter(d=>!filter.owner||active.some(r=>r.dept===d.dept));
  function update(dept:string,change:(prev:StaffEdit)=>StaffEdit){
    setDraft(previous=>({...previous,[dept]:change(previous[dept]??data.edits[dept]??{items:{}})}));
  }
  function setItem(r:Pick<BaseItem,'dept'|'key'>,values:StaffItem){
    update(r.dept,v=>({...v,items:{...v.items,[r.key]:{...v.items[r.key],...values}}}));
  }
  async function save(){
    setBusy(true);
    try{
      const changes=Object.entries(draft).map(([office,{version=0,...values}])=>({office,version,values}));
      await request('/api/rd/staff',{method:'POST',body:{year:data.year,changes}});
      await reload();setDraft({});void message.success(offline?'本年人效填报已保存到本机':'本年人效填报已保存');
    }catch(e){void message.error((e as Error).message);}finally{setBusy(false);}
  }
  function add(v:StaffItem & {dept:string;code:string}){
    const code=v.code.trim(),dept=v.dept,key='extra:'+code;
    if(!code||all.some(b=>b.dept===dept&&(b.codes.includes(code)||b.sourceCode===code)))return void message.warning('请填写未重复的代码，已删除的行可从恢复入口找回');
    if(data.goals.some(g=>g.code===code&&g.inKpi==='是'&&g.status!=='已取消'))return void message.warning('该项目已纳入年度 KPI');
    const p=data.projects.find(p=>p.code===code);
    if(!p&&!v.projectName?.trim())return void message.warning('主数据外的项目须填名称');
    if(p?.dept&&!p.dept.endsWith(dept))return void message.warning('该项目属于'+p.dept);
    const {stageCategory,workloadFactor,managerN,otherN}=v;
    setItem({dept,key},{code,stageCategory,workloadFactor,managerN,otherN,projectName:v.projectName?.trim()||p?.name||''});
    setAdding(false);form.resetFields();locate('');
  }
  function fillStage(){
    let count=0;
    for(const r of active){
      if(!['在研','申报'].includes(r.stageCategory??''))continue;
      const gs=data.goals.filter(g=>r.codes.includes(g.code)&&!g.fin&&g.status!=='已取消'&&g.status!=='已完成');
      if(!gs.length)continue;
      const groups=new Set(gs.map(g=>g.group));
      const stage=groups.size===1&&(groups.has('申报与发补')||groups.has('获得批件'))?'申报':'在研';
      if(stage!==r.stageCategory){setItem(r,{stageCategory:stage});count++;}
    }
    void message.info('按未完成目标回填 '+count+' 行。发补、变更和评估调研保持原分类。');
  }
  function heads(reset:boolean){
    for(const d of data.offices){
      const count=unique(data.people.filter(p=>p.dept==='化学研究'+d.dept).map(p=>p.no||p.name)).length;
      if(reset||count)update(d.dept,v=>({...v,...(reset?{headcount:d.headcount}:{}),actualHeadcount:reset?d.actualHeadcount:count}));
    }
  }
  const stats=[...offices,{dept:'全所合计',headcount:sum(offices.map(d=>d.headcount??0)),actualHeadcount:sum(offices.map(d=>d.actualHeadcount??0)),director:'',deputy:''}].map(d=>{
    const total=d.dept==='全所合计';
    const list=active.filter(b=>total||b.dept===d.dept);
    const n=list.some(b=>b.workloadFactor==null)?null:Math.round(sum(list.map(b=>b.workloadFactor!))*10)/10;
    const counts=staffStages.map(stage=>list.filter(b=>b.stageCategory===stage).length);
    return {...d,total,counts,length:list.length,n,ratio:n&&d.actualHeadcount!=null?d.actualHeadcount/n:null};
  });
  const head=['科室','主任','副主任','总编制','现有人员',...staffStages,'总跟进项目数','综合项目数','人效比'];
  const detail=['科室','阶段归类','项目代码','项目名称','项目状态','阶段系数','工作量系数','项目经理数','其他人员数','合计人数','项目团队'];
  const team=(r:BaseItem)=>unique(projects(r).flatMap(p=>names(p.team))).join('、');
  const count=(r:BaseItem)=>r.managerN==null||r.otherN==null?null:r.managerN+r.otherN;
  const controls=locked?'只读':<Flex align="center" wrap gap="small"><span className="table-hint">{dirty?'修改尚未保存':offline?'仅保存在本机浏览器':'保存后更新本年数据'}</span>
    <Button disabled={!dirty||busy} onClick={()=>setDraft({})}>放弃修改</Button>
    <Button type="primary" loading={busy} disabled={!dirty} onClick={()=>void save()}>保存填报</Button></Flex>;
  return <div className="business-page rd-work">
    <div className="business-kpis">
      <Card size="small"><Statistic title="总跟进项目" value={active.length} suffix="项"/><span className="table-hint">{staffStages.slice(0,3).map((s,i)=>s+' '+stats.at(-1)?.counts[i]).join(' · ')}</span></Card>
      <Card size="small"><Statistic title="综合项目数" value={fmt(stats.at(-1)?.n,1)} suffix="个"/><span className="table-hint">各项目工作量系数之和</span></Card>
      <Card size="small"><Statistic title={snapshot?.context.bootstrap.scope==='all'&&!filter.owner?'全所人效比':'当前范围人效比'} value={fmt(stats.at(-1)?.ratio)} suffix="人/项"/><span className="table-hint">{stats.at(-1)?.actualHeadcount} 人 ÷ {fmt(stats.at(-1)?.n,1)} 个综合项目</span></Card>
      <Card size="small" hoverable onClick={()=>modal.info({width:740,title:data.year+' 年度目标责任人',content:<AnnualTable size="small" scroll={{y:410}} rowKey="name" dataSource={unique(data.goals.flatMap(g=>names(g.owner))).map(name=>{
        const goals=data.goals.filter(g=>names(g.owner).includes(name));return {name,goals:goals.length,codes:unique(goals.map(g=>g.code)).join('、')};
      })} columns={[{title:'责任人',dataIndex:'name'},{title:'目标数',dataIndex:'goals',sorter:(a,b)=>a.goals-b.goals},{title:'项目',dataIndex:'codes'}]}/>})}>
        <Statistic title={data.year+' 年度目标责任人'} value={unique(data.goals.flatMap(g=>names(g.owner))).length} suffix="人"/><span className="table-hint">承担 {data.goals.length} 项年度目标</span></Card>
    </div>
    <div ref={summaryRef}><Card size="small" title="各室项目综合工作量人效比" extra={controls}>
      <Flex wrap gap="small" align="center" className="table-hint">
        <span>总跟进项目 {active.length} 项　综合项目数 {fmt(stats.at(-1)?.n,1)}　人效比 {fmt(stats.at(-1)?.ratio)} 人/项</span>
        <span>按阶段数量查看工作量明细</span>
      </Flex>
      <Table className="rd-summary" size="small" bordered tableLayout="fixed" rowKey="dept" pagination={false} dataSource={stats}
        rowClassName={r=>r.total?'staff-total':''} columns={[
          {title:'科室',width:'7%',render:(_,r)=>r.total?r.dept:<Button type="link" onClick={()=>locate(r.dept)}>{r.dept}</Button>},
          {title:'主任 / 副主任',width:'14%',render:(_,r)=>r.total?'—':(['director','deputy'] as const).map((k,i)=>
            <Input disabled={locked||busy} key={k} size="small" aria-label={r.dept+(i?'副主任':'主任')} placeholder={i?'副主任':'主任'} value={r[k]??''} onChange={e=>{const value=e.target.value;update(r.dept,v=>({...v,[k]:value}));}}/>)},
          ...(['headcount','actualHeadcount'] as const).map((k,i)=>({title:i?'现有人员':'总编制',width:'8%',render:(_:unknown,r:typeof stats[number])=>r.total?r[k]:
            <InputNumber disabled={locked||busy} size="small" controls={false} aria-label={r.dept+(i?'现有人员':'总编制')} min={0} precision={0} value={r[k]} onChange={n=>update(r.dept,v=>({...v,[k]:n}))}/>})),
          ...staffStages.map((stage,i)=>({title:i<3?stage+'项目数':i===3?'变更/工艺优化/协助调查':stage,width:i===3?'12%':undefined,
            render:(_:unknown,r:typeof stats[number])=><Button type="link" onClick={()=>locate(r.total?'':r.dept,stage)}>{r.counts[i]}</Button>})),
          {title:'总跟进项目数',render:(_,r)=><Button type="link" onClick={()=>locate(r.total?'':r.dept)}>{r.length}</Button>},
          {title:'综合项目数',render:(_,r)=>fmt(r.n,1)},{title:'人效比',render:(_,r)=><strong>{fmt(r.ratio)}</strong>},
        ]}/>
      <Flex gap="small" wrap style={{marginTop:10}}>
        <Button disabled={locked||busy} onClick={()=>heads(false)}>按项目团队名单自动计数</Button><Button disabled={locked||busy} onClick={()=>heads(true)}>恢复编制与人数底稿</Button>
        <Button disabled={!canExport} onClick={()=>exportRows(data.year+'各室人效比',[head,...stats.map(d=>[d.dept,d.director,d.deputy,d.headcount,d.actualHeadcount,...d.counts,d.length,d.n,fmt(d.ratio)])])}>导出表1（CSV）</Button>
      </Flex>
    </Card></div>
    <div ref={detailRef}><Card size="small" title="各室项目工作量明细" extra={controls}>
      <Flex gap="small" align="center" wrap style={{marginBottom:10}}>
        <strong>{[filter.dept,filter.stage].filter(Boolean).join(' · ')||'全部可见项目'}（{visible.length}）</strong>
        <Button onClick={()=>locate('')}>清除定位</Button><Button onClick={()=>summaryRef.current?.scrollIntoView()}>返回总表</Button>
        <Button disabled={locked||busy} onClick={fillStage}>按年度目标回填阶段</Button>
        <Button disabled={locked||busy} onClick={()=>setAdding(true)}>新增 KPI 外项目</Button>
        {!locked&&removed.length>0&&<Select disabled={busy} aria-label="恢复已删除明细" placeholder={'恢复已删除（'+removed.length+'）'} style={{width:185}} value={null}
          options={removed.map((r,i)=>({label:r.dept+' · '+r.sourceCode,value:i}))} onChange={v=>setItem(removed[Number(v)],{removed:false})}/>}
        <Button disabled={!canExport} onClick={()=>exportRows(data.year+'工作量明细',[detail,...visible.map(r=>[r.dept,r.stageCategory,r.sourceCode,r.projectName,r.sourceStage,r.stageFactor,r.workloadFactor,r.managerN,r.otherN,count(r),team(r)])])}>导出表2（CSV）</Button>
      </Flex>
      <div className="table-hint">点击团队可看全部人员。人数可填小数。零工作量计入项目数，空值表示待补。删除只影响当前年度的填报，保存后仍可恢复。</div>
      <AnnualTable<BaseItem> className="rd-detail" size="small" bordered tableLayout="fixed" rowKey={r=>r.dept+r.key}
        dataSource={visible} scroll={{y:480}} columns={[
          {title:'科室 / 阶段归类',width:'16%',render:(_,r)=><>{r.dept}<Select disabled={locked||busy} aria-label={r.sourceCode+'阶段归类'} value={r.stageCategory} options={options(staffStages)} onChange={stageCategory=>setItem(r,{stageCategory})}/></>},
          {title:'项目代码 / 名称',width:'17%',sorter:(a,b)=>a.sourceCode.localeCompare(b.sourceCode),render:(_,r)=><><b>{r.sourceCode}</b><div>{r.projectName}</div></>},
          {title:'项目状态 / 阶段系数',width:'12%',render:(_,r)=><>{r.sourceStage}<div>{fmt(r.stageFactor)}</div></>},
          ...(['workloadFactor','managerN','otherN'] as const).map((k,i)=>({title:detail[6+i],width:'9%',render:(_:unknown,r:BaseItem)=>
            <InputNumber disabled={locked||busy} precision={i?2:4} controls={false} min={0} step={0.1} aria-label={r.sourceCode+detail[6+i]} value={r[k]} onChange={n=>setItem(r,{[k]:n})}/>})),
          {title:'合计人数',width:'7%',render:(_,r)=>fmt(count(r))},
          {title:'项目团队',render:(_,r)=>team(r)?<button className="rd-team" title="查看全部项目团队" onClick={()=>modal.info({title:r.sourceCode+' · 项目团队',content:team(r)})}><span className="rd-people">{team(r)}</span></button>:'—'},
          {title:'操作',width:'8%',render:(_,r)=><Button disabled={locked||busy} size="small" danger type="link" onClick={()=>modal.confirm({title:'删除工作量明细？',content:data.year+' 年 · '+r.dept+' · '+r.sourceCode+'，保留原始底稿。',okText:offline?'删除本地明细':'删除年度明细',cancelText:'取消',onOk:()=>setItem(r,{removed:true})})}>删除</Button>},
        ]}/>
    </Card></div>
    <div className="business-charts">
      <Card title="各科室人数与在研项目数" size="small" extra="点击看分表"><ColumnChart height={205} label="科室在研项目数" items={stats.slice(0,-1).map(r=>({
        label:r.dept+'\n'+(r.actualHeadcount??'—')+'人',value:r.counts[0],onClick:()=>locate(r.dept,'在研'),
      }))}/></Card>
      <Card title="科室人效比（人数/综合项目数）" size="small"><BarChart labelWidth={130} rowHeight={25} decimals={2} label="科室人效比" items={stats.slice(0,-1).filter(r=>r.ratio!=null).map(r=>({
        label:r.dept,value:r.ratio!,color:'#2f73b6',onClick:()=>locate(r.dept),
      }))}/>{stats.slice(0,-1).filter(r=>r.ratio==null).map(r=><div key={r.dept}>{r.dept}　—（工作量缺失或综合项目数为 0）</div>)}</Card>
    </div>
    <Modal title="新增 KPI 年度目标外的项目" open={adding} onOk={()=>form.submit()} okText="加入填报" onCancel={()=>setAdding(false)}>
      <Form form={form} onFinish={add} initialValues={{dept:filter.dept||data.offices[0]?.dept,stageCategory:filter.stage||'在研',workloadFactor:1,managerN:1,otherN:0}}>
        <Form.Item label="科室" name="dept"><Select options={options(depts.map(d=>d.dept))}/></Form.Item>
        <Form.Item label="阶段归类" name="stageCategory"><Select options={options(staffStages)}/></Form.Item>
        <Form.Item label="项目代码" name="code" rules={[{required:true,whitespace:true}]}><Input/></Form.Item>
        <Form.Item label="项目名称" name="projectName"><Input/></Form.Item>
        {['workloadFactor','managerN','otherN'].map((k,i)=><Form.Item key={k} label={detail[6+i]} name={k}><InputNumber min={0} precision={i?2:4}/></Form.Item>)}
      </Form>
    </Modal>
  </div>;
}
