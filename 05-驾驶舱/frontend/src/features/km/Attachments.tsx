import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { Alert, App, Button, Listy, Space, Typography, Upload } from 'antd';
import { ApiError, request } from '../../api/client';
import { downloadFile } from '../../api/files';
import type { Attachment, FileLocation } from './types';
import { uploadFile } from './files';

export function Attachments({ location, canEdit, title = '附件' }: { location: FileLocation; canEdit: boolean; title?: string }) {
  const [files, setFiles] = useState<Attachment[]>([]), [error, setError] = useState('');
  const [busy, setBusy] = useState(false), [uncertain, setUncertain] = useState(false), working = useRef(false), generation = useRef(0);
  const { modal } = App.useApp();
  const uploadId = useId();
  const { code, module, rowKey, sectionKey } = location;
  const reload = useCallback(async () => {
    const data = await request<{ files: Attachment[] }>(`/api/km-attachments?${new URLSearchParams({ code, module, rowKey, sectionKey })}`);
    setFiles(data.files);
  }, [code, module, rowKey, sectionKey]);
  useEffect(() => {
    const current = ++generation.current;
    setFiles([]); setError(''); setUncertain(false);
    void request<{ files: Attachment[] }>(`/api/km-attachments?${new URLSearchParams({ code, module, rowKey, sectionKey })}`)
      .then((result) => { if (current === generation.current) setFiles(result.files); })
      .catch((failure) => { if (current === generation.current) setError((failure as Error).message); });
    return () => { generation.current++; };
  }, [code, module, rowKey, sectionKey]);
  async function mutate(action: () => Promise<unknown>) {
    if (working.current || !canEdit || uncertain) return;
    working.current = true; setBusy(true); setError('');
    let accepted = false;
    try { await action(); accepted = true; await reload(); }
    catch (failure) {
      setError(`${accepted ? '附件操作已成功，但列表刷新失败：' : ''}${(failure as Error).message}`);
      if (failure instanceof ApiError && failure.status === 0) setUncertain(true);
    } finally { working.current = false; setBusy(false); }
  }
  const item = (file: Attachment) => <div className="attachment-file">
    <span>📎 {file.filename}</span> <span className="detail-muted">{file.uploadedBy} · {file.uploadedAt} · {Math.ceil(file.size / 1024)} KB</span>{' '}
    {file.mime.startsWith('image/') && <><a href={`/api/km-attachments/${file.id}/download?preview=true`} target="_blank" rel="noopener">预览</a> · </>}
    <Button type="link" aria-label={`下载附件 ${file.filename}`} onClick={() => void downloadFile(`/api/km-attachments/${file.id}/download`, file.filename).catch((failure: Error) => setError(failure.message))}>下载</Button>
    {canEdit && <Button type="link" aria-label={`删除附件 ${file.filename}`} disabled={busy || uncertain} onClick={() => modal.confirm({ title: `删除附件“${file.filename}”？`, okText: '删除附件', cancelText: '取消',
      onOk: () => mutate(() => request(`/api/km-attachments/${file.id}`, { method: 'DELETE' })) })}>删除</Button>}
  </div>;
  return <section className="attachments"><Typography.Title level={5}>{title}</Typography.Title><div className="attachment-box">
    {error && <Alert type="warning" showIcon title={error} action={<Button onClick={() => void reload().catch((failure: Error) => setError(failure.message))}>重新读取附件</Button>} />}
    {uncertain && <Typography.Paragraph type="warning">上传或删除结果未确认。请核对列表后关闭并重新进入，当前不重复提交。</Typography.Paragraph>}
    {files.length ? <Listy items={files} rowKey="id" itemRender={(file) => item(file)} /> : <p className="detail-muted">暂无附件</p>}
    {canEdit && <Space wrap><label className="attachment-upload-label" htmlFor={uploadId}>{title}上传</label><Upload id={uploadId} fileList={[]} showUploadList={false} disabled={busy || uncertain}
      beforeUpload={(file) => { void mutate(() => uploadFile(location, file)); return false; }}><Button disabled={busy || uncertain} loading={busy}>上传图片/文件</Button></Upload>
      </Space>}
  </div></section>;
}
