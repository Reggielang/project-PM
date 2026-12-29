import { useEffect, useRef } from 'react';
import { Button, Flex, Table, Tag } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import type { BusinessRow, UiSnapshot } from '../api/types';
import { datasets } from '../domain/datasets';
import { goalStatus, number } from '../domain/business';

export function StatusTag({ value, level = false }: { value: unknown; level?: boolean }) {
  const text = String(value ?? '');
  const tone = level ? ({高:'bad',中:'warn',低:'gray'} as Record<string,string>)[text]
    : ({已载入:'ok','空·待导入':'warn',已完成:'ok',按期:'ok',已闭环:'ok',进行中:'blue','进行中 · 已逾期':'bad',滞后:'bad',滞后完成:'warn',已取消:'gray',待落实:'warn',已落实:'ok',计划中:'blue',未完成:'warn',暂停:'bad'} as Record<string,string>)[text];
  return text ? <Tag className={`business-tag business-tag-${tone || 'gray'}`}>{text}</Tag> : <span className="cell-muted">—</span>;
}
export function RateCell({ value, decimals = 1 }: { value: unknown; decimals?: number }) {
  const amount = number(value), width = Math.max(0, Math.min(100, amount ?? 0));
  return <span className="rate-cell"><span className="cell-bar" title={amount === null ? '—' : `${amount.toFixed(1)}%`}><i style={{ width:`${width}%`, background:width >= 100 ? '#d9534f' : width >= 80 ? '#e8a33d' : '#4f91c9' }} /></span> {amount === null ? '—' : `${amount.toFixed(decimals)}%`}</span>;
}

const issueWidths:Record<string,number>={raiseYm:96,prio:100,cat:95,code:106,desc:515,respDept:145,resp:116,
  targetYm:124,status:125,prog:125,detail:330,inPerf:154};

export function BusinessTable({ dataset, source, rows, fields: layout, extraColumns = [], onProject, onEdit, onDelete, onRowClick, rowActions = true }: {
  dataset: string; source: UiSnapshot; rows: BusinessRow[]; fields?: string[] | Record<string, string>; extraColumns?: ColumnsType<BusinessRow>;
  onRowClick?: (row: BusinessRow) => void; rowActions?: boolean;
  onProject?: (code: string) => void; onEdit?: (row: BusinessRow) => void; onDelete?: (row: BusinessRow) => void;
}) {
  const clickTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(clickTimer.current), []);
  const definition = datasets[dataset];
  const titles = layout && !Array.isArray(layout) ? layout : undefined;
  const ledger = dataset==='issues' && titles?.desc==='事项具体内容';
  const fields = Array.isArray(layout) ? layout : titles && Object.keys(titles);
  const selected = fields ? fields.map((field) => definition.columns.find((column) => column.field === field)).filter((column) => column !== undefined)
    : definition.columns;
  const columns: ColumnsType<BusinessRow> = selected.map((column) => ({
    title: titles?.[column.field] ?? ((dataset === 'projects' ? {prio:'优先度',big:'大类',sub:'子类',totB:'立项总预算',totS:'累计支出',yrB:'年度预算',yrS:'年度支出'} : dataset === 'goals' ? {planLast:'计划完成',fin:'实际完成',dept:'牵头科室',owner:'负责人',status:'达成情况'} : dataset === 'issues' ? {code:'项目',targetYm:'目标闭环',prog:'进度'} : dataset === 'risks' ? {code:'项目',goal:'关联年度目标',dept:'科室',desc:'风险描述',owner:'责任人',prob:'概率%',impact:'影响'} : {}) as Record<string,string>)[column.field] ?? column.title,
    dataIndex: column.field, key: column.field, align: (['prio','code','big','sub','goal','dept','owner','fin','planLast','status','targetYm','inPerf','level','prob','impact'].includes(column.field) ? 'center' : undefined), width: ledger ? issueWidths[column.field] : ['desc', 'detail', 'work', 'reason'].includes(column.field) ? 240 : undefined,
    sorter: (a, b) => {
      if (dataset === 'goals' && column.field === 'status') return goalStatus(source, a).localeCompare(goalStatus(source, b), 'zh-CN');
      const left = a[column.field], right = b[column.field];
      if (left === null || left === undefined || left === '') return right == null || right === '' ? 0 : 1;
      if (right === null || right === undefined || right === '') return -1;
      if (typeof left === 'number' && typeof right === 'number') return left - right;
      if (['prio', 'level'].includes(column.field) && ['高', '中', '低'].includes(String(left)))
        return ['高', '中', '低'].indexOf(String(left)) - ['高', '中', '低'].indexOf(String(right));
      return String(left).localeCompare(String(right), 'zh-CN', { numeric: true });
    },
    defaultSortOrder: dataset === 'projects' && column.field === 'prio' || dataset === 'issues' && column.field === 'prio' || dataset === 'risks' && column.field === 'level' ? 'ascend' : undefined,
    render: (value, row) => {
      if (column.field === 'code' && onProject && rowActions) return <Button type="link" onClick={() => onProject(String(value))}>{String(value ?? '全所')}</Button>;
      if (dataset === 'projects' && column.field === 'yrB' && value == null) return <StatusTag value="机动" />;
      if (dataset === 'goals' && column.field === 'fin' && !value) return '未完成';
      if (dataset === 'issues' && column.field === 'inPerf' && (value === null || value === undefined || value === '')) return '未定';
      if (dataset === 'goals' && column.field === 'status') return <StatusTag value={goalStatus(source, row)} />;
      if (column.field === 'status') return <StatusTag value={value} />;
      if (dataset === 'issues' && column.field === 'prio' || column.field === 'level') return <StatusTag value={value} level />;
      if (column.field === 'prog' || column.field === 'actPct') return value == null ? <span className="cell-muted">—</span> : <RateCell value={value} decimals={0} />;
      if (dataset === 'issues' && column.field === 'detail' && !value) return <span className="cell-muted">暂无反馈</span>;
      if (dataset === 'issues' && column.field === 'targetYm' && row.status !== '已闭环' && value && String(value) < source.context.defaultMonth) return <b style={{color:'#d9534f'}}>{String(value)}</b>;
      if (ledger && column.field==='respDept') {
        const names=Array.isArray(value)?value:String(value??'').split(/[、,，;；\n]/);
        return <div style={{overflowWrap:'anywhere'}}>{names.map(name=>String(name).trim().split(/\s*(?:-|>|\/|→)\s*/).at(-1)).filter(Boolean).join('、')||'—'}</div>;
      }
      return <div style={ledger?{maxWidth:'none',minWidth:0,overflowWrap:'anywhere',whiteSpace:'pre-wrap'}:undefined} className="text-original">{Array.isArray(value) ? value.join('、') : value === null || value === undefined || value === '' ? '—' : String(value)}</div>;
    },
  }));
  if (dataset === 'goals') {
    const priority = (row: BusinessRow) => number((source.data.projects as BusinessRow[]).find((project) => project.code === row.code)?.prio);
    columns.unshift({ title: '优先度', key: 'projectPriority', width: 82, align: 'center', defaultSortOrder: 'ascend',
      sorter: (a, b) => (priority(a) ?? Infinity) - (priority(b) ?? Infinity), render: (_value, row) => priority(row) ?? '—' });
  }
  columns.push(...extraColumns);
  if (fields) columns.sort((a,b) => {
    const key = (column: typeof a) => 'dataIndex' in column ? String(column.dataIndex) : String(column.key);
    const at = (column: typeof a) => key(column) === 'projectPriority' ? -1 : fields.indexOf(key(column)) < 0 ? fields.length : fields.indexOf(key(column));
    return at(a) - at(b);
  });
  if (rowActions && (onEdit || onDelete)) columns.push({ title: '操作', key: 'actions', width: onEdit && onDelete ? 140 : 85, fixed: 'right',
    render: (_value, row) => <Flex gap="small">{onEdit && <Button size="small" onClick={() => onEdit(row)}>编辑</Button>}
      {onDelete && <Button size="small" danger onClick={() => onDelete(row)}>删除</Button>}</Flex> });
  return <><Table<BusinessRow> sortDirections={['descend','ascend','descend']} size="small" columns={columns} dataSource={rows} tableLayout={ledger?'fixed':undefined} scroll={{ x: ledger ? Object.values(issueWidths).reduce((a,b)=>a+b,0) : 'max-content', y: 520 }}
    onRow={(row) => ({ onClick: () => { if (!onRowClick) return; clearTimeout(clickTimer.current); clickTimer.current = setTimeout(() => onRowClick(row), 200); },
      onDoubleClick: () => { clearTimeout(clickTimer.current); onEdit?.(row); }, style: onRowClick ? { cursor: 'pointer' } : undefined })}
    rowKey={(row) => dataset === 'projects' ? String(row.code) : `${dataset}-${rows.indexOf(row)}`}
    pagination={false} /><div className="table-hint">{onRowClick && '单击行看详情'}{onRowClick && onEdit && ' ｜ '}{onEdit && '双击行可编辑'}</div></>;
}
