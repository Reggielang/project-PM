import { useEffect, useState } from 'react';
import { Alert, App, Button, Checkbox, Drawer, Input, Select, Space, Switch, Table, Tag } from 'antd';
import { SearchOutlined } from '@ant-design/icons';
import { api, type Person } from './Portal';
import { labels, type Page } from './menu';

type Member = Person & {
  version:number; center:boolean; portalDisabled:boolean; roles:string[]; pages:Page[];
  directManager:boolean; inherited:Page[]; modules:{ version:number; pages:Page[] };
};
const states = ['全部状态','已开通','未开通','项管关闭','门户禁用','待配页面'];
const status = (r:Member) => r.portalDisabled?4:r.center?(r.pages.length?1:5):r.version?3:2;
const colors = ['','success','default','orange','red','gold'];

export default function CenterAccess({uid}:{uid:string}) {
  const {message} = App.useApp();
  const [members,setMembers] = useState<Member[]>([]);
  const [loading,setLoading] = useState(false);
  const [saving,setSaving] = useState(false);
  const [query,setQuery] = useState('');
  const [group,setGroup] = useState(0);
  const [edit,setEdit] = useState<Member>();
  const [enabled,setEnabled] = useState(false);
  const [pages,setPages] = useState<Page[]>([]);

  async function load() {
    setLoading(true);
    try { setMembers(await api<Member[]>('/space-access')); }
    catch(e) { setMembers([]); message.error((e as Error).message); }
    finally { setLoading(false); }
  }
  useEffect(()=>{void load();},[]);
  const keyword = query.trim().toLowerCase();
  const filtered = members.filter(r=>(!group||group===status(r))&&
    [r.name,r.id,...r.departments].some(field=>field.toLowerCase().includes(keyword)));
  function open(r:Member) {
    setEdit(r);
    setEnabled(r.center);
    setPages(r.modules.pages);
  }
  const inherited = edit?.directManager ? edit.pages : edit?.inherited || [];
  const missing = enabled&&!pages.length&&!inherited.length;
  const changed = edit && enabled && (pages.length!==edit.modules.pages.length||pages.some(p=>!edit.modules.pages.includes(p)));
  async function save() {
    if (!edit || missing) return;
    setSaving(true);
    try {
      await api('/space-access',{id:edit.id,version:edit.version,center:enabled,
        ...(changed?{modules:{version:edit.modules.version,pages}}:{})});
      message.success('统筹空间授权已保存');
      setEdit(undefined);
      await load();
    } catch(e) {
      message.error((e as Error).message);
      setEdit(undefined);
      await load();
    } finally { setSaving(false); }
  }
  return <section>
    <p>可为其他人员开关统筹空间、配置可见页面。门户禁用的账号仅门户超级管理员可重新开启。</p>
    <Space wrap style={{marginBottom:16}}>
      <Input allowClear placeholder="搜索姓名、部门或账号" prefix={<SearchOutlined/>} value={query} onChange={e=>setQuery(e.target.value)}/>
      <Select style={{width:150}} value={group} onChange={setGroup} options={states.map((label,value)=>({label,value}))}/>
      <Button onClick={()=>{setQuery('');setGroup(0);}}>重置</Button>
      <Button loading={loading} onClick={()=>void load()}>刷新</Button>
    </Space>
    <Table<Member> rowKey="id" loading={loading} dataSource={filtered} scroll={{x:860}}
      pagination={{defaultPageSize:10,showTotal:n=>'共 '+n+' 人'}} columns={[
        {title:'姓名',width:125,render:(_,r)=><strong title={r.id}>{r.name}</strong>},
        {title:'所属部门',render:(_,r)=>r.departments.join('、')||'—'},
        {title:'统筹空间',width:120,render:(_,r)=><Tag color={colors[status(r)]}>{states[status(r)]}</Tag>},
        {title:'角色',render:(_,r)=>[...r.roles,...(r.directManager?['个人项管授权']:[])].join('、')||'—'},
        {title:'可见页面',width:'32%',render:(_,r)=>r.center&&r.pages.length?r.pages.map(p=>labels[p]).join('、'):'—'},
        {title:'操作',width:100,fixed:'right',render:(_,r)=>r.id===uid?'本人':
          <Button type="link" disabled={r.portalDisabled} onClick={()=>open(r)}>配置</Button>},
      ]}/>
    <Drawer title="统筹空间授权" open={!!edit} size={480} onClose={()=>!saving&&setEdit(undefined)}
      footer={<Space><Button disabled={saving} onClick={()=>setEdit(undefined)}>取消</Button>
        <Button type="primary" loading={saving} disabled={missing||(!changed&&enabled===edit?.center)} onClick={save}>保存授权</Button></Space>}>
      {edit&&<>
        <h3>{edit.name}</h3><p>{[...edit.departments,edit.id].join(' · ')}</p>
        <div className="cc-sp-box">
          <header><strong>项目管理统筹中心</strong><Switch aria-label="统筹空间开关" checked={enabled} onChange={setEnabled}/></header>
          {enabled?<><p>可见页面</p>
            <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(154px,1fr))',gap:12}}>
              {(Object.keys(labels) as Page[]).filter(k=>k!=='daily'||inherited.includes(k)).map(k=>
                <Checkbox key={k} disabled={inherited.includes(k)} checked={inherited.includes(k)||pages.includes(k)}
                  onChange={e=>setPages(e.target.checked?[...pages,k]:pages.filter(p=>p!==k))}>{labels[k]}</Checkbox>)}
            </div>
            <p>灰色勾选项来自角色、项管权限或会议责任人自动授权。项目范围和编辑权请在「个人授权与项目范围」中配置。</p>
            {missing&&<Alert type="warning" showIcon title="请至少选择一个可见页面"/>}
          </>:<p>关闭后无法进入统筹中心，也不会收到统筹周提醒。原有角色、页面和项目范围保留。</p>}
        </div>
      </>}
    </Drawer>
  </section>;
}
