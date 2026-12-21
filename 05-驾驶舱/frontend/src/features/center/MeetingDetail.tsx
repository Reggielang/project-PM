import { App, Button, Drawer, Form, Input, Select, Space, Switch } from 'antd';
import { SaveOutlined } from '@ant-design/icons';
import { complete, late, type Row } from './Workspace';
import { meetingType, sourceType } from './TaskViews';
import { FeedbackEditor, FeedbackText, useFeedback } from './MeetingFeedback';
import './meeting-detail.css';

type Props = {
  daily:boolean; row:Row; asOf:string; manager:boolean; owner:boolean; busy:boolean; projectPage:string;
  catalog:Row[]; directory:{value:string;label:string}[];
  close:()=>void; submit:(patch:Row)=>Promise<void>;
};
const options = (values:string[])=>values.map(value=>({value,label:value||'未标记'}));
const changeLabels:Record<string,string> = {
  title:'事项内容',category:'事项分类 / 主题',names:'责任人',department:'责任部门',due:'预计完成时间',originalDue:'原计划完成时间',
  status:'当前状态',progress:'完成进度',feedback:'最新反馈',codes:'研发项目编号',note:'备注',priority:'重要级别',
  owners:'责任人账号',assessment:'绩效考核',review:'复核',question:'待核实',ppt:'PPT 展示',source:'来源',basis:'完成依据',
  meetingDate:'会议日期',finishedAt:'实际完成时间',star:'标星重点',removed:'删除',linkSource:'关联来源',
};
export default function TaskDetail({daily,row,asOf,manager,owner,busy,projectPage,catalog,directory,close,submit}:Props){
  const {message}=App.useApp();
  const {editing,edit,patch:feedbackPatch,editor}=useFeedback(row);
  const [form]=Form.useForm();
  const canEdit=manager||(!daily&&owner);
  const history:Row[] = row.history||[];
  const lastFeedback = history.filter(h=>h.new.feedback!==undefined&&h.new.feedback!==h.old?.feedback).at(-1);
  const originalDue = row.originalDue??history.find(h=>h.old?.due!=null&&h.old.due!==h.new.due)?.old.due??row.due;
  const progress = String(row.progress??'').replace(/%$/,'');
  const percent = Number.isFinite(+progress)?Math.min(100,Math.max(0,Math.round(+progress*(!String(row.progress).includes('%')&&+progress<=1?100:1)))):0;
  const initial = {...row,originalDue,progress:progress===''?'':String(percent),due:row.due===originalDue?'':row.due};
  const original = Object.entries(row.original||{}).filter(([label,v])=>v&&/进度|反馈|^\d{4}[./-]/.test(label)&&!['完成进度','进度详情'].includes(label));
  const state = complete(row)?'已完成':late(row,asOf)?'已延期':row.status||(daily&&row.feedback?'未标记':'待反馈');
  function update(values:Row) {
    const patch:Row={};
    for(const key of Object.keys(values)){
      if(form.isFieldTouched(key)&&JSON.stringify(values[key])!==JSON.stringify(initial[key as keyof typeof initial]))patch[key]=values[key];
    }
    if('due' in patch || ('originalDue' in patch&&!values.due))patch.due=values.due||(values.originalDue??originalDue??'');
    if('progress' in patch && patch.progress!=='')patch.progress=String(+patch.progress/100);
    if(editing&&editor.dirty)Object.assign(patch,feedbackPatch);
    if(!Object.keys(patch).length)return message.warning('请先修改需要更新的内容');
    void submit(patch);
  }
  return <Drawer open size="min(760px, 95vw)" rootClassName="cc-meeting-drawer" onClose={close} closable={{placement:'end'}}
    title={<><div className="cc-action-label">ACTION DETAIL</div><h2>事项详情与进度反馈</h2></>}>
    <Space wrap size={9}>
      <span className="cc-action-badge">{daily?sourceType(row):meetingType(row)}</span>
      <span className={'cc-action-badge '+(complete(row)?'done':late(row,asOf)?'overdue':'')}>{state}</span>
      {row.assessment==='是'&&<span className="cc-action-badge assessed">纳入绩效</span>}
    </Space>
    {!daily&&meetingType(row)==='项目专项会议'&&<p>{row.source}</p>}
    <div className="cc-action-content">{row.title}</div>
    {!!row.codes?.length&&<Space wrap>{row.codes.map((code:string)=>projectPage?
      <a key={code} href={'#'+projectPage+'/'+encodeURIComponent(code)}>{code}</a>:<span key={code}>{code}</span>)}</Space>}
    <div className="cc-action-facts">
      <div><label>责任人</label><Space wrap size={4}>{row.names?String(row.names).split(/[、,，；;]/).filter(Boolean).map((n,i)=><span key={i}>{n}</span>):'未提供'}</Space></div>
      <div><label>责任部门</label>{row.department||'未提供'}</div>
      <div><label>原计划完成时间</label>{originalDue||'未提供'}</div>
      <div><label>完成进度</label><div className="cc-action-progress"><i><b style={{width:percent+'%'}}/></i>{percent}%</div></div>
    </div>
    <h3>当前进度反馈</h3>
    {editing?<FeedbackEditor {...editor} busy={busy}
      save={()=>void submit(feedbackPatch)}/>
      :canEdit?<button type="button" className="cc-current-feedback" title="点击编辑最新反馈" onClick={edit}>
        {row.feedback?<FeedbackText text={row.feedback} marks={row.feedbackStyles}/>:'暂无反馈，点击填写'}</button>:
      <div className="cc-current-feedback"><FeedbackText text={row.feedback||'暂无反馈'} marks={row.feedbackStyles}/></div>}
    {lastFeedback?<div>{lastFeedback.actor} 录入　{lastFeedback.time}</div>:manager&&<div>暂无记录</div>}
    {!!history.length&&<details><summary>更新历史（{history.length}）</summary>
      {history.slice().reverse().map((h,i)=><div key={i} className="cc-action-history">
        <small>{h.time}　{h.actor}</small>
        {Object.keys(h.new).filter(k=>k!=='feedbackStyles'&&JSON.stringify(h.old?.[k])!==JSON.stringify(h.new[k])).map(k=>
          <div key={k}><b>{changeLabels[k]||k}</b>　更新前　{String(h.old?.[k]??'—')}　更新后　{String(h.new[k]??'—')}</div>)}
      </div>)}
    </details>}
    <div className="cc-action-source">来源：{row.source||'未提供'}</div>
    {canEdit&&<Form form={form} layout="vertical" initialValues={initial} className="cc-action-form" requiredMark={false} onFinish={update}>
      <h3>编辑信息与进度</h3>
      <div className="cc-edit-grid">
        {manager&&<>
          <Form.Item name="title" className="cc-wide" label="事项内容" rules={[{required:true,whitespace:true,message:'请填写事项内容'}]}><Input.TextArea rows={5}/></Form.Item>
          <Form.Item name="category" label="事项分类 / 主题"><Input/></Form.Item>
          <Form.Item name="priority" label="重要级别（1 最高）"><Select options={options(['','1','2','3'])}/></Form.Item>
          <Form.Item name="assessment" label="是否纳入绩效考核"><Select options={options(['','是','否'])}/></Form.Item>
          <Form.Item name="department" label="责任部门" className="cc-wide"><Input/></Form.Item>
          {daily?<Form.Item name="names" label="责任人" className="cc-wide"><Input/></Form.Item>:<>
            <Form.Item name="owners" label="责任人（可新增 / 移除）" className="cc-wide"><Select mode="multiple" showSearch optionFilterProp="label" options={directory}/></Form.Item>
            {!row.owners?.length&&<Form.Item name="names" label="原责任人姓名" className="cc-wide"><Input/></Form.Item>}
          </>}
          <Form.Item name="originalDue" label="计划完成日期（调整会记录变更）"><Input placeholder="YYYY-MM-DD"/></Form.Item>
        </>}
        <Form.Item name="status" label="当前状态"><Select options={options(['待反馈','未启动','进行中','受阻','暂停','已完成','已关闭','关闭'])}/></Form.Item>
        <Form.Item name="progress" label="完成进度（0—100%）"><Input type="number" min={0} max={100}/></Form.Item>
        <Form.Item name="due" label="最新预计完成日期"><Input type="date"/></Form.Item>
        {manager&&<>
          <Form.Item name="note" label="备注" className="cc-wide"><Input.TextArea rows={3}/></Form.Item>
          <Form.Item name="codes" label="研发项目编号" className="cc-wide"><Select mode={catalog.length?'multiple':'tags'} showSearch
            options={catalog.map(r=>({value:r.code,label:r.code+' · '+r.name}))} optionFilterProp="label" tokenSeparators={['、',',']}/></Form.Item>
          <Form.Item name="source" label="信息来源" className={daily?'cc-wide':''}><Input/></Form.Item>
          {!daily&&<Form.Item name="meetingDate" label="会议日期"><Input placeholder="YYYY-MM-DD 或 YYYY-MM"/></Form.Item>}
          <Form.Item name="finishedAt" label="实际完成时间"><Input/></Form.Item>
          <Form.Item name="basis" label="完成依据"><Input/></Form.Item>
          {!daily&&<>
            <Form.Item name="ppt" label="PPT 展示"><Input/></Form.Item>
            <Form.Item name="review" label="复核"><Select options={options(['待复核','通过','退回补充'])}/></Form.Item>
            <Form.Item name="question" label="待核实"><Input/></Form.Item>
          </>}
          <Form.Item name="star" label="标星重点" valuePropName="checked"><Switch/></Form.Item>
        </>}
      </div>
      <div style={{textAlign:'right'}}><Button type="primary" icon={<SaveOutlined/>} loading={busy} htmlType="submit">保存更新</Button></div>
    </Form>}
    {!!original.length&&<><h3>原表历史反馈</h3>{original.map(([key,value])=><div key={key} className="cc-action-history"><small>{key}</small><p>{String(value)}</p></div>)}</>}
    {row.original&&<details><summary>原表及历次进度</summary>{Object.entries(row.original).map(([k,v])=><p key={k}>{k}　{String(v)}</p>)}</details>}
  </Drawer>;
}
