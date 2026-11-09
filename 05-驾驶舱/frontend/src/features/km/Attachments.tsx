import { useCallback, useEffect, useId, useRef, useState } from 'react';
import { Alert, App, Button, Empty, Flex, Listy, Space, Typography, Upload } from 'antd';
import { ApiError, request } from '../../api/client';
import { downloadFile } from '../../api/files';
import type { Attachment, FileLocation } from './types';
import { uploadFile } from './files';

export function Attachments({ location, canEdit, title = '附件' }: { location: FileLocation; canEdit: boolean; title?: string }) {
  const [files, setFiles] = useState<Attachment[]>([]), [removed, setRemoved] = useState<Attachment[]>([]), [error, setError] = useState('');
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
    setFiles([]); setRemoved([]); setError(''); setUncertain(false);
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
  const item = (file: Attachment, deleted = false) => <Flex justify="space-between" align="center" gap="small" wrap>
    <div><Typography.Text strong>{file.filename}</Typography.Text><br /><Typography.Text type="secondary">{file.uploadedBy} · {file.uploadedAt} · {Math.ceil(file.size / 1024)} KB</Typography.Text></div>
    <Space wrap>{deleted ? [<Button key="restore" disabled={!canEdit || busy || uncertain}
    onClick={() => void mutate(async () => { await request(`/api/km-attachments/${file.id}/restore`, { method: 'POST' }); setRemoved((before) => before.filter((row) => row.id !== file.id)); })}>恢复附件</Button>] : [
      <Button key="download" onClick={() => void downloadFile(`/api/km-attachments/${file.id}/download`, file.filename).catch((failure: Error) => setError(failure.message))}>下载</Button>,
      ...(file.mime.startsWith('image/') ? [<a key="preview" href={`/api/km-attachments/${file.id}/download?preview=true`} target="_blank" rel="noopener noreferrer">预览</a>] : []),
      ...(canEdit ? [<Button key="delete" danger disabled={busy || uncertain} onClick={() => modal.confirm({ title: `删除附件“${file.filename}”？`, content: '删除后可在本次会话的最近删除列表恢复。', okText: '删除附件', cancelText: '取消',
        onOk: () => mutate(async () => { await request(`/api/km-attachments/${file.id}`, { method: 'DELETE' }); setRemoved((before) => [...before.filter((row) => row.id !== file.id), file]); }) })}>删除</Button>] : []),
    ]}</Space></Flex>;
  return <section><Typography.Title level={5}>{title}</Typography.Title>
    {error && <Alert type="warning" showIcon title={error} action={<Button onClick={() => void reload().catch((failure: Error) => setError(failure.message))}>重新读取附件</Button>} />}
    {uncertain && <Typography.Paragraph type="warning">上传或删除结果未确认。请核对列表后关闭并重新进入，当前不重复提交。</Typography.Paragraph>}
    {files.length ? <Listy items={files} rowKey="id" itemRender={(file) => item(file)} /> : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无附件" />}
    {!!removed.length && <><Typography.Text type="secondary">本次会话最近删除</Typography.Text><Listy items={removed} rowKey="id" itemRender={(file) => item(file, true)} /></>}
    {canEdit && <Space wrap><label htmlFor={uploadId}>{title}上传</label><Upload id={uploadId} fileList={[]} showUploadList={false} disabled={busy || uncertain}
      beforeUpload={(file) => { void mutate(() => uploadFile(location, file)); return false; }}><Button disabled={busy || uncertain} loading={busy}>选择文件上传</Button></Upload>
      <Typography.Text type="secondary">单个文件最多20 MB</Typography.Text></Space>}
  </section>;
}
