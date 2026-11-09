import { useEffect, useState } from 'react';
import { Alert, Button, Modal, Table } from 'antd';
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
  const display = (value: unknown) => Array.isArray(value) ? value.join('、') : String(value ?? '空');
  return <Modal open width={1000} title={`修改历史 · ${rowKey}`} onCancel={onClose} footer={<Button onClick={onClose}>关闭</Button>}>
    {error && <Alert type="error" showIcon title={error} />}
    <Table<HistoryItem> rowKey="id" size="small" loading={loading} dataSource={result?.items ?? []}
      scroll={{ x: 760 }} pagination={{ current: page, pageSize: 50, total: result?.total ?? 0, showSizeChanger: false, onChange: setPage }}
      columns={[{ title: '时间', dataIndex: 'createdAt', width: 180 }, { title: '操作人', dataIndex: 'actor', width: 120 },
        { title: '字段修改（只读）', render: (_value, row) => <div className="history-changes">
          {[...new Set([...Object.keys(row.before ?? {}), ...Object.keys(row.after ?? {})])]
            .filter((field) => JSON.stringify(row.before?.[field]) !== JSON.stringify(row.after?.[field]))
            .map((field) => <div key={field}><strong>{datasets[dataset].columns.find((column) => column.field === field)?.title ?? field}</strong>
              <div>{display(row.before?.[field])}</div><span>→</span><div>{display(row.after?.[field])}</div></div>)}
        </div> }]} />
  </Modal>;
}
