import { useState } from 'react';
import { Button, Table, Typography } from 'antd';
import { useLocation, useNavigate } from 'react-router';
import { useBoard } from '../../app/BoardProvider';
import { datasets } from '../../domain/datasets';
import { rowsOf } from '../../domain/fields';
import { DatasetGrid } from '../../components/DatasetGrid';
import { ItEngineeringGrid } from '../it/ItPage';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';

export function DataCenterPage() {
  const { snapshot } = useBoard();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [dirty, setDirty] = useState(false);
  if (!snapshot) return null;
  const dataset = pathname.split('/')[2];
  if (dataset) return <>
    <UnsavedChangesGuard dirty={dirty} />
    <Button className="back-to-list" onClick={() => void navigate('/data')}>返回底单列表</Button>
    <Typography.Title level={4}>{datasets[dataset]?.title ?? '底单'}</Typography.Title>
    {dataset === 'it_projects' ? <ItEngineeringGrid /> : <DatasetGrid dataset={dataset} onDirtyChange={setDirty} />}
  </>;
  const configuredRole = snapshot.context.bootstrap.configuredRole;
  const records = Object.entries(datasets).filter(([key]) => snapshot.context.allowedDatasets.includes(key)
      && (configuredRole !== 'IT部' || ['issues', 'it_projects'].includes(key))
      && (configuredRole !== '工程部' || key === 'engineering_worklist'))
    .map(([key, definition]) => ({ key, title: definition.title, rows: rowsOf(snapshot, key).length,
      writable: snapshot.context.writableDatasets.includes(key) }));
  return <Table size="small" rowKey="key" dataSource={records} pagination={false} columns={[
    { title: '底单', dataIndex: 'title', render: (title, row) => <Button type="link"
      onClick={() => void navigate(`/data/${row.key}`)}>{title}</Button> },
    { title: '行数', dataIndex: 'rows', width: 100 },
    { title: '操作权限', dataIndex: 'writable', width: 140, render: (value) => value ? '可编辑' : '只读' },
  ]} />;
}
