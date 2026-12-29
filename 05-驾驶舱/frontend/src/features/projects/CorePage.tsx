import { useEffect, useMemo, useState } from 'react';
import type { ColumnsType } from 'antd/es/table';
import { Alert, App, Button, Card, Descriptions, Flex, Modal, Segmented, Select, Statistic, Table, Typography } from 'antd';
import { useBoard } from '../../app/BoardProvider';
import type { BusinessRow } from '../../api/types';
import { BusinessTable, RateCell, StatusTag } from '../../components/BusinessTable';
import { BubbleChart, ColumnChart, DonutChart, GaugeChart, chartNumber } from '../../components/SvgCharts';
import { BarChart } from '../../components/BarChart';
import { Planned } from '../annual/Plans';
import { CostAnnual } from '../annual/CostAnnual';
import { GanttChart } from '../../components/GanttChart';
import { ProjectDrawer } from '../../components/ProjectDrawer';
import { ProjectFilters } from '../../components/ProjectFilters';
import { RowEditor } from '../../components/RowEditor';
import { DeleteRow } from '../../components/DeleteRow';
import { UnsavedChangesGuard } from '../../components/UnsavedChangesGuard';
import { bindRows, type BoundRow } from '../../domain/records';
import { IssueDepartmentSelect } from '../../components/IssueDepartmentSelect';
import { issueDepartments, rowsOf, sortedOptions } from '../../domain/fields';
import { achievements, cancelled, done, goalLateDays, goalOverdue, goalStatus, number, portfolio, projectStats, sum } from '../../domain/business';
import { budgetRate, costModel, progressModel, type ProjectFilters as FilterState } from '../../domain/projectViews';
import { useNavigate } from 'react-router';
import { multipleState, savedFilters } from '../../app/navigation';
import { AnalysisPanel } from '../ai/AnalysisPanel';
import { analysisSource } from '../../domain/ai';

type CoreView = 'overview' | 'progress' | 'cost' | 'issues' | 'risk';
const pct = (value: number | null) => value === null ? '—' : `${value.toFixed(1)}%`;
const amount = (value: unknown) => chartNumber(number(value));
interface Drill { title: string; dataset: string; rows: BusinessRow[]; keys: string[] | null }

function Metric({ title, value, help, onClick, tone = '', unit }: { title: string; value: string | number; help?: string; onClick?: () => void; tone?: string; unit?: string }) {
  return <Card className={`metric-${tone}`} size="small" hoverable={!!onClick} role={onClick ? 'button' : undefined} tabIndex={onClick ? 0 : undefined}
    onClick={onClick} onKeyDown={(event) => { if (onClick && ['Enter', ' '].includes(event.key)) { event.preventDefault(); onClick(); } }}>
    <Statistic title={<>{title}{onClick && <span className="metric-drill">🔍</span>}</>} value={value} formatter={() => typeof value === 'string' && value.includes('/') ? <>{value.split('/')[0]}<small className="metric-denominator">/{value.split('/')[1]}</small></> : value} suffix={unit} /><Typography.Text type="secondary">{help}</Typography.Text>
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
  const directory = snapshot?.context.issueDepartments;
  const filterPaths = useMemo(() => {
    if (!snapshot || view !== 'issues' || !directory) return [];
    const used = new Set(rowsOf(snapshot, 'issues').flatMap((row) => issueDepartments(row.respDept, directory)));
    return directory.paths.filter((parts) => used.has(parts.join('-')));
  }, [snapshot, view, directory]);
  const [issueFilters, setIssueFilters] = useState<Record<string, string[]>>(() => Object.fromEntries(Object.entries(issueKeys).map(([key, legacy]) => {
    const values = multipleState(stored[legacy]);
    return [key, key === 'respDept' ? issueDepartments(values, directory)
      .filter((name) => filterPaths.some((path) => path.join('-') === name)) : values];
  })));
  const changeFilters = (next: FilterState) => {
    setFilters(next); saveUserState({ f: Object.fromEntries(Object.entries(filterKeys).map(([key, legacy]) => [legacy, next[key as keyof FilterState] ?? []])) });
  };
  const changeIssues = (next: Record<string, string[]>) => {
    setIssueFilters(next); saveUserState({ f: Object.fromEntries(Object.entries(issueKeys).map(([key, legacy]) => [legacy, next[key] ?? []])) });
  };
  const [code, setCode] = useState<string | null>(null), [detailDirty, setDetailDirty] = useState(false);
  const [editing, setEditing] = useState<{ dataset: string; row?: BoundRow } | null>(null);
  const [deleting, setDeleting] = useState<{ dataset: string; row: BoundRow } | null>(null);
  const [issueDetail, setIssueDetail] = useState<BusinessRow | null>(null);
  const [drill, setDrill] = useState<Drill | null>(null);
  const [granularity, setGranularity] = useState<'month' | 'quarter' | 'year'>(() => stored.gran === 'quarter' || stored.gran === 'year' ? stored.gran : 'month');
  const [ganttSort, setGanttSort] = useState(() => stored.gsort === 'dept' ? 'dept' : stored.gsort === 'prio' ? 'prio' : 'date');
  const [showAll,setShowAll]=useState(false), [includeOther,setIncludeOther]=useState(false);
  const [kpiGroup,setKpiGroup]=useState<string>();
  const dirty = !!editing || detailDirty;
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
  const table = (dataset: string, rows: BusinessRow[], fields?: string[] | Record<string, string>, extraColumns?: ColumnsType<BusinessRow>) => <BusinessTable dataset={dataset} source={source} rows={rows}
    fields={fields ?? (dataset === 'issues' ? ['prio','cat','code','desc','respDept','resp','raiseYm','targetYm','prog','status','detail','inPerf']
      : dataset === 'risks' ? ['level','type','code','goal','dept','desc','owner','prob','impact','cv','status']
      : dataset === 'goals' ? ['code','name','dept','owner','goal','planLast','fin','status']
      : dataset === 'projects' ? view === 'cost' ? ['prio','code','name','dept','owner','totB','totS','totR','yrB','yrS'] : ['code','name','big','sub','stage','dept','owner','totB','totR','pw'] : undefined)} extraColumns={dataset === 'risks' ? [{title:'综合风险值',key:'cv',render:(_value,row) => number(row.prob) === null || number(row.impact) === null ? '—' : (Number(row.prob) * Number(row.impact) / 100).toFixed(1)}] : dataset === 'projects' && !extraColumns ? [{title:view === 'cost' ? '立项使用率' : '使用率',key:'totR',render:(_value,row) => view === 'cost' ? <RateCell value={budgetRate(row.totB,row.totS)} /> : pct(budgetRate(row.totB,row.totS))}] : extraColumns} rowActions={false}
    onRowClick={(row) => dataset === 'issues' ? setIssueDetail(row) : dataset === 'risks' ? edit(dataset,row) : openProject(String(row.code))} onProject={identity.issueAllProjects ? undefined : openProject}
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
  const yearRateUnavailable = !!context.annual && (!number(meta.yearBudget) || number(meta.spendAll) == null);
  const yUse = number(meta.yearBudget) ? (number(meta.spendAll) ?? 0) / Number(meta.yearBudget) * 100 : 0;
  let content;
  if (view === 'overview') content = <>
    <div className="business-kpis">
      <Metric title="在研项目总数" value={projects.length} unit="个" help={`制剂${projects.filter((project) => project.big === '制剂').length} · 原料药${projects.filter((project) => project.big === '原料药').length}`} onClick={() => projectDrill('全部在研项目', projects)} />
      <Metric title="年度KPI完成" value={`${f.finN}/${f.planN}`} tone={f.finN / (f.planN || 1) >= .7 ? 'ok' : f.finN / (f.planN || 1) >= .45 ? 'warn' : 'bad'} help={`完成率 ${pct(f.planN ? f.finN / f.planN * 100 : 0)} ｜ 按期${f.onN}项`} onClick={() => goalDrill('已完成的年度目标', f.fin)} />
      <Metric title="按期完成率" value={pct(f.finN ? f.onN / f.finN * 100 : 0)} tone={f.onN / (f.finN || 1) >= .8 ? 'ok' : f.onN / (f.finN || 1) >= .6 ? 'warn' : 'bad'} help={`滞后完成${f.finN - f.onN}项`} onClick={() => goalDrill('滞后完成的年度目标', f.fin.filter((goal) => goal.ontime === '逾期'))} />
      <Metric title="年度绩效得分" value={f.sc.toFixed(1)} unit="分" tone={f.pw && f.sc / f.pw >= .7 ? 'ok' : 'warn'} help={`满分基准 ${f.pw.toFixed(1)} 分`} onClick={() => projectDrill('项目绩效得分明细', f.performanceProjects.filter((project) => project.pw !== null && project.pw !== undefined))} />
      {identity.scope === 'all' && <Metric title="年度预算使用率" value={yearRateUnavailable ? '—' : pct(yUse)} tone={yUse >= 90 ? 'bad' : yUse >= 70 ? 'warn' : 'ok'} help={`${amount(meta.spendAll)} / ${amount(meta.yearBudget)}万元（全口径）`}
        onClick={identity.allowedPages.includes('cost') ? () => void navigate('/cost') : undefined} />}
      <Metric title="立项预算使用" value={pct(sum(projects, 'totB') ? sum(projects, 'totS') / sum(projects, 'totB') * 100 : null)} help={`${amount(sum(projects, 'totS'))} / ${amount(sum(projects, 'totB'))}万元`} onClick={() => projectDrill('立项预算使用情况', costModel(source, {}).rows)} />
      {identity.scope === 'all' && <Metric title="研发人员" value={sum(rowsOf(source, 'depts').filter((dept) => dept.inEff), 'n')} unit="人" help={`${rowsOf(source, 'depts').filter((dept) => dept.inEff).length} 个科室 ｜ 人效比 ${sum(rowsOf(source, 'depts').filter((dept) => dept.inEff), 'n') ? (projects.length / sum(rowsOf(source, 'depts').filter((dept) => dept.inEff), 'n')).toFixed(2) : '—'} 项目/人`}
        onClick={identity.allowedPages.includes('staff') ? () => void navigate('/staff') : undefined} />}
      <Metric title="滞后" value={f.overdue.length} unit="项" tone={f.overdue.length > 10 ? 'bad' : f.overdue.length ? 'warn' : 'ok'} help="已到期未完成，包含仍在进行的目标；已取消不计入" onClick={() => goalDrill('滞后的年度目标', f.overdue)} />
    </div>
    <div className="business-charts">
      <Card title="年度目标达成（实际 / 计划）" size="small" extra="点柱子看是哪几个项目"><ColumnChart height={225} label="年度目标达成" items={achievements(source).map((item) => ({
        label: `${String(item.goal).replace(/\(.*\)/, '').replace('临床与非临床样品','临床与\n非临床样品')}\n${item.finN}/${item.planN ?? '—'}`, value: item.finN, color: (item.rate ?? 0) >= 70 ? '#2e9e6b' : (item.rate ?? 0) >= 45 ? '#e8a33d' : '#d9534f',
        onClick: () => goalDrill(String(item.goal), item.rows),
      }))} /></Card>
      <Card title="项目类型构成" size="small" extra="点扇区看项目清单"><div className="donut-pair"><DonutChart label="大类构成" size={165} sub="项目" items={groupProjects('big', '未定')} /><DonutChart label="子类构成" size={165} sub="子类" items={groupProjects('sub', '未定')} /></div></Card>
      {identity.scope === 'all' && <><Card title="年度预算结构（万元）" size="small" extra={`总预算 ${amount(meta.yearBudget)} 万元`}><DonutChart size={185} center={chartNumber(number(meta.yearBudget), 0)} sub="年度总预算" label="年度预算结构" items={[
        { label: '已明确到项目', color: '#2e75b6', value: number(meta.namedBudget), onClick: () => projectDrill('有年度预算的项目', projects.filter((project) => project.yrB !== null && project.yrB !== undefined)) },
        { label: '其他预算(机动)', color: '#a5cbe9', value: number(meta.otherBudget), onClick: () => projectDrill('机动预算项目', projects.filter((project) => project.yrB === null || project.yrB === undefined)) },
      ]} /></Card><Card title="年度预算使用率（全口径）" size="small"><GaugeChart value={yearRateUnavailable ? null : yUse} label={`已用 ${chartNumber(number(meta.spendAll))} / ${chartNumber(number(meta.yearBudget))} 万元`} />
        <Typography.Paragraph className="chart-note" style={{ textAlign: 'center' }}>含非项目归集科目 {amount(meta.nonProj)} 万元；仅项目口径 {pct(number(meta.yearBudget) ? Number(meta.spendProj) / Number(meta.yearBudget) * 100 : 0)}</Typography.Paragraph></Card></>}
    </div>
    <Card title="里程碑分布（年度目标所处阶段）" size="small" extra="点柱子看是哪几个项目"><ColumnChart label="里程碑分布" items={[1, 2, 3, 4, 5, 6].map((milestone) => {
      const rows = rowsOf(source, 'goals').filter((goal) => Number(goal.ms) === milestone);
      const names = meta.msName as Record<string, string> | undefined;
      return { label: names?.[milestone] ?? `M${milestone}`, value: rows.length, onClick: () => goalDrill(`里程碑 ${milestone}`, rows) };
    })} /></Card>
  </>;
  else if (view === 'cost') content = <>
    <ProjectFilters source={source} value={filters} onChange={changeFilters} count={cost.rows.length} />
    <div className="business-kpis">
      {identity.scope === 'all' && <><Metric title="年度总预算" value={context.annual && meta.yearBudget==null?'待维护':amount(meta.yearBudget)} unit="万元" help={`其中机动${amount(meta.otherBudget)}万元`} /><Metric title="年度已使用" value={amount(meta.spendAll)} unit="万元" tone={yUse >= 90 ? 'bad' : yUse >= 70 ? 'warn' : 'ok'} help={`使用率${yearRateUnavailable?'—':pct(yUse)}（全口径）`} /></>}
      <Metric title="立项总预算" value={amount(cost.totB)} unit="万元" help={`${cost.rows.length}个项目，单位万元`} />
      <Metric title="立项累计支出" value={amount(cost.totS)} unit="万元" help={`使用率${pct(cost.totB ? cost.totS / cost.totB * 100 : null)}`} />
      <Metric title="立项超支项目" value={cost.over.length} unit="个" tone={cost.over.length ? 'bad' : 'ok'} help={`另有${cost.high.length}个≥80%`} onClick={() => projectDrill('立项预算超支项目', cost.over)} />
      <Metric title="年度预算超支" value={cost.yOver.length} unit="个" tone={cost.yOver.length ? 'bad' : 'ok'} help="年度使用率>100%" onClick={() => projectDrill('年度预算超支项目', cost.yOver)} />
    </div>
    {identity.scope === 'all' && <div className="business-charts"><Card title="年度预算结构（万元）" size="small" extra={`总预算 ${amount(meta.yearBudget)} 万元`}><DonutChart size={185} center={chartNumber(number(meta.yearBudget), 0)} sub="年度总预算" label="年度预算结构" items={[
      { label: '已明确到项目', color: '#2e75b6', value: number(meta.namedBudget) }, { label: '其他预算(机动)', color: '#a5cbe9', value: number(meta.otherBudget) },
    ]} /></Card><Card title="立项预算使用率 TOP15" size="small" extra="点条看项目详情"><BarChart labelWidth={110} rowHeight={21} decimals={1} suffix="%" label="预算使用率TOP15" items={[...cost.rows].filter((project) => project.totR !== null)
      .sort((a, b) => b.totR! - a.totR!).slice(0, 15).map((project) => ({ label: String(project.code), value: project.totR,
        color: project.totR! > 100 ? '#d9534f' : project.totR! >= 80 ? '#e8a33d' : '#4f91c9', onClick: () => openProject(String(project.code)) }))} /></Card></div>}
    <Card title={`项目成本明细（${cost.rows.length}个项目）`} size="small" extra="金额单位：万元 ｜ 单击行看项目详情，双击可编辑预算等信息"><BusinessTable dataset="projects" source={source} rows={cost.rows}
      fields={['prio', 'code', 'name', 'dept', 'big', 'sub', 'totB', 'totS', 'totR', 'yrB', 'yrS', 'yrR']} onProject={openProject} rowActions={false} onRowClick={(row) => openProject(String(row.code))}
      onEdit={canEdit('projects') ? (row) => edit('projects', row) : undefined} extraColumns={[
        { title: '立项使用率', dataIndex: 'totR', width: 125, render: (value) => value === null ? '无预算' : <RateCell value={value} /> },
        { title: '年度预算使用率', dataIndex: 'yrR', width: 140, render: (value) => value === null ? '—' : <RateCell value={value} /> },
      ]} /></Card>
  </>;
  else if (view === 'progress') {
    const priority = (goal: BusinessRow) => number(projects.find((project) => project.code === goal.code)?.prio) ?? Infinity;
    const ordered = (includeOther?progress.matching:progress.visibleGoals).filter(g=>!kpiGroup || g.group===kpiGroup)
      .sort((a,b)=>(ganttSort==='prio'?priority(a)-priority(b):ganttSort==='dept'?String(a.dept).localeCompare(String(b.dept),'zh-CN'):0)
        || String(a.planLast || '9').localeCompare(String(b.planLast || '9')));
    const gantt=showAll?ordered:ordered.slice(0,80);
    content = <>
      <ProjectFilters source={source} value={filters} onChange={changeFilters} withGoals count={progress.goals.length} />
      <div className="business-kpis"><Metric title="年度计划目标" value={progress.planN} unit="项" help={(filters.dept ?? []).join('、') || '全所'} /><Metric title="已完成" value={progress.fin.length} unit="项" tone={progress.fin.length / (progress.planN || 1) >= .7 ? 'ok' : progress.fin.length / (progress.planN || 1) >= .45 ? 'warn' : 'bad'}
        help={`完成率${pct(progress.planN ? progress.fin.length / progress.planN * 100 : 0)}`} onClick={() => goalDrill('已完成年度目标', progress.fin)} />
        <Metric title="按期完成" value={progress.on.length} unit="项" tone={progress.on.length / (progress.fin.length || 1) >= .8 ? 'ok' : 'warn'} help={`按期完成率${pct(progress.fin.length ? progress.on.length / progress.fin.length * 100 : 0)}`} onClick={() => goalDrill('按期完成年度目标', progress.on)} />
        <Metric title="滞后" value={progress.lag.length} unit="项" tone={progress.lag.length / (progress.goals.length || 1) >= .4 ? 'bad' : progress.lag.length / (progress.goals.length || 1) >= .2 ? 'warn' : 'ok'} help={`滞后率${pct(progress.goals.length ? progress.lag.length / progress.goals.length * 100 : 0)}`} onClick={() => goalDrill('滞后及滞后完成年度目标', progress.lag)} /></div>
      <Card title="年度目标达成明细" size="small" extra="完成率 = 实际完成 ÷ 年度计划数"><Table sortDirections={['descend','ascend','descend']} size="small" rowKey={(row) => `${row.goal}|${row.big}`} dataSource={[...progress.achievements].sort((a,b) => (a.rate ?? -Infinity) - (b.rate ?? -Infinity))} pagination={false} scroll={{ x: 'max-content' }}
        onRow={(row) => ({ onClick: () => goalDrill(String(row.goal), row.rows) })} columns={[
          ...['年度目标', '大类', '计划', '实际完成', '其中按期', '其中滞后完成', '未完成', '完成率', '按期率', 'KPI分组'].map((title, i) => ({
            title, dataIndex: ['goal', 'big', 'planN', 'finN', 'onN', 'lateN', 'unfinN', 'rate', 'onRate', 'group'][i],
            sorter: (a: typeof progress.achievements[number],b: typeof progress.achievements[number]) => { const field = ['goal','big','planN','finN','onN','lateN','unfinN','rate','onRate','group'][i] as keyof typeof a; return typeof a[field] === 'number' ? Number(a[field]) - Number(b[field]) : String(a[field] ?? '').localeCompare(String(b[field] ?? ''), 'zh-CN'); },
            align: i >= 1 ? 'center' as const : undefined,
            render: (value: unknown) => i === 7 ? <RateCell value={value} /> : i === 8 ? pct(number(value)) : String(value ?? '—'),
          })),
        ]} /><div className="table-hint">单击行看详情</div></Card>
      <Card title="项目进度甘特" size="small" extra={<Flex wrap gap="small"><Segmented value={ganttSort} onChange={(value) => { setGanttSort(String(value)); saveUserState({ f: { gsort: value } }); }}
        options={[{ value: 'date', label: '按计划完成日' }, { value: 'prio', label: '按优先度' }, {value:'dept',label:'按科室'}]} />
        <Segmented value={granularity} onChange={(value) => { setGranularity(value as typeof granularity); saveUserState({ f: { gran: value } }); }} options={[{ value: 'month', label: '月度' }, { value: 'quarter', label: '季度' }, { value: 'year', label: '年度' }]} /></Flex>}>
        <GanttChart year={context.annual?.year} cutoff={context.defaultMonth} granularity={granularity} rows={gantt.map((goal, i) => ({ key: String(i),
          label: `${ganttSort === 'prio' && Number.isFinite(priority(goal)) ? `#${priority(goal)} ` : ''}${goal.inKpi==='是'?'':'非KPI · '}${goal.code} ${goal.goal}`, end: goal.planLast, fin: done(goal) ? goal.fin : null,
          ontime: goal.ontime, color: cancelled(goal) ? '#9bb0c4' : undefined, status: goalStatus(source, goal), overdue: goalOverdue(goal), onClick: () => openProject(String(goal.code)) }))} />
        <Flex wrap gap="small" align="center" className="chart-note">
          <Segmented options={['纳入 KPI','全部目标']} value={includeOther?'全部目标':'纳入 KPI'} onChange={v=>setIncludeOther(v==='全部目标')}/>
          <Select aria-label="甘特 KPI 分组" placeholder="全部 KPI 分组" allowClear style={{minWidth:140}} onChange={setKpiGroup}
            options={sortedOptions(progress.matching.map(g=>g.group)).map(value=>({value,label:value}))}/>
          <Button onClick={()=>setShowAll(!showAll)}>{showAll?'恢复前 80 项':'展开全部'}</Button>
          已展示 {gantt.length} / {ordered.length} 项 · {ganttSort==='prio'?'立项管理部数字排名，未排名置后':ganttSort==='dept'?'按科室及计划完成日':'按计划完成日'}
        </Flex>
      </Card>
      <Card title={`滞后清单（${progress.lag.length}项）`} size="small">{table('goals', progress.lag, ['code','name','goal','dept','owner','planLast','fin','status','days','cause','actPct'], [
        { title:'滞后天数', key:'days', render: (_value,row) => { const days = goalLateDays(row); return days === null ? '—' : <b style={{color:days > 60 ? '#d9534f' : days > 30 ? '#e8a33d' : '#6b7c8f'}}>{days}</b>; } },
        ...[['cause','原因大类'],['actPct','措施进度']].map(([field,title]) => ({ title, key:field, render: (_value:unknown,row:BusinessRow) => { const value = rowsOf(source,'deviation').find((item) => item.code === row.code)?.[field]; return value == null ? '—' : field === 'actPct' ? <RateCell value={value} decimals={0} /> : <span className="business-tag business-tag-warn">{String(value)}</span>; } })),
      ])}</Card>
    </>;
  } else if (view === 'issues') {
    const issues = rowsOf(source, 'issues'), closed = issues.filter((issue) => issue.status === '已闭环');
    const overdue = issues.filter((issue) => issue.status !== '已闭环' && issue.targetYm && String(issue.targetYm) < context.defaultMonth);
    const high = issues.filter((issue) => issue.prio === '高' && issue.status !== '已闭环');
    const valueOf = (row: BusinessRow, field: string) => field === 'year' ? String(row.raiseYm ?? '').slice(0, 4) : field === 'month' ? `${Number(String(row.raiseYm ?? '').slice(5, 7))}月` : String(row[field] ?? '');
    const filtered = issues.filter((issue) => Object.entries(issueFilters).every(([field, values]) => {
      if (!values.length) return true;
      const raw = valueOf(issue, field);
      if (field !== 'respDept') return values.includes(raw);
      return issueDepartments(raw, directory).some((name) => values.includes(name));
    }));
    aiSource = analysisSource(source, view, filters, issues);
    content = <>
      <div className="business-kpis"><Metric title="问题总数" value={issues.length} unit="条" help={`截止 ${context.defaultMonth}`} onClick={() => showDrill('全部问题', 'issues', issues)} /><Metric title="已闭环" value={closed.length} unit="条" onClick={() => showDrill('已闭环问题', 'issues', closed)} tone={closed.length / (issues.length || 1) >= .5 ? 'ok' : 'warn'} help={`闭环率${pct(issues.length ? closed.length / issues.length * 100 : 0)}`} />
        <Metric title="高优先未闭环" value={high.length} unit="条" help="需重点督办" tone={high.length > 10 ? 'bad' : high.length ? 'warn' : 'ok'} onClick={() => showDrill('高优先级未闭环问题', 'issues', high)} />
        <Metric title="滞后" value={overdue.length} unit="条" help="目标闭环月已过" tone={overdue.length ? 'bad' : 'ok'} onClick={() => showDrill('滞后问题', 'issues', overdue)} /></div>
      <div className="filter-bar">{[['cat', '类别'], ['status', '状态'], ['respDept', '责任部门'], ['year', '提出年'], ['month', '提出月'], ['inPerf', '纳入绩效考核']].map(([field, label]) => <label className="filter-field" key={field}><span>{label}</span>
        {field === 'respDept' ? <IssueDepartmentSelect label={label} directory={directory} filterPaths={filterPaths}
          value={issueFilters[field]} onChange={(value) => changeIssues({ ...issueFilters, [field]: value })} />
        : <Select mode="multiple" allowClear aria-label={label} placeholder={({cat:'全部类别',status:'全部状态',year:'全部年份',month:'全部月份',inPerf:'全部'} as Record<string,string>)[field]} style={{ minWidth: 108, maxWidth: 220 }} maxTagCount={1} value={issueFilters[field] ?? []}
        options={(field === 'inPerf' ? ['是', '否'] : field === 'cat' ? (meta.issueCats as string[] ?? []) : field === 'month' ? Array.from({length:12},(_,i) => `${i+1}月`) : sortedOptions(issues.map((issue) => valueOf(issue, field)))).map((value) => ({ value, label: value }))}
        onChange={(value) => changeIssues({ ...issueFilters, [field]: value })} />}</label>)}
        {canEdit('issues') && <Button type="primary" onClick={() => setEditing({ dataset: 'issues' })}>+ 新增问题</Button>}
        <span className="filter-summary">筛选出 <b>{filtered.length}</b> 条{Object.values(issueFilters).some((values) => values.length) && <Button type="link" onClick={() => changeIssues({})}>清除筛选</Button>}</span></div>
      <div className="business-charts"><Card title="问题类别分布" size="small" extra="点条看清单"><BarChart labelWidth={120} rowHeight={22} decimals={0} label="问题类别分布" items={[...new Set(issues.map((issue) => String(issue.cat || '')))].map((category) => ({ label: category,
        value: issues.filter((issue) => issue.cat === category).length, onClick: () => showDrill(`类别：${category}`, 'issues', issues.filter((issue) => issue.cat === category)) })).sort((a,b) => b.value - a.value)} /></Card>
      <Card title="闭环进度分布" size="small"><ColumnChart label="闭环进度分布" height={200} items={[
        { label: '已闭环', value: closed.length, color: '#2e9e6b', onClick: () => showDrill('已闭环问题', 'issues', closed) },
        { label: '进行中', value: issues.length - closed.length - overdue.length, color: '#4f91c9', onClick: () => showDrill('进行中问题', 'issues', issues.filter((issue) => issue.status !== '已闭环' && !overdue.includes(issue))) },
        { label: '滞后', value: overdue.length, color: '#d9534f', onClick: () => showDrill('滞后问题', 'issues', overdue) },
      ]} /></Card></div>
      <Card title={`问题台账（${filtered.length}条）`} size="small" extra="默认按优先级 高→低 ｜ 单击看详情，双击可编辑反馈进度">
        {table('issues', filtered, {
          raiseYm: '提出月', prio: '重要级别', cat: '类别', code: '项目', desc: '事项具体内容', respDept: '责任部门',
          resp: '责任人', targetYm: '预计完成时间', status: '当前任务状态', prog: '完成进度', detail: '进度详情', inPerf: '是否纳入绩效考核',
        })}
      </Card>
    </>;
  } else {
    const risks = rowsOf(source, 'risks'), scored = risks.filter((risk) => number(risk.prob) !== null && number(risk.impact) !== null);
    content = <>
      <div className="business-kpis"><Metric title="风险条目" value={risks.length} unit="条" help="来自进度状态中的滞后/风险描述" /><Metric title="已完成量化评估" value={`${scored.length}/${risks.length}`} tone={scored.length ? 'ok' : 'warn'} help={scored.length ? '' : '等级/概率/影响待填写'} />
        <Metric title="高等级风险" value={risks.filter((risk) => risk.level === '高').length} unit="条" tone={risks.some((risk) => risk.level === '高') ? 'bad' : 'warn'} help={risks.some((risk) => risk.level === '高') ? '需优先处置' : '待评估后统计'} /><Metric title="涉及项目" value={new Set(risks.map((risk) => risk.code).filter(Boolean)).size} unit="个" /></div>
      {!scored.length && <Alert type="info" title="等级、发生概率、影响程度和处置状态待填写；系统不代填量化值。" />}
      <div className="business-charts"><Card title="风险类型分布" size="small" extra="点条看清单"><BarChart labelWidth={130} rowHeight={24} decimals={0} label="风险类型分布" items={[...new Set(risks.map((risk) => String(risk.type || '')))].map((type) => ({
        label: type, value: risks.filter((risk) => risk.type === type).length, onClick: () => showDrill(type, 'risks', risks.filter((risk) => risk.type === type)),
      })).sort((a,b) => b.value - a.value)} /></Card><Card title="风险矩阵（概率 × 影响）" size="small">{scored.length ? <BubbleChart label="风险矩阵" points={scored.map((risk) => ({
          x: Number(risk.prob), y: Number(risk.impact), label: `${risk.code} ${String(risk.desc).slice(0, 40)}`, tag: String(risk.code),
          color: risk.level === '高' ? '#d9534f' : risk.level === '中' ? '#e8a33d' : '#4f91c9', onClick: () => openProject(String(risk.code)),
        }))} /> : <Typography.Text type="secondary">量化字段填写后显示风险矩阵</Typography.Text>}</Card></div>
      <Card title={`风险台账（${risks.length}条）`} size="small" extra="综合风险值 = 概率 × 影响 ÷ 100 ｜ 单击行即可填写等级/概率/影响">
        {table('risks', risks)}
      </Card>
    </>;
  }
  return <section className="business-page"><UnsavedChangesGuard dirty={dirty} />
    <Typography.Title level={3}>{({ overview: '项目总览', progress: '项目进度', cost: '成本分析', issues: '问题闭环', risk: '风险预警' })[view]}</Typography.Title>
    {content}
    {context.annual && (view==='progress'||view==='overview') && <Planned source={source} overview={view==='overview'} open={openProject}
      goals={view==='progress'?progress.matching:rowsOf(source,'goals')}/>}
    {context.annual && view==='cost' && <CostAnnual projects={cost.rows} open={openProject}/>}
    <AnalysisPanel source={aiSource} page={view} />
    {code && <ProjectDrawer key={code} code={code} source={source} refresh={refresh} onClose={() => setCode(null)} onDirtyChange={setDetailDirty} />}
    {editing && <RowEditor business dataset={editing.dataset} snapshot={source} row={editing.row} refresh={refresh} onClose={() => setEditing(null)} />}
    {deleting && <DeleteRow dataset={deleting.dataset} snapshot={source} row={deleting.row} refresh={refresh} onClose={() => setDeleting(null)} />}
    {issueDetail && <Modal open centered width="min(1240px,96vw)" className="issue-detail-modal" title="问题详情" onCancel={() => setIssueDetail(null)} footer={null}>
      <Descriptions bordered column={1} size="small" items={[
        { key:'cat', label:'问题类别', children:String(issueDetail.cat || '') }, { key:'prio', label:'优先级', children:<StatusTag value={issueDetail.prio} level /> },
        { key:'project', label:'关联项目', children:issueDetail.code && !identity.issueAllProjects ? <Button type="link" onClick={() => { setIssueDetail(null); openProject(String(issueDetail.code)); }}>{String(issueDetail.code)}</Button> : String(issueDetail.code || '全所') },
        { key:'respDept', label:'责任部门', children:String(issueDetail.respDept || '') }, { key:'resp', label:'责任人', children:String(issueDetail.resp || '') },
        { key:'dates', label:'提出月 / 目标闭环月', children:`${issueDetail.raiseYm || '—'} → ${issueDetail.targetYm || '—'}` },
        { key:'prog', label:'完成进度', children:issueDetail.prog == null ? '—' : <RateCell value={issueDetail.prog} decimals={0} /> }, { key:'status', label:'状态', children:<StatusTag value={issueDetail.status} /> },
        { key:'inPerf', label:'纳入绩效考核', children:String(issueDetail.inPerf || '未定') },
      ]} /><h4 className="detail-heading">问题描述</h4><div className="detail-text">{String(issueDetail.desc || '')}</div>
      <h4 className="detail-heading">进度详情 / 最新反馈</h4><div className="detail-text">{issueDetail.detail ? String(issueDetail.detail) : <span className="cell-muted">暂无反馈</span>}</div>
      {canEdit('issues') && <Button type="primary" style={{ marginTop:14 }} onClick={() => { edit('issues',issueDetail); setIssueDetail(null); }}>编辑反馈进度</Button>}
    </Modal>}
    {drill && <Modal open={!editing} centered width="min(1240px,96vw)" title={drill.title} onCancel={() => setDrill(null)} footer={null}>
      <div className="drill-summary">{drill.dataset === 'goals' ? <><b>{drillRows.length}</b> 项目标 ｜ 已完成 <b style={{color:'#2e9e6b'}}>{drillRows.filter(done).length}</b>（按期 {drillRows.filter((row) => done(row) && row.ontime !== '逾期').length} ｜ 滞后完成 {drillRows.filter((row) => done(row) && row.ontime === '逾期').length}） ｜ 未完成 <b style={{color:'#d9534f'}}>{drillRows.filter((row) => !cancelled(row) && !done(row)).length}</b>（进行中 {drillRows.filter((row) => goalStatus(source,row).startsWith('进行中')).length}；已逾期 {drillRows.filter((row) => goalOverdue(row)).length}） ｜ 已取消 {drillRows.filter(cancelled).length}</> : <>共 <b>{drillRows.length}</b> {drill.dataset === 'projects' ? '个项目' : '条'} ｜ 单击看详情{canEdit(drill.dataset) && '，双击可编辑'}</>}</div>
      {drill.title === '项目绩效得分明细' ? table('projects',drillRows,['code','name','dept','owner','pw','cr','sc'],[
        {title:'完成度',key:'cr',render:(_value,row) => {const stats = projectStats(source,row.code); return <><RateCell value={stats.cr} /> <span className="cell-muted">({stats.done}/{stats.total})</span></>;}},
        {title:'绩效得分',key:'sc',render:(_value,row) => <b>{((number(row.pw) ?? 0) * (projectStats(source,row.code).cr ?? 0) / 100).toFixed(2)}</b>},
      ]) : table(drill.dataset, drillRows)}
    </Modal>}
  </section>;
}
