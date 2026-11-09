import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Card, Flex, Modal, Select, Statistic, Table, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useBoard } from '../../app/BoardProvider';
import type { BusinessRow } from '../../api/types';
import { RowEditor } from '../../components/RowEditor';
import { BarChart } from '../../components/BarChart';
import { rowsOf, sortedOptions } from '../../domain/fields';
import { bindRows, type BoundRow } from '../../domain/records';
import { done, number } from '../../domain/business';
import { staffDatasets } from '../../domain/datasets';
import { staffCounts, staffEfficiency, staffRatio, staffStages, type StaffFilter } from '../../domain/staff';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { multipleState, savedFilters } from '../../app/navigation';
import { AnalysisPanel } from '../ai/AnalysisPanel';

const display = (value: unknown, digits?: number) => value === null || value === undefined || value === '' ? '—'
  : digits === undefined ? String(value) : number(value)?.toFixed(digits) ?? String(value);

export function StaffPage() {
  const { snapshot, refresh, userState, saveUserState } = useBoard();
  const [departments, setDepartments] = useState(() => multipleState(savedFilters(userState).sdept));
  const [stages, setStages] = useState(() => multipleState(savedFilters(userState).sstage));
  const [filter, setFilter] = useState<StaffFilter>({ owner: '', dept: '', stage: '' });
  const [editing, setEditing] = useState<{ dataset: string; row: BoundRow } | null>(null);
  const [person, setPerson] = useState<BusinessRow | null>(null);
  const summaryRef = useRef<HTMLDivElement>(null), detailRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!editing) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', guard); return () => window.removeEventListener('beforeunload', guard);
  }, [editing]);
  if (!snapshot) return null;
  const context = snapshot.context, model = staffEfficiency(snapshot, departments, stages), ratio = staffRatio(snapshot, filter);
  const deptRows = bindRows(rowsOf(snapshot, 'staff_efficiency_depts'), context.rowKeys.staff_efficiency_depts, context.rowVersions.staff_efficiency_depts);
  const ownerViews = (snapshot.data.staff_efficiency_owner_views ?? []) as { owner: string; rowKeys: string[] }[];
  const canEdit = (dataset: string) => context.writableDatasets.includes(dataset) && (context.editableFields[dataset]?.length ?? 0) > 0;
  function locate(dept: string, stage = '') {
    setFilter((before) => ({ ...before, dept: dept === '__all__' ? '' : dept, stage }));
    detailRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }
  const summaryLabel = (row: BusinessRow) => row.dept === '__all__' ? filter.owner ? '筛选范围合计'
    : context.bootstrap.scope === 'all' ? '合计' : '当前范围合计' : String(row.dept);
  const summaryColumns: ColumnsType<BusinessRow> = [
    { title: '科室', dataIndex: 'dept', fixed: 'left', width: 100,
      render: (_value, row) => <Button type="link" onClick={() => locate(String(row.dept))}>{summaryLabel(row)}</Button> },
    { title: '总编制人数', dataIndex: 'headcount', width: 86, render: (value) => display(value) },
    { title: '现有总人数', dataIndex: 'actualHeadcount', width: 86, render: (value) => display(value) },
    ...staffStages.map((stage, i) => ({ title: i < 3 ? `${stage}项目数` : stage, dataIndex: staffCounts[i], width: 100,
      render: (value: unknown, row: BusinessRow) => row.dept === '__all__' ? display(value)
        : <Button type="link" onClick={() => locate(String(row.dept), stage)}>{display(value)}</Button> })),
    { title: '总跟进项目数', dataIndex: 'totalN', width: 100,
      render: (value, row) => <Button type="link" onClick={() => locate(String(row.dept))}>{display(value)}</Button> },
    { title: '综合项目数（各室项目工作量系数之和）', dataIndex: 'weightedProjects', width: 180, render: (value) => display(value, 1) },
    { title: '人效比（人数/综合项目数）', dataIndex: 'ratio', width: 150,
      render: (value, row) => <Button type="link" onClick={() => locate(String(row.dept))}>{display(value, 2)}</Button> },
    { title: '目前可承接新项目情况', dataIndex: 'capacityNote', width: 260, render: (value) => <div className="text-original">{display(value)}</div> },
  ];
  if (canEdit('staff_efficiency_depts')) summaryColumns.push({ title: '操作', fixed: 'right', width: 125, render: (_value, row) => {
    const source = deptRows.rows.find((item) => item.value.dept === row.dept);
    return source?.rowKey && source.version && deptRows.editable ? <Button size="small"
      onClick={() => setEditing({ dataset: 'staff_efficiency_depts', row: source })}>编辑承接情况</Button> : '—';
  } });
  const detailColumns: ColumnsType<BoundRow> = [
    ...[{ field: 'dept', title: '科室' }, { field: 'stageCategory', title: '阶段归类' }, { field: 'sourceCode', title: '项目代码' },
      { field: 'projectName', title: '项目名称' }, ...staffDatasets.staff_efficiency_projects.columns].map((column, i) => ({
      title: column.title, dataIndex: ['value', column.field], width: ['projectName', 'sourceStage', 'remark'].includes(column.field) ? 200 : 130,
      fixed: i === 0 ? 'left' as const : undefined,
      render: (value: unknown) => <div className="text-original">{display(value)}</div>,
    })),
  ];
  if (canEdit('staff_efficiency_projects')) detailColumns.push({ title: '操作', fixed: 'right', width: 86,
    render: (_value, row) => <Button size="small" disabled={!ratio.bound.editable || !row.rowKey || !row.version}
      onClick={() => setEditing({ dataset: 'staff_efficiency_projects', row })}>编辑</Button> });
  const ratios = ratio.summary.filter((row) => row.dept !== '__all__');
  const best = [...model.departments].sort((a, b) => (b.gEff ?? -Infinity) - (a.gEff ?? -Infinity))[0];
  const topPerson = [...model.people].sort((a, b) => b.done - a.done)[0];
  return <section className="business-page">
    <UnsavedChangesGuard dirty={!!editing} />
    <Typography.Title level={3}>人员效率</Typography.Title>
    <Flex gap="middle" wrap align="center">
      <Select mode="multiple" allowClear aria-label="科室筛选" placeholder="全部科室" value={departments} onChange={(value) => { setDepartments(value); saveUserState({ f: { sdept: value } }); }} style={{ minWidth: 220 }}
        options={sortedOptions(rowsOf(snapshot, 'depts').map((row) => row.dept), true).map((value) => ({ value, label: value }))} />
      <Select mode="multiple" allowClear aria-label="项目阶段筛选" placeholder="全部阶段" value={stages} onChange={(value) => { setStages(value); saveUserState({ f: { sstage: value } }); }} style={{ minWidth: 220 }}
        options={sortedOptions(rowsOf(snapshot, 'projects').map((row) => row.stage)).map((value) => ({ value, label: value }))} />
      <Button onClick={() => { setDepartments([]); setStages([]); saveUserState({ f: { sdept: [], sstage: [] } }); }}>清除筛选</Button>
    </Flex>
    <div className="business-kpis">
      <Card size="small"><Statistic title="研发人员" value={model.effN} suffix="人" /><Typography.Text type="secondary">所级3人不计入分母</Typography.Text></Card>
      <Card size="small"><Statistic title="人均在研项目" value={model.effN ? (model.projects.length / model.effN).toFixed(2) : '—'} /></Card>
      <Card size="small"><Statistic title="人均完成目标" value={model.effN ? (rowsOf(snapshot, 'goals').filter(done).length / model.effN).toFixed(2) : '—'} /></Card>
      <Card size="small"><Statistic title="人均目标最高科室" value={best ? String(best.dept) : '—'} /><Typography.Text type="secondary">每人完成 {display(best?.gEff, 2)} 项目标</Typography.Text></Card>
      <Card size="small" hoverable onClick={() => topPerson && setPerson(topPerson)}><Statistic title="个人产出第一" value={topPerson?.name ?? '—'} /><Typography.Text type="secondary">完成 {topPerson?.done ?? 0} 项</Typography.Text></Card>
    </div>
    <section className="staff-ratio business-page" aria-label="人效比双表">
      <Flex gap="middle" wrap align="center"><span>项目负责人</span><Select aria-label="项目负责人" value={filter.owner} style={{ width: 220 }}
        onChange={(owner) => setFilter({ owner, dept: '', stage: '' })} options={['', ...ownerViews.map((view) => view.owner)].map((value) => ({ value, label: value || '全部负责人' }))} />
        <Typography.Text>筛选出 {staffRatio(snapshot, { ...filter, dept: '', stage: '' }).rows.length} 个项目</Typography.Text></Flex>
      <Alert type="info" title={`${context.bootstrap.scope === 'own' ? '本人项目范围；' : context.bootstrap.scope === 'dept' ? '本科室范围；' : '全部科室；'}按9月底稿统计。${filter.owner ? '当前按负责人筛选，' : ''}科室人数取底稿，项目数与工作量只统计可见项目，局部计算值不代表完整科室人效比。双表及下方两图不受上方主项目筛选影响。`} />
      <div ref={summaryRef}><Card title="各室项目综合工作量人效比" size="small">
        <Table<BusinessRow> size="small" bordered rowKey={(row) => String(row.dept)} columns={summaryColumns} dataSource={ratio.summary}
          scroll={{ x: 1650 }} pagination={false} rowClassName={(row) => row.dept === '__all__' ? 'staff-total' : ''} />
        <Typography.Text type="secondary">人效比＝现有总人数÷综合项目数；综合项目数仅累加工作量系数。</Typography.Text>
      </Card></div>
      {ratios.some((row) => row.missingWorkload) && <Alert type="warning" title={ratios.filter((row) => row.missingWorkload)
        .map((row) => `${row.dept}有${row.missingWorkload}条工作量缺失，对应综合项目数与人效比暂不可计算`).join('；')} />}
      <div ref={detailRef}><Flex gap="middle" wrap align="center"><Typography.Text strong>{filter.dept ? `当前定位：${filter.dept}${filter.stage ? ` · ${filter.stage}` : ''}` : '全部可见项目'}</Typography.Text>
        <Button onClick={() => locate('')}>清除定位</Button><Button onClick={() => summaryRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })}>返回总表</Button></Flex>
        <Card title="各室项目工作量明细" size="small"><Table<BoundRow> size="small" bordered
          rowKey={(row) => row.rowKey ?? `readonly-${ratio.bound.rows.indexOf(row)}`} dataSource={ratio.rows} columns={detailColumns}
          scroll={{ x: 1900 }} pagination={{ pageSize: 50, showSizeChanger: false }} />
          <Typography.Text type="secondary">0工作量项目计入项目数；项目人数允许小数，空值表示待补。</Typography.Text>
        </Card></div>
    </section>
    <div className="business-charts">
      <Card title="各科室人数与在研项目数" size="small"><BarChart label="科室在研项目数" items={ratios.map((row) => ({
        label: `${row.dept} ${row.actualHeadcount}人`, value: number(row.researchN), onClick: () => locate(String(row.dept), '在研'),
      }))} /></Card>
      <Card title="科室人效比（人数/综合项目数）" size="small"><BarChart label="科室人效比" items={ratios.filter((row) => row.ratio !== null).map((row) => ({
        label: String(row.dept), value: number(row.ratio), onClick: () => locate(String(row.dept)),
      }))} />{ratios.filter((row) => row.ratio === null).map((row) => <div key={String(row.dept)}>{String(row.dept)}：—（工作量缺失或综合项目数为0）</div>)}</Card>
    </div>
    <Card title="科室效率明细" size="small"><Table<BusinessRow> size="small" rowKey={(row) => String(row.dept)} dataSource={model.departments}
      scroll={{ x: 1250 }} pagination={false} columns={[
        { title: '科室', dataIndex: 'dept' }, { title: '主任', dataIndex: 'director' }, { title: '总人数', dataIndex: 'n' },
        { title: '在研项目', dataIndex: 'projN' }, { title: '人均项目', dataIndex: 'eff', render: (value) => display(value, 2) },
        { title: '年度目标', dataIndex: 'goals' }, { title: '已完成', dataIndex: 'done' },
        { title: '完成率', dataIndex: 'rate', render: (value) => value === null ? '—' : `${display(value, 1)}%` },
        { title: '人均完成目标数', dataIndex: 'gEff', sorter: (a, b) => (number(a.gEff) ?? -Infinity) - (number(b.gEff) ?? -Infinity), defaultSortOrder: 'descend', render: (value) => display(value, 2) },
        { title: '绩效得分', dataIndex: 'score', render: (value) => display(value, 2) },
      ]} onRow={(row) => ({ onDoubleClick: () => {
        if (!canEdit('depts')) return;
        const bound = bindRows(rowsOf(snapshot, 'depts'), context.rowKeys.depts, context.rowVersions.depts);
        const source = bound.rows.find((item) => item.value.dept === row.dept);
        if (source && bound.editable) setEditing({ dataset: 'depts', row: source });
      } })} /></Card>
    <Card title={`个人负荷与产出（${model.people.length}人参与项目）`} size="small"><Table<BusinessRow> size="small"
      rowKey={(row) => String(row.name)} dataSource={model.people} scroll={{ x: 1200 }} onRow={(row) => ({ onClick: () => setPerson(row) })}
      columns={[...['姓名', '工号', '科室', '岗位', '参与项目数', '负责年度目标', '已完成', '完成率', '项目'].map((title, i) => ({
        title, dataIndex: ['name', 'no', 'dept', 'pos', 'n', 'goals', 'done', 'rate', 'projs'][i],
        render: (value: unknown) => Array.isArray(value) ? value.join('、') : display(value),
      }))]} /></Card>
    <AnalysisPanel source={snapshot} page="staff" staffDepartments={departments} staffStages={stages} />
    {editing && <RowEditor dataset={editing.dataset} snapshot={snapshot} row={editing.row} refresh={refresh} onClose={() => setEditing(null)} />}
    {person && <Modal open width={900} title={`人员项目 · ${person.name}`} footer={null} onCancel={() => setPerson(null)}>
      <Table rowKey={(row) => String(row.code)} dataSource={rowsOf(snapshot, 'projects').filter((row) => (person.projs as string[]).includes(String(row.code)))}
        columns={[{ title: '项目代码', dataIndex: 'code' }, { title: '项目名称', dataIndex: 'name' }, { title: '牵头科室', dataIndex: 'dept' }, { title: '负责人', dataIndex: 'owner' }]} />
    </Modal>}
  </section>;
}
