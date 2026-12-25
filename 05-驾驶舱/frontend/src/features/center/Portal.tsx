import { lazy, Suspense } from 'react';
import { TaskEntry } from './TaskEntry';
import { complete, Panel, exportRows, Heading, Workspace, nowDay } from './Workspace';
import TaskDetail from './MeetingDetail';
import { Tasks, MeetingHome, dailyItem } from './TaskViews';
import { ArrowRightOutlined, AppstoreFilled, SafetyCertificateOutlined, ImportOutlined, PlusOutlined } from '@ant-design/icons';
import { useEffect, useState } from 'react';
import { App, Button, Card, Collapse, Empty, Form, Input, Modal, Result, Select, Space, Spin, Switch, Table, Tag, Typography } from 'antd';
import { centerMenu, labels, type Page } from './menu';
import './portal.css';
import './workspace.css';
import Projects from './Projects';
import Construction, { Weekly, Zeyu } from './Construction';
import Permissions from './Permissions';
import Spaces from './Spaces';
import CenterAccess from './CenterAccess';
import CenterLog from './CenterLog';

export type Context = { displayName?:string; roleNames?:string[]; pages: Page[]; uid: string; manager: boolean; editMeetings: boolean; editZeyu: boolean; editConstruction: boolean; asOf?: string; board: boolean; localPreview?: boolean; spaceAdmin?:boolean; viewLog?:boolean; previewName?:string };
export type Person = { id: string; name: string; departments: string[] };
type Row = Record<string, any>;
type Entry = { book: string; id: string; version: number; patch: Row };
const TrialEngineering=lazy(()=>import('./TrialEngineering'));
const centerName = '项目管理统筹中心';
const books = { ...labels, minutes: '会议纪要整理', access: '个人授权与项目范围' };
const fieldNames: Record<string, string> = {
  basis:'完成依据',finishedAt:'实际完成时间',userId:'授权人员',pages:'可见模块',meetingDate:'会议日期',star:'周会重点',owners:'责任人账号',weekly:'工程周报',start:'计划开始', codes:'研发项目', title: '事项内容', source: '信息来源', names: '责任人', department: '责任部门', priority: '重要级别', due: '预计完成时间',
  status: '状态', progress: '完成进度', feedback: '最新反馈', review: '复核', risk: '风险', area: '区域',
  project: '对应项目', bottleneck: '瓶颈问题', code: '项目编号', name: '项目名称', owner: '负责人', stage: '阶段',
  dept: '部门', goal: '年度目标', planLast: '最新计划', fin: '实际完成', ontime: '按期情况', ms: '里程碑',
  work: '工作内容', plan: '计划', latest: '最新计划', node: '节点', st: '开始', en: '结束', question: '待核实',
  text: '会议原文', minutes: '纪要草稿', note: '备注', assessment: '纳入考核', ppt: 'PPT 展示', category: '类别',
};
export const newEntryId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), v => v.toString(16).padStart(2,'0')).join('');
const feedback = ['due', 'status', 'progress', 'feedback'];
const columns = (keys: string[]) => keys.map(key => ({
  title: fieldNames[key] || key, dataIndex: key, width: ['title','work','feedback'].includes(key) ? 280 : 134,
  render: (value: unknown) => key === 'risk' && value ? <Tag color={value === '严重' ? 'red' : 'orange'}>{String(value)}</Tag> : String(value ?? ''),
}));
export async function api<T>(path: string, body?: unknown): Promise<T> {
  const result = await fetch('/api/center' + path, { cache: 'no-store', ...(body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': body instanceof File ? 'application/octet-stream' : 'application/json' },
    body: body instanceof File ? body : JSON.stringify(body),
  }) });
  if (result.status === 401) location.reload();
  const data = await result.json();
  if (!result.ok) throw Error(typeof data.detail === 'string' ? data.detail : '提交失败，请检查内容');
  return data;
}
function match(patch: Row, people: Person[]) {
  const names = String(patch.names || '').split(/[、,，；;\s]+/).map(n => n.replace(/^@/, '')).filter(Boolean);
  const owners: string[] = [];
  const missing: string[] = [];
  for (const name of names) {
    const found = people.filter(p => p.name === name);
    if (found.length === 1) owners.push(found[0].id);
    else missing.push(name);
  }
  return { ...patch, owners, question: [patch.question, missing.length ? '请核对人员 ' + missing.join('、') : ''].filter(Boolean).join('，') };
}

function SheetView({book}: {book:string}) {
  const [sheets,setSheets] = useState<Record<string,string[][]>>({});
  const [name,setName] = useState('');
  useEffect(() => { void api<Record<string,string[][]>>('/sheets/'+book).then(data => {setSheets(data); setName(Object.keys(data)[0]);}); },[book]);
  const rows = sheets[name] || [];
  return <details><summary>原工作表 · 只读</summary>
    <Select style={{width:350}} value={name} options={Object.keys(sheets).map(value=>({value}))} onChange={setName}/>
    <Table<string[]> size="small" key={name} rowKey={(_,i)=>String(i)} scroll={{x:'max-content',y:480}}
      pagination={{pageSize:20}} dataSource={rows} showHeader={false}
      columns={Array.from({length:Math.max(0,...rows.map(r=>r.length))},(_,i)=>({width:i===0?110:190,render:(_:unknown,r:string[])=>r[i]}))}/>
  </details>;
}

function Workbench({ ctx, page, changed }: { changed:()=>void; ctx: Context; page: Page }) {
  const { message } = App.useApp();
  const [book, setBook] = useState<string>(location.hash.split('/')[0] === '#individual' ? 'access' : ctx.manager&&location.hash==='#meetings/minutes'?'minutes':page);
  const [asOf,setAsOf]=useState(nowDay);
  const [meetingList,setMeetingList]=useState(!!location.hash.split('/')[1] || !ctx.manager);
  const [minutesCount,setMinutesCount]=useState(0);
  const [rows, setRows] = useState<Row[]>([]);
  const [people, setPeople] = useState<Person[]>([]);
  const [links, setLinks] = useState<Row[]>([]);
  const [active, setActive] = useState<Row>();
  const [preview, setPreview] = useState<Entry[]>([]);
  const [selected, setSelected] = useState<React.Key[]>([]);
  const [adding,setAdding]=useState(false);
  const [paste,setPaste]=useState<string>();
  const [recycle,setRecycle]=useState<Row[]>();
  const [responsible,setResponsible]=useState(''),[onlyOpen,setOnlyOpen]=useState(false);
  const [plan,setPlan]=useState('');
  const [code,setCode]=useState('');
  const [expanded,setExpanded]=useState<string[]>([]);
  const [day,setDay]=useState('');
  const [search, setSearch] = useState('');
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const [form] = Form.useForm();
  const projectPage=ctx.pages.includes('overview')?'overview':ctx.pages.includes('progress')?'progress':'';
  const project = book === 'overview' || book === 'progress';
  const empty = ['launch', 'optimization'].includes(book);
  const manager = ctx.manager;
  const task=book==='meetings'||book==='daily';
  const engineering = book === 'construction';
  const [catalog,setCatalog] = useState<Row[]>([]);
  const editable = manager || (engineering && ctx.editConstruction) || (book === 'zeyu' && ctx.editZeyu);
  const directory = people.map(p => ({ value: p.id, label: p.name + ' · ' + p.departments.join(' / ') + ' · ' + p.id }));
  const error = (e: Error) => message.error(e.message);
  useEffect(() => {
    let stale = false;
    if (!project && !(task && revision)) { setRows([]); setLinks([]); }
    setSearch('');
    if (empty) return;
    if (manager && book==='meetings') api<Row[]>('/rows/minutes').then(data=>{if(!stale)setMinutesCount(data.length);}).catch(error);
    const fetchRows = (key: string) => api<Row[]>('/rows/' + key);
    setBusy(true);
    Promise.all([fetchRows(book), ...(['meetings','zeyu','construction','daily','overview'] as Page[]).filter(k => project && k!==book && ctx.pages.includes(k)).map(async k => (await fetchRows(k)).map(r => ({...r,book:k})))])
      .then(([data, ...related]) => { if (!stale) { const flat:Row[]=related.flat();
        const goals=new Map(flat.filter(r=>r.book==='overview').map(r=>[r.code,r.goals]));
        const items=book==='daily'?data.map(dailyItem):data;
        setRows(book==='progress'?items.map(r=>({...r,goals:goals.get(r.code)||r.goals||[]})):items);
        setLinks(flat.filter(r=>r.book!=='overview'));
        const deepLink = location.hash.split('/')[1];
        if(book==='access'&&deepLink&&!revision){
          const userId=decodeURIComponent(deepLink);
          open(data.find(r=>r.userId===userId)||{userId,pages:[]});
        }
        if (!project && deepLink && deepLink!=="tasks" && !revision && book === page) {
          const row = items.find(r => r.id === decodeURIComponent(deepLink));
          if (row) open(row); else message.error('无权查看或记录已变更');
        } } })
      .catch(error).finally(() => { if (!stale) setBusy(false); });
    return () => { stale = true; };
  }, [book, revision]);
  useEffect(() => { if (manager) api<Person[]>('/people').then(setPeople).catch(error); }, [manager]);
  useEffect(() => {
    if (project || empty || !editable) return;
    const read = ctx.pages.includes('overview') ? 'overview' : ctx.pages.includes('progress') ? 'progress' : '';
    if (read) api<Row[]>('/rows/'+read).then(setCatalog).catch(error);
  },[book]);
  const fields = engineering ? ['source','area','title','names','start','due','finishedAt','status','progress','feedback','bottleneck','note'] : book === 'minutes' ? ['source','title','meetingDate','text','minutes'] : book === 'zeyu'
    ? ['area','project','title','names','start','status','progress','due','feedback','bottleneck','note']
    : ['title','source','department','names','priority','category',...feedback,'finishedAt','basis','assessment','note'];
  const canEditItem = (row:Row)=>book==='meetings'
    ? (!!ctx.editMeetings||!!row.owners?.includes(ctx.uid))
    : book==='daily'&&!!row.owners?.includes(ctx.uid);
  const canEditCell = (row:Row, field:string) => {
    if (ctx.previewName || !task) return false;
    const own = !!row.owners?.includes(ctx.uid);
    if (book === 'daily') return manager || (own && ['due','status','progress','feedback'].includes(field));
    if (manager) return field !== 'source';
    return book === 'meetings' && (!!ctx.editMeetings || own) &&
      ['due','status','progress','feedback'].includes(field);
  };
  const open = (row: Row) => {
    if(!task){form.resetFields(); form.setFieldsValue(row);}
    setActive(row); if(book==='minutes')document.getElementById('cc-minutes')?.scrollIntoView(); };
  const save = async (batch: Entry[], onSaved?:()=>void) => {
    setBusy(true);
    try {
      await api('/save', batch);
      onSaved?.();
      if(book==='minutes')form.resetFields();
      setActive(undefined); setAdding(false); setPreview([]); setRecycle(undefined); changed(); setRevision(r => r + 1); message.success('已保存');
    } catch (e) { error(e as Error); } finally { setBusy(false); }
  };
  const entry = (values: Row): Entry => {
    const id = active?.id || (book === 'access' ? values.userId : newEntryId());
    if (book === 'meetings' && manager && values.owners) {
      values.names = values.owners.map((id: string) => people.find(p => p.id === id)?.name || id).join('、');
    }
    if (book === 'access') values.codes = values.limited ? (values.codes || []) : [];
    else if (values.codes && JSON.stringify(active?.codes || []) !== JSON.stringify(values.codes)) values.linkSource='人工关联';
    return { book, id, version: active?.version || 0, patch: values };
  };
  const showPreview = (items: Entry[]) => {
    if (!items.length) { message.warning('没有可导入的记录'); return; }
    setPreview(items.map(item => ({ ...item, patch: match(item.patch, people) })));
    setSelected([]);
  };
  const upload = async (file: File) => {
    if(book==='minutes'&&/\.(txt|json)$/i.test(file.name)){
      const text=await file.text();
      if(file.name.endsWith('.txt'))return open({title:file.name,text});
      const doc=JSON.parse(text);
      if(!doc||typeof doc.minutes!=='string'||!Array.isArray(doc.items)||doc.items.some((r:Row)=>typeof r?.title!=='string'))throw Error('请导入包含 minutes 和 items 的纪要 JSON');
      return open({title:String(doc.title||file.name),minutes:doc.minutes,items:doc.items.map((r:Row)=>Object.fromEntries(['title','names','department','due','question'].map(k=>[k,String(r[k]||'')])))});
    }
    const data = await api<any>('/preview/' + book + '?filename=' + encodeURIComponent(file.name), file);
    if (book === 'minutes') open({title: file.name, text: data.text});
    else showPreview(data);
  };
  const generate = async (extract=false) => {
    const material=form.getFieldValue(extract?'minutes':'text');
    if(!material?.trim())return message.warning(extract?'请先填写纪要':'请先填写会议原文');
    setBusy(true);
    try {
      const draft = await api<Row>('/draft', {text: [form.getFieldValue('title'),form.getFieldValue('meetingDate'),material].filter(Boolean).join('\n')});
      form.setFieldsValue({minutes: extract?material:draft.minutes, items: draft.items});
    } catch (e) { error(e as Error); } finally { setBusy(false); }
  };
  const push = async () => {
    const values = await form.validateFields().catch(()=>null);
    if(!values)return;
    const source = entry(values);
    setActive({ ...active, id: source.id });
    const existing=await Promise.all([api<Row[]>('/rows/meetings'),api<Row[]>('/recycle/meetings')]).then(([rows,removed])=>rows.concat(removed)).catch(e=>{error(e);return null;});
    if(!existing)return;
    const identity=(r:Row)=>JSON.stringify([String(r.title||'').trim(),r.names||'',r.department||'',r.due||'']);
    const titles=new Set(existing.filter(r=>r.minutesId===source.id||r.id.startsWith(source.id+'-')).map(identity));
    const pending:Entry[]=[];
    for(const item of values.items||[]){
      const title=item.title.trim();
      if(titles.has(identity(item)))continue;
      titles.add(identity(item));
      pending.push({book:'meetings',id:source.id+'-'+newEntryId(),version:0,patch:{...item,title,minutesId:source.id,codes:[],meetingDate:values.meetingDate,source:[values.source,values.meetingDate,values.title].filter(Boolean).join(' · ')}});
    }
    if(!pending.length)return message.warning('没有新增跟进事项，请检查空项和已提交事项');
    showPreview(pending);
  };
  const home=book==='meetings'&&!meetingList;
  const data = rows.filter(r => (!onlyOpen||!complete(r))&&String(r.names||'').includes(responsible)&&(!plan||!!r.civil===(plan==='civil'))&&(!search||JSON.stringify(r).includes(search))&&
    (book!=='minutes'||((!code||r.codes?.includes(code))&&(!day||r.meetingDate===day))));
  if(book==='minutes')data.sort((a,b)=>String(b.meetingDate||'').localeCompare(a.meetingDate||''));
  const actions=<>
    {manager&&task&&<>
      <Button onClick={()=>setPaste('')}>批量粘贴</Button>
      <Button onClick={()=>api<Row[]>('/recycle/'+book).then(setRecycle).catch(error)}>回收站</Button>
    </>}
    {book==='zeyu'&&<Button onClick={()=>exportRows('泽宇进度',data,{area:'区域',project:'项目',title:'工作内容',names:'责任人',due:'预计完成',status:'状态',progress:'进度',feedback:'反馈',bottleneck:'瓶颈'})}>导出进度</Button>}
    {page==='meetings' && manager && <Button onClick={()=>{setBook('meetings');setMeetingList(false);location.hash='meetings';}}>会议事项总览</Button>}
    {editable && <Button type="primary" icon={<PlusOutlined/>} onClick={()=>task?setAdding(true):open(book==='zeyu'?{civil:plan==='civil'}:{})}>{book==='minutes'?'整理纪要':book==='access'?'新增授权':'新增事项'}</Button>}
    {manager && book!=='access' && <label className="pm-import"><ImportOutlined/> 导入{book==='minutes'?'纪要':'工作簿'}<input hidden type="file" accept={book==='minutes'?'.docx,.txt,.json':'.xlsx'} onChange={e=>{const f=e.target.files?.[0]; if(f) upload(f).catch(error);e.target.value='';}}/></label>}
  </>;
  const tableFields = book === 'access' ? ['userId','pages','codes']
    : book === 'zeyu' ? ['area','project','codes',...fields.slice(2)] : ['title','source','codes','names','due','risk','status','progress','feedback','review'];
  const editor=(
      <Form form={form} initialValues={book==="minutes"?{source:"研发月例会"}:undefined} layout="vertical" preserve={false} onFinish={v => save([entry(v)])}>
        {book === 'access' ? <>
          <Form.Item name="userId" label="钉钉账号" rules={[{required:true}]}><Select disabled={!!active?.id} showSearch optionFilterProp="label" options={directory}/></Form.Item>
          <Form.Item name="pages" label="可见模块（清空并关闭管理权限可撤权）"><Select mode="multiple" options={centerMenu(ctx.pages).filter(i => i.key !== 'daily').map(i => ({value:i.key,label:i.label}))}/></Form.Item>
          {Object.entries({manager:'项目管理部管理权限', readAll:'查看全部会议事项', editMeetings:'编辑全部会议事项（预计完成时间、进度和最新反馈）', editZeyu:'编辑泽宇进度', editConstruction:'编辑工程建设项目', limited:'仅查看指定研发项目'}).map(([k,l]) => <Form.Item key={k} name={k} label={l} valuePropName="checked"><Switch/></Form.Item>)}
          <Form.Item noStyle shouldUpdate={(prev, cur) => prev.limited !== cur.limited}>
            {({getFieldValue}) => getFieldValue('limited') && <Form.Item name="codes" label="指定研发项目" rules={[{required:true, message:'请选择至少一个研发项目'}]}>
              <Select mode="multiple" showSearch optionFilterProp="label" placeholder="搜索并选择项目" options={catalog.map(r => ({value:r.code, label:r.code+' · '+r.name}))}/>
            </Form.Item>}
          </Form.Item>
        </> : <div className={book==='minutes'?'cc-minutes-grid':'cc-edit-grid'}>{fields.filter(k => editable || engineering || book === 'zeyu' || feedback.includes(k)).map(k =>
          <Form.Item className={(['text','minutes','feedback','note','bottleneck'].includes(k)||k==='title'&&book!=='minutes')?'cc-wide':''} key={k} name={k} label={book==='minutes'&&k==='title'?'会议标题':engineering ? ({title:'工作内容',source:'工作表',area:'工程分类'} as Record<string,string>)[k] || fieldNames[k] : fieldNames[k]} rules={[{required:k === 'title'|| (engineering && k==='source')}]}>
            {book==='minutes'&&k==='source'?<Select options={['研发月例会','生产月例会','项目专项会议','其他会议'].map(value=>({value}))}/>:k==='meetingDate'?<Input type="date"/>:k==='status' ? <Select disabled={!editable&&!active?.owners?.includes(ctx.uid)} options={Array.from(new Set(['未启动','进行中','受阻','暂停','已完成','已关闭','关闭',...rows.map(r=>r.status).filter(Boolean)])).map(value=>({value}))}/> : k === 'review' ? <Select options={['待复核','通过','退回补充'].map(value => ({value}))}/> : <Input.TextArea placeholder={k === 'due' ? 'YYYY-MM-DD' : undefined} disabled={!editable && (book !== 'meetings' || !active?.owners?.includes(ctx.uid))} autoSize={{minRows:['minutes','text'].includes(k)?6:1,maxRows:12}}/>}
          </Form.Item>)}</div>}
        {book === 'minutes' && <>
          <Form.Item shouldUpdate noStyle>{()=>form.getFieldValue('minutes')?<details className="cc-minute-preview"><summary>查看并复制纪要</summary><Typography.Paragraph copyable style={{whiteSpace:'pre-wrap'}}>{form.getFieldValue('minutes')}</Typography.Paragraph></details>:null}</Form.Item>
          <Form.List name="items">{(items,{add,remove})=><>
            <Space><strong>跟进事项 · {items.length}</strong><Button onClick={()=>add({})}>添加事项</Button><Button loading={busy} onClick={()=>generate(true)}>从纪要重新提取</Button></Space>
            {items.map(({key,name})=><div className="cc-candidate" key={key}>{['title','names','department','due','question'].map(field=><Form.Item key={field} label={fieldNames[field]} name={[name,field]} rules={[{required:field==='title',whitespace:true}]}><Input/></Form.Item>)}<Button danger onClick={()=>remove(name)}>移除</Button></div>)}
          </>}</Form.List>
        </>}
        {book==='zeyu'&&<Form.Item name="civil" label="土建验收计划" valuePropName="checked"><Switch disabled={!editable}/></Form.Item>}
        {(engineering||book==='zeyu') && <Form.Item name="star"  label="周会重点" valuePropName="checked"><Switch disabled={!editable}/></Form.Item>}
        {editable && ['access','minutes','zeyu','construction'].includes(book) && <Form.Item name="codes" dependencies={['source']} rules={[({getFieldValue})=>({validator:(_,v)=>book==='minutes'&&getFieldValue('source')==='项目专项会议'&&!v?.length?Promise.reject(new Error('请关联专项会议项目')):Promise.resolve()})]} label="确认关联的研发项目编号"><Select mode={catalog.length && book!=='access'?'multiple':'tags'} options={catalog.map(r=>({value:r.code,label:r.code+' · '+r.name}))} optionFilterProp="label" tokenSeparators={['、',',']}/></Form.Item>}
        {book==='minutes'&&<Space wrap>
          <Button loading={busy} onClick={()=>generate()}>生成纪要草稿</Button>
          <Button loading={busy} onClick={()=>form.submit()}>仅保存纪要</Button>
          <Button type="primary" loading={busy} onClick={push}>选择跟进事项</Button>
        </Space>}
        {active?.original && <details><summary>原表及历次进度</summary>{Object.entries(active.original).map(([k,v]) => <p key={k}>{k}　{String(v)}</p>)}</details>}
        {active?.history && <details><summary>变更记录</summary>{active.history.map((h:Row,i:number) => <p key={i}>{h.time}　{h.actor}　{Object.keys(h.new).filter(k=>JSON.stringify(h.old?.[k])!==JSON.stringify(h.new[k])).map(k=><span style={{display:'block'}} key={k}>{fieldNames[k]||k}　{String(h.old?.[k]??'—')} → {String(h.new[k]??'—')}</span>)}</p>)}</details>}
      </Form>
  );
  return <>
    {project ? <Projects asOf={asOf} setAsOf={setAsOf} manage={manager} rows={rows} links={links} page={book} busy={busy} refresh={()=>setRevision(r=>r+1)}/> :
      home ? <><Heading title="会议事项总览" book="home" asOf={asOf} setAsOf={setAsOf}/>
        <MeetingHome manage={manager} rows={rows} minutes={minutesCount} asOf={asOf} refresh={()=>setRevision(r=>r+1)}
          go={minutes=>{if(minutes)location.hash='meetings/minutes';else location.hash='meetings/tasks';}}/></> :
      task ? <Tasks daily={book==='daily'} rows={rows} actions={actions} asOf={asOf} setAsOf={setAsOf} open={open}
        busy={busy} canEdit={canEditCell} people={people}
        saveRow={(r,patch,done)=>save([{book,id:r.id,version:r.version,patch}],done)}
        remove={manager&&!ctx.previewName?r=>save([{book,id:r.id,version:r.version,patch:{removed:true}}]):undefined}/> :
      <>{!engineering&&<Heading title={books[book as keyof typeof books]} book={book} asOf={asOf} setAsOf={setAsOf}>{!engineering&&!empty&&book!=='zeyu'&&actions}</Heading>}
      {engineering ? <Suspense fallback={<Spin/>}><TrialEngineering asOf={asOf} changeDate={setAsOf} manager={manager&&!ctx.previewName} editable={editable&&!ctx.previewName}>
        <Construction asOf={asOf} rows={rows} busy={busy} open={open} manager={manager} editable={editable} upload={upload} refresh={()=>setRevision(r=>r+1)}/>
        {ctx.localPreview&&<div className="cc-panel center-tools" id="cc-sheets"><SheetView book={book}/></div>}
      </TrialEngineering></Suspense> :
      empty ? <Card><Empty description="底单整理中" /></Card> : <>
      {book==='minutes'&&<div id="cc-minutes"><Panel title={active?.id?'编辑纪要':'整理会议内容'} extra="支持 Word、TXT 和纪要 JSON 导入">
        <div className="cc-minutes-body"><p>录入会议笔记或转写稿，核对纪要与行动项后选择跟进事项。点击生成或重新提取才会将会议标题、日期和所选正文发送至驾驶舱模型。</p>
          {editor}
        </div>
      </Panel><h3>历史纪要</h3></div>}
      {book==='zeyu' && <Zeyu rows={rows} asOf={asOf} refresh={()=>setRevision(r=>r+1)} choose={key=>{setSearch('');setOnlyOpen(false);setResponsible('');setPlan(key);}}/>}
      {book==='zeyu'&&<Weekly rows={rows} editable={editable} book={book} date={asOf} refresh={()=>setRevision(r=>r+1)}/>}
      <div className="cc-panel" id="cc-list"><div className="center-tools"><Input.Search value={search} placeholder="搜索编号、内容或人员" allowClear style={{width:260}} onChange={e => setSearch(e.target.value)} />
        {book==='zeyu'&&<>
          <Input style={{width:170}} allowClear value={responsible} placeholder="负责人姓名关键词" onChange={e=>setResponsible(e.target.value)}/>
          <Button type={onlyOpen?'primary':'default'} onClick={()=>setOnlyOpen(!onlyOpen)}>仅看未完成</Button>
          <small>匹配 {data.length} 条 · 未完成 {data.filter(r=>!complete(r)).length} 条</small>
        </>}
        {book==='zeyu'&&<Select style={{width:165}} value={plan} onChange={setPlan} options={[{value:'',label:'全部计划'},{value:'main',label:'泽宇工程建设进度表'},{value:'civil',label:'土建验收计划'}]}/>}
        {book==='minutes'&&<>
          <Select allowClear showSearch optionFilterProp="label" placeholder="按专项项目查看" style={{width:240}} options={catalog.map(r=>({label:r.code+' · '+r.name,value:r.code}))} onChange={v=>setCode(v||'')}/>
          <Input type="date" style={{width:160}} value={day} onChange={e=>setDay(e.target.value)}/>
        </>}
        <Button onClick={() => setRevision(r => r + 1)}>刷新</Button>{book==='zeyu'&&actions}
      </div>
      {book==='minutes'?<>
        <div className="center-tools">
          <strong>{data.length} 场会议</strong>
          <Button onClick={()=>setExpanded(data.map(r=>r.id))}>展开全部</Button>
          <Button onClick={()=>setExpanded([])}>收起全部</Button>
          {code&&<Button href={'#meetings/tasks/project/'+encodeURIComponent(code)}>查看本项目全部事项</Button>}
        </div>
        {!data.length?<Empty description="当前筛选无会议纪要"/>:<Collapse activeKey={expanded} onChange={setExpanded} items={data.map(r=>({
          key:r.id,label:[r.meetingDate||'日期未填',r.source,r.codes?.join('、'),r.title].filter(Boolean).join('　·　'),
          children:<><Typography.Paragraph copyable style={{whiteSpace:'pre-wrap'}}>{r.minutes}</Typography.Paragraph>
            <Space><Button onClick={()=>open(r)}>编辑纪要</Button><Button href={'#meetings/tasks/session/'+encodeURIComponent(r.id)}>查看本场事项</Button></Space></>
        }))}/>}
      </>:<Table<Row> loading={busy} size="small" rowKey="id" dataSource={data} scroll={{x:'max-content'}}
        columns={[{title:'操作', fixed:'left', width:90, render: (_, row) => <Button type="link" onClick={() => open(row)}>详情</Button>}, ...columns(tableFields).map(c=>book==='access'?{...c,render:(value:any)=>c.dataIndex==='userId'?directory.find(p=>p.value===value)?.label||value:c.dataIndex==='pages'?value?.map((k:Page)=>labels[k]).join('、')||'无直接授权':value?.join('、')||'—'}:c.dataIndex==='codes'?{...c,render:(codes:string[])=><Space wrap>{codes?.map(code=><a key={code} href={'#'+(ctx.pages.includes('overview')?'overview':'progress')+'/'+encodeURIComponent(code)}>{code}</a>)}</Space>}:c)]} />}
      </div></>}
      {ctx.localPreview && book==='zeyu' && <div className="cc-panel center-tools" id="cc-sheets"><SheetView book={book}/></div>}
      </>}
    {manager&&task&&<>
      {adding&&<TaskEntry daily={book==='daily'} rows={rows} close={()=>setAdding(false)} review={items=>showPreview(items.map(patch=>({id:newEntryId(),book,patch,version:0})))}/>}
      <Modal title="批量粘贴事项" open={paste!==undefined} onCancel={()=>setPaste(undefined)} okText="核对事项" onOk={()=>{
        const lines=paste?.split(/\r?\n/).filter(line=>line.trim())||[];
        if(!lines.length||lines.some(line=>!line.split('\t')[0].trim()||line.split('\t').length>5))return message.warning('请核对事项内容及列数');
        showPreview(lines.map(line=>{
          const [title,names='',department='',due='',source='']=line.split('\t').map(x=>x.trim());
          return {book,id:newEntryId(),version:0,patch:{title,names,department,due,source}};
        }));setPaste(undefined);
      }}>
        <p>每行一项，可直接复制 Excel 单元格。按事项内容、责任人、责任部门、预计完成、来源排列，不含表头。</p>
        <Input.TextArea aria-label="粘贴事项" rows={10} value={paste} onChange={e=>setPaste(e.target.value)}/>
      </Modal>
      <Modal title="回收站" open={!!recycle} footer={null} onCancel={()=>setRecycle(undefined)}>
        <Table<Row> rowKey="id" dataSource={recycle} columns={[{title:'事项内容',dataIndex:'title'},{title:'操作',render:(_,r)=><Button loading={busy} onClick={()=>save([{book,id:r.id,version:r.version,patch:{removed:false}}])}>恢复</Button>}]}/>
      </Modal>
    </>}
    {task&&active&&<TaskDetail daily={book==='daily'} projectPage={projectPage} key={active.id} row={active} asOf={asOf} busy={busy}
      manager={manager&&!ctx.previewName} owner={!ctx.previewName&&canEditItem(active)}
      catalog={catalog} directory={directory} close={()=>setActive(undefined)} submit={patch=>save([entry(patch)])}/>}
    {!project && book!=='minutes' && !task && <Modal forceRender width={840} title={active?.name || books[book as keyof typeof books]} open={!!active} onCancel={() => setActive(undefined)}
      footer={!editable ? null :
        <Button type="primary" loading={busy} onClick={() => form.submit()}>保存</Button>}>
      {!project && !editable && <p>{active?.title || active?.project}</p>}
      {editor}
    </Modal>}
    <Modal title="核对并勾选需要保存的记录" width={1000} open={!!preview.length} onCancel={() => setPreview([])} confirmLoading={busy}
      okButtonProps={{disabled:!selected.length}} onOk={() => {
        const picked = preview.filter(r => selected.includes(r.id)).map(r=>{
          if(!r.patch.owners?.length||!['daily','meetings'].includes(r.book))return r;
          const names=r.patch.owners.map((id:string)=>people.find(p=>p.id===id)?.name||id).join('、');
          return {...r,patch:{...r.patch,names}};
        });
        void save(book === 'minutes' ? [entry(form.getFieldsValue()), ...picked] : picked);
      }}>
      <Table<Entry> rowKey="id" size="small" dataSource={preview} rowSelection={{selectedRowKeys:selected,onChange:setSelected}}
        columns={[{title:'内容',render:(_,r) => r.patch.title},{title:'原责任人',render:(_,r) => r.patch.names},
          {title:'日期',render:(_,r) => r.patch.due},{title:'待核实',render:(_,r) => r.patch.question},
          {title:'确认人员',width:250,render:(_,r) => <Select style={{width:'100%'}} mode="multiple" optionFilterProp="label" options={directory} value={r.patch.owners}
            onChange={owners => setPreview(prev => prev.map(item => item === r ? {...item,patch:{...item.patch,owners}}:item))}/>}]}/>
    </Modal>
  </>;
}

export default function Portal() {
  const [revision,revise]=useState(0);
  const [ctx, setContext] = useState<Context>();
  const [error, setError] = useState('');
  const choose=new URLSearchParams(location.search).get('choose')==='1';
  const [hash, setHash] = useState(() => {
    const saved=sessionStorage.getItem('pm-portal-target');
    sessionStorage.removeItem('pm-portal-target');
    if(!location.hash&&saved&&/^#(meetings|daily)\//.test(saved))history.replaceState(null,'','/portal'+saved);
    return location.hash;
  });
  useEffect(() => {
    api<Context>('').then(setContext).catch(e => setError(e.message));
    const update = () => setHash(location.hash);
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, []);
  useEffect(()=>{
    if(!ctx||ctx.spaceAdmin||hash||!ctx.board||ctx.pages.length||choose)return;
    location.replace('/?space=board');
  },[ctx,hash,choose]);
  if (error) return <Result status="error" title={error}/>;
  if (!ctx) return <Spin fullscreen/>;
  const menu = centerMenu(ctx.pages);
  const logAccess=ctx.viewLog&&!ctx.previewName;
  if(hash==='#log'&&logAccess)return <Workspace ctx={ctx} page="log" revision={revision}><CenterLog/></Workspace>;
  if(['#spaces','#spaces/admins'].includes(hash)&&ctx.spaceAdmin)return <Spaces tab={hash==='#spaces/admins'?'admins':'members'} local={!!ctx.localPreview} manager={ctx.manager} readonly={!!ctx.previewName}/>;
  if(!hash&&!ctx.spaceAdmin&&!choose){
    if(!ctx.board&&!menu.length)return <Result status="403" title="暂无访问权限" subTitle="请联系管理员开通空间和模块权限"/>;
    if(ctx.board&&!menu.length)return <Spin fullscreen/>;
    if(!ctx.board&&menu.length)return <Workspace ctx={ctx} page={menu[0].key} revision={revision}>
      <Workbench key={hash} page={menu[0].key} ctx={ctx} changed={()=>revise(n=>n+1)}/>
    </Workspace>;
  }
  if (!hash) return <main className="center-welcome"><div>
    <header className="cc-portal-head">
      <div><div className="cc-portal-caption"><AppstoreFilled/> PROJECT MANAGEMENT</div><h1>项目管理工作空间</h1></div>
      {ctx.spaceAdmin&&<Button href="#spaces" icon={<SafetyCertificateOutlined/>}>空间权限管理</Button>}
    </header>
    <div className="center-choices">
      {[
        {title:'一所项目管理驾驶舱',description:'查看研发项目总览、年度目标与关键节点。',action:'进入驾驶舱',enabled:ctx.board,url:'/?space=board'},
        {title:centerName,description:!menu.length&&logAccess?'查看统筹中心系统日志。':'工程建设、IT、上市筹备等项目总览、瓶颈；会议决议落地',action:'进入统筹中心',enabled:!!menu.length||!!logAccess,url:'#'+(menu[0]?.key||'log')},
      ].map(({title,description,action,enabled,url})=><a className="cc-space-entry" key={title} aria-label={action}
        href={enabled?url:undefined} aria-disabled={!enabled}>
        <div className="cc-space-art" aria-hidden="true"/>
        <div className="cc-space-text"><h2>{title}</h2><p>{description}</p>
          <span>{enabled?action:'暂无访问权限'}{enabled&&<ArrowRightOutlined/>}</span>
        </div>
      </a>)}
    </div>
  </div></main>;
  if (ctx.manager && (['#permissions','#individual','#space-access'].includes(hash)||ctx.spaceAdmin&&hash.startsWith('#individual/'))) return <Workspace ctx={ctx} page="permissions" revision={revision}>
    <Heading title="权限配置中心" book="permissions" asOf={nowDay()} setAsOf={()=>{}}/>
    <div className="cc-panel cc-admin">
      <Space wrap className="cc-admin-tabs">{ctx.spaceAdmin&&<Button href="#spaces">空间权限管理</Button>}{[['#permissions','角色权限管理'],['#individual','个人授权与项目范围'],['#space-access','统筹空间访问']].map(([url,title])=>
        <Button key={url} type={hash.split('/')[0]===url?'primary':'text'} href={url}>{title}</Button>)}</Space>
      {hash==='#permissions'?<Permissions/>:hash==='#space-access'?<CenterAccess uid={ctx.uid}/>:<Workbench key={hash} page="overview" ctx={ctx} changed={()=>revise(n=>n+1)}/>}
    </div>
  </Workspace>;
  const page = menu.find(i => i.key === hash.slice(1).split('/')[0])?.key;
  if (!page) return <Result status="403" title="无权查看该板块" extra={<Button href="/portal">返回门户</Button>}/>;
  return <Workspace ctx={ctx} page={page} revision={revision}>
    <Workbench key={hash} page={page} ctx={ctx} changed={()=>revise(n=>n+1)}/>
  </Workspace>;
}
