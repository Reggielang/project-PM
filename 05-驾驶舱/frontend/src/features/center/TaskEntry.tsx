import { useState } from 'react';
import { AutoComplete, Button, Input, Modal, Select, Space, Table } from 'antd';
import type { Row } from './Workspace';

export function TaskEntry({daily,rows,close,review}:{daily:boolean;rows:Row[];close:()=>void;review:(items:Row[])=>void}){
  const sources=daily?['日常事项','邮件','群消息','单独沟通','其他来源']:['研发月例会','生产月例会','项目专项会议'];
  const [meetingDate,setMeetingDate]=useState('');
  const [source,setSource]=useState(sources[0]);
  const [items,setItems]=useState<Row[]>(()=>Array.from({length:4},()=>({})));
  const filled=items.filter(r=>r.title?.trim());
  const partial=items.some(r=>!r.title?.trim()&&Object.values(r).some(Boolean));
  function update(index:number,key:string,value:string){
    setItems(list=>{
      const next=list.map((row,i)=>i===index?{...row,[key]:value}:row);
      if(index===next.length-1&&value.trim())next.push({});
      return next;
    });
  }
  function field(key:string,title:string,width:number){
    const options=Array.from(new Set(rows.map(r=>r[key]).filter(Boolean))).map(value=>({value}));
    return {title,width,render:(_:unknown,r:Row,i:number)=>{
      const props={'aria-label':title+(i+1),value:r[key]||'',style:{width:'100%'}};
      if(key==='title')return <Input.TextArea {...props} rows={3} onChange={e=>update(i,key,e.target.value)}/>;
      if(key==='priority')return <Select {...props} options={['','1','2','3'].map(value=>({value,label:value||'未标记'}))} onChange={v=>update(i,key,v)}/>;
      return <AutoComplete {...props} options={options} filterOption={(v,o)=>String(o?.value).includes(v)} onChange={v=>update(i,key,v)}/>;
    }};
  }
  return <Modal title="新增事项" width="95%" open onCancel={close} okText="核对事项" okButtonProps={{disabled:!filled.length||partial}} onOk={()=>review(filled.map(r=>({...r,title:r.title.trim(),source,...(meetingDate?{meetingDate}:{})})))}>
    <p>事项来源</p>
    <Select style={{width:'100%'}} value={source} options={sources.map(value=>({value}))} onChange={setSource}/>
    {!daily&&<label>会议日期<Input type="date" value={meetingDate} onChange={e=>setMeetingDate(e.target.value)}/></label>}
    <p>逐行填写事项具体内容，最后一行输入后自动增加空行。可直接输入或选择已有分类、部门和责任人。</p>
    <Table<Row> size="small" pagination={false} scroll={{x:1080,y:420}} dataSource={items.map((r,key)=>({...r,key}))}
      columns={[{title:'序号',width:60,render:(_,__,i)=>rows.length+i+1},field('priority','重要级别',100),field('category','事项',145),
        field('title','事项具体内容',350),field('department','责任部门',155),field('names','责任人',140),
        {title:'其他信息',width:180,render:(_,r,i)=><details><summary>填写</summary>
          <Input type="date" aria-label="预计完成" value={r.due||''} onChange={e=>update(i,'due',e.target.value)}/>
          <Input placeholder="备注" value={r.note||''} onChange={e=>update(i,'note',e.target.value)}/>
          <Select style={{width:'100%'}} placeholder="纳入考核" options={['是','否'].map(value=>({value}))} value={r.assessment} onChange={v=>update(i,'assessment',v)}/>
        </details>}]}/>
    <Space wrap><Button onClick={()=>setItems([...items,{}])}>新增一行</Button>已填写 {filled.length} 条
      {partial&&<span style={{color:'#b64637'}}>请补充已填写行的事项具体内容</span>}</Space>
  </Modal>;
}
