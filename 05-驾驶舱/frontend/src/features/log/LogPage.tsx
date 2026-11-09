import { useEffect, useRef, useState } from 'react';
import { Alert, Button, Card, DatePicker, Flex, Input, Space, Table, Typography } from 'antd';
import dayjs from 'dayjs';
import { useBoard } from '../../app/BoardProvider';
import { request } from '../../api/client';
import type { BusinessRow } from '../../api/types';
import { downloadBlob } from '../../api/files';

interface Filters { start_date: string; end_date: string; actor: string }
interface Result { items: BusinessRow[]; total: number; page: number; pageSize: number }
const empty: Filters = { start_date: '', end_date: '', actor: '' };
const columns = [{ key: 't', title: '时间' }, { key: 'who', title: '操作人' }, { key: 'ip', title: '来源 IP' },
  { key: 'pg', title: '页面' }, { key: 'act', title: '操作' }, { key: 'det', title: '详情' }];
export function LogPage() {
  const { snapshot } = useBoard();
  const [draft, setDraft] = useState(empty), [applied, setApplied] = useState(empty), [page, setPage] = useState(1);
  const [sort, setSort] = useState('id'), [direction, setDirection] = useState<'asc' | 'desc'>('desc');
  const [result, setResult] = useState<Result | null>(null), [loading, setLoading] = useState(false), [error, setError] = useState('');
  const [revision, setRevision] = useState(0);
  const generation = useRef(0);
  const allowed = !!snapshot?.context.bootstrap.flags.viewLog;
  const currentPage = result?.page ?? page, totalPages = Math.max(1, Math.ceil((result?.total ?? 0) / (result?.pageSize ?? 50)));
  useEffect(() => {
    if (!allowed) return;
    const current = ++generation.current, controller = new AbortController();
    setLoading(true); setError(''); setResult(null);
    const query = new URLSearchParams({ page: String(page), sort, direction });
    Object.entries(applied).forEach(([key, value]) => { if (value) query.set(key, value); });
    void request<Result>(`/api/action-log?${query}`, { signal: controller.signal })
      .then((data) => { if (current === generation.current) setResult(data); })
      .catch((failure) => { if (current === generation.current) setError((failure as Error).message); })
      .finally(() => { if (current === generation.current) setLoading(false); });
    return () => { generation.current++; controller.abort(); };
  }, [allowed, applied, page, sort, direction, revision]);
  function query(filters = draft) {
    if (filters.start_date && filters.end_date && filters.start_date > filters.end_date) { setError('开始日期不能晚于结束日期。'); return; }
    const next = { ...filters, actor: filters.actor.trim() }; setDraft(next); setApplied(next); setPage(1); setRevision((before) => before + 1);
  }
  function exportLoaded() {
    const rows = snapshot?.context.log.slice(0, 800) ?? [];
    if (!rows.length || !allowed) return;
    const fields = ['t', 'who', 'pg', 'act', 'det'];
    const quote = (raw: unknown) => { const value = String(raw ?? ''); return /[",\n\r]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value; };
    const csv = [fields.join(','), ...rows.map((row) => fields.map((field) => quote(row[field])).join(','))].join('\n');
    downloadBlob(new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' }), `系统操作日志_${snapshot!.context.defaultMonth}.csv`);
  }
  if (!allowed) return <Alert type="error" title="当前账号没有系统日志权限。" />;
  return <section className="business-page"><Typography.Title level={3}>系统日志</Typography.Title>
    <Card size="small" title={`系统日志${result ? `（${result.total} 条）` : ''}`} extra="按日期和操作人查询全部可见历史，仅管理员与 PMO 可见">
      <form className="filter-bar log-filters" aria-label="系统日志搜索" onSubmit={(event) => { event.preventDefault(); query(); }}><Flex gap="small" wrap>
        <label>开始日期<DatePicker aria-label="开始日期" placeholder="" value={draft.start_date ? dayjs(draft.start_date) : null} onChange={(date) => setDraft({ ...draft, start_date: date?.format('YYYY-MM-DD') ?? '' })} /></label>
        <label>结束日期<DatePicker aria-label="结束日期" placeholder="" value={draft.end_date ? dayjs(draft.end_date) : null} onChange={(date) => setDraft({ ...draft, end_date: date?.format('YYYY-MM-DD') ?? '' })} /></label>
        <label>操作人<Input aria-label="操作人" placeholder="输入姓名或部分姓名" value={draft.actor} onChange={(event) => setDraft({ ...draft, actor: event.target.value })} style={{ width: 220 }} /></label>
        <Button htmlType="submit" type="primary" loading={loading}>查询</Button><Button onClick={() => query(empty)}>重置</Button>
      </Flex></form>
    {error && <Alert type="error" showIcon title={error} />}
    {result?.items.length ? <Table<BusinessRow> size="small" sortDirections={['descend','ascend','descend']} loading={loading} dataSource={result?.items ?? []} rowKey={(row) => String(row.id)} scroll={{ x: 1100 }}
      locale={{ emptyText: error ? '查询失败，请点击查询重试' : '无符合条件的日志' }}
      columns={columns.map(({ key, title }) => ({ key, title, dataIndex: key, sorter: true,
        sortOrder: sort === key ? direction === 'asc' ? 'ascend' : 'descend' : null,
        width: key === 'det' ? undefined : key === 't' ? 180 : 120,
        render: (value: unknown) => <span className="text-original">{String(value ?? '') || '—'}</span>,
      }))} pagination={false} onChange={(_pagination, _filters, sorter) => {
        const selected = Array.isArray(sorter) ? sorter[0] : sorter;
        setSort(selected.columnKey ? String(selected.columnKey) : 'id'); setDirection(selected.order === 'ascend' ? 'asc' : 'desc'); setPage(1);
      }} /> : <div className="log-empty" role="status">{loading ? '日志加载中…' : error ? '查询失败，请点击查询重试' : '无符合条件的日志。'}</div>}
    {result && <div className="log-pager">
      <Button disabled={loading || currentPage === 1} onClick={() => setPage(1)}>« 首页</Button>
      <Button aria-label="上一页" disabled={loading || currentPage === 1} onClick={() => setPage(currentPage - 1)}>‹ 上一页</Button>
      <span>第 <b>{currentPage}</b> / {totalPages} 页　共 {result.total} 条</span>
      <Button aria-label="下一页" disabled={loading || currentPage >= totalPages} onClick={() => setPage(currentPage + 1)}>下一页 ›</Button>
      <Button disabled={loading || currentPage >= totalPages} onClick={() => setPage(totalPages)}>末页 »</Button>
    </div>}
    <Space wrap><Button disabled={!snapshot?.context.log.length} onClick={exportLoaded}>导出已加载日志</Button><Typography.Text type="secondary">仅导出已加载日志，最多 800 条。</Typography.Text></Space>
    </Card>
  </section>;
}
