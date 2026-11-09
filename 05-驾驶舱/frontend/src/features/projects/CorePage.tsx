import { useCallback, useEffect, useState } from 'react';
import type { ColumnsType } from 'antd/es/table';
import { Alert, App, Button, Card, Flex, Modal, Progress, Segmented, Select, Statistic, Table, Tabs, Typography } from 'antd';
import { useBoard } from '../../app/BoardProvider';
import type { BusinessRow } from '../../api/types';
import { BusinessTable } from '../../components/BusinessTable';
import { BarChart } from '../../components/BarChart';
import { GanttChart } from '../../components/GanttChart';
import { ProjectDrawer } from '../../components/ProjectDrawer';
import { ProjectFilters } from '../../components/ProjectFilters';
import { RowEditor } from '../../components/RowEditor';
import { DeleteRow } from '../../components/DeleteRow';
import { DatasetGrid } from '../../components/DatasetGrid';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { bindRows, type BoundRow } from '../../domain/records';
import { rowsOf, sortedOptions } from '../../domain/fields';
import { achievements, done, dueBy, number, portfolio, projectStats, sum } from '../../domain/business';
import { budgetRate, costModel, progressModel, type ProjectFilters as FilterState } from '../../domain/projectViews';
import { datasets } from '../../domain/datasets';
import { useNavigate } from 'react-router';
import { multipleState, savedFilters } from '../../app/navigation';
import { AnalysisPanel } from '../ai/AnalysisPanel';
import { analysisSource } from '../../domain/ai';

type CoreView = 'overview' | 'progress' | 'cost' | 'issues' | 'risk';
const pct = (value: number | null) => value === null ? '—' : `${value.toFixed(1)}%`;
const amount = (value: unknown) => number(value)?.toFixed(1) ?? '—';
interface Drill { title: string; dataset: string; rows: BusinessRow[]; keys: string[] | null }

function TrackedGrid({ dataset, onDirty, codes }: { dataset: string; onDirty: (key: string, dirty: boolean) => void; codes?: Set<unknown> }) {
  const change = useCallback((dirty: boolean) => onDirty(dataset, dirty), [dataset, onDirty]);
  return <DatasetGrid dataset={dataset} onDirtyChange={change} rowFilter={codes ? (row) => codes.has(row.code) : undefined}
    filterKey={codes ? JSON.stringify([...codes]) : ''} />;
}
function Metric({ title, value, help, onClick }: { title: string; value: string | number; help?: string; onClick?: () => void }) {
  return <Card size="small" hoverable={!!onClick} role={onClick ? 'button' : undefined} tabIndex={onClick ? 0 : undefined}
    onClick={onClick} onKeyDown={(event) => { if (onClick && ['Enter', ' '].includes(event.key)) { event.preventDefault(); onClick(); } }}>
    <Statistic title={title} value={value} /><Typography.Text type="secondary">{help}</Typography.Text>
  </Card>;
}

export function CorePage({ view }: { view: CoreView }) {
  const navigate = useNavigate();
  const { snapshot, refresh, userState, saveUserState } = useBoard(), { message } = App.useApp();
  const stored = savedFilters(userState);
  const filterKeys: Record<keyof FilterState, string> = view === 'progress'
    ? { dept: 'pdept', big: 'gbig', sub: 'gsub', category: 'gcat', market: 'gmkt', goal: 'pgoal' }
    : { dept: 'cdept', big: 'big', sub: 'sub', category: 'pcat', market: 'pmkt', goal: 'pgoal' };
  const issueKeys: Record<string, string> = { cat: 'cat', status: 'ist', respDept: 'idept', year: 'iyear', month: 'imonth', inPerf: 'iperf' };
  const [filters, setFilters] = useState<FilterState>(() => Object.fromEntries(Object.entries(filterKeys).map(([key, legacy]) => [key, multipleState(stored[legacy])])));
  const [issueFilters, setIssueFilters] = useState<Record<string, string[]>>(() => Object.fromEntries(Object.entries(issueKeys).map(([key, legacy]) => [key, multipleState(stored[legacy])])));
  const changeFilters = (next: FilterState) => {
    setFilters(next); saveUserState({ f: Object.fromEntries(Object.entries(filterKeys).map(([key, legacy]) => [legacy, next[key as keyof FilterState] ?? []])) });
  };
  const changeIssues = (next: Record<string, string[]>) => {
    setIssueFilters(next); saveUserState({ f: Object.fromEntries(Object.entries(issueKeys).map(([key, legacy]) => [legacy, next[key] ?? []])) });
  };
  const [code, setCode] = useState<string | null>(null), [detailDirty, setDetailDirty] = useState(false);
  const [editing, setEditing] = useState<{ dataset: string; row?: BoundRow } | null>(null);
  const [deleting, setDeleting] = useState<{ dataset: string; row: BoundRow } | null>(null);
  const [drill, setDrill] = useState<Drill | null>(null);
  const [gridDirty, setGridDirty] = useState<Record<string, boolean>>({});
  const [granularity, setGranularity] = useState<'month' | 'quarter' | 'year'>(() => stored.gran === 'quarter' || stored.gran === 'year' ? stored.gran : 'month');
  const [ganttSort, setGanttSort] = useState(() => stored.gsort === 'prio' ? 'prio' : 'date');
  const trackGrid = useCallback((key: string, dirty: boolean) => setGridDirty((before) => before[key] === dirty ? before : { ...before, [key]: dirty }), []);
  const dirty = !!editing || detailDirty || Object.values(gridDirty).some(Boolean);
  useEffect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', guard); return () => window.removeEventListener('beforeunload', guard);
  }, [dirty]);
  if (!snapshot) return null;
  const source = snapshot, context = source.context, identity = context.bootstrap;
  const canEdit = (dataset: string) => context.writableDatasets.includes(dataset);
  const boundRow = (dataset: string, row: BusinessRow) => {
    const bound = bindRows(rowsOf(source, dataset), context.rowKeys[dataset], context.rowVersions[dataset]);
    if (!bound.editable) { void message.error(bound.reason); return; }
    return bound.rows.find((item) => dataset === 'projects' ? item.value.code === row.code : item.value === row);
  };
  const edit = (dataset: string, row: BusinessRow) => { if (!canEdit(dataset)) return; const bound = boundRow(dataset, row); if (bound) setEditing({ dataset, row: bound }); };
  const openProject = (projectCode: string) => { if (!identity.issueAllProjects && projectCode) { setDrill(null); setCode(projectCode); } };
  const table = (dataset: string, rows: BusinessRow[], fields?: string[], extraColumns?: ColumnsType<BusinessRow>) => <BusinessTable dataset={dataset} source={source} rows={rows}
    fields={fields} extraColumns={extraColumns} onProject={identity.issueAllProjects ? undefined : openProject}
    onEdit={canEdit(dataset) ? (row) => edit(dataset, row) : undefined}
    onDelete={canEdit(dataset) && (context.deletableDatasets.includes(dataset)
      || dataset === 'projects' && identity.flags.projectAdmin && context.cascadeDeleteDatasets.includes(dataset))
      ? (row) => { const bound = boundRow(dataset, row); if (bound) setDeleting({ dataset, row: bound }); } : undefined} />;
  const showDrill = (title: string, dataset: string, rows: BusinessRow[]) => {
    const bound = bindRows(rowsOf(source, dataset), context.rowKeys[dataset], context.rowVersions[dataset]);
    const selected = bound.rows.filter((item) => rows.some((row) => dataset === 'projects' ? item.value.code === row.code : item.value === row));
    const keys = selected.length === rows.length && selected.every((item) => item.rowKey !== null)
      ? selected.map((item) => item.rowKey!) : null;
    setDrill({ title, dataset, rows, keys });
  };
  const projectDrill = (title: string, rows: BusinessRow[]) => showDrill(title, 'projects', rows);
  const goalDrill = (title: string, rows: BusinessRow[]) => showDrill(title, 'goals', rows);
  const drillRows = drill?.keys ? bindRows(rowsOf(source, drill.dataset), context.rowKeys[drill.dataset], context.rowVersions[drill.dataset])
    .rows.filter((row) => row.rowKey !== null && drill.keys!.includes(row.rowKey)).map((row) => row.value) : drill?.rows ?? [];
  const f = portfolio(source), projects = rowsOf(source, 'projects'), meta = source.data.meta;
  const cost = costModel(source, filters), progress = progressModel(source, filters);
  let aiSource = analysisSource(source, view, filters);
  const groupProjects = (field: string, missing: string) => {
    const groups = new Map<string, BusinessRow[]>();
    projects.forEach((project) => { const name = String(project[field] || missing); if (!groups.has(name)) groups.set(name, []); groups.get(name)!.push(project); });
    return [...groups].map(([name, rows]) => ({ label: name, value: rows.length, onClick: () => projectDrill(name, rows) }));
  };
  const yUse = number(meta.yearBudget) ? (number(meta.spendAll) ?? 0) / Number(meta.yearBudget) * 100 : 0;
  let content;
  if (view === 'overview') content = <>
    <div className="business-kpis">
      <Metric title="在研项目总数" value={projects.length} help={`制剂${projects.filter((project) => project.big === '制剂').length} · 原料药${projects.filter((project) => project.big === '原料药').length}`} onClick={() => projectDrill('全部在研项目', projects)} />
      <Metric title="年度KPI完成" value={`${f.finN}/${f.planN}`} help={`完成率 ${pct(f.planN ? f.finN / f.planN * 100 : 0)} ｜ 按期${f.onN}项`} onClick={() => goalDrill('已完成的年度目标', f.fin)} />
      <Metric title="按期完成率" value={pct(f.finN ? f.onN / f.finN * 100 : 0)} help={`滞后完成${f.finN - f.onN}项`} onClick={() => goalDrill('滞后完成的年度目标', f.fin.filter((goal) => goal.ontime === '逾期'))} />
      <Metric title="年度绩效得分" value={f.sc.toFixed(1)} help={`满分基准 ${f.pw.toFixed(1)} 分`} onClick={() => projectDrill('项目绩效得分明细', projects.filter((project) => project.pw !== null && project.pw !== undefined))} />
      {identity.scope === 'all' && <Metric title="年度预算使用率" value={pct(yUse)} help={`${amount(meta.spendAll)} / ${amount(meta.yearBudget)}万元（全口径）`}
        onClick={identity.allowedPages.includes('cost') ? () => void navigate('/cost') : undefined} />}
      <Metric title="立项预算使用" value={pct(sum(projects, 'totB') ? sum(projects, 'totS') / sum(projects, 'totB') * 100 : null)} help={`${amount(sum(projects, 'totS'))} / ${amount(sum(projects, 'totB'))}万元`} onClick={() => projectDrill('立项预算使用情况', costModel(source, {}).rows)} />
      {identity.scope === 'all' && <Metric title="研发人员" value={sum(rowsOf(source, 'depts').filter((dept) => dept.inEff), 'n')} help="所级人员不计入分母"
        onClick={identity.allowedPages.includes('staff') ? () => void navigate('/staff') : undefined} />}
      <Metric title="滞后" value={f.overdue.length} help="计划日已过但未完成" onClick={() => goalDrill('滞后的年度目标', f.overdue)} />
    </div>
    <div className="business-charts">
      <Card title="年度目标达成（实际 / 计划）" size="small"><BarChart label="年度目标达成" items={achievements(source).map((item) => ({
        label: `${item.goal} ${item.finN}/${item.planN ?? '—'}`, value: item.finN, color: (item.rate ?? 0) >= 70 ? '#2e9e6b' : (item.rate ?? 0) >= 45 ? '#e8a33d' : '#d9534f',
        onClick: () => goalDrill(String(item.goal), item.rows),
      }))} /></Card>
      <Card title="项目类型构成" size="small"><BarChart label="大类构成" items={groupProjects('big', '未定')} /><BarChart label="子类构成" items={groupProjects('sub', '未定')} /></Card>
      {identity.scope === 'all' && <><Card title="年度预算结构（万元）" size="small"><BarChart label="年度预算结构" items={[
        { label: '已明确到项目', value: number(meta.namedBudget), onClick: () => projectDrill('有年度预算的项目', projects.filter((project) => project.yrB !== null && project.yrB !== undefined)) },
        { label: '其他预算(机动)', value: number(meta.otherBudget), onClick: () => projectDrill('机动预算项目', projects.filter((project) => project.yrB === null || project.yrB === undefined)) },
      ]} /></Card><Card title="年度预算使用率（全口径）" size="small"><Progress type="dashboard" percent={yUse} format={() => pct(yUse)} />
        <Typography.Paragraph>含非项目归集科目 {amount(meta.nonProj)} 万元；仅项目口径 {pct(number(meta.yearBudget) ? Number(meta.spendProj) / Number(meta.yearBudget) * 100 : 0)}</Typography.Paragraph></Card></>}
    </div>
    <Card title="里程碑分布（年度目标所处阶段）" size="small"><BarChart label="里程碑分布" items={[1, 2, 3, 4, 5, 6].map((milestone) => {
      const rows = rowsOf(source, 'goals').filter((goal) => Number(goal.ms) === milestone);
      const names = meta.msName as Record<string, string> | undefined;
      return { label: names?.[milestone] ?? `M${milestone}`, value: rows.length, onClick: () => goalDrill(`里程碑 ${milestone}`, rows) };
    })} /></Card>
  </>;
  else if (view === 'cost') content = <>
    <ProjectFilters source={source} value={filters} onChange={changeFilters} />
    <div className="business-kpis">
      {identity.scope === 'all' && <><Metric title="年度总预算" value={amount(meta.yearBudget)} help={`其中机动${amount(meta.otherBudget)}万元`} /><Metric title="年度已使用" value={amount(meta.spendAll)} help={`使用率${pct(yUse)}（全口径）`} /></>}
      <Metric title="立项总预算" value={amount(cost.totB)} help={`${cost.rows.length}个项目，单位万元`} />
      <Metric title="立项累计支出" value={amount(cost.totS)} help={`使用率${pct(cost.totB ? cost.totS / cost.totB * 100 : null)}`} />
      <Metric title="立项超支项目" value={cost.over.length} help={`另有${cost.high.length}个≥80%`} onClick={() => projectDrill('立项预算超支项目', cost.over)} />
      <Metric title="年度预算超支" value={cost.yOver.length} help="年度使用率>100%" onClick={() => projectDrill('年度预算超支项目', cost.yOver)} />
    </div>
    <div className="business-charts"><Card title="年度预算结构（万元）" size="small"><BarChart label="年度预算结构" items={[
      { label: '已明确到项目', value: number(meta.namedBudget) }, { label: '其他预算(机动)', value: number(meta.otherBudget) },
    ]} /></Card><Card title="立项预算使用率 TOP15" size="small"><BarChart label="预算使用率TOP15" items={[...cost.rows].filter((project) => project.totR !== null)
      .sort((a, b) => b.totR! - a.totR!).slice(0, 15).map((project) => ({ label: String(project.code), value: project.totR,
        color: project.totR! > 100 ? '#d9534f' : project.totR! >= 80 ? '#e8a33d' : '#4f91c9', onClick: () => openProject(String(project.code)) }))} /></Card></div>
    <Card title={`项目成本明细（${cost.rows.length}个项目）`} size="small"><BusinessTable dataset="projects" source={source} rows={cost.rows}
      fields={['prio', 'code', 'name', 'dept', 'big', 'sub', 'totB', 'totS', 'yrB', 'yrS']} onProject={openProject}
      onEdit={canEdit('projects') ? (row) => edit('projects', row) : undefined} extraColumns={[
        { title: '立项使用率', dataIndex: 'totR', width: 150, render: (value) => value === null ? '无预算' : pct(value) },
        { title: '年度预算使用率', dataIndex: 'yrR', width: 150, render: (value) => pct(value) },
      ]} /><Typography.Text type="secondary">金额单位：万元；支出取服务端财务来源，0与未填分别显示。</Typography.Text></Card>
  </>;
  else if (view === 'progress') {
    const priority = (goal: BusinessRow) => number(projects.find((project) => project.code === goal.code)?.prio) ?? 9999;
    const gantt = [...progress.goals].sort((a, b) => (ganttSort === 'prio' ? priority(a) - priority(b) : 0)
      || String(a.planLast || '9').localeCompare(String(b.planLast || '9'))).slice(0, 80);
    content = <>
      <ProjectFilters source={source} value={filters} onChange={changeFilters} withGoals />
      <div className="business-kpis"><Metric title="年度计划目标" value={progress.planN} /><Metric title="已完成" value={progress.fin.length}
        help={`完成率${pct(progress.planN ? progress.fin.length / progress.planN * 100 : 0)}`} onClick={() => goalDrill('已完成年度目标', progress.fin)} />
        <Metric title="按期完成" value={progress.on.length} help={`按期完成率${pct(progress.fin.length ? progress.on.length / progress.fin.length * 100 : 0)}`} onClick={() => goalDrill('按期完成年度目标', progress.on)} />
        <Metric title="滞后" value={progress.lag.length} help={`滞后率${pct(progress.goals.length ? progress.lag.length / progress.goals.length * 100 : 0)}`} onClick={() => goalDrill('滞后及滞后完成年度目标', progress.lag)} /></div>
      <Card title="年度目标达成明细" size="small"><Table rowKey={(row) => `${row.goal}|${row.big}`} dataSource={progress.achievements} pagination={false} scroll={{ x: 1200 }}
        onRow={(row) => ({ onClick: () => goalDrill(String(row.goal), row.rows) })} columns={[
          ...['年度目标', '大类', '计划', '实际完成', '其中按期', '其中滞后完成', '未完成', '完成率', '按期率', 'KPI分组'].map((title, i) => ({
            title, dataIndex: ['goal', 'big', 'planN', 'finN', 'onN', 'lateN', 'unfinN', 'rate', 'onRate', 'group'][i],
            render: (value: unknown) => i === 7 || i === 8 ? pct(number(value)) : String(value ?? '—'),
          })),
        ]} /></Card>
      <Card title="项目进度甘特" size="small" extra={<Flex wrap gap="small"><Segmented value={ganttSort} onChange={(value) => { setGanttSort(String(value)); saveUserState({ f: { gsort: value } }); }}
        options={[{ value: 'date', label: '按计划完成日' }, { value: 'prio', label: '按优先度' }]} />
        <Segmented value={granularity} onChange={(value) => { setGranularity(value as typeof granularity); saveUserState({ f: { gran: value } }); }} options={[{ value: 'month', label: '月度' }, { value: 'quarter', label: '季度' }, { value: 'year', label: '年度' }]} /></Flex>}>
        <GanttChart cutoff={context.defaultMonth} granularity={granularity} rows={gantt.map((goal, i) => ({ key: String(i),
          label: `${ganttSort === 'prio' && priority(goal) < 9999 ? `#${priority(goal)} ` : ''}${goal.code} ${goal.goal}`, end: goal.planLast, fin: done(goal) ? goal.fin : null,
          color: !done(goal) && dueBy(goal, context.defaultMonth) ? '#d9534f' : '#79b3ff', onClick: () => openProject(String(goal.code)) }))} />
        <Typography.Text type="secondary">跟随上方筛选，显示{gantt.length}/{progress.goals.length}项；未画出的{Math.max(0, progress.goals.length - gantt.length)}项目标保留在下方清单。</Typography.Text>
      </Card>
      <Card title={`滞后清单（${progress.lag.length}项）`} size="small">{table('goals', progress.lag, undefined, [['cause', '原因大类'], ['actProg', '措施进度']].map(([field, title]) => ({ title, key: field, width: 200, render: (_value, row) => String(rowsOf(source, 'deviation').find((item) => item.code === row.code)?.[field] || '—') })))}</Card>
      <Card title="目标、进度计划、关键节点与纠偏维护" size="small"><Tabs items={['goals', 'tasks', 'nodes', 'deviation']
        .filter((dataset) => context.allowedDatasets.includes(dataset)).map((dataset) => ({ key: dataset, label: datasets[dataset].title.replace('底单', ''),
          children: <TrackedGrid dataset={dataset} onDirty={trackGrid} codes={new Set(progress.goals.map((goal) => goal.code))} /> }))} /></Card>
    </>;
  } else if (view === 'issues') {
    const issues = rowsOf(source, 'issues'), closed = issues.filter((issue) => issue.status === '已闭环');
    const overdue = issues.filter((issue) => issue.status !== '已闭环' && issue.targetYm && String(issue.targetYm) < context.defaultMonth);
    const high = issues.filter((issue) => issue.prio === '高' && issue.status !== '已闭环');
    const valueOf = (row: BusinessRow, field: string) => field === 'year' ? String(row.raiseYm ?? '').slice(0, 4) : field === 'month' ? String(row.raiseYm ?? '').slice(5, 7) : String(row[field] ?? '');
    const filtered = issues.filter((issue) => Object.entries(issueFilters).every(([field, values]) => !values.length
      || values.some((value) => field === 'respDept' ? valueOf(issue, field).includes(value) : valueOf(issue, field) === value)));
    aiSource = analysisSource(source, view, filters, filtered);
    content = <>
      <Flex gap="small" wrap>{[['cat', '类别'], ['status', '状态'], ['respDept', '责任部门'], ['year', '提出年份'], ['month', '提出月份'], ['inPerf', '纳入绩效考核']].map(([field, label]) => <Select
        key={field} mode="multiple" allowClear aria-label={label} placeholder={`全部${label}`} style={{ minWidth: 170 }} value={issueFilters[field] ?? []}
        options={(field === 'inPerf' ? ['是', '否'] : sortedOptions(issues.map((issue) => valueOf(issue, field)))).map((value) => ({ value, label: value }))}
        onChange={(value) => changeIssues({ ...issueFilters, [field]: value })} />)}<Button onClick={() => changeIssues({})}>清除筛选</Button></Flex>
      <div className="business-kpis"><Metric title="问题总数" value={issues.length} /><Metric title="已闭环" value={closed.length} help={`闭环率${pct(issues.length ? closed.length / issues.length * 100 : 0)}`} />
        <Metric title="逾期未闭环" value={overdue.length} onClick={() => showDrill('逾期未闭环', 'issues', overdue)} />
        <Metric title="高优先级未闭环" value={high.length} onClick={() => showDrill('高优先级未闭环', 'issues', high)} /></div>
      <Card title="问题类别分布" size="small"><BarChart label="问题类别分布" items={sortedOptions(issues.map((issue) => issue.cat)).map((category) => ({ label: category,
        value: issues.filter((issue) => issue.cat === category).length, onClick: () => showDrill(`类别：${category}`, 'issues', issues.filter((issue) => issue.cat === category)) }))} /></Card>
      <Card title={`问题台账（${filtered.length}条）`} size="small" extra={canEdit('issues') && <Button onClick={() => setEditing({ dataset: 'issues' })}>新增问题</Button>}>
        {table('issues', filtered)}
      </Card>
    </>;
  } else {
    const risks = rowsOf(source, 'risks'), scored = risks.filter((risk) => number(risk.prob) !== null && number(risk.impact) !== null);
    content = <>
      <div className="business-kpis"><Metric title="风险条目" value={risks.length} /><Metric title="已完成量化评估" value={`${scored.length}/${risks.length}`} />
        <Metric title="高等级风险" value={risks.filter((risk) => risk.level === '高').length} /><Metric title="涉及项目" value={new Set(risks.map((risk) => risk.code).filter(Boolean)).size} /></div>
      {!scored.length && <Alert type="info" title="等级、发生概率、影响程度和处置状态待填写；系统不代填量化值。" />}
      <div className="business-charts"><Card title="风险类型分布" size="small"><BarChart label="风险类型分布" items={sortedOptions(risks.map((risk) => risk.type)).map((type) => ({
        label: type, value: risks.filter((risk) => risk.type === type).length, onClick: () => showDrill(type, 'risks', risks.filter((risk) => risk.type === type)),
      }))} /></Card><Card title="风险矩阵（概率 × 影响）" size="small">{scored.length ? <svg viewBox="0 0 520 320" role="img" aria-label="风险矩阵" className="risk-matrix">
        <line x1={45} x2={490} y1={275} y2={275} stroke="#8994a6" /><line x1={45} x2={45} y1={25} y2={275} stroke="#8994a6" />
        <text x={215} y={308}>发生概率 %（0–100）</text><text x={8} y={19}>影响（0–5）</text>
        {scored.map((risk, i) => <g key={i} role="button" tabIndex={0} onClick={() => openProject(String(risk.code))} onKeyDown={(event) => { if (event.key === 'Enter') openProject(String(risk.code)); }}>
          <title>{String(risk.code)} {String(risk.desc)}；概率{String(risk.prob)}%，影响{String(risk.impact)}</title>
          <circle cx={45 + Number(risk.prob) / 100 * 445} cy={275 - Number(risk.impact) / 5 * 250} r={9} fill={risk.level === '高' ? '#d9534f' : risk.level === '中' ? '#e8a33d' : '#4f91c9'} />
          <text x={57 + Number(risk.prob) / 100 * 445} y={279 - Number(risk.impact) / 5 * 250} fontSize={11}>{String(risk.code)}</text>
        </g>)}
      </svg> : <Typography.Text type="secondary">量化字段填写后显示风险矩阵</Typography.Text>}</Card></div>
      <Card title={`风险台账（${risks.length}条）`} size="small" extra={canEdit('risks') && <Button onClick={() => setEditing({ dataset: 'risks' })}>新增风险</Button>}>
        {table('risks', risks)}<Typography.Text type="secondary">综合风险值＝概率×影响÷100。</Typography.Text>
      </Card>
    </>;
  }
  return <section className="business-page"><UnsavedChangesGuard dirty={dirty} />
    <Typography.Title level={3}>{({ overview: '项目总览', progress: '项目进度', cost: '成本分析', issues: '问题闭环', risk: '风险预警' })[view]}</Typography.Title>
    {content}
    <AnalysisPanel source={aiSource} page={view} />
    {code && <ProjectDrawer key={code} code={code} source={source} refresh={refresh} onClose={() => setCode(null)} onDirtyChange={setDetailDirty} />}
    {editing && <RowEditor dataset={editing.dataset} snapshot={source} row={editing.row} refresh={refresh} onClose={() => setEditing(null)} />}
    {deleting && <DeleteRow dataset={deleting.dataset} snapshot={source} row={deleting.row} refresh={refresh} onClose={() => setDeleting(null)} />}
    {drill && <Modal open width={1200} title={drill.title} onCancel={() => setDrill(null)} footer={<Button onClick={() => setDrill(null)}>关闭</Button>}>
      {table(drill.dataset, drillRows)}
      {drill.dataset === 'projects' && <Table size="small" pagination={false} rowKey={(row) => String(row.code)} dataSource={drillRows} columns={[
        { title: '项目代码', dataIndex: 'code' }, { title: '年度目标完成度', render: (_value, row) => pct(projectStats(source, row.code).cr) },
        { title: '绩效得分', render: (_value, row) => amount(projectStats(source, row.code).score) },
        { title: '立项使用率', render: (_value, row) => pct(budgetRate(row.totB, row.totS)) },
      ]} />}
    </Modal>}
  </section>;
}
