import { useEffect, useState } from 'react';
import { Alert, App, Button, DatePicker, Input, Space, Table } from 'antd';
import { DownloadOutlined, ReloadOutlined, SearchOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import { api } from './Portal';
import { Heading, Panel, exportRows, nowDay, type Row } from './Workspace';

const fields = {t:'时间',who:'操作人',ip:'来源 IP',pg:'页面',act:'操作',det:'详情'};
const empty = {start_date:'',end_date:'',actor:''};
type Result = {items:Row[];total:number;pageSize:number;page:number};

export default function CenterLog(){
  const {message}=App.useApp();
  const [draft,setDraft]=useState(empty),[filters,setFilters]=useState(empty);
  const [page,setPage]=useState(1),[sort,setSort]=useState('id'),[direction,setDirection]=useState('desc');
  const [data,setData]=useState<Result>(),[error,setError]=useState('');
  const [exporting,setExporting]=useState(false);
  const query = new URLSearchParams({page:String(page),sort,direction});
  Object.entries(filters).forEach(([k,v])=>{if(v)query.set(k,v);});
  const url='/action-log?'+query;
  useEffect(()=>{
    let current=true;
    setData(undefined);
    setError('');
    api<Result>(url).then(r=>{if(current)setData(r);}).catch(e=>{if(current)setError(e.message);});
    return ()=>{current=false;};
  },[url,filters]);
  function search(values= draft){
    if(values.start_date&&values.end_date&&values.start_date>values.end_date){
      message.warning('开始日期不能晚于结束日期');return;
    }
    const next={...values,actor:values.actor.trim()};
    setPage(1);setDraft(next);setFilters(next);
  }
  async function download(){
    setExporting(true);
    try{
      const result=await api<Result>(url+'&export=true');
      exportRows('统筹中心系统日志_'+nowDay(),result.items,fields);
      if(result.total>result.items.length)message.info('已导出当前排序的前 800 条，请缩小日期范围导出其余记录');
    }catch(e){message.error((e as Error).message);}
    finally{setExporting(false);}
  }
  const pages=Math.max(1,Math.ceil((data?.total||0)/(data?.pageSize||50)));
  return <>
    <Heading title="系统日志" book="log" asOf={nowDay()} setAsOf={()=>{}}>
      <Button icon={<DownloadOutlined/>} disabled={!data?.total} loading={exporting} onClick={download}>导出日志</Button>
    </Heading>
    <Panel title={'操作记录'+(data?'（'+data.total+' 条）':'')} extra="仅门户超级管理员和项目管理部可见">
      <form className="center-tools" aria-label="系统日志搜索" onSubmit={e=>{e.preventDefault();search();}}>
        {(['start_date','end_date'] as const).map((key,i)=><label key={key}>{i?'结束日期':'开始日期'}　
          <DatePicker aria-label={i?'结束日期':'开始日期'} value={draft[key]?dayjs(draft[key]):null}
            onChange={v=>setDraft({...draft,[key]:v?.format('YYYY-MM-DD')||''})}/></label>)}
        <label>操作人　<Input allowClear style={{width:190}} aria-label="操作人" placeholder="输入姓名或部分姓名" value={draft.actor}
          onChange={e=>setDraft({...draft,actor:e.target.value})}/></label>
        <Button type="primary" htmlType="submit" icon={<SearchOutlined/>}>查询</Button>
        <Button icon={<ReloadOutlined/>} onClick={()=>search(empty)}>重置</Button>
      </form>
      {error&&<Alert showIcon type="error" title={error}/>}
      <Table<Row> rowKey="id" size="small" loading={!data&&!error} pagination={false} dataSource={data?.items||[]}
        locale={{emptyText:error?'查询失败，请重试':'无符合条件的日志'}} scroll={{x:1060}}
        sortDirections={['descend','ascend','descend']}
        columns={Object.entries(fields).map(([key,title])=>({key,title,dataIndex:key,sorter:true,
          width:key==='det'?undefined:key==='t'?180:key==='pg'||key==='ip'?160:120,
          sortOrder:sort===key?direction==='asc'?'ascend':'descend':null,
          render:v=><span style={{overflowWrap:'anywhere'}}>{v||'—'}</span>}))}
        onChange={(_,__,value)=>{const s=Array.isArray(value)?value[0]:value;
          setSort(String(s.columnKey));setDirection(s.order==='ascend'?'asc':'desc');setPage(1);}}/>
      <div className="center-tools" style={{justifyContent:'space-between'}}>
        <small>按当前筛选和排序导出，最多 800 条</small>
        <Space wrap>
          <Button disabled={!data||page===1} onClick={()=>setPage(1)}>« 首页</Button>
          <Button disabled={!data||page===1} onClick={()=>setPage(page-1)}>‹ 上一页</Button>
          <span>第 {page} / {pages} 页　共 {data?.total||0} 条</span>
          <Button disabled={!data||page>=pages} onClick={()=>setPage(page+1)}>下一页 ›</Button>
          <Button disabled={!data||page>=pages} onClick={()=>setPage(pages)}>末页 »</Button>
        </Space>
      </div>
    </Panel>
  </>;
}
