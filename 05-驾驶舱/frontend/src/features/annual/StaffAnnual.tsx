import { useState } from 'react';
import { App, Button, Card, Flex, Input, InputNumber, Modal, Select, Statistic, Tag } from 'antd';
import { useBoard } from '../../app/BoardProvider';
import { request } from '../../api/client';
import { names } from '../../domain/business';
import { staffStages } from '../../domain/staff';
import { officeOrder, AnnualTable, AnnualData, Matrix, exportRows, fmt, sum, unique, options } from './common';
import { assignment, managerOptions, forecast, memberList, positions, quotas, type StaffData, type StaffItem, type StaffEdit, type BaseItem } from './capacity';

export function StaffAnnual({capacity=false,owner=''}:{capacity?:boolean;owner?:string}){
  return <AnnualData<StaffData> page={capacity?'capacity':'staff'}>{(data,reload)=><Staff key={data.year} data={data} owner={owner} reload={reload} capacity={capacity}/>}</AnnualData>;
}

type Scenario={limits:(number|null)[][];month:number};
function Capacity({data,start}:{data:StaffData;start:(dept:string)=>void}){
  const {userState,saveUserState}=useBoard();
  const key='capacity'+data.year;
  const saved=import.meta.env.MODE==='offline'?userState[key] as Scenario|undefined:undefined;
  const [scenario,setScenario]=useState<Scenario>(()=>saved??{limits:quotas.map(row=>row.map(()=>null)),month:1});
  const {limits,month}=scenario;
  function change(next:Scenario){
    setScenario(next);
    if(import.meta.env.MODE==='offline')saveUserState({[key]:next});
  }
  const reference=data.year+'-'+String(month).padStart(2,'0');
  const effective=limits.map((row,i)=>row.map((value,j)=>value??quotas[i][j]));
  const {managers,releases,pending,unassigned}=forecast(data,reference,effective);
  const {modal}=App.useApp();
  const project=(code:string)=>data.projects.find(p=>p.code===code);
  const detail=(code:string)=><Button type="link" size="small" onClick={()=>modal.info({width:800,title:code+' · 目标计划',
    content:<><p>{project(code)?.name}</p><Matrix headers={['目标','计划完成','实际完成','状态']} rows={data.goals.filter(g=>g.code===code).map(g=>[g.goal,g.planLast,g.fin,g.status])}/></>})}>{code}</Button>;
  const active=managers.filter(m=>m.load[0]>0),idle=managers.filter(m=>!m.load[0]);
  const inWindow=releases.filter(r=>r.status==='预告中'),expired=releases.filter(r=>r.status==='已失效');
  type Manager=typeof managers[number];
  type Release=typeof releases[number];
  const showManager=(m:Manager)=>modal.info({width:800,title:m.name+' · 项目清单',content:<>
    <p>{m.dept}　{m.title}　按{m.position}配额推演</p>
    <Matrix headers={['项目代码','名称','阶段归类','在研释放日期']} rows={m.codes.map((c,i)=>[detail(c),project(c)?.name,m.stages[i],releases.find(r=>r.code===c)?.finish])}/></>});
  const showList=(list:Manager[],title:string)=>modal.info({width:750,title,content:<Matrix headers={['科室','项目经理','岗位','在研','名额']}
    rows={list.map(m=>[m.dept,<Button type="link" onClick={()=>showManager(m)}>{m.name}</Button>,m.title,m.load[0],m.now+m.confirm])}/>});
  const showDates=(list:Release[],title:string)=>modal.info({width:830,title,content:<Matrix headers={['项目经理','项目','最后一个年度目标计划完成','预告触发月']}
    rows={list.map(r=>[r.name,detail(r.code),r.finish,r.start])}/>});
  const gaps=()=>modal.info({title:'待核对明细',width:720,content:pending.map((s,i)=><p key={i}>{s}</p>)});
  const metrics:[string,number,string,()=>void][]=[
    ['可立即承接',sum(active.map(x=>x.now)),active.length+' 名经理有在研项目',()=>showList(active,'在研项目经理')],
    ['待确认名额',sum(idle.map(x=>x.confirm)),idle.length+' 名经理暂无在研项目',()=>showList(idle,'待确认名额')],
    ['进入预告窗口',inWindow.length,reference+' · 提前三个月',()=>showDates(inWindow,'已进入预告窗口')],
    ['全年在研释放节点',releases.length,'按最后一个未完成目标计算',()=>showDates(releases,'全年在研释放节点')],
    ['失效节点',expired.length,'逾期未完成不释放名额',()=>showDates(expired,'已失效的预告')],
    ['未指定项目经理的项目',unassigned.length,'含负责人或项目待核对',gaps],
  ];
  const label=(m:Manager)=>m.load[0]?m.now?'可承接 '+m.now:'满额':'待确认 '+m.confirm;
  return <section className="business-page capacity-view">
    <Flex className="filter-bar" align="center" wrap gap="small">
      <label>参考月份　<Select virtual={false} aria-label="参考月份" style={{width:130}} value={month} onChange={m=>change({limits,month:m})}
        options={Array.from({length:12},(_,i)=>({label:data.year+' 年 '+(i+1)+' 月',value:i+1}))}/></label>
      <span>当前范围 {managers.length} 名项目经理，按参考月判断是否进入预告窗口</span>
    </Flex>
    <div className="business-kpis">{metrics.map(([title,value,help,open])=>
      <Card key={title} size="small" hoverable onClick={open}><Statistic title={title} value={managers.length||open===gaps?value:'—'}/><span className="table-hint">{help}</span></Card>)}</div>
    {data.access.staff&&<Flex wrap gap="small" className="filter-bar" align="center">
      <strong>核对经理与岗位</strong>{[...data.offices].sort((a,b)=>officeOrder(a.dept,b.dept)).map(o=><Button key={o.dept} onClick={()=>start(o.dept)}>{o.dept}</Button>)}
      <span>手工确认优先，其次采用年度责任人或项目负责人，岗位取自名册。</span>
    </Flex>}
    <Card size="small" title="岗位并行配额" extra={<Button onClick={()=>change({month,limits:quotas})}>恢复默认</Button>}>
      <Matrix headers={['岗位',...staffStages]} rows={positions.map((pos,i)=>[pos,...limits[i].map((_,j)=>
        <InputNumber aria-label={pos+staffStages[j]} controls min={0} precision={0} value={effective[i][j]} onChange={n=>change({month,limits:limits.map((row,k)=>k===i?row.map((item,l)=>l===j?n:item):row)})}/>)])}/>
      <div className="table-hint">按名册岗位中的“高级”“助理”匹配对应配额，其余有岗位的负责人按项目经理推演。仅在研余量计入可承接数，无在研的名额单列待确认。</div>
    </Card>
    <Card size="small" title={'在研名额释放时间线（'+releases.length+' 条，其中 '+inWindow.length+' 条已进入 3 个月预告窗口）'} extra="承接类型与完成的项目类型等同">
      <AnnualTable<Release> size="small" rowKey="code" dataSource={releases} scroll={{y:420}} columns={[
        {title:'项目经理',dataIndex:'name',sorter:(a,b)=>a.name.localeCompare(b.name)},
        {title:'岗位',dataIndex:'title'},{title:'科室',dataIndex:'dept',sorter:(a,b)=>officeOrder(a.dept,b.dept)},
        {title:'项目',width:'23%',render:(_,r)=><>{detail(r.code)} {project(r.code)?.name}</>},
        {title:'最后一个年度目标计划完成',width:'18%',dataIndex:'finish',sorter:(a,b)=>a.finish.localeCompare(b.finish)},
        {title:'预告触发月',dataIndex:'start',sorter:(a,b)=>a.start.localeCompare(b.start)},
        {title:'状态',sorter:(a,b)=>a.status.localeCompare(b.status),render:(_,r)=><Tag color={r.status==='预告中'?'orange':r.status==='已失效'?'red':'blue'}>{r.status==='未到预告月'?'未到窗口':r.status}</Tag>},
      ]}/>
    </Card>
    <Card size="small" title={'项目经理负荷与余量（'+managers.length+' 人）'} extra="单击行看该项目经理的项目清单">
      <AnnualTable<Manager> size="small" rowKey={r=>r.dept+'|'+r.name} dataSource={[...managers].sort((a,b)=>officeOrder(a.dept,b.dept))} scroll={{y:420}}
        onRow={m=>({onClick:()=>showManager(m),style:{cursor:'pointer'}})} columns={[
          {title:'项目经理',dataIndex:'name',sorter:(a,b)=>a.name.localeCompare(b.name)},
          {title:'岗位',dataIndex:'title',render:(_,r)=><span title={'配额档位 · '+r.position}>{r.title}</span>},
          {title:'科室',dataIndex:'dept',sorter:(a,b)=>officeOrder(a.dept,b.dept)},
          ...staffStages.map((stage,i)=>({title:stage,sorter:(a:Manager,b:Manager)=>a.load[i]-b.load[i],render:(_:unknown,r:Manager)=>{
            const left=r.cap[i]-r.load[i];
            return <>{r.load[i]} / {r.cap[i]} {left<0?<Tag color="red">超额</Tag>:left===0&&r.cap[i]?<Tag color="orange">满额</Tag>:left>0&&r.load[i]?<Tag color="green">余{left}</Tag>:null}</>;
          }})),
          {title:'可承接在研',sorter:(a,b)=>(a.now+a.confirm)-(b.now+b.confirm),render:(_,r)=><Tag color={!r.load[0]?'default':r.now?'green':'orange'}>{label(r)}</Tag>},
        ]}/>
    </Card>
    <Card size="small" title={'算不出承接预告的项目（'+pending.length+' 条待核对）'} extra="仍计入工作量，缺项不估算">
      <Matrix headers={['科室','项目代码','项目名称','原因']} rows={pending.map(message=>{
        const fields=message.split(' · '),why=fields.pop();
        const item=data.base.find(r=>fields.includes(r.sourceCode)||r.codes.some(c=>fields.includes(c)));
        return [item?.dept,item?.codes.length===1?detail(item.codes[0]):item?.sourceCode||fields.join(' '),item?.projectName,why];
      })}/>
    </Card>
  </section>;
}

function Staff({data,owner,reload,capacity}:{data:StaffData;owner:string;reload:()=>Promise<void>;capacity:boolean}){
  const {snapshot}=useBoard(),{modal,message}=App.useApp();
  const [office,setOffice]=useState(''), [busy,setBusy]=useState(false);
  const [edit,setEdit]=useState<StaffEdit>({items:{}});
  const [items,setItems]=useState<BaseItem[]>([]);
  const detail=memberList(data).filter(r=>!owner||r.codes.some(c=>names(data.projects.find(p=>p.code===c)?.owner).includes(owner)));
  const offices=data.offices.map(d=>({...d,...data.edits[d.dept]})).sort((a,b)=>officeOrder(a.dept,b.dept)).filter(d=>!owner||detail.some(r=>r.dept===d.dept));
  function start(dept:string){
    setOffice(dept);
    const {items={},headcount,actualHeadcount,director,deputy}=data.edits[dept]??{};
    setItems(data.base.filter(r=>r.dept===dept&&!items[r.key]?.removed));setEdit({items,headcount,actualHeadcount,director,deputy});
  }
  const baseOffice=data.offices.find(d=>d.dept===office);
  const field=(key:keyof StaffEdit)=>edit[key]===undefined?baseOffice?.[key as keyof typeof baseOffice]:edit[key];
  function update(k:string,value:StaffItem){
    setEdit({...edit,items:{...edit.items,[k]:{...edit.items[k],...value}}});
  }
  function suggest(){
    const roster=data.people.filter(p=>p.dept?.endsWith(office));
    const count=unique(roster.map(p=>p.no||p.name)).length;
    const next={...edit.items};
    const hints=items.map(b=>{
      const now=next[b.key]?.stageCategory??b.stageCategory;
      const goals=data.goals.filter(g=>b.codes.includes(g.code)&&g.status!=='已取消'&&!g.fin);
      if(!goals.length||!['申报','在研'].includes(now??''))return b.sourceCode+' · '+(!goals.length?'缺在办目标':'保留原分类');
      const stage=goals.every(g=>/申报|发补|获得批件/.test(g.goal))?'申报':'在研';
      next[b.key]={...next[b.key],stageCategory:stage};
      return b.sourceCode+' · '+now+' → '+stage;
    });
    modal.confirm({title:'核对名册人数与阶段建议',content:<div style={{maxHeight:380,overflow:'auto'}}><p>{office} · {count?count+' 人':'缺名册，保留原人数'}</p>
      {hints.map((s,i)=><div key={i}>{s}</div>)}</div>,okText:'采用到填报表',onOk:()=>setEdit({...edit,...(count?{actualHeadcount:count}:{}),items:next})});
  }
  async function save(){
    setBusy(true);
    try{
      await request('/api/rd/staff',{method:'POST',body:{year:data.year,office,version:data.edits[office]?.version??0,values:edit}});
      await reload();setOffice('');void message.success('年度人效已保存');
    }catch(e){void message.error((e as Error).message);}finally{setBusy(false);}
  }
  const header=['科室','主任','副主任','编制','现有人数','跟进项目','综合项目数','人效比','项目经理数','其他人数','岗位合计','目标责任人数','人均目标','正式预算（万元）','内含药理支持费（万元）','药理费待核对项目'];
  const totals=offices.map(d=>{
    const list=detail.filter(r=>r.dept===d.dept),codes=unique(list.flatMap(r=>r.codes));
    const goals=data.goals.filter(g=>codes.includes(g.code)&&g.status!=='已取消'), people=unique(goals.flatMap(g=>names(g.owner)));
    const workload=list.some(r=>r.workloadFactor==null)?null:Math.round(sum(list.map(r=>r.workloadFactor!))*10)/10;
    const money=data.projects.filter(p=>codes.includes(p.code)&&p.yrB!=null);
    const role=(k:'managerN'|'otherN')=>list.some(r=>r[k]==null)?'—':sum(list.map(r=>r[k]!));
    return [d.dept,d.director,d.deputy,d.headcount,d.actualHeadcount,list.length,workload??'缺工作量',workload&&d.actualHeadcount!=null?fmt(d.actualHeadcount/workload):'—',
      role('managerN'),role('otherN'),list.every(r=>r.managerN!=null&&r.otherN!=null)?sum(list.map(r=>r.managerN!+r.otherN!)):'—',people.length,people.length?fmt(goals.length/people.length):'—',money.length?fmt(sum(money.map(p=>p.yrB!)),6):'—',
      money.some(p=>p.support!=null)?fmt(sum(money.map(p=>p.support??0))/1e6,6):'—',
      money.filter(p=>p.support==null).map(p=>p.code).join('、')||'—'];
  });
  const weighted=totals.every(r=>typeof r[6]==='number')?sum(totals.map(r=>Number(r[6]))):null;
  const headcount=offices.every(o=>o.actualHeadcount!=null)?sum(offices.map(o=>o.actualHeadcount!)):null;
  const support=data.projects.filter(p=>p.support!=null&&(!owner||names(p.owner).includes(owner)));
  const available=data.projects.filter(p=>p.dept?.endsWith(office)&&!data.base.some(i=>i.dept===office&&i.codes.includes(p.code))&&!data.goals.some(g=>g.code===p.code&&g.inKpi==='是'&&g.status!=='已取消'));
  return <>
    {capacity?<Capacity data={data} start={start}/>:<>
    <Card size="small" title={data.year+' 年人效填报与分析'} extra={(snapshot?.context.bootstrap.flags.edit||import.meta.env.MODE==='offline')&&<Button onClick={()=>exportRows(data.year+'人效年度总表',[header,...totals])}>导出年度总表</Button>}>
      <div className="table-hint">当前范围 · 跟进 {detail.length} 项 ｜ 综合项目数 {fmt(weighted,1)} ｜ 人效比 {weighted&&headcount!=null?fmt(headcount/weighted):'—'} ｜ 未填报项沿用底稿参考值</div>
      <Matrix headers={[...header,'来源','填报']} rows={totals.map(row=>[...row,data.edits[String(row[0])]?.version?'年度填报':'底稿',
        data.access.staff?<Button size="small" onClick={()=>start(String(row[0]))}>年度填报</Button>:'只读'])}/>
    </Card>
    <Card size="small" title="科室与阶段投入" extra="项目数 / 去重团队人数">
      <Matrix headers={['科室',...staffStages]} rows={offices.map(d=>[d.dept,...staffStages.map(stage=>{
        const list=detail.filter(r=>r.dept===d.dept&&r.stageCategory===stage);
        const codes=unique(list.flatMap(r=>r.codes)),people=unique(data.projects.filter(p=>codes.includes(p.code)).flatMap(p=>names(p.team)));
        return <Button size="small" type="link" onClick={()=>modal.info({title:d.dept+' · '+stage,content:<><p>{list.map(x=>x.sourceCode).join('、')||'暂无项目'}</p><p>{people.join('、')||'暂无团队数据'}</p></>})}>{list.length} / {people.length}</Button>;
      })])}/>
    </Card>
    <Card size="small" title="药理室投入（只计费用，不单独做人效比）" extra="仅显示已审定的项目支持费">
      <div className="table-hint">已并入项目成本，合计 {support.length?fmt(sum(support.map(p=>p.support!))/1e6,6):'—'} 万元</div>
      <Matrix headers={['并入项目','项目名称','科室','药理支持费（万元）','处理']} rows={support.map(p=>[p.code,p.name,p.dept,fmt(p.support!/1e6,6),'已并入项目成本'])}/>
    </Card>
    </>}
    <Modal title={office+' · '+data.year+' 年人效填报'} width="min(1320px,96vw)" open={!!office} confirmLoading={busy} onCancel={()=>setOffice('')} okText="保存年度填报" onOk={()=>void save()}>
      <Flex wrap gap="small" align="center">
        {(['director','deputy'] as const).map((k,i)=><label key={k}>{i?'副主任':'主任'} <Input style={{width:116}} value={String(field(k)??'')} onChange={e=>setEdit({...edit,[k]:e.target.value})}/></label>)}
        {(['headcount','actualHeadcount'] as const).map((k,i)=><label key={k}>{i?'现有人数':'编制'} <InputNumber precision={0} min={0} value={field(k) as number} onChange={v=>setEdit({...edit,[k]:v})}/></label>)}
        <Button onClick={suggest}>预览名册和阶段建议</Button>
        <Select aria-label="添加 KPI 外项目" placeholder="添加 KPI 外项目" style={{width:185}} value={null} options={options(available.map(p=>p.code))} onChange={v=>{
          const code=String(v),key='extra:'+code;
          setItems([...items,{key,dept:office,codes:[code],sourceCode:code,extra:true}]);update(key,{code,stageCategory:'在研'});
        }}/>
      </Flex>
      <Matrix headers={['项目','阶段归类','工作量','经理数','其他人数','占用名额的经理','岗位','底稿']} rows={items.map(b=>{
        const v={...b,...edit.items[b.key]}, managers=managerOptions(data,b),suggested=assignment(data,v);
        return [b.sourceCode,<Select style={{width:122}} value={v.stageCategory} options={options(staffStages)} onChange={stageCategory=>update(b.key,{stageCategory})}/>,
          ...(['workloadFactor','managerN','otherN'] as const).map(k=><InputNumber aria-label={b.sourceCode+k} min={0} precision={k==='workloadFactor'?4:2} value={v[k]} onChange={n=>update(b.key,{[k]:n})}/>),
          <Select aria-label={b.sourceCode+' 经理'} style={{width:110}} value={suggested.name||undefined} options={options(managers)} onChange={manager=>update(b.key,{manager})}/>,
          <Select aria-label={b.sourceCode+' 岗位'} style={{width:146}} value={suggested.position||undefined} options={options(positions)} onChange={position=>update(b.key,{position})}/>,
          b.extra?'年度补充':<Button onClick={()=>{const copy={...edit.items};delete copy[b.key];setEdit({...edit,items:copy});}}>恢复底稿</Button>];
      })}/>
    </Modal>
  </>;
}
