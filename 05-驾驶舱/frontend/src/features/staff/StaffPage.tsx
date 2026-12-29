import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Card, Flex, Modal, Select, Statistic, Table, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { useBoard } from '../../app/BoardProvider';
import type { BusinessRow } from '../../api/types';
import { BusinessTable, RateCell } from '../../components/BusinessTable';
import { ProjectDrawer } from '../../components/ProjectDrawer';
import { RowEditor } from '../../components/RowEditor';
import { ColumnChart } from '../../components/SvgCharts';
import { BarChart } from '../../components/BarChart';
import { rowsOf, sortedOptions } from '../../domain/fields';
import { bindRows, type BoundRow } from '../../domain/records';
import { done, names, number } from '../../domain/business';
import { staffDatasets } from '../../domain/datasets';
import { outputLeaders, staffCounts, staffEfficiency, staffRatio, staffStages, type StaffFilter } from '../../domain/staff';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { multipleState, savedFilters } from '../../app/navigation';
import { WorkloadTables } from '../annual/WorkloadTables';
import { StaffAnnual } from '../annual/StaffAnnual';
import { AnalysisPanel } from '../ai/AnalysisPanel';

const display = (value: unknown, digits?: number) => value === null || value === undefined || value === '' ? '—'
  : digits === undefined ? String(value) : number(value)?.toFixed(digits) ?? String(value);

export function StaffPage() {
  const { snapshot, refresh, userState, saveUserState } = useBoard();
  const [departments, setDepartments] = useState(() => multipleState(savedFilters(userState).sdept));
  const [stages, setStages] = useState(() => multipleState(savedFilters(userState).sstage));
  const [fixed,setFixed]=useState(false);
  const [staffDirty,setStaffDirty]=useState(false);
  const [filter, setFilter] = useState<StaffFilter>({ owner: '', dept: '', stage: '' });
  const [editing, setEditing] = useState<{ dataset: string; row: BoundRow } | null>(null);
  const [ranking,setRanking] = useState<'people'|'dept'>();
  const [person, setPerson] = useState<BusinessRow | null>(null);
  const [code,setCode] = useState<string | null>(null), [detailDirty,setDetailDirty] = useState(false);
  const clickTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(clickTimer.current), []);
  const summaryRef = useRef<HTMLDivElement>(null), detailRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!editing) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', guard); return () => window.removeEventListener('beforeunload', guard);
  }, [editing]);
  useEffect(()=>{setRanking(undefined);setPerson(null);},[snapshot?.context.annual?.year,departments,stages]);
  if (!snapshot) return null;
  const context = snapshot.context, model = staffEfficiency(snapshot, departments, stages), ratio = staffRatio(snapshot, filter);
  const ownerViews = (snapshot.data.staff_efficiency_owner_views ?? []) as { owner: string; rowKeys: string[] }[];
  const canEdit = (dataset: string) => context.writableDatasets.includes(dataset) && (context.editableFields[dataset]?.length ?? 0) > 0;
  function locate(dept: string, stage = '') {
    setFilter((before) => ({ ...before, dept: dept === '__all__' ? '' : dept, stage }));
    detailRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' });
  }
  const summaryLabel = (row: BusinessRow) => row.dept === '__all__' ? filter.owner ? '筛选范围合计'
    : context.bootstrap.scope === 'all' ? '合计' : '当前范围合计' : String(row.dept);
  const summaryColumns: ColumnsType<BusinessRow> = [
    { title: '科室', dataIndex: 'dept', width: 56,
      render: (_value, row) => row.dept === '__all__' ? summaryLabel(row) : <Button type="link" onClick={() => locate(String(row.dept))}>{summaryLabel(row)}</Button> },
    { title: '总编制人数', dataIndex: 'headcount', width: 70, render: (value) => display(value) },
    { title: '现有总人数', dataIndex: 'actualHeadcount', width: 70, render: (value) => display(value) },
    ...staffStages.map((stage, i) => ({ title: i < 3 ? `${stage}项目数` : stage, dataIndex: staffCounts[i], width: 70,
      render: (value: unknown, row: BusinessRow) => row.dept === '__all__' ? display(value)
        : <Button type="link" onClick={() => locate(String(row.dept), stage)}>{display(value)}</Button> })),
    { title: '总跟进项目数', dataIndex: 'totalN', width: 70,
      render: (value, row) => <Button type="link" onClick={() => locate(String(row.dept))}>{display(value)}</Button> },
    { title: '综合项目数（各室项目工作量系数之和）', dataIndex: 'weightedProjects', width: 130, render: (value) => display(value, 1) },
    { title: '人效比（人数/综合项目数）', dataIndex: 'ratio', width: 100,
      render: (value, row) => row.dept === '__all__' ? display(value, 2) : <Button type="link" onClick={() => locate(String(row.dept))}>{display(value, 2)}</Button> },
  ];
  const detailColumns: ColumnsType<BoundRow> = [
    ...[{ field: 'dept', title: '科室' }, { field: 'sourceCode', title: '项目代码' },
      { field: 'projectName', title: '项目名称' }, ...staffDatasets.staff_efficiency_projects.columns].map((column) => ({
      title: column.title, dataIndex: ['value', column.field], width: ['projectName', 'sourceStage', 'remark'].includes(column.field) ? 160 : 100,
      render: (value: unknown) => <div className="text-original">{display(value)}</div>,
    })),
  ];
  if (canEdit('staff_efficiency_projects')) detailColumns.push({ title: '操作', width: 86,
    render: (_value, row) => <Button size="small" disabled={!ratio.bound.editable || !row.rowKey || !row.version}
      onClick={() => setEditing({ dataset: 'staff_efficiency_projects', row })}>编辑</Button> });
  const ratios = ratio.summary.filter((row) => row.dept !== '__all__');
  const offices = outputLeaders(model.departments,row=>row.gEff);
  const people = outputLeaders(model.people,row=>row.done);
  const best = offices[0], topPerson = people[0];
  return <section className="business-page">
    <UnsavedChangesGuard dirty={!!editing || detailDirty || staffDirty} />
    <Typography.Title level={3}>人员效率</Typography.Title>
    <div className="filter-bar">
      <label className="filter-field"><span>科室</span><Select mode="multiple" allowClear aria-label="科室筛选" placeholder="全部科室" value={departments} onChange={(value) => { setDepartments(value); saveUserState({ f: { sdept: value } }); }} style={{ minWidth:108 }} maxTagCount={1}
        options={sortedOptions(rowsOf(snapshot, 'depts').map((row) => row.dept), true).map((value) => ({ value, label: value }))} /></label>
      <label className="filter-field"><span>项目阶段</span><Select mode="multiple" allowClear aria-label="项目阶段筛选" placeholder="全部阶段" value={stages} onChange={(value) => { setStages(value); saveUserState({ f: { sstage: value } }); }} style={{ minWidth:108 }} maxTagCount={1}
        options={sortedOptions(rowsOf(snapshot, 'projects').map((row) => row.stage)).map((value) => ({ value, label: value }))} /></label>
      <span className="filter-summary">筛选出 <b>{model.projects.length}</b> 个项目 / <b>{model.departments.length}</b> 个科室{(departments.length > 0 || stages.length > 0) && <Button type="link" onClick={() => { setDepartments([]); setStages([]); saveUserState({ f: { sdept: [], sstage: [] } }); }}>清除筛选</Button>}</span>
    </div>
    <div className="business-kpis">
      <Card size="small"><Statistic title="研发人员" value={model.effN} suffix="人" /><Typography.Text type="secondary">{model.departments.length} 个科室（所级 3 人不计入分母）</Typography.Text></Card>
      <Card size="small"><Statistic title="人均在研项目" value={model.effN ? (model.projects.length / model.effN).toFixed(2) : '—'} suffix="项/人" /><Typography.Text type="secondary">{model.projects.length} 个项目 ÷ {model.effN} 人</Typography.Text></Card>
      <Card size="small"><Statistic title="人均完成目标" value={model.effN ? (rowsOf(snapshot, 'goals').filter(done).length / model.effN).toFixed(2) : '—'} suffix="项/人" /></Card>
      <Card size="small" className="metric-ok" hoverable={!!best} onClick={()=>best&&setRanking('dept')}>
        <Statistic title="人均目标最高科室" value={!best?'暂无产出':offices.length>1?offices.length+' 个科室并列第一':String(best.dept).replace('化学研究','')}/>
        <Typography.Text type="secondary">{best?'每人完成 '+display(best.gEff,2)+' 项目标':'当前范围暂无可排名的已完成目标'}</Typography.Text>
      </Card>
      <Card size="small" className="metric-ok" hoverable={!!topPerson} onClick={()=>people.length===1?setPerson(topPerson):topPerson&&setRanking('people')}>
        <Statistic title="个人产出第一 🔍" value={!topPerson?'暂无产出':people.length>1?people.length+' 人并列第一':topPerson.name}/>
        <Typography.Text type="secondary">{!topPerson?'本年度暂无已完成目标':people.length>1?'每人完成 '+topPerson.done+' 项 ｜ 点击查看名单':'完成 '+topPerson.done+' 项 ｜ 参与 '+topPerson.n+' 个项目'}</Typography.Text>
      </Card>
      <Modal title={ranking==='dept'?'人均目标最高科室':'个人产出第一'} open={!!ranking} onCancel={()=>setRanking(undefined)} footer={null}>
        {ranking==='dept'?offices.map(d=><p key={String(d.dept)}>{String(d.dept)}　完成 {String(d.done)} 项 ÷ {String(d.n)} 人 ＝ 人均 {display(d.gEff,2)} 项</p>):
          people.map(row=><p key={row.name}><Button type="link" onClick={()=>{setRanking(undefined);setPerson(row);}}>{row.name}</Button>完成 {row.done} 项　参与 {row.n} 个项目</p>)}
      </Modal>
    </div>
    <section className="staff-ratio business-page" aria-label="人效比双表">
      <Flex className="filter-bar" gap="small" wrap align="center"><span>项目负责人</span><Select aria-label="项目负责人" value={filter.owner} style={{ width: 108 }}
        onChange={(owner) => setFilter({ owner, dept: '', stage: '' })} options={['', ...ownerViews.map((view) => view.owner)].map((value) => ({ value, label: value || '全部负责人' }))} />
        {context.annual&&canEdit('staff_efficiency_projects')&&<Button onClick={()=>setFixed(!fixed)}>{fixed?'返回年度工作量':'维护固定底稿'}</Button>}
        {(!context.annual||fixed)&&<Typography.Text className="filter-summary">筛选出 {staffRatio(snapshot, { ...filter, dept: '', stage: '' }).rows.length} 个项目</Typography.Text>}</Flex>
      {context.annual&&!fixed?<WorkloadTables filter={filter} locate={locate} onDirty={setStaffDirty} summaryRef={summaryRef} detailRef={detailRef}/>:<>
      <div className="staff-ratio-toolbar table-hint">{context.bootstrap.scope === 'own' ? '本人项目范围：科室人数取自9月底稿，分母只含本人可见项目，计算值不代表完整科室人效比。' : context.bootstrap.scope === 'dept' ? '本科室范围，按9月底稿统计。' : '全部科室，按9月底稿统计。'}{filter.owner && ' 当前按负责人筛选：科室人数仍取底稿，项目数与工作量仅统计所选负责人的可见项目，计算值不代表完整科室人效比。'} 双表及下方两幅图使用此负责人筛选，不受上方主项目筛选影响。</div>
      <div ref={summaryRef}><Card title="各室项目综合工作量人效比" size="small" extra="人效比＝现有总人数÷综合项目数；综合项目数仅累加工作量系数。">
        <Table<BusinessRow> size="small" bordered rowKey={(row) => String(row.dept)} columns={summaryColumns} dataSource={ratio.summary}
          scroll={{ x: 1320 }} pagination={false} rowClassName={(row) => row.dept === '__all__' ? 'staff-total' : ''} />
      </Card></div>
      {ratios.some((row) => row.missingWorkload) && <Alert type="warning" title={ratios.filter((row) => row.missingWorkload)
        .map((row) => `${row.dept}有${row.missingWorkload}条工作量缺失，对应综合项目数与人效比暂不可计算`).join('；')} />}
      <div ref={detailRef}><Flex gap="middle" wrap align="center"><Typography.Text strong>{filter.dept ? `当前定位：${filter.dept}${filter.stage ? ` · ${filter.stage}` : ''}` : '全部可见项目'}</Typography.Text>
        <Button onClick={() => locate('')}>清除定位</Button><Button onClick={() => summaryRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })}>返回总表</Button></Flex>
        <Card title="各室项目工作量明细" size="small" extra="0工作量项目计入项目数；项目人数允许小数，空值表示待补。"><Table<BoundRow> size="small" bordered
          rowKey={(row) => row.rowKey ?? `readonly-${ratio.bound.rows.indexOf(row)}`} dataSource={ratio.rows} columns={detailColumns}
          scroll={{ x: 1660 }} pagination={{ pageSize: 50, showSizeChanger: false, hideOnSinglePage: true }} />
        </Card></div>
      </>}
    </section>
    {(!context.annual||fixed)&&<div className="business-charts">
      <Card title="各科室人数与在研项目数" size="small" extra="人效比总表：现有总人数 / 在研项目数，点击看分表"><ColumnChart height={205} label="科室在研项目数" items={ratios.map((row) => ({
        label: `${row.dept}\n${row.actualHeadcount}人`, value: number(row.researchN), onClick: () => locate(String(row.dept), '在研'),
      }))} /></Card>
      <Card title="科室人效比（人数/综合项目数）" size="small"><BarChart labelWidth={130} rowHeight={25} decimals={2} label="科室人效比" items={ratios.filter((row) => row.ratio !== null).map((row) => ({
        label: String(row.dept), value: number(row.ratio), color: '#2f73b6', onClick: () => locate(String(row.dept)),
      }))} />{ratios.filter((row) => row.ratio === null).map((row) => <div key={String(row.dept)}>{String(row.dept)}：—（工作量缺失或综合项目数为0）</div>)}</Card>
    </div>}
    <Card title="科室效率明细" size="small" extra="人均完成目标数 = 已完成年度目标数 ÷ 科室人数 ｜ 双击行可改主任 / 编制人数"><Table<BusinessRow> sortDirections={['descend','ascend','descend']} size="small" rowKey={(row) => String(row.dept)} dataSource={model.departments}
      scroll={{ x: 1000 }} pagination={false} columns={([
        { title: '科室', dataIndex: 'dept' }, { title: '主任', dataIndex: 'director', render: (value) => display(value) }, { title: '总人数', dataIndex: 'n' },
        { title: '在研项目', dataIndex: 'projN' }, { title: '人均项目', dataIndex: 'eff', render: (value) => display(value, 2) },
        { title: '年度目标', dataIndex: 'goals' }, { title: '已完成', dataIndex: 'done' },
        { title: '完成率', dataIndex: 'rate', render: (value) => <RateCell value={value} /> },
        { title: '人均完成目标数', dataIndex: 'gEff', sorter: (a, b) => (number(a.gEff) ?? -Infinity) - (number(b.gEff) ?? -Infinity), defaultSortOrder: 'descend', render: (value) => display(value, 2) },
        { title: '绩效得分', dataIndex: 'score', render: (value) => display(value, 2) },
      ] satisfies ColumnsType<BusinessRow>).map((column) => ({ ...column, align: column.dataIndex === 'dept' ? 'left' as const : column.dataIndex === 'director' ? 'center' as const : 'right' as const, sorter: column.sorter ?? ((a: BusinessRow, b: BusinessRow) => typeof a[column.dataIndex] === 'number' ? Number(a[column.dataIndex]) - Number(b[column.dataIndex]) : String(a[column.dataIndex] ?? '').localeCompare(String(b[column.dataIndex] ?? ''), 'zh-CN')) }))} onRow={(row) => ({ onDoubleClick: () => {
        if (!canEdit('depts')) return;
        const bound = bindRows(rowsOf(snapshot, 'depts'), context.rowKeys.depts, context.rowVersions.depts);
        const source = bound.rows.find((item) => item.value.dept === row.dept);
        if (source && bound.editable) setEditing({ dataset: 'depts', row: source });
      } })} /><div className="table-hint">双击行可编辑</div></Card>
    <Card title={`个人负荷与产出（${model.people.length}人参与项目）`} size="small"><Table<BusinessRow> sortDirections={['descend','ascend','descend']} size="small"
      rowKey={(row) => String(row.name)} dataSource={model.people} scroll={{ x: 1000 }} pagination={false} onRow={(row) => ({ onClick: () => { clearTimeout(clickTimer.current); clickTimer.current = setTimeout(() => setPerson(row),200); }, onDoubleClick: () => {
        clearTimeout(clickTimer.current); if (!canEdit('people')) return;
        const bound = bindRows(rowsOf(snapshot,'people'),context.rowKeys.people,context.rowVersions.people);
        const item = bound.rows.find((item) => item.value.name === row.name); if (item && bound.editable) setEditing({dataset:'people',row:item});
      } })}
      columns={[...['姓名', '工号', '科室', '岗位', '参与项目数', '负责年度目标', '已完成', '完成率', '项目'].map((title, i) => ({
        title, dataIndex: ['name', 'no', 'dept', 'pos', 'n', 'goals', 'done', 'rate', 'projs'][i], align: i === 1 ? 'center' as const : i >= 4 && i <= 7 ? 'right' as const : 'left' as const,
        sorter: (a: BusinessRow,b: BusinessRow) => { const field = ['name','no','dept','pos','n','goals','done','rate','projs'][i]; return typeof a[field] === 'number' ? Number(a[field]) - Number(b[field]) : String(a[field] ?? '').localeCompare(String(b[field] ?? ''),'zh-CN'); },
        defaultSortOrder: i === 4 ? 'descend' as const : undefined,
        render: (value: unknown) => i === 7 ? value == null ? '—' : <RateCell value={value} /> : i === 8 ? <span className="cell-muted">{Array.isArray(value) ? value.join('、') : display(value)}</span> : i === 3 ? String(value ?? '') : display(value),
      }))]} /><div className="table-hint">单击行看详情 ｜ 双击行可编辑</div></Card>
    {context.annual && <StaffAnnual owner={filter.owner}/>}
    <AnalysisPanel source={snapshot} page="staff" staffDepartments={departments} staffStages={stages} />
    {editing && <RowEditor business dataset={editing.dataset} snapshot={snapshot} row={editing.row} refresh={refresh} onClose={() => setEditing(null)} />}
    {person && <Modal open centered width="min(1240px,96vw)" title={`人员详情 · ${person.name}`} footer={null} onCancel={() => setPerson(null)}>
      <div className="drill-summary">{String(person.dept)} ｜ 工号 {String(person.no)} ｜ {String(person.pos)}<br />参与 <b>{(person.projs as string[]).length}</b> 个项目 ｜ 作为负责人承担 <b>{person.goals as number}</b> 项年度目标，已完成 <b>{person.done as number}</b> 项</div>
      <BusinessTable dataset="projects" source={snapshot} rows={rowsOf(snapshot,'projects').filter((row) => (person.projs as string[]).includes(String(row.code)))} fields={['code','name','stage','dept','owner','role']} rowActions={false}
        extraColumns={[{title:'担任',key:'role',render:(_value,row) => [names(row.owner).includes(String(person.name)) ? '负责人' : '', ...[['tech','工艺'],['qa','质量'],['pharm','药理']].filter(([field]) => names(row[field]).includes(String(person.name))).map(([,label]) => label)].filter(Boolean).join(' / ') || '团队'}]}
        onRowClick={(row) => {setPerson(null);setCode(String(row.code));}} />
    </Modal>}
    {code && <ProjectDrawer key={code} code={code} source={snapshot} refresh={refresh} onClose={() => setCode(null)} onDirtyChange={setDetailDirty} />}
  </section>;
}
