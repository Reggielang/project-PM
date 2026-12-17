import { useEffect, useState } from 'react';
import { Alert, App, Button, Modal, Select, Space, Table, Tag } from 'antd';
import { PlusOutlined } from '@ant-design/icons';
import { api, type Person } from './Portal';

type Change = { time:string; actor:string; target:string; action:string };
type Directory = { current:string; version:number; admins:Person[]; candidates:Person[]; readonly:boolean; events:Change[] };

export default function Administrators({preview}:{preview?:(id:string)=>Promise<void>}){
  const {message,modal}=App.useApp();
  const [data,setData]=useState<Directory>();
  const [adding,setAdding]=useState(false);
  const [chosen,setChosen]=useState<string>();
  const [busy,setBusy]=useState(false);
  const load=async()=>{
    try{setData(await api<Directory>('/administrators'));}
    catch(e){message.error((e as Error).message);}
  };
  useEffect(()=>{void load();},[]);
  const change=async(action:'add'|'remove',id:string)=>{
    setBusy(true);
    try{
      await api('/administrators',{id,action,version:data?.version});
      setAdding(false);setChosen(undefined);
      message.success(action==='add'?'已添加超级管理员':'已移除超级管理员');
    }catch(e){message.error((e as Error).message);}
    finally{await load();setBusy(false);}
  };
  const current=data?.admins.find(p=>p.id===data.current);
  return <>
    <Alert type="info" showIcon title={data?.readonly?'当前为只读预览，不能修改授权':'仅门户超级管理员可管理两个空间的访问权和超级管理员名单。不能移除本人，至少保留一名管理员。'}/>
    <div className="cc-sp-list cc-admin-roster">
      <header><h2>超级管理员 · {data?.admins.length??0} 人</h2>
        <Space wrap><Button onClick={load}>刷新</Button>
          <Button type="primary" disabled={!data||data.readonly} icon={<PlusOutlined/>} onClick={()=>setAdding(true)}>添加超级管理员</Button>
        </Space>
      </header>
      <Table<Person> rowKey="id" dataSource={data?.admins} loading={!data} scroll={{x:570}} pagination={false} columns={[
        {title:'姓名',render:(_,r)=><Space><strong>{r.name}</strong>{r.id===current?.id&&<Tag color="green">本人</Tag>}</Space>},
        {title:'所属部门',render:(_,r)=>r.departments.join('、')||'—'},
        {title:'操作',width:190,render:(_,r)=>r.id===current?.id?'当前账号':<Space>
          {preview&&<Button size="small" disabled={data?.readonly} onClick={()=>preview(r.id)}>预览</Button>}
          <Button danger size="small" disabled={busy||data?.readonly||(data?.admins.length??0)<=1} onClick={()=>modal.confirm({
            title:'移除 '+r.name+' 的门户超级管理员权限？',content:'原有空间角色和个人授权将保留。',okText:'确认移除',okButtonProps:{danger:true},cancelText:'取消',
            onOk:()=>change('remove',r.id)
          })}>移除</Button></Space>}
      ]}/>
    </div>
    <div className="cc-sp-list cc-admin-roster">
      <header><h2>门户授权记录</h2><small>按操作时间倒序排列</small></header>
      <Table<Change> dataSource={data?.events.map((e,key)=>({...e,key}))} size="small" scroll={{x:640}} pagination={{pageSize:8,hideOnSinglePage:true}} columns={[
        {title:'时间',dataIndex:'time',width:190},{title:'操作人',dataIndex:'actor'},{title:'授权对象',dataIndex:'target'},{title:'操作内容',dataIndex:'action'}
      ]}/>
    </div>
    <Modal title="添加超级管理员" open={adding} okText="确认添加" cancelText="取消" confirmLoading={busy}
      okButtonProps={{disabled:!chosen}} onCancel={()=>{setChosen(undefined);setAdding(false);}} onOk={()=>chosen&&change('add',chosen)}>
      <p>从钉钉通讯录中选择人员。授权后可管理门户空间权限，并可添加或移除其他超级管理员。</p>
      <Select showSearch optionFilterProp="label" style={{width:'100%'}} value={chosen} placeholder="搜索姓名或部门" onChange={setChosen}
        options={data?.candidates.filter(p=>!data.admins.some(a=>a.id===p.id)).map(p=>({value:p.id,label:[p.name,...p.departments].join(' · ')}))}/>
      <p>此操作不修改驾驶舱角色和统筹模块授权。</p>
    </Modal>
  </>;
}
