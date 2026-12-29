import { useEffect, useState, type ReactNode } from 'react';
import { AnnualDetail } from '../features/annual/common';
import { App, Button, Descriptions, Empty, Modal, Table, Typography } from 'antd';
import type { BusinessRow, UiSnapshot } from '../api/types';
import { rowsOf } from '../domain/fields';
import { bindRows, type BoundRow } from '../domain/records';
import { goalStatus, number, projectStats } from '../domain/business';
import { budgetRate } from '../domain/projectViews';
import { RowEditor } from './RowEditor';
import { RateCell, StatusTag } from './BusinessTable';
import { NodeTimeline } from './NodeTimeline';
import { chartNumber } from './SvgCharts';

export function ProjectDrawer({ code, source, refresh, onClose, onDirtyChange }: {
  code: string; source: UiSnapshot; refresh: () => Promise<void>; onClose: () => void; onDirtyChange: (dirty: boolean) => void;
}) {
  const { modal, message } = App.useApp();
  const [editing, setEditing] = useState<{ dataset: string; row?: BoundRow } | null>(null);
  useEffect(() => { onDirtyChange(!!editing); return () => onDirtyChange(false); }, [editing, onDirtyChange]);
  const projects = bindRows(rowsOf(source, 'projects'), source.context.rowKeys.projects, source.context.rowVersions.projects);
  const bound = projects.rows.find((row) => row.value.code === code), project = bound?.value;
  const close = () => {
    if (!editing) { onClose(); return; }
    modal.confirm({ title: '项目详情中有未保存内容', content: '关闭会放弃这些草稿。', okText: '放弃并关闭', cancelText: '继续编辑', onOk: onClose });
  };
  const visible = (dataset: string) => source.context.allowedDatasets.includes(dataset);
  const canEdit = (dataset: string) => source.context.writableDatasets.includes(dataset);
  const related = (dataset: string) => rowsOf(source, dataset).filter((row) => row.code === code);
  function edit(dataset: string, value: BusinessRow) {
    if (!canEdit(dataset)) return;
    const records = bindRows(rowsOf(source, dataset), source.context.rowKeys[dataset], source.context.rowVersions[dataset]);
    const row = records.rows.find((row) => row.value === value);
    if (!records.editable || !row) {
      void message.warning(records.reason ?? '这行已变化，请刷新后重试。');
      return;
    }
    setEditing({ dataset, row });
  }
  const add = (dataset: string, label: string) => canEdit(dataset) && source.context.createFields[dataset]?.length
    ? <Button type="link" onClick={() => setEditing({ dataset })}>+ 新增{label}</Button> : null;
  const text = (value: unknown): ReactNode => value == null || value === '' ? <Button type="link" className="detail-todo" disabled={!canEdit('projects') || !projects.editable} onClick={() => setEditing({dataset:'projects',row:bound})}>待补 ↗</Button> : Array.isArray(value) ? value.join('、') : String(value);
  const rate = (value: number | null) => value === null ? text(null) : <RateCell value={value} />;
  const money = (value: unknown) => value == null ? text(null) : `${chartNumber(number(value))} 万元`;
  const summary = (entries: [string, ReactNode][]) => <Descriptions bordered column={1} size="small" items={entries.map(([label, children]) => ({ key: label, label, children }))} />;
  if (!project) return <Modal open centered width={1240} title="项目详情" onCancel={close} footer={null}><Empty description="项目已不存在或无权查看" /></Modal>;
  const stats = projectStats(source, code), nodes = related('nodes').sort((a, b) => (number(a.seq) ?? 0) - (number(b.seq) ?? 0));
  const goals = related('goals'), issues = related('issues'), risks = related('risks'), deviation = related('deviation')[0];
  const nodeColumns = [['seq','#'],['node','关键节点'],['st','计划开始'],['en','计划完成'],['status','状态'],['bud','节点预算'],['spend','节点累计支出'],['raw','起止时间']];
  const plainColumns = (fields: string[][]) => fields.map(([dataIndex, title]) => ({ dataIndex, title, sorter: (a: BusinessRow, b: BusinessRow) => typeof a[dataIndex] === 'string' || typeof b[dataIndex] === 'string' ? String(a[dataIndex] ?? '').localeCompare(String(b[dataIndex] ?? ''),'zh-CN') : (number(a[dataIndex]) ?? -Infinity) - (number(b[dataIndex]) ?? -Infinity), render: (value: unknown) => dataIndex === 'status' ? <StatusTag value={value} /> : value == null || value === '' ? '—' : String(value) }));
  return <><Modal open={!editing} centered className="project-detail-modal" width="min(1240px, 96vw)" title={`项目详情 · ${code}`} onCancel={close} footer={null}>
    <div className="project-detail-summary">
      {summary([
        ['项目代码', <b>{code}</b>], ['项目名称', text(project.name)], ['类型', `${project.big || '—'} / ${project.sub || '子类待定'}`],
        ['优先度排序', <>{text(project.prio)} <span className="detail-muted">{String(project.prioCat || '')}</span></>], ['项目阶段', text(project.stage)], ['牵头科室', text(project.dept)],
        ['项目负责人', <b>{text(project.owner)}</b>], ['申报市场', text(project.mkt)], ['规格', text(project.spec)], ['批量', text(project.batch)], ['生产车间', text(project.shop)],
        ['项目启动时间', text(project.start)], ['立项总工期(月)', text(project.dur)],
      ])}
      {summary([
        ['立项总预算', money(project.totB)], ['累计支出', money(project.totS)], ['立项总预算使用率', rate(budgetRate(project.totB, project.totS))],
        ['年度预算', project.yrB == null ? '归入机动预算' : money(project.yrB)], ['年度支出', money(project.yrS)], ['年度预算使用率', project.yrB == null ? '机动预算' : rate(budgetRate(project.yrB, project.yrS))],
        ['绩效满分', project.pw == null ? text(null) : `${chartNumber(number(project.pw), 2)} 分`], ['完成度', <>{rate(stats.cr)}（{stats.done}/{stats.total}）</>],
        ['绩效得分', `${chartNumber(stats.score, 2)} 分`], ['产品类别', text(project.cat)], ['项目来源', text(project.src)],
        ...(project.budSrc ? [['预算数据来源', text(project.budSrc)] as [string, ReactNode]] : []),
      ])}
    </div>
    <div className="project-team">{[['tech','工艺人员'],['qa','质量人员'],['pharm','药理人员']].map(([field,label]) => {
      const people = Array.isArray(project[field]) ? project[field] as string[] : [];
      return <div key={field}><h5>{label}（{people.length}）</h5><div className="detail-text">{people.slice().sort((a,b) => a.localeCompare(b,'zh-CN')).join('、') || '无'}</div></div>;
    })}</div>
    {visible('nodes') && <>{!!nodes.length && <><h4 className="detail-heading">项目总进度时间轴</h4><NodeTimeline rows={nodes} cutoff={source.context.defaultMonth} /></>}
      <h4 className="detail-heading">关键节点（{nodes.length}）{add('nodes','关键节点')}</h4>
      {nodes.length ? <Table sortDirections={['descend','ascend','descend']} size="small" rowKey={(row) => String(row.seq)} dataSource={nodes} columns={plainColumns(nodeColumns)} pagination={false} scroll={{ x: 'max-content' }} onRow={(row) => ({ onDoubleClick: () => edit('nodes',row), style: canEdit('nodes') ? { cursor: 'pointer', userSelect: 'none' } : undefined })} />
        : <div className="chart-empty">该项目在《研发项目关键节点进度计划表》中暂无关键节点数据</div>}
    </>}
    {visible('goals') && <><h4 className="detail-heading">年度目标（{goals.length}）{add('goals','年度目标')}</h4>
      <Table sortDirections={['descend','ascend','descend']} size="small" rowKey={(_row,i) => String(i)} dataSource={goals} pagination={false} onRow={(row) => ({ onDoubleClick: () => edit('goals',row) })}
        columns={[...plainColumns([['goal','年度目标'],['planLast','计划完成']]), { title:'实际完成', dataIndex:'fin', sorter:(a,b) => String(a.fin ?? '').localeCompare(String(b.fin ?? ''),'zh-CN'), render: (_value,row) => row.fin ? String(row.fin) : '未完成' },
          { title: '情况', key:'status', sorter:(a,b) => goalStatus(source,a).localeCompare(goalStatus(source,b),'zh-CN'), render: (_value,row) => <StatusTag value={goalStatus(source,row)} /> }]} />
    </>}
    {visible('deviation') && (deviation || canEdit('deviation')) && <><h4 className="detail-heading">偏离分析与纠偏措施{deviation ? canEdit('deviation') && <Button type="link" onClick={() => edit('deviation',deviation)}>✎ 编辑</Button> : add('deviation','纠偏记录')}</h4>
      {deviation && <>{summary([['延迟情况', `${deviation.delay || '—'}　${deviation.cause || ''}`], ['措施责任', `${deviation.actDept || '—'}　${deviation.actOwner || ''}`],
        ['预计完成', String(deviation.actDue || deviation.actDueRaw || '—')], ['落实进度', number(deviation.actPct) === null ? '—' : <RateCell value={deviation.actPct} />]])}
        <div className="project-team">{[['reason','延迟原因'],['rdAct','研发措施'],['njAct','内江基地措施'],['promote','可沉淀 / 推广事项'],['actProg','落实进度详情']].filter(([field]) => deviation[field] && deviation[field] !== '/').map(([field,label]) =>
          <div key={field}><h5>{label}</h5><div className="detail-text">{String(deviation[field])}</div></div>)}</div></>}
    </>}
    {visible('issues') && <><h4 className="detail-heading">相关问题（{issues.length}）{add('issues','问题')}</h4>{issues.length
      ? <Table sortDirections={['descend','ascend','descend']} size="small" rowKey={(_row,i) => String(i)} dataSource={issues} columns={plainColumns([['prio','优先级'],['cat','类别'],['desc','问题'],['resp','责任人'],['targetYm','目标闭环'],['status','状态']])} pagination={false} />
      : <div className="chart-empty">该项目暂无关联问题</div>}</>}
    {visible('risks') && !!risks.length && <><h4 className="detail-heading">相关风险（{risks.length}）</h4><Table sortDirections={['descend','ascend','descend']} size="small" rowKey={(_row,i) => String(i)} dataSource={risks} columns={plainColumns([['type','风险类型'],['desc','描述'],['level','等级']])} pagination={false} /></>}
    {!!project.todo && <Typography.Paragraph>待确认：{String(project.todo)}</Typography.Paragraph>}
    <div className="project-detail-footer">{canEdit('projects') && <Button type="primary" disabled={!projects.editable} onClick={() => setEditing({ dataset: 'projects', row: bound })}>✎ 编辑项目信息</Button>}</div>
    {source.context.annual && <AnnualDetail project={project}/>}
  </Modal>
    {editing && <RowEditor business dataset={editing.dataset} snapshot={source} row={editing.row} refresh={refresh} onClose={() => setEditing(null)}
      defaults={{ code, ...(editing.dataset === 'nodes' ? { seq: Math.max(0,...nodes.map((row) => number(row.seq) ?? 0)) + 1 } : {}) }} lockedFields={['code']} />}
  </>;
}
