import { useMemo, useState } from 'react';
import { Card, Flex, Select, Statistic, Table, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import type { BusinessRow } from '../../api/types';
import { exportDate } from '../../api/files';
import { addMonth } from '../../domain/business';
import { calculateIt, itStates, type ItItem } from '../../domain/itOverview';

function monthLabels(row: BusinessRow) {
  const raw = String(row.reportYm ?? ''), valid = /^\d{4}-(0[1-9]|1[0-2])$/.test(raw);
  return { month: valid ? raw : raw ? `月份无效：${raw}` : '月份未填', next: valid ? addMonth(raw, 1) : '月份待确认' };
}
function Evidence({ item }: { item: ItItem }) {
  const labels = monthLabels(item.row);
  return <details><summary>查看原文与依据</summary>
    <Typography.Paragraph>汇报月份：{labels.month}</Typography.Paragraph>
    <Typography.Paragraph>{item.reason ? `${item.reason.category}（辅助判断）` : '未纳入滞后原因分析'}</Typography.Paragraph>
    {item.reason?.matches.map((hit, index) => <div key={index}>{hit.field} · 命中“{hit.word}”</div>)}
    {[[`本月完成（${labels.month}）`, item.row.currentDone], [`次月计划（${labels.next}）`, item.row.nextPlan], ['备注', item.row.remarks]]
      .map(([label, value]) => <div className="ito-source" key={String(label)}><strong>{String(label)}</strong><pre className="text-original">{String(value || '未填')}</pre></div>)}
  </details>;
}
function Panorama({ items, title, independent = false }: { items: ItItem[]; title: string; independent?: boolean }) {
  return <Card className="ito-panel" title={title} size="small"><p className="ito-help">{independent
    ? `不纳入主统计、滞后原因和交付风险；保留原始进度与计划日，请在例会确认${title.startsWith('暂停') ? '恢复' : '收尾'}安排。`
    : '仅正常状态项目；滞后项目排在最前。条长为整体进度原值，百分比直接标注。'}</p>
    {items.length ? items.map((item) => {
      const labels = monthLabels(item.row), state = itStates.find((entry) => entry.key === item.status);
      const days = independent ? '不纳入滞后统计' : item.isLate ? `滞后 ${item.lateDays} 天` : item.dueDay === null ? '日期待补齐' : '—';
      const text = `${item.name} · ${item.stage} · ${item.projectStatus} · ${item.progress === null ? '未填' : item.progress + '%'} · ${days}\n汇报月份：${labels.month}\n本月完成（${labels.month}）：${item.row.currentDone || '未填'}\n次月计划（${labels.next}）：${item.row.nextPlan || '未填'}`;
      return <div key={item.id} className={`ito-project${independent ? ' ito-independent' : ''}`} data-it-project={item.id}>
        <div className="ito-project-name">{item.name}<small>{item.department} · {item.projectStatus}{independent ? ` · 完成时间：${item.row.dueText || '未填'}` : ''}</small></div>
        <div className="ito-progress" title={text}><div className="ito-track"><div style={{width:`${item.progress ?? 0}%`,background:independent ? '#778fae' : state?.color ?? '#d2dae6'}} /></div><b>{item.progress === null ? '未填' : `${item.progress}%`}</b></div>
        <span className="ito-days">{days}</span>
      </div>;
    }) : <p className="ito-empty">暂无项目</p>}
  </Card>;
}

export function ItOverview({ rows, site: controlledSite, onSiteChange }: { rows: BusinessRow[]; site?: string; onSiteChange?: (site: string) => void }) {
  const [localSite, setLocalSite] = useState('');
  const site = controlledSite ?? localSite, setSite = onSiteChange ?? setLocalSite;
  const today = exportDate();
  const model = useMemo(() => calculateIt(rows, today, site), [rows, today, site]);
  const percent = (value: number) => model.total ? `${(value / model.total * 100).toFixed(1)}%` : '0.0%';
  const cards = [
    { key: 'total', title: '正常状态项目', value: model.total, help: '当前区域的正常状态记录' },
    { key: 'completed', title: '已完成（进度 100%）', value: model.completed, help: `占 ${percent(model.completed)}` },
    { key: 'averageProgress', title: '平均整体进度', value: model.averageProgress === null ? '—' : `${model.averageProgress.toFixed(1)}%`, help: `按 ${model.validProgress} 个有效项目计算` },
    { key: 'highPriority', title: '高优先级项目', value: model.highPriority, help: `其中 ${model.highLate} 个已滞后` },
    { key: 'lateCount', title: '已滞后项目', value: model.lateCount, help: `滞后率 ${percent(model.lateCount)}` },
    { key: 'averageLate', title: '平均滞后', value: model.averageLate.toFixed(1), help: `天 · 最长 ${model.maxLate} 天` },
  ];
  const columns: ColumnsType<ItItem> = [
    { title: '在建项目', dataIndex: 'name', width: 200 },
    { title: '所属基地', render: (_value, item) => String(item.row.site || '未填'), width: 100 },
    { title: '需求部门', dataIndex: 'department', width: 140 },
    { title: '当前阶段', dataIndex: 'stage', width: 140, render: (value, item) => <>{value}<details><summary>阶段原文</summary><pre>{String(item.row.currentStage || '未填')}</pre></details></> },
    { title: '项目状态', dataIndex: 'projectStatus', width: 100 },
    { title: '整体进度', dataIndex: 'progress', width: 100, render: (value) => value === null ? '未填' : `${value}%` },
    { title: '计划完成时间原文', width: 160, render: (_value, item) => String(item.row.dueText || '未填') },
    { title: '进度状态', width: 130, render: (_value, item) => item.projectStatus !== '正常' ? item.projectStatus
      : <>{itStates.find((entry) => entry.key === item.status)?.name ?? '进度待补齐'}
        {item.dueDay === null && item.progress !== 100 && <div>滞后情况待确认</div>}</> },
    { title: '滞后天数', width: 140, render: (_value, item) => item.projectStatus !== '正常' ? '不纳入滞后统计' : item.isLate ? `${item.lateDays} 天` : '—' },
    { title: '汇报月份', width: 110, render: (_value, item) => String(item.row.reportYm || '未填') },
    { title: '原因与三列原文', width: 180, render: (_value,item) => <Evidence item={item} /> },
  ];
  const legend = <div className="ito-legend">{itStates.map((state) => <span key={state.key} title={`${state.name}：${model.statuses[state.key]} (${percent(model.statuses[state.key])})`}>
    <i style={{ background: state.color }} />{state.name} {model.statuses[state.key]} · {percent(model.statuses[state.key])}</span>)}</div>;
  const maxDepartment = Math.max(1, ...model.departments.map((department) => department.total));
  let offset = 0;
  return <section className="it-overview">
    <header className="ito-heading"><Typography.Title level={1}>IT 进度 · 在建项目总览</Typography.Title>
      <p className="ito-help">数据源：IT工程底表（IT 信息技术室在建项目进度汇总清单）。以项目为单位，所有数字由当前保存记录现场聚合。</p>
      <div className="ito-baseline">统计基准日 <b>{today}</b> · Asia/Shanghai</div>
      <label className="ito-site">区域 <Select aria-label="总览区域" value={site} onChange={setSite} style={{ width: 88 }}
        options={['', '内江', '成都'].map((value) => ({ value, label: value || '全部' }))} /></label>
      <p className="ito-help">当前区域全部 {model.scopedTotal} 个项目：正常 {model.total}、暂停 {model.paused.length}、终止 {model.terminated.length}。主指标与图表仅统计正常状态项目。</p>
    </header>
    <div className="ito-kpis">{cards.map((card) => <Card className={`ito-kpi ito-${card.key}`} size="small" key={card.key}>
      <div data-it-metric={card.key}><Statistic title={card.title} value={card.value} /></div><p className="ito-help">{card.help}</p>
    </Card>)}</div>
    {!model.scopedTotal && <div className="ito-empty">当前区域暂无项目</div>}
    <div className="ito-grid">
      <Card className="ito-panel" title="项目状态构成" size="small">
        <p className="ito-help">四种进度状态互斥；未完成项目中滞后优先判定。进度未填单独说明。</p>
        <svg className="ito-donut" viewBox="0 0 200 200" role="img" aria-label="项目进度状态构成，具体数量见下方图例" data-chart="donut">
          <circle cx={100} cy={100} r={76} fill="none" stroke="#e5ebf3" strokeWidth={26}><title>{model.total ? `进度待补齐：${model.statuses.missing} (${percent(model.statuses.missing)})` : '暂无项目'}</title></circle>
          <g transform="rotate(-90 100 100)">{itStates.map((state) => {
            const count = model.statuses[state.key], part = model.total ? count / model.total * 100 : 0, start = offset;
            offset += part;
            return count ? <circle key={state.key} cx={100} cy={100} r={76} pathLength={100} fill="none" stroke={state.color} strokeWidth={26}
              strokeDasharray={`${part} ${100 - part}`} strokeDashoffset={-start}><title>{state.name}：{count} ({percent(count)})</title></circle> : null;
          })}</g><text x={100} y={101} textAnchor="middle" className="ito-donut-n">{model.total}</text><text x={100} y={120} textAnchor="middle" className="ito-donut-label">正常状态项目</text>
        </svg>{legend}
        <p className="ito-help">进度待补齐 {model.statuses.missing}；日期待补齐 {model.dateMissing}。进行中、未启动不代表已确认未到期。</p>
      </Card>
      <Card className="ito-panel" title="各需求部门项目分布" size="small"><p className="ito-help">按滞后项数降序，右侧为部门项目总数；浅灰为进度待补齐。</p>
        <div data-chart="stacked" aria-label="各需求部门项目分布">{model.departments.length ? model.departments.map((department) => <div className="ito-dept" key={department.name} title={`${department.name}：${department.total} 个项目，已滞后 ${department.late} 个`}>
          <span className="ito-dept-name">{department.name}</span><div className="ito-track"><div className="ito-stack" style={{ width: `${department.total / maxDepartment * 100}%` }}>
            {itStates.map((state) => department.counts[state.key] ? <span key={state.key} style={{ width: `${department.counts[state.key] / department.total * 100}%`, background: state.color }}
              title={`${department.name} · ${state.name}：${department.counts[state.key]} (${(department.counts[state.key] / department.total * 100).toFixed(1)}%)`}>{department.counts[state.key]}</span> : null)}
            {!!department.counts.missing && <span className="ito-missing" style={{ width: `${department.counts.missing / department.total * 100}%` }} title={`${department.name} · 进度待补齐：${department.counts.missing}`}>{department.counts.missing}</span>}
          </div></div><b>{department.total}</b></div>) : <p className="ito-empty">暂无项目</p>}</div>{legend}
      </Card>
    </div>
    <div className="ito-grid">
      <Card className="ito-panel" title="生命周期阶段分布" size="small"><p className="ito-help">按当前阶段归并：需求与方案 → 开发与实施 → 测试与验证 → 上线试运行 → 验收。颜色深浅表示先后，不代表好坏。</p>
        {model.stages.filter((stage, i) => i < 5 || stage.count).map((stage, i) => <div className="ito-distribution" key={stage.name} title={`${stage.name}：${stage.count} (${percent(stage.count)})`}>
          <span>{stage.name}</span><div className="ito-track"><div style={{ width: percent(stage.count), background: ['#b9d7f5', '#88b9e8', '#5597d6', '#2878b8', '#16548c', '#758094'][i] }} /></div><b>{stage.count}</b></div>)}
      </Card>
      <Card className="ito-panel" title="滞后原因分析" size="small"><p className="ito-help">原表没有滞后原因字段；从当月完成、次月计划、备注中按关键词辅助判断，无可归因文字单列未填写原因。</p>
        {model.reasons.map((reason) => <div className="ito-distribution" key={reason.name} title={`${reason.name}：${reason.count} (${model.lateCount ? (reason.count / model.lateCount * 100).toFixed(1) : '0.0'}%)`}>
          <span>{reason.name}</span><div className="ito-track"><div style={{ width: `${model.lateCount ? reason.count / model.lateCount * 100 : 0}%`, background: '#778fae' }} /></div><b>{reason.count}</b></div>)}
      </Card>
    </div>
    <Panorama title="项目进度全景" items={model.rows} />
    <Panorama title={`暂停项目（${model.paused.length}）`} items={model.paused} independent />
    <Panorama title={`终止项目（${model.terminated.length}）`} items={model.terminated} independent />
    <Card className="ito-panel" title="风险提示" size="small"><p className="ito-help">由固定规则按当前数据实时触发，非人工填写。按严重、警示、关注排列。</p><div className="ito-risk-count">共 {model.risks.length} 个项目触发提示，按项目去重。</div>
      {model.risks.length ? model.risks.map((item) => <details className="ito-risk" key={item.id}><summary><span className={`ito-level ito-level-${item.riskLevel}`}>{['严重','警示','关注'][item.riskLevel]}</span> {item.name} <small>{item.risks.length} 项依据</small></summary><ul>{item.risks.map((risk,index) => <li key={index}><b>{['严重','警示','关注'][risk.level]} · {risk.title}</b><p>{risk.evidence}</p></li>)}</ul></details>) : <p className="ito-empty">当前未触发提示</p>}
      <details className="ito-rules"><summary>查看风险触发规则</summary>
        <p>严重：正常项目已滞后；或正常、高优先级、有效进度不足100%，计划在基准日起 7 个自然日内到期（含当天）。</p>
        <p>警示：进度待补齐、日期不完整、阶段待确认或需求部门未填。</p><p>关注：正常状态项目滞后但未填写原因。</p>
        <p>暂停、终止不纳入主统计、原因分析和任何风险提示，另列核对。一个项目以最高等级排列，并保留全部触发依据。</p>
      </details>
    </Card>
    <Card className="ito-panel" title="项目明细" size="small"><p className="ito-help">可核对计划时间、独立项目状态、阶段原文和归因依据。未完整填写日期的项目不计算滞后天数。</p><Table<ItItem> size="small" bordered rowKey="id" dataSource={model.allRows} columns={columns}
      scroll={{ x: 1420 }} pagination={false} /></Card>
    <Typography.Text type="secondary">未填进度不按0计算；月份文本或待定不推算日期。原因分类只作辅助判断。</Typography.Text>
  </section>;
}
