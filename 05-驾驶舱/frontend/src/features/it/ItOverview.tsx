import { useMemo, useState } from 'react';
import { Alert, Card, Collapse, Empty, Flex, List, Progress, Select, Statistic, Table, Tag, Typography } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import type { BusinessRow } from '../../api/types';
import { exportDate } from '../../api/files';
import { addMonth } from '../../domain/business';
import { calculateIt, itStates, type ItItem } from '../../domain/itOverview';
import { BarChart } from '../../components/BarChart';

function monthLabels(row: BusinessRow) {
  const raw = String(row.reportYm ?? ''), valid = /^\d{4}-(0[1-9]|1[0-2])$/.test(raw);
  return { month: valid ? raw : raw ? `月份无效：${raw}` : '月份未填', next: valid ? addMonth(raw, 1) : '月份待确认' };
}
function Evidence({ item }: { item: ItItem }) {
  const labels = monthLabels(item.row);
  return <div>
    <Typography.Paragraph>汇报月份：{labels.month}</Typography.Paragraph>
    <Typography.Paragraph>{item.reason ? `${item.reason.category}（辅助判断）` : '未纳入滞后原因分析'}</Typography.Paragraph>
    {item.reason?.matches.map((hit, index) => <div key={index}>{hit.field} · 命中“{hit.word}”</div>)}
    {[[`本月完成（${labels.month}）`, item.row.currentDone], [`次月计划（${labels.next}）`, item.row.nextPlan], ['备注', item.row.remarks]]
      .map(([label, value]) => <div key={String(label)}><strong>{String(label)}</strong><pre className="text-original">{String(value || '未填')}</pre></div>)}
  </div>;
}
function Panorama({ items, title, independent = false }: { items: ItItem[]; title: string; independent?: boolean }) {
  return <Card title={title} size="small"><Typography.Paragraph type="secondary">{independent
    ? '不纳入主统计、滞后原因和交付风险；保留原始进度与计划日。'
    : '仅正常状态项目，滞后项目排在最前；进度使用原值。'}</Typography.Paragraph>
    <List dataSource={items} locale={{ emptyText: '暂无项目' }} renderItem={(item) => {
      const labels = monthLabels(item.row), state = itStates.find((entry) => entry.key === item.status);
      const days = independent ? '不纳入滞后统计' : item.isLate ? `滞后 ${item.lateDays} 天` : item.dueDay === null ? '日期待补齐' : '—';
      const text = `${item.name} · ${item.stage} · ${item.projectStatus} · ${item.progress === null ? '未填' : item.progress + '%'} · ${days}\n汇报月份：${labels.month}\n本月完成（${labels.month}）：${item.row.currentDone || '未填'}\n次月计划（${labels.next}）：${item.row.nextPlan || '未填'}`;
      return <List.Item data-it-project={item.id}><Flex gap="middle" align="center" wrap className="it-panorama-row">
        <div className="it-project-label"><Typography.Text strong>{item.name}</Typography.Text>
          <div>{item.department} · {item.projectStatus}{independent ? ` · 完成时间：${item.row.dueText || '未填'}` : ''}</div></div>
        <div title={text} className="it-progress-original"><Progress percent={item.progress ?? 0}
          strokeColor={independent ? '#778fae' : state?.color ?? '#d2dae6'} status="normal"
          format={() => item.progress === null ? '未填' : `${item.progress}%`} /></div>
        <Typography.Text type={!independent && item.isLate ? 'danger' : 'secondary'}>{days}</Typography.Text>
      </Flex></List.Item>;
    }} />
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
    { title: '在建项目', dataIndex: 'name', fixed: 'left', width: 200 },
    { title: '所属基地', render: (_value, item) => String(item.row.site || '未填'), width: 100 },
    { title: '需求部门', dataIndex: 'department', width: 140 },
    { title: '当前阶段', dataIndex: 'stage', width: 140, render: (value, item) => <>{value}<div title={String(item.row.currentStage || '未填')}>
      <Typography.Text type="secondary">原文：{String(item.row.currentStage || '未填')}</Typography.Text></div></> },
    { title: '项目状态', dataIndex: 'projectStatus', width: 100 },
    { title: '整体进度', dataIndex: 'progress', width: 100, render: (value) => value === null ? '未填' : `${value}%` },
    { title: '计划完成时间原文', width: 160, render: (_value, item) => String(item.row.dueText || '未填') },
    { title: '进度状态', width: 130, render: (_value, item) => item.projectStatus !== '正常' ? item.projectStatus
      : <>{itStates.find((entry) => entry.key === item.status)?.name ?? '进度待补齐'}
        {item.dueDay === null && item.progress !== 100 && <div>滞后情况待确认</div>}</> },
    { title: '滞后天数', width: 140, render: (_value, item) => item.projectStatus !== '正常' ? '不纳入滞后统计' : item.isLate ? `${item.lateDays} 天` : '—' },
    { title: '汇报月份', width: 110, render: (_value, item) => monthLabels(item.row).month },
  ];
  return <section className="business-page">
    <Typography.Title level={3}>IT 进度 · 在建项目总览</Typography.Title>
    <Typography.Paragraph type="secondary">数据源：IT工程底表。所有数字按当前保存记录聚合；统计基准日 {today} · Asia/Shanghai</Typography.Paragraph>
    <Flex gap="middle" wrap align="center"><span>区域</span><Select aria-label="总览区域" value={site} onChange={setSite} style={{ width: 170 }}
      options={['', '内江', '成都'].map((value) => ({ value, label: value || '全部' }))} />
      <Typography.Text>当前区域全部 {model.scopedTotal} 个项目：正常 {model.total}、暂停 {model.paused.length}、终止 {model.terminated.length}。主指标与图表仅统计正常状态项目。</Typography.Text></Flex>
    {!model.scopedTotal && <Empty description="当前区域暂无项目" />}
    <div className="business-kpis">{cards.map((card) => <Card size="small" key={card.key}>
      <div data-it-metric={card.key}><Statistic title={card.title} value={card.value} /></div><Typography.Text type="secondary">{card.help}</Typography.Text>
    </Card>)}</div>
    <div className="business-charts">
      <Card title="项目进度状态" size="small"><BarChart label="项目进度状态" items={itStates.map((state) => ({
        label: state.name, value: model.statuses[state.key], color: state.color, title: `${state.name}：${model.statuses[state.key]}（${percent(model.statuses[state.key])}）`,
      }))} />{model.statuses.missing > 0 && <Alert type="info" title={`进度待补齐 ${model.statuses.missing}`} />}</Card>
      <Card title="需求部门交付情况" size="small"><BarChart label="需求部门交付情况" items={model.departments.map((department) => ({
        label: department.name, value: department.total, title: `${department.name}：全部${department.total}，已完成${department.counts.completed}，进行中${department.counts.running}，未启动${department.counts.notStarted}，滞后${department.late}，进度待补${department.counts.missing}`,
      }))} /></Card>
      <Card title="生命周期阶段分布" size="small"><BarChart label="生命周期阶段分布" items={model.stages.filter((stage, i) => i < 5 || stage.count).map((stage, i) => ({
        label: stage.name, value: stage.count, color: ['#a8cfff', '#79b3ff', '#4096ff', '#1677ff', '#0958d9', '#758094'][i],
        title: `${stage.name}：${stage.count}（${percent(stage.count)}）`,
      }))} /></Card>
      <Card title="滞后原因分析" size="small"><Typography.Paragraph type="secondary">从当月完成、次月计划、备注按关键词辅助判断，无可归因文字单列未填写原因。</Typography.Paragraph>
        <BarChart label="滞后原因分析" items={model.reasons.map((reason) => ({ label: reason.name, value: reason.count }))} /></Card>
    </div>
    <Panorama title="项目进度全景" items={model.rows} />
    <Panorama title={`暂停项目（${model.paused.length}）`} items={model.paused} independent />
    <Panorama title={`终止项目（${model.terminated.length}）`} items={model.terminated} independent />
    <Card title="风险提示" size="small"><Typography.Paragraph>共 {model.risks.length} 个项目触发提示，按项目去重。</Typography.Paragraph>
      {model.risks.length ? <Collapse items={model.risks.map((item) => ({ key: item.id,
        label: <><Tag color={['red', 'orange', 'blue'][item.riskLevel]}>{['严重', '警示', '关注'][item.riskLevel]}</Tag>{item.name} · {item.risks.length}项依据</>,
        children: <List dataSource={item.risks} renderItem={(risk) => <List.Item><div><strong>{risk.title}</strong><p>{risk.evidence}</p></div></List.Item>} />,
      }))} /> : <Empty description="当前未触发提示" />}
      <Collapse ghost items={[{ key: 'rules', label: '查看风险触发规则', children: <>
        <p>严重：正常项目已滞后；或高优先级、有效进度不足100%，计划在基准日起7个自然日内到期（含当天）。</p>
        <p>警示：进度、完整日期、阶段或需求部门未填写。关注：已滞后但未填写原因。</p>
        <p>暂停、终止不纳入主统计、原因分析和任何风险提示，另列核对。</p>
      </> }]} />
    </Card>
    <Card title="项目明细" size="small"><Table<ItItem> size="small" bordered rowKey="id" dataSource={model.allRows} columns={columns}
      scroll={{ x: 1420 }} pagination={false} expandable={{ expandedRowRender: (item) => <Evidence item={item} />, columnTitle: '原文与依据' }} /></Card>
    <Typography.Text type="secondary">未填进度不按0计算；月份文本或待定不推算日期。原因分类只作辅助判断。</Typography.Text>
  </section>;
}
