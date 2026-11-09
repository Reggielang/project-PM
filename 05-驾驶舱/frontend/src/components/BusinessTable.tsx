import { Button, Flex, Table } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import type { BusinessRow, UiSnapshot } from '../api/types';
import { datasets } from '../domain/datasets';
import { done, dueBy, number } from '../domain/business';

export function BusinessTable({ dataset, source, rows, fields, extraColumns = [], onProject, onEdit, onDelete }: {
  dataset: string; source: UiSnapshot; rows: BusinessRow[]; fields?: string[]; extraColumns?: ColumnsType<BusinessRow>;
  onProject?: (code: string) => void; onEdit?: (row: BusinessRow) => void; onDelete?: (row: BusinessRow) => void;
}) {
  const definition = datasets[dataset];
  const selected = fields ? fields.map((field) => definition.columns.find((column) => column.field === field)).filter((column) => column !== undefined)
    : definition.columns;
  const columns: ColumnsType<BusinessRow> = selected.map((column, index) => ({
    title: dataset === 'goals' && column.field === 'status' ? '达成情况（现算）' : column.title,
    dataIndex: column.field, key: column.field, width: ['desc', 'detail', 'work', 'reason'].includes(column.field) ? 300 : column.field === 'name' ? 240 : 140,
    fixed: index === 0 ? 'left' : undefined,
    sorter: (a, b) => {
      const left = a[column.field], right = b[column.field];
      if (left === null || left === undefined || left === '') return right == null || right === '' ? 0 : 1;
      if (right === null || right === undefined || right === '') return -1;
      if (typeof left === 'number' && typeof right === 'number') return left - right;
      if (['prio', 'level'].includes(column.field) && ['高', '中', '低'].includes(String(left)))
        return ['高', '中', '低'].indexOf(String(left)) - ['高', '中', '低'].indexOf(String(right));
      return String(left).localeCompare(String(right), 'zh-CN', { numeric: true });
    },
    defaultSortOrder: dataset === 'projects' && column.field === 'prio' ? 'ascend' : undefined,
    render: (value, row) => {
      if (column.field === 'code' && onProject) return <Button type="link" onClick={() => onProject(String(value))}>{String(value ?? '全所')}</Button>;
      if (dataset === 'issues' && column.field === 'inPerf' && (value === null || value === undefined || value === '')) return '未定';
      if (dataset === 'goals' && column.field === 'status') return done(row) ? row.ontime === '逾期' ? '滞后完成' : '按期完成'
        : dueBy(row, source.context.defaultMonth) ? '滞后' : '进行中';
      return <div className="text-original">{Array.isArray(value) ? value.join('、') : value === null || value === undefined || value === '' ? '—' : String(value)}</div>;
    },
  }));
  if (dataset === 'goals') {
    const priority = (row: BusinessRow) => number((source.data.projects as BusinessRow[]).find((project) => project.code === row.code)?.prio);
    columns.unshift({ title: '优先度', key: 'projectPriority', width: 100, fixed: 'left', defaultSortOrder: 'ascend',
      sorter: (a, b) => (priority(a) ?? Infinity) - (priority(b) ?? Infinity), render: (_value, row) => priority(row) ?? '—' });
  }
  columns.push(...extraColumns);
  if (onEdit || onDelete) columns.push({ title: '操作', key: 'actions', width: onEdit && onDelete ? 140 : 85, fixed: 'right',
    render: (_value, row) => <Flex gap="small">{onEdit && <Button size="small" onClick={() => onEdit(row)}>编辑</Button>}
      {onDelete && <Button size="small" danger onClick={() => onDelete(row)}>删除</Button>}</Flex> });
  return <Table<BusinessRow> size="small" bordered columns={columns} dataSource={rows} scroll={{ x: 'max-content' }}
    rowKey={(row) => dataset === 'projects' ? String(row.code) : `${dataset}-${rows.indexOf(row)}`}
    pagination={{ pageSize: 50, showSizeChanger: false, showTotal: (total) => `共 ${total} 行` }} />;
}
