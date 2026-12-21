import { Button, Space } from 'antd';
import { useRef, useState } from 'react';

type Mark = { start:number; end:number; bold:boolean; color:string };
export type Feedback = { feedback:string; feedbackStyles:Mark[] };
const colors:Record<string,string> = {red:'#bd3439',orange:'#ae5900',green:'#147550',blue:'#2062a4'};

export function useFeedback(row:Partial<Feedback>){
  const [editing,setEditing]=useState(false);
  const saved:Feedback={feedback:row.feedback||'',feedbackStyles:row.feedbackStyles||[]};
  const [draft,setDraft]=useState(saved);
  const dirty=JSON.stringify(draft)!==JSON.stringify(saved);
  const patch=draft.feedbackStyles.length||saved.feedbackStyles.length?draft:{feedback:draft.feedback};
  return {editing,edit:()=>{setDraft(saved);setEditing(true);},patch,
    editor:{draft,change:setDraft,dirty,cancel:()=>setEditing(false)}};
}

export function FeedbackText({text,marks=[]}:{text:string;marks?:Mark[]}){
  let offset=0;
  const pieces=marks.map(({start,end,color,bold})=>{
    const before=text.slice(offset,start);
    offset=end;
    return <span key={start}>{before}<span style={{color:colors[color],fontWeight:bold?700:undefined}}>{text.slice(start,end)}</span></span>;
  });
  return <>{pieces}{text.slice(offset)}</>;
}

export function FeedbackEditor({draft,change,save,cancel,busy,dirty}:{
  draft:Feedback; change:(draft:Feedback)=>void; save:()=>void; cancel:()=>void; busy:boolean; dirty:boolean;
}){
  const input=useRef<HTMLTextAreaElement>(null);
  const {feedback:text,feedbackStyles:marks}=draft;
  function format(color?:string){
    const el=input.current!;
    const selected=el.selectionStart!==el.selectionEnd;
    const start=selected?el.selectionStart:0, end=selected?el.selectionEnd:text.length;
    const bounds=[...new Set([start,end,...marks.flatMap(m=>[m.start,m.end])])].sort((a,b)=>a-b);
    const parts:Mark[]=[];
    let idx=0;
    for(let i=1;i<bounds.length;i++){
      const left=bounds[i-1],right=bounds[i];
      while(marks[idx]?.end<=left)idx++;
      const old=marks[idx]?.start<=left?marks[idx]:undefined;
      parts.push({start:left,end:right,bold:old?.bold||false,color:old?.color||''});
    }
    const chosen=parts.filter(p=>p.start>=start&&p.end<=end);
    const bold=!chosen.every(p=>p.bold);
    for(const p of chosen){
      if(color===undefined)p.bold=bold;
      else p.color=color;
    }
    change({feedback:text,feedbackStyles:parts.filter(p=>p.bold||p.color)});
    el.focus();
  }
  function update(value:string){
    const delta=value.length-text.length;
    let start=0,end=text.length;
    while(start<Math.min(value.length,text.length)&&value[start]===text[start])start++;
    while(end>start&&end+delta>start&&text[end-1]===value[end+delta-1])end--;
    const next=marks.flatMap(m=>{
      if(m.end<=start)return [m];
      if(m.start>=end)return [{...m,start:m.start+delta,end:m.end+delta}];
      if(m.start<start&&m.end>end)return [{...m,end:m.end+delta}];
      if(m.start<start)return [{...m,end:start}];
      if(m.end>end)return [{...m,start:end+delta,end:m.end+delta}];
      return [];
    });
    change({feedback:value,feedbackStyles:next});
  }
  return <div className="cc-feedback-editor">
    <textarea ref={input} aria-label="最新反馈" autoFocus readOnly={busy} value={text} rows={4} onChange={e=>update(e.target.value)}/>
    <Space wrap size={6}>
      <Button size="small" disabled={busy||!text} onClick={()=>format()}><b>加粗</b></Button>
      <select aria-label="文字颜色" disabled={busy||!text} value="" onChange={e=>format(e.target.value==='clear'?'':e.target.value)}>
        <option value="" disabled>文字颜色</option><option value="red">红色</option><option value="orange">橙色</option>
        <option value="green">绿色</option><option value="blue">蓝色</option><option value="clear">恢复默认颜色</option>
      </select>
    </Space>
    <small>选中文字后设置格式，未选择时应用于整段</small>
    {!!marks.length&&<div className="cc-current-feedback" aria-label="格式预览"><FeedbackText text={text} marks={marks}/></div>}
    <Space size={6}><Button type="primary" size="small" loading={busy} onClick={save} disabled={!dirty}>保存</Button>
      <Button size="small" disabled={busy} onClick={cancel}>取消</Button></Space>
  </div>;
}
