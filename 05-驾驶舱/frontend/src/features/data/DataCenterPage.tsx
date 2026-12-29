import { useState } from 'react';
import { App, Button, Card, Space, Statistic, Table, Typography } from 'antd';
import { useLocation, useNavigate } from 'react-router';
import { useBoard } from '../../app/BoardProvider';
import { datasets } from '../../domain/datasets';
import { rowsOf } from '../../domain/fields';
import { StatusTag } from '../../components/BusinessTable';
import { DatasetGrid } from '../../components/DatasetGrid';
import { ItEngineeringGrid } from '../it/ItPage';
import { Directives } from '../directives/Directives';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';

import { ImportDataset } from '../../components/ImportDataset';
import { canImport, csvRows, updateSheets } from '../../domain/imports';
import { archiveDataset, archiveCsv, downloadFile, exportDate } from '../../api/files';
import { auditEntry, writeAudit } from '../../domain/audit';

const directiveColumns=[['code','项目'],['txt','批示内容'],['by','批示人'],['date','日期'],['to','指派给'],['fb','落实反馈'],['fbBy','反馈人'],['st','状态']];
export function DataCenterPage() {
  const { snapshot, refresh } = useBoard();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [directiveOpen, setDirectiveOpen] = useState(false);
  const [directiveIndex,setDirectiveIndex] = useState<number | null>(null);
  const {message}=App.useApp();
  const [importing,setImporting]=useState(''),[exporting,setExporting]=useState('');
  const [dirty, setDirty] = useState(false);
  if (!snapshot) return null;
  const dataset = pathname.split('/')[2];
  if (dataset) return <>
    <UnsavedChangesGuard dirty={dirty} />
    {dataset === 'it_projects' ? <ItEngineeringGrid /> : <DatasetGrid dataset={dataset} onDirtyChange={setDirty} />}
  </>;
  const configuredRole = snapshot.context.bootstrap.configuredRole;
  const baseKeys = ['projects','tasks','nodes','deviation','goals','achieve','cost','depts','people','issues','risks','monthly'];
  const records = [...baseKeys,'it_projects','engineering_worklist'].filter((key) => (key !== 'cost' && snapshot.context.allowedDatasets.includes(key))
      && (configuredRole !== 'IT部' || ['issues', 'it_projects'].includes(key))
      && (configuredRole !== '工程部' || key === 'engineering_worklist'))
    .map((key) => ({ key, title: datasets[key].title, rows: rowsOf(snapshot, key).length,
      writable: snapshot.context.writableDatasets.includes(key) && !!snapshot.context.editableFields[key]?.length }));
  const directives = snapshot.context.directives;
  const exportingAllowed=snapshot.context.bootstrap.flags.edit||import.meta.env.MODE==='offline';
  async function download(key:string){
    if(!snapshot||exporting||!exportingAllowed||!snapshot.context.allowedDatasets.includes(key))return;
    setExporting(key);
    try{
      const history=key==='directives';
      const rows=history?directives:rowsOf(snapshot,key);
      const file=history?await archiveCsv(key,'批示意见历史_'+exportDate(),csvRows(directiveColumns.map(([field,title])=>({field,title})),rows)):
        await archiveDataset(key,rows,undefined,snapshot);
      await downloadFile(file.url,file.filename);
      const warning=await writeAudit([auditEntry(snapshot.context.bootstrap,'data','导出底单',(history?'批示意见历史':datasets[key].title)+'（'+rows.length+'行）')]);
      if(warning)void message.warning(warning);
    }catch(failure){void message.error((failure as Error).message);}
    finally{setExporting('');}
  }
  const exportButton=(key:string)=><Button size="small" disabled={!!exporting&&exporting!==key} loading={exporting===key} onClick={()=>void download(key)}>导出 Excel</Button>;
  return <section className="business-page">
    <div className="business-kpis">
      <Card size="small" className="metric-ok"><Statistic title="底单数量" value={records.length} suffix="张" /><Typography.Text type="secondary">当前可见底单</Typography.Text></Card>
      <Card size="small"><Statistic title="数据行数" value={records.reduce((count,row)=>count+row.rows,0)} suffix="行" /></Card>
      <Card size="small" hoverable role="button" tabIndex={0} onClick={() => setDirectiveOpen(true)} onKeyDown={(event) => { if (event.key === 'Enter') setDirectiveOpen(true); }}>
        <Statistic title="批示意见 🔍" value={directives.length} suffix="条" /><Typography.Text type="secondary">待落实 {directives.filter((row) => row.st === '待落实').length} 条</Typography.Text>
      </Card>
      {snapshot.context.bootstrap.flags.viewLog && <Card size="small"><Statistic title="系统操作日志" value={snapshot.context.log.length} suffix="条" /><Typography.Text type="secondary">本机记录</Typography.Text></Card>}
    </div>
    <Card className="data-source-list" title="底单载入情况" size="small"><Table size="small" rowKey="key" dataSource={records} pagination={false} columns={[
      { title: '底单', dataIndex: 'title', render: (title, row) => <><Button type="link" onClick={() => void navigate(`/data/${row.key}`)}>{title}</Button>{!row.writable && !canImport(row.key,snapshot) && <Typography.Text type="secondary">（只读）</Typography.Text>}</> },
      { title: '行数', dataIndex: 'rows', align: 'right', sorter: (a,b) => a.rows - b.rows },
      { title: '状态', dataIndex: 'rows', align: 'center', render: (value) => <StatusTag value={value ? '已载入' : '空·待导入'} /> },
      {title:'Excel 操作',align:'right',width:320,render:(_,row)=><Space>
        {canImport(row.key,snapshot)&&<Button size="small" title={updateSheets.has(row.key)?'更新已有记录':'按主键合并'} onClick={()=>setImporting(row.key)}>导入 Excel / CSV</Button>}
        {exportingAllowed&&exportButton(row.key)}
      </Space>},
    ]} /></Card>
    {importing&&<ImportDataset dataset={importing} snapshot={snapshot} refresh={refresh} onClose={()=>setImporting('')}/>}
    <Card title={`批示意见历史（${directives.length}）`} size="small" extra={<Space>批示下达后会自动生成问题闭环条目并指派给项目负责人与科室主任
      {exportingAllowed&&snapshot.context.allowedDatasets.includes('directives')&&!['IT部','工程部'].includes(configuredRole)&&exportButton('directives')}</Space>}>
      {snapshot.context.bootstrap.flags.direct && <Button type="primary" style={{ marginBottom:10 }} onClick={() => setDirectiveOpen(true)}>下达新批示</Button>}
      {directives.length ? <Table size="small" rowKey={(_row,index) => String(index)} dataSource={directives} pagination={false}
        onRow={(row) => ({ onClick: () => {setDirectiveIndex(directives.indexOf(row));setDirectiveOpen(true);} })} columns={[
          ...directiveColumns.map(([dataIndex,title]) => ({ title, dataIndex, render: (value:unknown) => String(value || '—') })),
        ]} /> : <div className="chart-empty">暂无批示。{snapshot.context.bootstrap.flags.direct ? '点上方按钮下达。' : '需董事长/所长角色下达。'}</div>}
    </Card>
    {directiveOpen && <Directives snapshot={snapshot} refresh={refresh} initialIndex={directiveIndex} onClose={() => {setDirectiveOpen(false);setDirectiveIndex(null);}} />}
  </section>;
}
