import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Alert, App, Spin } from 'antd';
import { Access, EngineeringPage, EngData, applyChange } from './engineering45';
import { api } from './Portal';
import type { Row } from './Workspace';

export default function TrialEngineering({asOf,changeDate,editable,manager,children}:{
  asOf:string;changeDate:(value:string)=>void;editable:boolean;manager:boolean;children:ReactNode
}){
  const [model,setModel]=useState<Row>();
  const [error,setError]=useState('');
  const saving=useRef(false);
  const [legacy,setLegacy]=useState(false);
  const {message}=App.useApp();
  useEffect(()=>{
    api<Row>('/engineering45').then(data=>{
      EngData.validate(data.engineeringBoard);
      setModel(data);
    }).catch(e=>setError(e.message));
  },[]);
  if(error)return <Alert showIcon type="error" title={error}/>;
  if(!model)return <Spin/>;
  const save=async(action:string,change:Row)=>{
    if(!editable)throw Error('当前为只读视图');
    if(saving.current)throw Error('正在保存前一项，请稍后重试');
    saving.current=true;
    try{
      const next=applyChange(model,action,change);
      const changes=Object.fromEntries(Object.entries(next).filter(([key,v])=>key!=='meta'&&v!==model[key]));
      const meta=await api<Row>('/engineering45',{version:model.meta.revision,changes});
      setModel({...next,meta});
      message.success(change.op==='import'?'工程进度看板已导入':'工程进度已保存');
    }finally{saving.current=false;}
  };
  return <Access.Provider value={editable}><div className="eng45">
    <EngineeringPage engineeringBoard={model.engineeringBoard} asOf={asOf} changeDate={changeDate} editable={editable}
      number={8} source={model.progressBooks[8]} edits={model.progressEdits?.[8]} version={model.progressVersions?.[8]||0}
      followup={model.phase3Followup} buildingReports={model.buildingReports}
      sendBoard={(change:Row)=>save('edit-engineering-board',change)}
      onBuildingSave={(sheet:string,field:string,value:string,week:string)=>save('save-building-report',{sheet,field,value,week})}
      onFollowup={(change:Row)=>save('edit-book-followup',{...change,number:8})}
      onEdit={(change:Row)=>save('edit-progress-cells',{...change,number:8})}
      onReplace={manager?(source:Row)=>save('replace-progress-book',{number:8,source}):undefined}/>
  </div><details className="cc-legacy-plans" onToggle={e=>setLegacy(e.currentTarget.open)}><summary>研发项目关联台账与原导入记录</summary>{legacy&&children}</details></Access.Provider>;
}
