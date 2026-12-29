import { useEffect, useState, useRef } from 'react';
import { Alert, App, Button, Card, Flex, Input, InputNumber, Modal, Segmented, Select, Space, Statistic, Tabs, Tag } from 'antd';
import { useBlocker } from 'react-router';
import { request } from '../../api/client';
import { useBoard } from '../../app/BoardProvider';
import { BudgetRollup } from './BudgetRollup';
import { officeOrder, AnnualData, Matrix, exportRows, fmt, options, sum } from './common';
import { BudgetLedger, SourceLedger } from './BudgetLedger';
import { ColumnChart } from '../../components/SvgCharts';
import { budgetRollup, breakdown, formCheck, inspect, budgetScope, emptyLine, foldLines, phases, quarters, type BudgetData, type Lines, type Proposal } from './budget';

const empty:Proposal={lines:{},days:{},status:'未填报',version:0,history:[]};
const dimensions=['科室','部门','科目','研发阶段','季度'];
const columns=['编号','科目','填报部门',...quarters,...phases,'全年（元）','核对'];
function exportForm(data:BudgetData,code:string,form:Proposal){
  const rows=breakdown(data.subjects,form.lines);
  exportRows(data.year+'-'+code+'-项目预算',[
    ['年度',data.year,'项目',code,'状态',form.status,'版本',form.version,'费用单位','元'],
    columns,...rows.map(r=>[r.no,r.t,r.by,...r.q.map(v=>v/100),...r.s.map(v=>v/100),r.cents/100,r.issue]),
    ['已含药理支持费（元）',form.support==null?'待核对':form.support/100],['人天投入'],...data.departments.map(k=>[k,form.days[k]??0])
  ]);
}
function BudgetSummary({data,select}:{data:BudgetData;select:(code:string)=>void}){
  const [dim,setDim]=useState('科室'),[key,setKey]=useState(''),[dept,setDept]=useState<string>(),[status,setStatus]=useState<string>();
  const [cause,setCause]=useState<string>();
  const all=budgetScope(data);
  const pool=all.filter(r=>(!dept||r.p.dept===dept)&&(!status||(r.app?.status??'未填报')===status));
  const rows=pool.filter(r=>!cause||formCheck(r.goals,r.plan)===cause);
  const hasApplications=rows.some(r=>r.app);
  const union=rows.filter(r=>r.goals.length||r.amount!=null);
  const [checkFilter,setCheckFilter]=useState<string>();
  const checks=union.map(r=>({...r,reasons:[r.balance,...r.issues.split(' ｜ ').map(x=>x.split(' ')[0])]}));
  const summary=budgetRollup(rows,dim);
  const drill=(code:string)=><Button size="small" type="link" onClick={()=>select(code)}>{code}</Button>;
  const codes=summary.groups.find(g=>g.label===key)?.codes;
  const cut=rows.filter(r=>!codes||codes.has(r.p.code));
  const {modal}=App.useApp();
  const filled=cut.filter(r=>r.app);
  const review=union.filter(r=>!['—','对得上'].includes(formCheck(r.goals,r.plan)));
  const projects=(title:string,list:typeof rows)=>modal.info({title,width:780,content:<Matrix headers={['项目','名称','填报状态','填报自查','编制金额（万元）']} rows={list.map(r=>[
    drill(r.p.code),r.p.name,r.app?.status??'未填报',formCheck(r.goals,r.plan),fmt(r.app?.amount,6)])}/>});
  function compare(label:string,list:typeof filled,quarter?:number){
    return ['参比制剂','外部检测'].map((kind,index)=>{
      const amount=(r:typeof filled[number])=>sum(r.entries.filter(e=>index?e.k==='s400':/参比/.test(e.t)&&!e.t.includes('不含'))
        .map(e=>quarter==null?e.cents:e.q[quarter]))/1e6;
      return {label:label+'\n'+(index?'外检':'参比'),color:index?'#e59740':'#2e75b6',value:sum(list.map(amount)),
        onClick:()=>modal.info({title:label+' · '+kind+'（万元）',width:680,content:<Matrix headers={['项目','名称','编制金额']}
          rows={list.filter(amount).map(r=>[drill(r.p.code),r.p.name,fmt(amount(r),6)])}/>})};
    });
  }
  return <>
    <Flex gap="small" wrap className="filter-bar"><Select allowClear placeholder="全部科室" style={{width:185}} options={options(data.projects.map(p=>p.dept).sort(officeOrder))} onChange={v=>{setDept(v);setKey('');}}/>
      <Select allowClear placeholder="全部填报自查" style={{width:170}} value={cause} options={options(all.map(r=>formCheck(r.goals,r.plan)))} onChange={v=>{setCause(v);setKey('');}}/>
      <Select allowClear placeholder="全部状态" style={{width:144}} options={options(['未填报','填报中','已提交','已退回','已审定'])} onChange={v=>{setStatus(v);setKey('');}}/></Flex>
    <div className="business-kpis">{[['已填报项目',rows.filter(r=>r.app).length+' / '+rows.length],['待审定',hasApplications?rows.filter(r=>r.app?.status==='已提交').length:'—'],
      ['编制金额（万元）',hasApplications?fmt(sum(rows.map(r=>r.app?.amount??0)),6):'—'],['正式预算（万元）',rows.some(r=>r.p.yrB!=null)?fmt(sum(rows.map(r=>r.p.yrB??0)),6):'—']].map(([title,v])=>
        <Card key={title} size="small"><Statistic title={title} value={v}/></Card>)}</div>
    <div className="business-kpis">
      <Card size="small" hoverable onClick={()=>projects('预算填报进度',rows)}><Statistic title="预算填报进度" value={rows.filter(r=>r.app?.status==='已审定').length+' / '+rows.length}/><span className="table-hint">已审定 / 可见项目</span></Card>
      <Card size="small" hoverable onClick={()=>projects('参比制剂与外部检测',rows.filter(r=>r.ref||r.ext))}><Statistic title="参比制剂 + 外部检测（万元）" value={hasApplications?fmt(sum(rows.map(r=>r.ref+r.ext))):'—'}/></Card>
      <Card size="small" hoverable onClick={()=>projects('药理室支持费用',rows.filter(r=>r.app?.support!=null))}><Statistic title="药理室支持费用（万元）" value={rows.some(r=>r.app?.support!=null)?fmt(sum(rows.map(r=>r.app?.support??0))/1e6,6):'—'}/><span className="table-hint">已计入项目编制金额</span></Card>
      <Card size="small" hoverable onClick={()=>projects('填报自查待处理',review)}><Statistic title="填报自查待处理" value={review.length} suffix="个项目"/></Card>
    </div>
    <Card title="编制预算汇总" size="small" extra={<Segmented options={dimensions.map(value=>({label:'按'+value,value}))} value={dim} onChange={v=>{setDim(String(v));setKey('');}}/>}>
      <BudgetRollup summary={summary} dim={dim} active={key} toggle={label=>setKey(key===label?'':label)}/>
    </Card>
    <Card title={'项目预算台账'+(key?' · '+key:'')} size="small" extra={key&&<Button onClick={()=>setKey('')}>显示全部</Button>}>
      <BudgetLedger year={data.year} rows={cut} select={select}/>
    </Card>
    <Card size="small" title="偏差归因 · 预算填报自查与审核" extra="单击筛选查看项目明细">
      <Flex wrap gap="small">{Array.from(new Set(all.filter(r=>r.goals.length||r.app).map(r=>formCheck(r.goals,r.plan)))).map(label=><Button key={label} type={cause===label?'primary':'default'}
        onClick={()=>{setKey('');setCause(cause===label?undefined:label);}}>{label} {pool.filter(r=>formCheck(r.goals,r.plan)===label).length}</Button>)}</Flex>
      <Matrix headers={['项目','负责人','自查类型','核对依据','建议操作']} rows={review.map(r=>[drill(r.p.code),r.p.owner,formCheck(r.goals,r.plan),r.issues,
        r.goals.length===0?'核对年度目标与项目归属':!r.plan?'补录预算明细':formCheck(r.goals,r.plan)==='节奏错配型'?'对照节点调整支付季度':'对照目标检查阶段分配'])}/>
    </Card>
    <Card title="目标、费用与立项余额自查" size="small" extra={'目标 '+union.filter(r=>r.goals.length).length+' · 有预算 '+union.filter(r=>r.amount!=null).length+' · 并集 '+union.length}>
      <Select allowClear placeholder="全部核对结果" style={{minWidth:190}} value={checkFilter} options={options(checks.flatMap(r=>r.reasons))} onChange={setCheckFilter}/>
      <Matrix headers={['项目','负责人','金额来源','年度（万元）','立项余额','判断','排期与阶段核对','计划节点']} rows={checks.filter(r=>!checkFilter||r.reasons.includes(checkFilter)).map(r=>[drill(r.p.code),r.p.owner,r.app?'编制':r.p.yrB!=null?'正式':'待维护',fmt(r.amount,6),fmt(r.left),r.balance,r.issues,
        r.goals.map(g=>g.goal+' '+(g.planLast??'缺日期')).join('、')||'无'])}/>
    </Card>
    {data.ledger&&<SourceLedger book={data.ledger} dept={dept}/>}
    {filled.length>0&&<div className="business-charts">
      <Card size="small" title="各科室参比制剂与外部检测（万元）"><ColumnChart decimals={1} label="科室参比外检" items={Array.from(new Set(filled.map(r=>r.p.dept))).sort(officeOrder).flatMap(d=>compare(d?.replace('化学研究','')||'待分配',filled.filter(r=>r.p.dept===d)))}/></Card>
      <Card size="small" title="季度节奏 · 参比制剂与外部检测（万元）"><ColumnChart decimals={1} label="季度参比外检" items={quarters.flatMap((q,i)=>compare(q,filled,i))}/></Card>
    </div>}
    <Card title="参比制剂与外部检验检测（万元）" size="small">
      <Matrix headers={['项目','科室','参比制剂','外检','合计占比','参比 / 外检',...quarters.map(q=>q+' 参比 / 外检')]} rows={cut.filter(r=>r.app).map(r=>[drill(r.p.code),r.p.dept,fmt(r.ref,6),fmt(r.ext,6),r.amount?fmt((r.ref+r.ext)/r.amount*100)+'%':'—',r.ext?fmt(r.ref/r.ext):'—',
        ...quarters.map((_,i)=>fmt(sum(r.entries.filter(e=>/参比/.test(e.t)&&!e.t.includes('不含')).map(e=>e.q[i]))/1e6,6)+' / '+fmt((r.entries.find(e=>e.k==='s400')?.q[i]??0)/1e6,6))])}/>
    </Card>
  </>;
}

export function BudgetPage(){
  return <AnnualData<BudgetData> page="budget">{(data,reload)=><Budget data={data} reload={reload}/>}</AnnualData>;
}

function Budget({data,reload}:{data:BudgetData;reload:()=>Promise<void>}){
  const {modal,message}=App.useApp(),{refresh,snapshot}=useBoard();
  const [tab,setTab]=useState('summary'),[id,setId]=useState(data.projects[0]?.code);
  const [section,setSection]=useState('直接费用'),[reason,setReason]=useState('');
  const [draft,setDraft]=useState<Proposal>(), [busy,setBusy]=useState(false);
  const [pending,setPending]=useState<()=>void>();
  const locked=useRef(false);
  const project=data.projects.find(p=>p.code===id);
  const original=data.applications[id]??empty;
  const form=draft??{...original,financeVersion:project?.financeVersion??0};
  const stale=draft && (draft.version!==original.version||draft.financeVersion!==(project?.financeVersion??0));
  const access=data.permissions[id];
  const editable=access?.fill && !['已提交','已审定'].includes(original.status);
  const unreported=!data.applications[id]&&!draft;
  const rows=breakdown(data.subjects,form.lines);
  const errors=rows.filter(r=>r.issue);
  const total=foldLines(rows.filter(r=>r.no).map(r=>r));
  const change=(next:()=>void)=>{if(draft)setPending(()=>next);else next();};
  const blocker=useBlocker(!!draft||busy);
  const select=(code:string)=>change(()=>{setId(code);setTab('entry');setSection('直接费用');setReason('');});
  useEffect(()=>{
    const yearEvent=(event:Event)=>{
      if(!draft&&!locked.current)return;
      event.preventDefault();
      if(!locked.current)setPending(()=>()=>void refresh((event as CustomEvent<number>).detail));
    };
    const unload=(event:BeforeUnloadEvent)=>{if(draft||locked.current){event.preventDefault();event.returnValue='';}};
    window.addEventListener('board-year',yearEvent);window.addEventListener('beforeunload',unload);
    return ()=>{window.removeEventListener('board-year',yearEvent);window.removeEventListener('beforeunload',unload);};
  },[draft,refresh]);
  if(!project)return <Alert title="本年度暂无可见项目" type="info"/>;
  async function send(action:string) {
    if(locked.current||stale)return false;
    if(action==='return'&&!reason.trim()){void message.warning('请填写退回原因');return false;}
    locked.current=true;setBusy(true);
    try{
      const payload={year:data.year,code:id,action,reason,version:form.version,financeVersion:form.financeVersion,
        ...(['save','submit'].includes(action)?{lines:form.lines,days:form.days,support:form.support}:{})};
      const result=await request<{status:string}>('/api/rd/budget',{method:'POST',body:payload});
      await reload();setDraft(undefined);setReason('');void message.success('预算已更新 · '+result.status);
      return true;
    }catch(e){void message.error((e as Error).message);await reload().catch(()=>{});return false;}
    finally{locked.current=false;setBusy(false);}
  }
  function leave(){
    const next=pending;
    setPending(undefined);setDraft(undefined);
    if(blocker.state==='blocked')blocker.proceed();else next?.();
  }
  const part=section==='直接费用'?'direct':'alloc';
  const canChange=editable&&!busy&&(part==='direct'||access.allocate);
  const inputs=(r:typeof rows[number],side:'q'|'s')=>r[side].map((n,i)=>r.kind==='sum'||!canChange?(unreported?'—':fmt(n/100)):
    <InputNumber aria-label={r.t+' '+(side==='q'?quarters:phases)[i]} style={{width:106}} controls={false}
      min={0} max={100000000000} precision={2} value={form.lines[r.k]?n/100:null} onChange={v=>setDraft(prev=>{
        const f=prev??form,line=f.lines[r.k]??emptyLine();
        const values=line[side].slice();values[i]=Math.round((v??0)*100);
        return {...f,lines:{...f.lines,[r.k]:{...line,[side]:values}}};
      })}/>);
  const goals=data.goals.filter(g=>g.code===id&&g.status!=='已取消');
  const plan=unreported?undefined:total;
  const check=inspect(project,goals,plan?sum(plan.q)/1e6:undefined,plan,data.year);
  const blocked=!!pending||blocker.state==='blocked';
  return <section className="business-page">
    <Tabs activeKey={tab} onChange={k=>change(()=>setTab(k))} items={[{key:'summary',label:'预算汇总看板'},{key:'entry',label:'项目预算填报'}]}/>
    {tab==='summary'?<BudgetSummary data={data} select={select}/>:<>
      <Flex wrap gap="small" align="center" className="filter-bar">
        <Select aria-label="预算项目" showSearch optionFilterProp="label" disabled={busy} style={{width:300}} value={id} onChange={select}
          options={data.projects.map(p=>({value:p.code,label:p.code+' · '+p.name}))}/>
        {project.dept} ｜ {project.owner} <Tag color="blue">{original.status}{original.version>0&&` · 第 ${original.version} 版`}</Tag>
        {(snapshot?.context.bootstrap.flags.edit||access?.fill)&&<Button onClick={()=>exportForm(data,id,form)}>导出本项目</Button>}
      </Flex>
      <div className="business-kpis">{[['正式年度预算（万元）',fmt(project.yrB,6)],['当前编制（元）',unreported?'—':fmt(sum(total.q)/100)],['历史累计支出（万元）',fmt(project.totS)],['人天投入',unreported?'—':fmt(sum(Object.values(form.days)))]].map(([label,value])=>
        <Card key={label} size="small"><Statistic title={label} value={value}/></Card>)}</div>
      {data.ledger?.sources[id]&&<div className="table-hint">原表来源　{data.ledger.sources[id].join('　｜　')}{id==='PA280-A'&&'　22.2 分摊有 2,400 元未拆分，未计入草稿。'}</div>}
      {stale&&<Alert type="warning" title="申请或正式预算已更新，请放弃旧稿，核对最新数据后再填写。" action={<Button onClick={()=>setDraft(undefined)}>放弃旧稿</Button>}/>}
      {errors.length>0&&<Alert type="warning" title={errors.map(r=>r.t+' '+r.issue).join(' ｜ ')}/>}
      <Card title={<Segmented options={['直接费用','分摊费用','人天投入']} value={section} onChange={v=>setSection(String(v))}/>} size="small" extra="季度和阶段分别分配同一笔费用">
        {section==='直接费用'&&<div className="table-hint">本项目直接费用中已含的药理支持费（元） <InputNumber aria-label="已含药理支持费" placeholder="待核对" min={0} precision={2}
          value={form.support==null?null:form.support/100} disabled={!editable||busy} onChange={v=>setDraft({...form,support:v==null?null:Math.round(v*100)})}/> 仅标记归属，不重复计入合计。无此项请填 0。</div>}
        {section==='人天投入'?<Matrix limit={20} headers={['部门','人天']} rows={data.departments.map(k=>[k,<InputNumber aria-label={k+' 人天'} disabled={!editable} min={0} precision={2}
          value={form.days[k]??null} onChange={v=>setDraft({...form,days:{...form.days,[k]:v??0}})}/>])}/>:
        <Matrix limit={80} headers={columns} rows={rows.filter(r=>r.grp===part).map(r=>[r.no||'↳',r.kind==='sum'?<b>{r.t}（小计）</b>:r.t,r.by,...inputs(r,'q'),...inputs(r,'s'),
          unreported?'—':fmt(r.cents/100),unreported?'—':r.issue||'一致'])}/>}
      </Card>
      <Flex wrap gap="small" className="filter-bar" align="center">
        {editable&&<>
          <Button disabled={!draft||busy} onClick={()=>setDraft(undefined)}>恢复编辑前值</Button>
          <Button disabled={busy} onClick={()=>modal.confirm({title:'清空可编辑输入？',content:'仅变更本次草稿，保留原记录。',onOk:()=>{
            const lines:Lines={};rows.filter(r=>r.kind==='sum'||(!access.allocate&&r.grp==='alloc')).forEach(r=>{if(form.lines[r.k])lines[r.k]=form.lines[r.k];});
            setDraft({...form,support:null,days:{},lines});
          }})}>清空草稿</Button>
          <Button disabled={busy||!!stale} onClick={()=>void send('save')}>保存草稿</Button>
          <Button type="primary" disabled={busy||!!stale||!!errors.length} onClick={()=>void send('submit')}>提交审定</Button>
        </>}
        {original.status==='已提交'&&access.review&&<>
          <Input aria-label="退回原因" style={{width:260}} placeholder="退回时填写原因" value={reason} onChange={e=>setReason(e.target.value)}/>
          <Button disabled={busy} onClick={()=>void send('return')}>退回</Button>
          <Button type="primary" disabled={busy||!!stale||!!errors.length} onClick={()=>modal.confirm({title:'审定后将更新本年正式预算',content:id+' · '+fmt(sum(total.q)/1e6,6)+' 万元',onOk:()=>send('approve')})}>审定通过</Button></>}
        {original.status==='已审定'&&access.fill&&<Button type="primary" disabled={busy} onClick={()=>void send('adjust')}>发起调整</Button>}
        {draft?'有未保存修改':'仅审定通过后更新成本分析与月报'}
      </Flex>
      <Card size="small" title="填报自查（本项目）" extra={<Tag color="blue">{formCheck(goals,plan)}</Tag>}>
        <p>立项剩余额度 {fmt(check.left,6)} 万元　{check.balance}　{check.issues}</p>
        <Matrix headers={['分配口径',...quarters,'全年合计（元）']} rows={[[ '季度预算',...total.q.map(n=>plan?fmt(n/100):'—'),plan?fmt(sum(total.q)/100):'—']]}/>
        <Matrix headers={phases} rows={[total.s.map(n=>plan?fmt(n/100):'—')]}/>
        <Matrix headers={['年度目标','KPI 分组','计划完成','实际完成']} rows={goals.map(g=>[g.goal,g.group,g.planLast,g.fin||'—'])}/>
      </Card>
      <Card size="small" title="填报和审定记录"><Matrix headers={['版本','状态','操作人','时间','编制（万元）','退回原因','明细']} rows={[...original.history].reverse().map(e=>[e.revision,e.status,e.name,e.at.slice(0,19).replace('T',' '),fmt(e.amount,6),e.reason||'—',
        e.lines&&<Button onClick={()=>modal.info({title:e.status+' · 第 '+e.revision+' 版',width:900,content:<Matrix headers={columns}
          rows={breakdown(data.subjects,e.lines!).filter(r=>r.cents).map(r=>[r.no,r.t,r.by,...r.q.map(n=>n/100),...r.s.map(n=>n/100),r.cents/100,r.issue])}/>})}>查看原稿</Button>])}/></Card>
    </>}
    <Modal open={blocked} title="预算尚未保存" closable={false} footer={<Space>
      <Button disabled={busy} onClick={()=>{setPending(undefined);if(blocker.state==='blocked')blocker.reset();}}>取消</Button>
      <Button disabled={busy} onClick={leave}>放弃并继续</Button><Button type="primary" disabled={busy} onClick={async()=>{if(await send('save'))leave();}}>保存并继续</Button></Space>}>
      请选择如何处理当前项目的预算输入。</Modal>
  </section>;
}
