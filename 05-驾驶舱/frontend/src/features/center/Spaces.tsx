import { useEffect, useState } from 'react';
import { Alert, App, Button, Checkbox, ConfigProvider, Drawer, Input, Select, Space, Switch, Table, Tabs, Tag } from 'antd';
import { ArrowLeftOutlined, EyeOutlined, PlusOutlined, SearchOutlined } from '@ant-design/icons';
import { api, type Person } from './Portal';
import { labels, type Page } from './menu';
import Administrators from './Administrators';
import './spaces.css';

type Modules={version:number;pages:Page[];limited:boolean;codes:string[]};
type Member = Person & { portalDisabled?:boolean; directManager?:boolean; modules?:Modules; inherited?:Page[]; board:boolean; center:boolean; reader:boolean; roles:string[]; pages:Page[]; version:number };
const access = (r:Member) => (r.board&&r.reader?1:0)+(r.center&&r.pages.length?2:0);
const groups = ['均未开通','仅驾驶舱','仅统筹中心','两个空间'];
const status = (enabled:boolean, configured:boolean) => !enabled?<Tag>未开通</Tag>:configured?<Tag color="success">已开通</Tag>:<Tag color="warning">待配模块</Tag>;

export default function Spaces({tab,readonly,local,manager}:{tab:'members'|'admins';readonly:boolean;local:boolean;manager:boolean}){
  type Snapshot={total:number;updated:string|null;running:boolean;failed:boolean};
  const [snapshot,setSnapshot]=useState<Snapshot>();
  const [projects,setProjects]=useState<string[]>([]);
  const [expanded,setExpanded]=useState(false);
  const [members,setMembers]=useState<Member[]>([]);
  const [loading,setLoading]=useState(false),[saving,setSaving]=useState(false);
  const [query,setQuery]=useState(''),[group,setGroup]=useState(-1);
  const [edit,setEdit]=useState<Member>(),[adding,setAdding]=useState(false);
  const {message}=App.useApp();
  const load=async()=>{
    setLoading(true);
    try{setMembers(await api<Member[]>('/spaces'));}
    catch(e){message.error((e as Error).message);}
    finally{setLoading(false);}
  };
  useEffect(()=>{void load();},[]);
  useEffect(()=>{
    if(local)return;
    let stopped=false,timer:number|undefined;
    const check=async()=>{
      try{
        const status=await api<Snapshot>('/roster');
        if(stopped)return;
        setSnapshot(status);
        if(status.running)timer=window.setTimeout(check,5000);
        else if(snapshot?.running&&!status.failed){message.success('通讯录已更新');void load();}
      }catch(e){if(!stopped)message.error((e as Error).message);}
    };
    void check();
    return ()=>{stopped=true;window.clearTimeout(timer);};
  },[local,snapshot?.running]);
  const refreshRoster=async()=>{
    if(!snapshot)return;
    try{
      await api('/roster/refresh',{});
      setSnapshot({...snapshot,running:true,failed:false});
    }catch(e){message.error((e as Error).message);}
  };
  const original=members.find(m=>m.id===edit?.id);
  const dirty=edit&&original&&(edit.board!==original.board||edit.center!==original.center||edit.reader!==original.reader);
  const close=()=>{setEdit(undefined);setAdding(false);setExpanded(false);};
  useEffect(()=>{if(tab==='admins')close();},[tab]);
  const modules=edit?.modules;
  const managerChanged=!!edit?.directManager!==!!original?.directManager;
  const roleManager=edit?.inherited?.includes('daily');
  const showModules=expanded||!!(edit?.center&&!edit.pages.length);
  const toggleManager=(enabled:boolean)=>{
    if(!edit||!original?.modules)return;
    const pages=enabled?Object.keys(labels) as Page[]:[...new Set([...(original.inherited||[]),...original.modules.pages])];
    setEdit({...edit,directManager:enabled,pages,modules:original.modules});
    setExpanded(false);
  };
  const updateModules=(patch:Partial<Modules>)=>{
    if(!edit||!modules)return;
    const next={...modules,...patch};
    setExpanded(true);
    setEdit({...edit,modules:next,pages:[...new Set([...(edit.inherited||[]),...next.pages])]});
  };
  useEffect(()=>{
    if(modules?.limited&&!projects.length)api<string[]>('/spaces/projects').then(setProjects).catch(e=>message.error(e.message));
  },[modules?.limited]);
  const save=async()=>{
    if(!edit)return;
    if(!local&&edit.center&&!edit.pages.length&&!managerChanged){
      setExpanded(true);
      return message.warning('请至少选择一个统筹模块，或关闭统筹中心开关');
    }
    if(edit.center&&!managerChanged&&!edit.directManager&&modules?.limited&&!modules.codes.length){
      setExpanded(true);
      return message.warning('请选择至少一个研发项目');
    }
    setSaving(true);
    const {id,board,center,reader,version}=edit;
    try{
      await api('/spaces',{id,board,center,version,...(local?{reader}:{}),
        ...(!local&&center&&managerChanged?{modules:{version:modules?.version,manager:edit.directManager}}:
          !local&&center&&modules!==original?.modules?{modules}:{})});
      await load();
      if(local&&manager&&center&&!edit.pages.length){
        close();
        location.hash='individual/'+encodeURIComponent(id);
        message.info('开关已保存，请继续选择可见模块');
      }else{close();message.success(center&&managerChanged?(edit.directManager?'已授予个人项管管理权':'已撤销个人项管管理权'):'空间授权已保存');}
    }catch(e){message.error((e as Error).message);}
    finally{setSaving(false);}
  };
  const preview=async(id:string)=>{
    try{await api('/preview-person',{id});location.assign('/portal?preview=1');}
    catch(e){message.error((e as Error).message);}
  };
  const filtered=members.filter(m=>(group===-1||group===access(m))&&[m.name,m.id,...m.departments].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  return <ConfigProvider button={{autoInsertSpace:false}} theme={{token:{colorPrimary:'#167754',colorText:'#183c40',borderRadius:7},components:{Table:{headerBg:'#e3f3ec',headerColor:'#18483c'}}}}>
    <main className="cc-spaces"><section>
      <header><Button type="text" href="/portal" icon={<ArrowLeftOutlined/>}>返回空间选择</Button><Tag color="green">{local?'本地预览 · 超级管理员':'门户超级管理员'}</Tag></header>
      <div className="cc-sp-title"><div><h1>空间权限管理</h1><p>管理人员能进入的空间。关闭入口会保留已有角色和模块权限。</p></div>
        {tab==='members'&&!readonly&&<Button type="primary" icon={<PlusOutlined/>} onClick={()=>setAdding(true)}>新增授权</Button>}
      </div>
      {!local&&snapshot&&<Space wrap style={{marginBlock:12}}>
        <strong>钉钉通讯录 · {snapshot.total} 人</strong>
        <span>上次同步（北京时间） {snapshot.updated?new Date(snapshot.updated).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false}):'暂无'}</span>
        <Button loading={snapshot.running} disabled={readonly} onClick={refreshRoster}>{snapshot.running?'正在同步':'同步钉钉通讯录'}</Button>
        {snapshot.failed&&<Tag color="error">上次同步失败，已保留原名单</Tag>}
      </Space>}
      <Tabs activeKey={tab} onChange={key=>{location.hash=key==='admins'?'spaces/admins':'spaces';}} items={[{key:'members',label:'人员空间授权'},{key:'admins',label:'超级管理员'}]}/>
      {tab==='admins'?<Administrators preview={local?preview:undefined}/>:<>
      <Alert showIcon type="info" title={local?"本地预览，使用演示角色":"在册会议责任人自动获得本人事项的查看和反馈权限。关闭统筹空间后，自动权限也会停用。"}/>
      <div className="cc-sp-stats">{[-1,3,1,2,0].map(n=><button key={n} aria-pressed={group===n} onClick={()=>setGroup(n)}>
        {n===-1?'全部人员':groups[n]}<strong>{members.filter(m=>n===-1||access(m)===n).length}</strong></button>)}</div>
      <div className="cc-sp-list">
        <Space wrap><Input allowClear prefix={<SearchOutlined/>} placeholder="搜索姓名、部门或账号" value={query} onChange={e=>setQuery(e.target.value)}/>
          <Select style={{width:158}} value={group} onChange={setGroup} options={[{value:-1,label:'全部授权状态'},...groups.map((label,value)=>({label,value}))]}/>
          <Button onClick={()=>{setQuery('');setGroup(-1);}}>重置</Button><Button onClick={()=>void load()}>刷新</Button>
        </Space>
        <Table<Member> rowKey="id" loading={loading} dataSource={filtered} scroll={{x:860}} pagination={{defaultPageSize:10,showTotal:n=>'共 '+n+' 人'}} columns={[
          {title:'姓名',dataIndex:'name',width:145,render:(v,r)=><strong title={r.id}>{v}</strong>},
          {title:'所属部门',render:(_,r)=>r.departments.join('、')||'—'},
          {title:'一所项目管理驾驶舱',width:200,render:(_,r)=><>{status(r.board,r.reader)}<small>{r.reader?(local?'本地只读':'已有驾驶舱授权'):'未配置角色'}</small></>},
          {title:'项目管理统筹中心',width:230,render:(_,r)=><>{r.portalDisabled?<Tag color="red">门户禁用</Tag>:!r.center&&r.version>0?<Tag>项管关闭</Tag>:status(r.center,!!r.pages.length)}<small>{r.directManager?'项目管理部（个人授权）':r.roles.join('、')||(r.pages.length?'个人授权':'未配置模块')}</small></>},
          {title:'操作',fixed:'right',width:172,render:(_,r)=>readonly?'只读预览':<Space><Button size="small" onClick={()=>setEdit(r)}>配置</Button>{local&&<Button type="link" size="small" icon={<EyeOutlined/>} onClick={()=>preview(r.id)}>预览</Button>}</Space>}
        ]}/>
      </div>
      </>}
    </section></main>
    <Drawer title="人员空间授权" open={!!edit||adding} size={490} onClose={close} footer={<Space><Button onClick={close}>取消</Button>
      <Button type="primary" loading={saving} disabled={!edit||edit.board&&!edit.reader} onClick={save}>保存授权</Button></Space>}>
      {adding&&<Select showSearch optionFilterProp="label" style={{width:'100%'}} placeholder="选择人员" options={members.map(m=>({value:m.id,label:[m.name,...m.departments,m.id].join(' · ')}))} onChange={id=>{setExpanded(false);setEdit(members.find(m=>m.id===id));}}/>}
      {edit&&<>
        <h2>{edit.name}</h2><p>{edit.departments.join('、')}　{edit.id}</p>
        <div className="cc-sp-box"><header><strong>一所项目管理驾驶舱</strong><Switch aria-label="驾驶舱空间" checked={edit.board} onChange={board=>setEdit({...edit,board})}/></header>
          <p>驾驶舱角色</p>
          <Select disabled={!local||!edit.board} style={{width:'100%'}} value={edit.reader?'reader':'none'} onChange={v=>setEdit({...edit,reader:v==='reader'})} options={[{value:'none',label:'未配置角色'},{value:'reader',label:local?'本地只读 · 项目总览、项目进度':'沿用驾驶舱角色'}]}/>
          {edit.board&&!edit.reader&&<p>{local?'请先选择本地只读角色。':'请先在驾驶舱配置角色。'}</p>}
        </div>
        <div className="cc-sp-box"><header><strong>项目管理统筹中心</strong><Switch aria-label="统筹中心空间" checked={edit.center} onChange={center=>setEdit({...edit,center})}/></header>
          {!local&&!edit.center&&<Alert type="warning" showIcon title="保存后将由门户禁用统筹空间，仅门户超级管理员可重新开启。"/>}
          <p>{edit.roles.join('、')||'未加入角色'}</p>
          <Space wrap>{edit.pages.map(p=><Tag color="green" key={p}>{labels[p]}</Tag>)}</Space>
          {local&&manager&&<p><Button href={'#individual/'+encodeURIComponent(edit.id)} disabled={dirty}>管理个人模块与项目范围</Button></p>}
          {!local&&edit.center&&modules&&<>
            <header style={{marginTop:16}}><strong>项目管理部管理权限</strong>
              <Switch aria-label="项目管理部管理权限" checked={!!edit.directManager} onChange={toggleManager}/>
            </header>
            <p>个人授予后可管理统筹全部模块、成员及角色，编辑工程建设和泽宇进度。原研发项目范围保留。</p>
            {roleManager&&<Alert type="info" showIcon title="已有角色授予项管权限，关闭个人授权后仍通过角色生效。"/>}
            {managerChanged&&<Alert type="warning" showIcon title={edit.directManager?'保存后授予项管管理权，原个人模块配置保持不变。':'保存后恢复原有角色和个人模块权限。'}/>}
            {!edit.directManager&&!roleManager&&!managerChanged&&<>
            {!!edit.pages.length&&<p><Button onClick={()=>setExpanded(!expanded)}>{expanded?'收起配置':'管理个人模块与项目范围'}</Button></p>}
            {showModules&&<>
              <p>个人可见模块 · 角色和事项自动授予的权限不可在此取消</p>
              <div style={{display:'grid',gap:8}}>
                {(Object.keys(labels) as Page[]).filter(k=>k!=='daily').map(k=>
                  <Checkbox key={k} checked={edit.pages.includes(k)} disabled={edit.inherited?.includes(k)}
                    onChange={e=>updateModules({pages:e.target.checked?[...modules.pages,k]:modules.pages.filter(p=>p!==k)})}>{labels[k]}</Checkbox>)}
              </div>
              <p><Checkbox checked={modules.limited} onChange={e=>updateModules({limited:e.target.checked})}>仅查看指定研发项目</Checkbox></p>
              {modules.limited&&<Select aria-label="研发项目范围" mode="multiple" style={{width:'100%'}} placeholder="选择项目编号"
                value={modules.codes} options={projects.map(value=>({value,label:value}))} onChange={codes=>updateModules({codes})}/>}
              <p>日常事项仅限项管，单独编辑权限由项目管理部维护。</p>
            </>}
            </>}
          </>}
        </div>
        <Alert type="info" showIcon title={'保存后可访问范围 · '+groups[access(edit)]}/>
      </>}
    </Drawer>
  </ConfigProvider>;
}
