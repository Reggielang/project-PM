import { memo, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Alert, App, Button, Empty, Flex, Input, Table, Tooltip, Typography } from 'antd';
import type { ColumnsType, SortOrder } from 'antd/es/table/interface';
import { useNavigate } from 'react-router';
import { useBoard } from '../app/BoardProvider';
import { datasets } from '../domain/datasets';
import { fieldRule } from '../domain/fields';
import type { BoundRow } from '../domain/records';
import { FieldEditor } from './FieldEditor';
import { useDatasetDrafts } from './useDatasetDrafts';
import { RowEditor } from './RowEditor';
import { DeleteRow } from './DeleteRow';
import { canImport } from '../domain/imports';
import { ImportDataset } from './ImportDataset';
import { archiveDataset, downloadFile } from '../api/files';
import { auditEntry, writeAudit } from '../domain/audit';
import { RowHistory } from './RowHistory';
import type { BusinessRow } from '../api/types';
import { addMonth } from '../domain/business';

interface GridProps { dataset: string; toolbarFilters?: ReactNode; onDirtyChange?: (dirty: boolean) => void;
  rowFilter?: (row: BusinessRow) => boolean; filterKey?: string; createDefaults?: BusinessRow; lockedFields?: string[] }

const PAGE_SIZE = 15;
const EMPTY_PATCH: BusinessRow = {};

export function DatasetGrid(props: GridProps) {
  const { dataset } = props;
  const { snapshot, refresh } = useBoard();
  if (!snapshot) return <Empty description="正在读取底单" />;
  if (!datasets[dataset] || !snapshot.context.allowedDatasets.includes(dataset)) return <Empty description="没有可访问的底单" />;
  return <LoadedGrid key={dataset} {...props} snapshot={snapshot} refresh={refresh} />;
}

const GridCell = memo(function GridCell({ snapshot, dataset, field, title, row, rowKey, patch, value, error,
  canEdit, financeLocked, onEdit }: {
  snapshot: NonNullable<ReturnType<typeof useBoard>['snapshot']>; dataset: string; field: string; title: string;
  row: BoundRow; rowKey: string; patch: BusinessRow; value: unknown; error?: string;
  canEdit: boolean; financeLocked: boolean; onEdit: (row: BoundRow, field: string, value: unknown) => void;
}) {
  const text = Array.isArray(value) ? value.join('、') : value === null || value === undefined || value === '' ? '—' : String(value);
  return <div className={Object.hasOwn(patch, field) ? 'grid-cell grid-cell-dirty' : 'grid-cell'}>
    {canEdit ? <FieldEditor snapshot={snapshot} dataset={dataset} field={field} title={title}
      rowKey={rowKey} row={{ ...row.value, ...patch }} value={value} error={error}
      onChange={(next) => onEdit(row, field, next)} />
      : <Tooltip title={financeLocked ? '由财务基数或月度投入计算，不可手填' : text}>
        <span className="grid-readonly">{text}</span></Tooltip>}
    {error && <Typography.Text type="danger">{error}</Typography.Text>}
    {dataset === 'it_projects' && ['currentDone', 'nextPlan'].includes(field) && <Typography.Text type="secondary" className="monthly-cell-label">
      {field === 'currentDone' ? '本月 ' : '次月 '}{/^\d{4}-(0[1-9]|1[0-2])$/.test(String(row.value.reportYm ?? ''))
        ? field === 'currentDone' ? String(row.value.reportYm) : addMonth(String(row.value.reportYm), 1) : '月份待确认'}</Typography.Text>}
  </div>;
});

function LoadedGrid({ dataset, toolbarFilters, onDirtyChange, rowFilter, filterKey, createDefaults, lockedFields, snapshot, refresh }: GridProps & {
  snapshot: NonNullable<ReturnType<typeof useBoard>['snapshot']>; refresh: () => Promise<void>;
}) {
  const navigate = useNavigate();
  const grid = useDatasetDrafts(dataset, snapshot, refresh);
  const { modal, message } = App.useApp();
  const [editor, setEditor] = useState<{ row?: BoundRow } | null>(null);
  const [deleting, setDeleting] = useState<BoundRow | null>(null);
  const [importing, setImporting] = useState(false);
  const [history, setHistory] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const exportBusy = useRef(false);
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<{ field?: string; order?: SortOrder }>({});
  const [page, setPage] = useState(1);
  useEffect(() => { setPage(1); }, [filterKey]);
  const definition = datasets[dataset];
  const writable = snapshot.context.writableDatasets.includes(dataset) && grid.bound.editable && !grid.needsReload;
  const canCreate = writable && snapshot.context.bootstrap.flags.edit && (snapshot.context.createFields[dataset]?.length ?? 0) > 0;
  const canDelete = writable && (dataset === 'projects' ? snapshot.context.bootstrap.flags.projectAdmin
    && snapshot.context.cascadeDeleteDatasets.includes(dataset) : snapshot.context.deletableDatasets.includes(dataset));
  const canExport = (snapshot.context.bootstrap.flags.edit || import.meta.env.MODE==='offline') && (snapshot.context.bootstrap.allowedPages.includes('data')
    || snapshot.context.bootstrap.configuredRole === 'IT部' && ['issues', 'it_projects'].includes(dataset)
    || snapshot.context.bootstrap.configuredRole === '工程部' && dataset === 'engineering_worklist');
  const afterDraftCheck = useCallback((action: () => void) => {
    if (!grid.cells) { action(); return; }
    modal.confirm({ title: '底单有未保存的修改', content: '继续会放弃当前底单草稿。也可以取消，先保存这些修改。',
      okText: '放弃并继续', cancelText: '取消', onOk: () => { grid.discard(); action(); } });
  }, [grid.cells, grid.discard, modal]);
  async function exportSheet() {
    if (exportBusy.current || !canExport) return;
    exportBusy.current = true; setExporting(true);
    if (grid.cells) void message.warning(`有${grid.cells}处改动尚未保存，导出的是已保存的数据。`);
    try {
      const file = await archiveDataset(dataset, filtered.map((row) => row.value), undefined, snapshot);
      await downloadFile(file.url, file.filename);
      const warning = await writeAudit([auditEntry(snapshot.context.bootstrap,
        window.location.hash.slice(2).split('/')[0] || 'data', '导出底单', `${definition.title}（${filtered.length}行）`)]);
      if (warning) void message.warning(warning);
    } catch (failure) { void message.error((failure as Error).message); }
    finally { exportBusy.current = false; setExporting(false); }
  }
  const dirty = grid.cells > 0 || !!editor || importing;
  useEffect(() => { onDirtyChange?.(dirty); return () => onDirtyChange?.(false); }, [dirty, onDirtyChange]);
  useEffect(() => {
    if (!editor && !importing) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', guard); return () => window.removeEventListener('beforeunload', guard);
  }, [editor, importing]);
  const filtered = useMemo(() => {
    const result = grid.bound.rows.filter((row) => (!rowFilter || rowFilter(row.value)) && (!query || Object.values(row.value)
      .some((value) => String(value ?? '').toLocaleLowerCase().includes(query.toLocaleLowerCase()))));
    if (!sort.field || !sort.order) return result;
    const field = sort.field;
    return [...result].sort((a, b) => {
      const left = a.value[field], right = b.value[field];
      const emptyLeft = left === null || left === undefined || left === '';
      const emptyRight = right === null || right === undefined || right === '';
      if (emptyLeft || emptyRight) return emptyLeft === emptyRight ? 0 : emptyLeft ? 1 : -1;
      const priority = ['高', '中', '低'];
      const comparison = field === 'priority' ? priority.indexOf(String(left)) - priority.indexOf(String(right))
        : typeof left === 'number' && typeof right === 'number' ? left - right
        : String(left).localeCompare(String(right), 'zh-CN', { numeric: true });
      return sort.order === 'descend' ? -comparison : comparison;
    });
  }, [grid.bound.rows, query, sort, rowFilter]);
  const stable = ['it_projects', 'engineering_worklist'].includes(dataset);
  const columns = useMemo<ColumnsType<BoundRow>>(() => {
    if (!definition) return [];
    const result: ColumnsType<BoundRow> = [{ title: '#', key: 'index', width: 36, fixed: 'left',
    render: (_value, _row, index) => (page - 1) * PAGE_SIZE + index + 1 },
    ...definition.columns.filter((column) => !stable || !['id', 'sourceNo'].includes(column.field)).map((column, index) => {
      const editableKind = writable && snapshot.context.editableFields[dataset]?.includes(column.field)
        ? fieldRule(snapshot.context.fieldRules, dataset, column.field).kind : undefined;
      // 多选标签按可用空间折叠，不能反过来撑开底单的 max-content 列。
      const issueMultiWidth = dataset === 'issues' && editableKind
        ? column.field === 'respDept' ? 360 : column.field === 'resp' ? 116 : undefined
        : undefined;
      return {
      className: issueMultiWidth ? 'issue-grid-multi' : undefined,
      title: column.title, key: column.field, dataIndex: ['value', column.field], sorter: true,
      sortOrder: sort.field === column.field ? sort.order : null,
      fixed: index === 0 ? 'left' as const : undefined,
      width: issueMultiWidth ?? (dataset === 'tasks' && column.field === 'work' ? 180
        : editableKind === 'date' ? 180 : editableKind === 'month' ? 160
        : ['desc', 'detail', 'work', 'progressNote', 'currentDone', 'nextPlan', 'completionCriteria'].includes(column.field) ? 260
        : /预算|支出|月份/.test(column.title) ? 130 : 100),
      render: (_value: unknown, row: BoundRow) => {
        const key = row.rowKey ?? '';
        const patch = grid.drafts[key] ?? EMPTY_PATCH;
        const raw = Object.hasOwn(patch, column.field) ? patch[column.field] : row.value[column.field];
        const value = dataset === 'it_projects' && column.field === 'projectStatus' && (raw == null || raw === '')
          ? '正常' : raw;
        const error = grid.errors[key + '\0' + column.field];
        const financeLocked = dataset === 'projects' && ['yrS', 'totS'].includes(column.field)
          && Object.hasOwn(snapshot.context.spendSources, String(row.value.code));
        const canEdit = writable && !financeLocked && !!snapshot.context.editableFields[dataset]?.includes(column.field);
        return <GridCell snapshot={grid.baseline} dataset={dataset} field={column.field} title={column.title}
          row={row} rowKey={key} patch={patch} value={value} error={error}
          canEdit={canEdit} financeLocked={financeLocked} onEdit={grid.edit} />;
      },
    }; })];
    if (canDelete || stable || (writable && dataset === 'projects')) result.push({ title: '操作', key: 'actions', width: stable ? 150 : 146,
    render: (_value, row) => <Flex gap="small">
      {dataset === 'projects' && writable && <Button size="small" disabled={grid.saving}
        onClick={() => afterDraftCheck(() => setEditor({ row }))}>编辑项目</Button>}
      {canDelete && <Button danger size="small" disabled={grid.saving}
        onClick={() => afterDraftCheck(() => setDeleting(row))}>删除</Button>}
      {stable && <Button size="small" disabled={!row.rowKey} onClick={() => setHistory(row.rowKey)}>修改历史</Button>}
    </Flex> });
    return result;
  }, [definition, dataset, stable, writable, snapshot, grid.drafts, grid.errors, grid.baseline, grid.edit,
    grid.saving, page, sort, canDelete, afterDraftCheck]);
  const table = useMemo(() => <Table<BoundRow> size="small" bordered columns={columns} dataSource={filtered}
    scroll={{ x: 'max-content' }} rowKey={(row) => row.rowKey ?? `readonly-${grid.bound.rows.indexOf(row)}`}
    rowClassName={(row) => grid.failedRows.includes(row.rowKey ?? '') ? 'grid-row-failed' : ''}
    pagination={{ current: page, pageSize: PAGE_SIZE, showSizeChanger: false, hideOnSinglePage: true, onChange: setPage }}
    onChange={(_pagination, _filters, sorter, extra) => {
      if (extra.action === 'sort' && !Array.isArray(sorter)) {
        setSort({ field: String(sorter.columnKey ?? ''), order: sorter.order }); setPage(1);
      }
    }} />, [columns, filtered, grid.bound.rows, grid.failedRows, page]);
  if (!definition || !snapshot.context.allowedDatasets.includes(dataset)) return <Empty description="没有可访问的底单" />;
  return <section className="dataset-grid" aria-label={definition.title}>
    {!grid.bound.editable && <Alert type="warning" title={grid.bound.reason} showIcon />}
    {snapshot.context.roleLockedNote[dataset] && <Alert type="info" title={snapshot.context.roleLockedNote[dataset]} showIcon />}
    {grid.warning && <Alert type="warning" title={grid.warning} showIcon />}
    {grid.error && <Alert type="error" title={grid.error} showIcon action={grid.needsReload
      ? <Button onClick={() => void grid.reload()}>重新读取</Button> : undefined} />}
    <Flex className="grid-toolbar" wrap gap="small" align="center">
      {snapshot.context.bootstrap.allowedPages.includes('data') && <Button onClick={() => void navigate('/data')}>← 底单列表</Button>}
      <Input aria-label="搜索底单" placeholder="搜索本表…" className="grid-search"
        value={query} onChange={(event) => { setQuery(event.target.value); setPage(1); }} />
      {toolbarFilters}
      <Typography.Text type="secondary" className="grid-row-count">共 {filtered.length} 行{query ? `（筛选自 ${grid.bound.rows.length} 行）` : ''}　可改 {snapshot.context.editableFields[dataset]?.length ?? 0} 列</Typography.Text>
      {canCreate && <Button disabled={grid.saving} onClick={() => afterDraftCheck(() => setEditor({}))}>{dataset === 'projects' ? '+ 新增项目' : '+ 新增一行'}</Button>}
      {canImport(dataset,snapshot) && <Button disabled={grid.saving || grid.needsReload}
        onClick={() => afterDraftCheck(() => setImporting(true))}>⬆ 导入 Excel / CSV</Button>}
      {canExport && <Button loading={exporting} onClick={() => void exportSheet()}>⬇ 导出 Excel</Button>}
    </Flex>
    <Flex className="grid-savebar" wrap gap="small" align="center">
      <Typography.Text>{grid.cells ? `${grid.cells} 处改动未保存（${Object.keys(grid.drafts).length} 行）` : import.meta.env.MODE==='offline'?'点击保存后仅写入本机浏览器。':'改动会先攒着，点保存才写入数据库'}</Typography.Text>
      <Button disabled={!grid.cells || grid.saving || grid.needsReload} onClick={grid.discard}>放弃修改</Button>
      <Button type="primary" loading={grid.saving} disabled={!writable || !grid.cells || Object.keys(grid.errors).length > 0}
        onClick={() => void grid.save()}>保存{grid.cells ? `（${grid.cells}处）` : ''}</Button>
    </Flex>
    {table}
    <div className="grid-readonly-note">灰底列不可改：主键、系统算出来的（使用率、团队人数、完成度），以及由别的底单顶掉的（项目支出来自月度投入）。{import.meta.env.MODE==='offline'?'本机验收，保存不写回线上。':'保存会写入数据库，并把四周业务页的数据实时一起刷新。'}</div>
    {editor && <RowEditor dataset={dataset} snapshot={snapshot} row={editor.row} refresh={refresh} onClose={() => setEditor(null)}
      defaults={createDefaults} lockedFields={lockedFields} />}
    {deleting && <DeleteRow dataset={dataset} snapshot={snapshot} row={deleting} refresh={refresh} onClose={() => setDeleting(null)} />}
    {importing && <ImportDataset dataset={dataset} snapshot={snapshot} refresh={refresh} onClose={() => setImporting(false)} />}
    {history && <RowHistory dataset={dataset} rowKey={history} onClose={() => setHistory(null)} />}
  </section>;
}
