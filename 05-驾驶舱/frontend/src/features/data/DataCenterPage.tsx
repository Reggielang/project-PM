import { useState } from 'react';
import { Button, Card, Statistic, Table, Typography } from 'antd';
import { useLocation, useNavigate } from 'react-router';
import { useBoard } from '../../app/BoardProvider';
import { datasets } from '../../domain/datasets';
import { rowsOf } from '../../domain/fields';
import { StatusTag } from '../../components/BusinessTable';
import { DatasetGrid } from '../../components/DatasetGrid';
import { ItEngineeringGrid } from '../it/ItPage';
import { Directives } from '../directives/Directives';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';

export function DataCenterPage() {
  const { snapshot, refresh } = useBoard();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [directiveOpen, setDirectiveOpen] = useState(false);
  const [directiveIndex,setDirectiveIndex] = useState<number | null>(null);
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
  return <section className="business-page">
    <div className="business-kpis">
      <Card size="small" className="metric-ok"><Statistic title="底单数量" value={baseKeys.length} suffix="张" /><Typography.Text type="secondary">可导入 / 可导出模板</Typography.Text></Card>
      <Card size="small"><Statistic title="数据行数" value={baseKeys.reduce((count,key) => count + rowsOf(snapshot,key).length,0)} suffix="行" /></Card>
      <Card size="small" hoverable role="button" tabIndex={0} onClick={() => setDirectiveOpen(true)} onKeyDown={(event) => { if (event.key === 'Enter') setDirectiveOpen(true); }}>
        <Statistic title="批示意见 🔍" value={directives.length} suffix="条" /><Typography.Text type="secondary">待落实 {directives.filter((row) => row.st === '待落实').length} 条</Typography.Text>
      </Card>
      {snapshot.context.bootstrap.flags.viewLog && <Card size="small"><Statistic title="系统操作日志" value={snapshot.context.log.length} suffix="条" /><Typography.Text type="secondary">本机记录</Typography.Text></Card>}
    </div>
    <Card className="data-source-list" title="底单载入情况" size="small"><Table size="small" rowKey="key" dataSource={records} pagination={false} columns={[
      { title: '底单', dataIndex: 'title', render: (title, row) => <><Button type="link" onClick={() => void navigate(`/data/${row.key}`)}>{title}</Button>{!row.writable && <Typography.Text type="secondary">（只读）</Typography.Text>}</> },
      { title: '行数', dataIndex: 'rows', align: 'right', sorter: (a,b) => a.rows - b.rows },
      { title: '状态', dataIndex: 'rows', align: 'center', render: (value) => <StatusTag value={value ? '已载入' : '空·待导入'} /> },
    ]} /></Card>
    <Card title={`批示意见历史（${directives.length}）`} size="small" extra="批示下达后会自动生成问题闭环条目并指派给项目负责人与科室主任">
      {snapshot.context.bootstrap.flags.direct && <Button type="primary" style={{ marginBottom:10 }} onClick={() => setDirectiveOpen(true)}>下达新批示</Button>}
      {directives.length ? <Table size="small" rowKey={(_row,index) => String(index)} dataSource={directives} pagination={false}
        onRow={(row) => ({ onClick: () => {setDirectiveIndex(directives.indexOf(row));setDirectiveOpen(true);} })} columns={[
          ...[['code','项目'],['txt','批示内容'],['by','批示人'],['date','日期'],['to','指派给'],['fb','落实反馈'],['fbBy','反馈人'],['st','状态']].map(([dataIndex,title]) => ({ title, dataIndex, render: (value:unknown) => String(value || '—') })),
        ]} /> : <div className="chart-empty">暂无批示。{snapshot.context.bootstrap.flags.direct ? '点上方按钮下达。' : '需董事长/所长角色下达。'}</div>}
    </Card>
    {directiveOpen && <Directives snapshot={snapshot} refresh={refresh} initialIndex={directiveIndex} onClose={() => {setDirectiveOpen(false);setDirectiveIndex(null);}} />}
  </section>;
}
