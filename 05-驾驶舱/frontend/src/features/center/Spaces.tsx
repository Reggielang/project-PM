import { useEffect, useState } from 'react';
import { Alert, App, Button, ConfigProvider, Drawer, Input, Select, Space, Switch, Table, Tabs, Tag } from 'antd';
import { ArrowLeftOutlined, EyeOutlined, PlusOutlined, SearchOutlined } from '@ant-design/icons';
import { api, type Person } from './Portal';
import { labels, type Page } from './menu';
import Administrators from './Administrators';
import './spaces.css';

type Member = Person & { board:boolean; center:boolean; reader:boolean; roles:string[]; pages:Page[]; version:number };
const access = (r:Member) => (r.board&&r.reader?1:0)+(r.center&&r.pages.length?2:0);
const groups = ['均未开通','仅驾驶舱','仅统筹中心','两个空间'];
const status = (enabled:boolean, configured:boolean) => !enabled?<Tag>未开通</Tag>:configured?<Tag color="success">已开通</Tag>:<Tag color="warning">待配模块</Tag>;

export default function Spaces({readonly,local,manager}:{readonly:boolean;local:boolean;manager:boolean}){
  const [tab,setTab]=useState(location.hash==='#spaces/admins'?'admins':'members');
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
  const original=members.find(m=>m.id===edit?.id);
  const dirty=edit&&original&&(edit.board!==original.board||edit.center!==original.center||edit.reader!==original.reader);
  const close=()=>{setEdit(undefined);setAdding(false);};
  const save=async()=>{
    if(!edit)return;
    setSaving(true);
    const {id,board,center,reader,version}=edit;
    try{
      await api('/spaces',{id,board,center,reader,version});
      await load();
      if(manager&&center&&!edit.pages.length){
        close();
        location.hash='individual/'+encodeURIComponent(id);
        message.info('开关已保存，请继续选择可见模块');
      }else{close();message.success('空间授权已保存');}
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
      <Tabs activeKey={tab} onChange={key=>{setTab(key);history.replaceState(null,'',key==='admins'?'#spaces/admins':'#spaces');}} items={[{key:'members',label:'人员空间授权'},{key:'admins',label:'超级管理员'}]}/>
      {tab==='admins'?<Administrators preview={local?preview:undefined}/>:<>
      <Alert showIcon type="info" title={local?"本地预览，使用演示角色":"驾驶舱沿用原有角色。空间开关仅控制入口和访问，模块授权由各空间管理员维护。"}/>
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
          {title:'项目管理统筹中心',width:230,render:(_,r)=><>{status(r.center,!!r.pages.length)}<small>{r.roles.join('、')||(r.pages.length?'个人授权':'未配置模块')}</small></>},
          {title:'操作',fixed:'right',width:172,render:(_,r)=>readonly?'只读预览':<Space><Button size="small" onClick={()=>setEdit(r)}>配置</Button>{local&&<Button type="link" size="small" icon={<EyeOutlined/>} onClick={()=>preview(r.id)}>预览</Button>}</Space>}
        ]}/>
      </div>
      </>}
    </section></main>
    <Drawer title="人员空间授权" open={!!edit||adding} size={490} onClose={close} footer={<Space><Button onClick={close}>取消</Button>
      <Button type="primary" loading={saving} disabled={!edit||edit.board&&!edit.reader} onClick={save}>保存授权</Button></Space>}>
      {adding&&<Select showSearch optionFilterProp="label" style={{width:'100%'}} placeholder="选择人员" options={members.map(m=>({value:m.id,label:[m.name,...m.departments,m.id].join(' · ')}))} onChange={id=>setEdit(members.find(m=>m.id===id))}/>}
      {edit&&<>
        <h2>{edit.name}</h2><p>{edit.departments.join('、')}　{edit.id}</p>
        <div className="cc-sp-box"><header><strong>一所项目管理驾驶舱</strong><Switch aria-label="驾驶舱空间" checked={edit.board} onChange={board=>setEdit({...edit,board})}/></header>
          <p>驾驶舱角色</p>
          <Select disabled={!local||!edit.board} style={{width:'100%'}} value={edit.reader?'reader':'none'} onChange={v=>setEdit({...edit,reader:v==='reader'})} options={[{value:'none',label:'未配置角色'},{value:'reader',label:local?'本地只读 · 项目总览、项目进度':'沿用驾驶舱角色'}]}/>
          {edit.board&&!edit.reader&&<p>{local?'请先选择本地只读角色。':'请先在驾驶舱配置角色。'}</p>}
        </div>
        <div className="cc-sp-box"><header><strong>项目管理统筹中心</strong><Switch aria-label="统筹中心空间" checked={edit.center} onChange={center=>setEdit({...edit,center})}/></header>
          <p>{edit.roles.join('、')||'未加入角色'}</p>
          <Space wrap>{edit.pages.map(p=><Tag color="green" key={p}>{labels[p]}</Tag>)}</Space>
          {edit.center&&!edit.pages.length&&<p>尚无可见模块。保存开关并配置模块后才可进入。</p>}
          <p><Button hidden={!manager} href={'#individual/'+encodeURIComponent(edit.id)} disabled={dirty}>管理个人模块与项目范围</Button></p>
          {dirty&&<small>请先保存空间开关，再配置详细权限。</small>}
        </div>
        <Alert type="info" showIcon title={'保存后可访问范围 · '+groups[access(edit)]}/>
      </>}
    </Drawer>
  </ConfigProvider>;
}
