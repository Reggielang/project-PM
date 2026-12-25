import { useEffect, useState } from 'react';
import { Alert, App, Button, Card, Checkbox, Input, Select, Space, Spin, Table, Typography } from 'antd';
import { labels } from './menu';
import { api, type Person } from './Portal';

interface Role {
  id: string; version: number; title: string; members: string[]; pages: string[];
  manager?: boolean; editMeetings?: boolean; editConstruction?: boolean; editZeyu?: boolean; readAll?: boolean;
}
const options = Object.entries(labels).filter(([key]) => key !== 'daily').map(([value,label]) => ({value,label}));

export default function Permissions() {
  const [roles, setRoles] = useState<Role[]>([]);
  const [people, setPeople] = useState<Person[]>([]);
  const [draft,setDraft] = useState<Role>();
  const [loading,setLoading] = useState(true);
  const [dirty,setDirty] = useState(false);
  const [query,setQuery] = useState('');
  const { message, modal } = App.useApp();
  const load = async (id?: string) => {
    setLoading(true);
    try {
      const [data,directory] = await Promise.all([api<Role[]>('/rows/roles'),api<Person[]>('/people')]);
      setRoles(data); setPeople(directory); setDraft(data.find(r => r.id === id) || data[0]);
      setDirty(false);
    } catch(e) { message.error((e as Error).message); }
    finally { setLoading(false); }
  };
  useEffect(() => { void load(); }, []);
  useEffect(() => {
    if (!dirty) return;
    const guard = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload',guard);
    return () => window.removeEventListener('beforeunload',guard);
  },[dirty]);
  const select = (role: Role) => {
    const apply = () => { setDraft(role); setDirty(false); setQuery(''); };
    if (dirty) modal.confirm({title:'放弃未保存的修改？',onOk:apply}); else apply();
  };
  const update = (changes: Partial<Role>) => { if (draft) { setDraft({...draft,...changes}); setDirty(true); } };
  const save = async () => {
    if (!draft) return;
    const {id,version,title,members,pages,manager,readAll,editMeetings,editZeyu,editConstruction} = draft;
    if (!title.trim() || roles.some(r => r.id !== id && r.title === title.trim())) {
      message.error('请填写唯一角色名'); return;
    }
    try {
      setLoading(true);
      await api('/save',[{book:'roles',id,version,patch:{title:title.trim(),members,pages,manager,readAll,editMeetings,editZeyu,editConstruction}}]);
      await load(id); message.success('角色权限已保存');
    } catch(e) { message.error((e as Error).message); setLoading(false); }
  };
  const names = new Map(people.map(p => [p.id,p]));
  const members = draft?.members.map(id => names.get(id) || {id,name:id,departments:[]}) || [];
  return <section className="cc-roles">
    <Typography.Paragraph type="secondary">先选角色，再管理成员和统一权限。多个角色和个人授权取并集，仅在统筹中心生效。</Typography.Paragraph>
    {loading ? <Spin/> : <div className="cc-role-grid"><Card title="角色" size="small">
      <Space orientation="vertical" style={{width:'100%'}}>
        {roles.map(r => <Button type="text" block key={r.id} className={'cc-role-item'+(draft?.id===r.id?' selected':'')} onClick={() => select(r)}>
          <strong>{r.title}</strong><span className="cc-role-count">{r.members.length} 人</span></Button>)}
        <Button block onClick={() => select({id:'role-'+Date.now(),title:'',version:0,members:[],pages:[]})}>新增角色</Button>
      </Space></Card>
      <Card title={draft?.title || '角色详情'} size="small">{draft ? <Space orientation="vertical" size="middle" style={{width:'100%'}}>
        <Input aria-label="角色名称" placeholder="角色名称" value={draft.title} onChange={e => update({title:e.target.value})}/>
        <strong>可访问的板块</strong>
        <Checkbox.Group disabled={draft.manager} options={options} value={draft.manager ? options.map(o => o.value) : draft.pages} onChange={pages => update({pages})}/>
        <strong>操作权限</strong>
        <Checkbox checked={!!draft.manager} onChange={e => update({manager:e.target.checked})}>项目管理部管理权限（含日常事项、全部板块和授权）</Checkbox>
        <Checkbox disabled={draft.manager || !draft.pages.includes('meetings')} checked={!!draft.readAll || !!draft.manager} onChange={e => update({readAll:e.target.checked})}>查看全部会议事项</Checkbox>
        <Checkbox disabled={draft.manager || !draft.pages.includes('meetings')} checked={!!draft.editMeetings || !!draft.manager} onChange={e => update({editMeetings:e.target.checked})}>编辑全部会议事项（预计完成时间、进度和最新反馈）</Checkbox>
        <Checkbox disabled={draft.manager || !draft.pages.includes('zeyu')} checked={!!draft.editZeyu || !!draft.manager} onChange={e => update({editZeyu:e.target.checked})}>编辑泽宇进度</Checkbox>
        <Checkbox disabled={draft.manager || !draft.pages.includes('construction')} checked={!!draft.editConstruction || !!draft.manager} onChange={e => update({editConstruction:e.target.checked})}>编辑工程建设项目</Checkbox>
        <Alert type="info" title="会议责任人可反馈本人事项；有编辑全部会议事项权限者可更新全部会议事项的预计完成时间、进度和最新反馈。研发总览与进度只读，项目范围在个人授权中设置。"/>
        <strong>角色成员 · {members.length} 人</strong>
        <Select showSearch optionFilterProp="label" style={{width:'100%'}} placeholder="搜索姓名、部门或账号添加成员" value={null}
          options={people.filter(p => !draft.members.includes(p.id)).map(p => ({value:p.id,label:[p.name,...p.departments,p.id].join(' · ')}))}
          onChange={(id:string) => update({members:[...draft.members,id]})}/>
        <Input.Search allowClear placeholder="筛选当前成员" value={query} onChange={e=>setQuery(e.target.value)}/>
        <Table<Person> rowKey="id" size="small" pagination={{pageSize:6}} dataSource={members.filter(p => [p.name,p.id,...p.departments].join(' ').includes(query))}
          columns={[{title:'姓名',dataIndex:'name'},{title:'部门',render:(_,p)=>p.departments.join('、')},{title:'账号',dataIndex:'id'},
            {title:'操作',render:(_,p)=><Button type="link" danger onClick={()=>update({members:draft.members.filter(id=>id!==p.id)})}>移除</Button>}]}/>
        <Space><Button type="primary" disabled={!dirty} onClick={() => modal.confirm({title:'保存角色权限？',content:'本次保存后该角色所有成员的下一次请求生效。',onOk:save})}>保存角色权限</Button>
          <Button onClick={()=>void load(draft.id)}>重置</Button></Space>
      </Space> : <Alert title="点击新增角色开始配置"/>}</Card>
    </div>}
  </section>;
}
