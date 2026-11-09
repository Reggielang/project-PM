import { useState } from 'react';
import { Flex, Select, Typography } from 'antd';
import { useLocation } from 'react-router';
import { useBoard } from '../../app/BoardProvider';
import { DatasetGrid } from '../../components/DatasetGrid';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { rowsOf, sortedOptions } from '../../domain/fields';
import { ItOverview } from './ItOverview';

export function ItPage() {
  const { snapshot } = useBoard(), location = useLocation();

  const [overviewSite, setOverviewSite] = useState('');
  if (!snapshot) return null;
  const rows = rowsOf(snapshot, 'it_projects');
  if (location.pathname.endsWith('/overview')) return <ItOverview rows={rows} site={overviewSite} onSiteChange={setOverviewSite} />;
  return <section className="business-page"><Typography.Title level={3}>IT工程 · 在建项目维护</Typography.Title><ItEngineeringGrid /></section>;
}

export function ItEngineeringGrid() {
  const { snapshot } = useBoard();
  const [site, setSite] = useState(''), [progress, setProgress] = useState(''), [dirty, setDirty] = useState(false);
  if (!snapshot) return null;
  const rows = rowsOf(snapshot, 'it_projects');
  return <section>
    <UnsavedChangesGuard dirty={dirty} />
    <Flex wrap gap="middle"><Select aria-label="工程基地" value={site} onChange={setSite} style={{ width: 170 }}
      options={['', ...sortedOptions(rows.map((row) => row.site))].map((value) => ({ value, label: value || '全部基地' }))} />
      <Select aria-label="工程进度" value={progress} onChange={setProgress} style={{ width: 170 }} options={[
        { value: '', label: '全部进度' }, { value: '100', label: '已完成 100%' }, { value: 'unfinished', label: '未完成 <100%' },
      ]} /></Flex>
    <DatasetGrid dataset="it_projects" onDirtyChange={setDirty} filterKey={JSON.stringify([site, progress])} rowFilter={(row) => (!site || String(row.site ?? '').trim() === site)
      && (!progress || typeof row.progressPct === 'number' && Number.isFinite(row.progressPct) && row.progressPct >= 0
        && row.progressPct <= 100 && (progress === '100' ? row.progressPct === 100 : row.progressPct < 100))} />
  </section>;
}

export function EngineeringPage() {
  const [dirty, setDirty] = useState(false);
  return <section className="business-page"><UnsavedChangesGuard dirty={dirty} />
    <Typography.Title level={3}>工程部工作清单</Typography.Title>
    <DatasetGrid dataset="engineering_worklist" onDirtyChange={setDirty} />
  </section>;
}
