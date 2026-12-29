import { ApiError, request } from './client';
import type { BusinessRow, UiSnapshot } from './types';
import { datasets } from '../domain/datasets';
import { csvForDataset } from '../domain/imports';

export function exportDate(now = new Date()): string {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(now).map(({ type, value }) => [type, value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
}

export async function archiveDataset(dataset: string, rows: BusinessRow[], now?: Date, snapshot?:UiSnapshot) {
  const year=dataset==='goals'&&rows[0]?.year?rows[0].year+'_':'';
  const name = `底单_${datasets[dataset].title}_${year}${exportDate(now)}`;
  return archiveCsv(dataset,name,csvForDataset(dataset,rows,snapshot));
}

export async function archiveCsv(dataset:string,name:string,content:string){
  const result = await request<{ fileId: number }>('/api/files', { method: 'POST', body: {
    category: 'dataset', dataset, filename: `${name}.csv`, content,
  } });
  if (!Number.isInteger(result.fileId) || result.fileId < 1) throw new Error('留档未返回有效文件编号，无法下载。');
  return { url: `/api/files/${result.fileId}?fmt=xlsx`, filename: `${name}.xlsx` };
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a'); anchor.href = url; anchor.download = filename;
  document.body.appendChild(anchor); anchor.click(); anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

export async function downloadFile(url: string, filename: string) {
  const response = await fetch(url, { credentials: 'same-origin' });
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: string };
    throw new ApiError(response.status, body.detail ?? `下载失败（HTTP ${response.status}）`);
  }
  downloadBlob(await response.blob(), filename);
}
