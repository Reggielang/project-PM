import { request } from '../../api/client';
import type { Attachment, FileLocation } from './types';

export function fileContent(file: File): Promise<string> {
  if (!file.size || file.size > 20 * 1024 * 1024) return Promise.reject(new Error('附件不能为空，单个文件不能超过20 MB。'));
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error(`无法读取附件：${file.name}`));
    reader.onload = () => resolve(String(reader.result).split(',')[1]);
    reader.readAsDataURL(file);
  });
}
export async function uploadFile(location: FileLocation, file: File) {
  return request<Attachment>('/api/km-attachments', { method: 'POST', body: { ...location, filename: file.name, mime: file.type, content: await fileContent(file) } });
}
