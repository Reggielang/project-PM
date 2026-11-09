import { useEffect, useState } from 'react';
import { Alert, Button, Modal, Spin } from 'antd';
import { request } from '../api/client';
import type { BusinessRow } from '../api/types';
import { datasets } from '../domain/datasets';

interface HistoryItem { id: number; actor: string; createdAt: string; before: BusinessRow | null; after: BusinessRow | null }
interface HistoryPage { items: HistoryItem[]; page: number; total: number; pageSize: number }

export function RowHistory({ dataset, rowKey, onClose }: { dataset: string; rowKey: string; onClose: () => void }) {
  const [page, setPage] = useState(1), [result, setResult] = useState<HistoryPage | null>(null);
  const [error, setError] = useState(''), [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true; setLoading(true); setError('');
    const endpoint = dataset === 'it_projects' ? 'it-projects' : 'engineering-worklist';
    request<HistoryPage>(`/api/${endpoint}/${encodeURIComponent(rowKey)}/history?page=${page}`)
      .then((value) => { if (active) setResult(value); })
      .catch((failure) => { if (active) setError(failure.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [dataset, rowKey, page]);
  const display = (value: unknown) => Array.isArray(value) ? value.join('、') : String(value ?? '');
  const record = (value: BusinessRow | null) => !value ? <p>无</p> : <table className="record-history"><tbody>{datasets[dataset].columns.filter((column) => column.field !== 'id').map((column) => <tr key={column.field}><th>{column.title}</th><td>{display(value[column.field])}</td></tr>)}</tbody></table>;
  return <Modal open centered width={1240} title={`${dataset === 'it_projects' ? 'IT工程' : '工程部工作清单'} · 修改历史`} onCancel={onClose} footer={null}>
    {error && <Alert type="error" showIcon title={error} />}
    {loading ? <Spin /> : <>{result?.items.length ? result.items.map((item) => <details className="record-history-entry" key={item.id}><summary>{item.createdAt} · {item.actor}</summary><h4>修改前</h4>{record(item.before)}<h4>修改后</h4>{record(item.after)}</details>) : <p>暂无修改历史。</p>}
      <div className="history-actions"><span>共 {result?.total ?? 0} 条，第 {page} 页</span>{page > 1 && <Button onClick={() => setPage(page - 1)}>上一页</Button>}{page * (result?.pageSize ?? 50) < (result?.total ?? 0) && <Button onClick={() => setPage(page + 1)}>下一页</Button>}</div></>}
  </Modal>;
}
