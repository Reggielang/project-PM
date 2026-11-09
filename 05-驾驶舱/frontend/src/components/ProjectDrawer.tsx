import { useCallback, useEffect, useState } from 'react';
import { App, Button, Descriptions, Drawer, Empty, Flex, Progress, Tabs, Typography } from 'antd';
import type { UiSnapshot } from '../api/types';
import { datasets, projectEditorColumns } from '../domain/datasets';
import { rowsOf } from '../domain/fields';
import { bindRows } from '../domain/records';
import { number, projectStats } from '../domain/business';
import { budgetRate } from '../domain/projectViews';
import { DatasetGrid } from './DatasetGrid';
import { RowEditor } from './RowEditor';
import { GanttChart } from './GanttChart';

function ProjectPane({ dataset, code, source, onDirty }: { dataset: string; code: string; source: UiSnapshot;
  onDirty: (dataset: string, dirty: boolean) => void }) {
  const change = useCallback((dirty: boolean) => onDirty(dataset, dirty), [dataset, onDirty]);
  const seq = Math.max(0, ...rowsOf(source, 'nodes').filter((row) => row.code === code).map((row) => number(row.seq) ?? 0)) + 1;
  return <DatasetGrid dataset={dataset} rowFilter={(row) => row.code === code} onDirtyChange={change}
    createDefaults={{ code, ...(dataset === 'nodes' ? { seq } : {}) }} lockedFields={['code']} />;
}

export function ProjectDrawer({ code, source, refresh, onClose, onDirtyChange }: {
  code: string; source: UiSnapshot; refresh: () => Promise<void>; onClose: () => void; onDirtyChange: (dirty: boolean) => void;
}) {
  const { modal } = App.useApp();
  const [editing, setEditing] = useState(false), [active, setActive] = useState('summary');
  const [drafts, setDrafts] = useState<Record<string, boolean>>({});
  const updateDirty = useCallback((dataset: string, dirty: boolean) => setDrafts((before) => before[dataset] === dirty ? before : { ...before, [dataset]: dirty }), []);
  const dirty = editing || Object.values(drafts).some(Boolean);
  useEffect(() => { onDirtyChange(dirty); return () => onDirtyChange(false); }, [dirty, onDirtyChange]);
  const projects = bindRows(rowsOf(source, 'projects'), source.context.rowKeys.projects, source.context.rowVersions.projects);
  const bound = projects.rows.find((row) => row.value.code === code), project = bound?.value;
  const close = () => {
    if (!dirty) { onClose(); return; }
    modal.confirm({ title: '项目详情中有未保存内容', content: '关闭会放弃这些草稿。', okText: '放弃并关闭', cancelText: '继续编辑', onOk: onClose });
  };
  if (!project) return <Drawer open size="large" title="项目详情" onClose={close}><Empty description="项目已不存在或无权查看" /></Drawer>;
  const stats = projectStats(source, code), rate = budgetRate(project.totB, project.totS);
  const nodes = rowsOf(source, 'nodes').filter((row) => row.code === code).sort((a, b) => (number(a.seq) ?? 0) - (number(b.seq) ?? 0));
  return <Drawer open size="large" title={`${code} · ${project.name || ''}`} onClose={close}
    extra={source.context.writableDatasets.includes('projects') && <Button disabled={!projects.editable} onClick={() => setEditing(true)}>编辑项目</Button>}>
    <Tabs activeKey={active} onChange={setActive} items={[
      { key: 'summary', label: '项目概况', children: <section className="business-page">
        <Flex gap="middle" wrap><div><Typography.Text>年度目标完成度 {stats.done}/{stats.total}</Typography.Text><Progress percent={stats.cr ?? 0} format={() => stats.cr === null ? '—' : `${stats.cr.toFixed(1)}%`} /></div>
          <div><Typography.Text>立项预算使用率</Typography.Text><Progress percent={rate ?? 0} format={() => rate === null ? '无预算' : `${rate.toFixed(1)}%`} /></div></Flex>
        <Descriptions bordered column={1} size="small" items={projectEditorColumns.map((column) => ({ key: column.field, label: column.title,
          children: <div className="text-original">{Array.isArray(project[column.field]) ? (project[column.field] as string[]).join('、') : String(project[column.field] ?? '—')}</div>,
        }))} />
        <Typography.Title level={5}>关键节点时间轴</Typography.Title>
        <GanttChart cutoff={source.context.defaultMonth} rows={nodes.map((node, i) => ({ key: String(i), label: String(node.node ?? ''),
          start: node.st, end: node.en, fin: node.status === '已完成' ? node.en : null,
          color: node.status === '已完成' ? '#2e9e6b' : node.status === '暂停' ? '#d9534f' : '#79b3ff', onClick: () => setActive('nodes') }))} />
        {!!project.todo && <Typography.Paragraph>待确认：{String(project.todo)}</Typography.Paragraph>}
      </section> },
      ...['nodes', 'goals', 'tasks', 'deviation', 'issues', 'risks'].filter((dataset) => source.context.allowedDatasets.includes(dataset)).map((dataset) => ({
        key: dataset, label: `${datasets[dataset].title.replace('底单', '')}（${rowsOf(source, dataset).filter((row) => row.code === code).length}）`,
        children: <ProjectPane dataset={dataset} code={code} source={source} onDirty={updateDirty} />,
      })),
    ]} />
    {editing && bound && <RowEditor dataset="projects" snapshot={source} row={bound} refresh={refresh} onClose={() => setEditing(false)} />}
  </Drawer>;
}
