import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Card, Checkbox, Form, Input, Modal, Select, Space, Table, Typography } from 'antd';
import type { BusinessRow, RowChange, UiSnapshot } from '../../api/types';
import { ApiError, request } from '../../api/client';
import { exportDate } from '../../api/files';
import { rowsOf } from '../../domain/fields';
import { addMonth, names, projectStats } from '../../domain/business';
import { budgetRate } from '../../domain/projectViews';
import { auditEntry, writeAudit } from '../../domain/audit';
import { bindRows } from '../../domain/records';

interface Values { code: string; txt: string; createIssue: boolean; feedback: string }
export function Directives({ snapshot, refresh, onClose }: { snapshot: UiSnapshot; refresh: () => Promise<void>; onClose: () => void }) {
  const [base] = useState(snapshot), [selected, setSelected] = useState<number | null>(null), [form] = Form.useForm<Values>();
  const [dirty, setDirty] = useState(false), [saving, setSaving] = useState(false), [acknowledged, setAcknowledged] = useState(false), [error, setError] = useState('');
  const working = useRef(false), { modal, message } = App.useApp();
  const identity = base.context.bootstrap, records = base.context.directives, projects = rowsOf(base, 'projects');
  const canWrite = snapshot.context.bootstrap.flags.direct;
  const canCreateIssue = base.context.writableDatasets.includes('issues') && base.context.createFields.issues?.includes('desc')
    && (base.data.meta.issueCats as string[] | undefined)?.includes('批示事项');
  const code = Form.useWatch('code', form) ?? '全部';
  const project = projects.find((row) => row.code === code), director = rowsOf(base, 'depts').find((row) => String(project?.dept ?? '').includes(String(row.dept)))?.director;
  const recipients = project ? [...new Set([...names(project.owner), ...names(director)])]
    : [...new Set(rowsOf(base, 'depts').flatMap((row) => names(row.director)))];
  const selectedRecord = selected === null ? null : records[selected];
  useEffect(() => {
    if (!dirty) return;
    const guard = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', guard); return () => window.removeEventListener('beforeunload', guard);
  }, [dirty]);
  function close() {
    if (saving) return;
    if (dirty && !acknowledged) modal.confirm({ title: '批示内容尚未保存，是否放弃？', okText: '放弃修改', cancelText: '继续填写', onOk: onClose });
    else onClose();
  }
  function editFeedback(index: number) {
    const show = () => { setSelected(index); form.setFieldValue('feedback', String(records[index].fb ?? '')); setDirty(false); setError(''); };
    if (dirty) modal.confirm({ title: '当前填写内容尚未保存，是否放弃？', okText: '放弃修改', cancelText: '继续填写', onOk: show }); else show();
  }
  async function save() {
    if (working.current || acknowledged || !canWrite) return;
    working.current = true; setSaving(true); setError('');
    let accepted = false;
    try {
      const values = await form.validateFields(selectedRecord ? ['feedback'] : ['code', 'txt', 'createIssue']);
      const incoming = records.map((record) => ({ ...record }));
      let action: string, detail: string, linkedIssue: BusinessRow | null = null, changes: RowChange[] = [];
      if (selected !== null && selectedRecord) {
        const feedback = String(values.feedback ?? '').trim();
        incoming[selected] = { ...incoming[selected], fb: feedback, fbBy: selectedRecord.fbBy || identity.displayName, st: feedback ? '已落实' : '待落实' };
        const bound = bindRows(rowsOf(base, 'issues'), base.context.rowKeys.issues, base.context.rowVersions.issues);
        const matches = feedback ? bound.rows.filter((row) => row.value.cat === '批示事项' && String(row.value.desc ?? '').includes(String(selectedRecord.txt ?? '').slice(0, 20))) : [];
        if (matches.length && (!bound.editable || !base.context.writableDatasets.includes('issues')
          || !['detail', 'status', 'prog'].every((field) => base.context.editableFields.issues?.includes(field)))) throw new Error('关联问题缺少稳定版本或字段写入权限，不能同时回填。');
        changes = matches.map((row) => ({ dataset: 'issues', rowKey: row.rowKey!, version: row.version!, patch: { detail: feedback, status: '已闭环', prog: 100 } }));
        action = '回填批示反馈'; detail = `${selectedRecord.code}：${feedback.slice(0, 40)}`;
      } else {
        const text = values.txt.trim(), date = exportDate();
        incoming.push({ code: values.code, txt: text, by: identity.displayName, date, to: recipients.join('、'), fb: '', fbBy: '', st: '待落实' });
        action = '下达批示'; detail = `${values.code} → ${recipients.join('、')}：${text.slice(0, 40)}`;
        if (values.createIssue && canCreateIssue) linkedIssue = { cat: '批示事项', prio: '高', code: project ? values.code : '', desc: `【${identity.displayName} ${date} 批示】${text}`,
          respDept: project ? project.dept : '化学药物研究所', resp: recipients.join('、'), raiseYm: base.context.defaultMonth,
          targetYm: addMonth(base.context.defaultMonth, 1), prog: 0, status: '进行中', detail: '' };
      }
      await request('/api/shared/directives', { method: 'PUT', body: { payload: incoming } });
      accepted = true; setAcknowledged(true); setDirty(false);
      const warning = await writeAudit([auditEntry(identity, window.location.hash.slice(2).split('/')[0] || 'overview', action, detail)]);
      if (warning) void message.warning(warning);
      if (linkedIssue) await request('/api/rows', { method: 'POST', body: { dataset: 'issues', payload: linkedIssue } });
      if (changes.length) await request('/api/edits', { method: 'POST', body: { changes } });
      await refresh(); void message.success(selectedRecord ? '落实反馈已保存。' : '批示已下达。'); onClose();
    } catch (failure) {
      setError(accepted ? `批示已保存；关联问题操作或刷新未完成，请重新读取核对，不能重复提交：${(failure as Error).message}` : (failure as Error).message || '请检查输入。');
      if (failure instanceof ApiError && failure.status === 0) setAcknowledged(true);
    } finally { working.current = false; setSaving(false); }
  }
  return <Modal open width={1100} title="批示意见通道" onCancel={close} closable={!saving} mask={{ closable: !saving }} keyboard={!saving} footer={<Space wrap>
    {acknowledged && <Button onClick={() => void refresh().then(onClose).catch((failure: Error) => setError(failure.message))}>重新读取</Button>}
    <Button disabled={saving} onClick={close}>关闭</Button>
  </Space>}>
    {error && <Alert type="error" showIcon title={error} />}
    <Card size="small" title={selectedRecord ? '回填落实反馈' : '下达新批示'}>
      {selectedRecord && <Typography.Paragraph>{String(selectedRecord.by)} · {String(selectedRecord.date)} · {String(selectedRecord.code)}：{String(selectedRecord.txt)}</Typography.Paragraph>}
      <Form form={form} layout="vertical" disabled={saving || acknowledged || !canWrite} initialValues={{ code: '全部', txt: '', createIssue: !!canCreateIssue, feedback: '' }} onValuesChange={() => setDirty(true)}>
        {selectedRecord ? <>
          <Form.Item label="落实反馈" name="feedback"><Input.TextArea rows={4} /></Form.Item>
          <Form.Item label="反馈人"><Input aria-label="反馈人" readOnly value={String(selectedRecord.fbBy || identity.displayName)} /></Form.Item>
        </> : <>
          <Form.Item label="批示对象" name="code"><Select options={[{ value: '全部', label: '全部项目——全所通用批示' }, ...projects.map((row) => ({ value: String(row.code), label: `${row.code} — ${row.name}` }))]} /></Form.Item>
          <Form.Item label="批示人"><Input aria-label="批示人" readOnly value={identity.displayName} /></Form.Item>
          {project && <Typography.Paragraph>{String(project.name)} · 负责人 {String(project.owner || '—')} · 科室 {String(project.dept || '—')} · 主任 {String(director || '—')} · 阶段 {String(project.stage || '—')}<br />
            年度目标 {projectStats(base, code).total} 项，完成 {projectStats(base, code).done} 项；立项预算 {String(project.totB ?? '—')} 万元，使用率 {budgetRate(project.totB, project.totS)?.toFixed(1) ?? '—'}%；未闭环问题 {rowsOf(base, 'issues').filter((row) => row.code === code && row.status !== '已闭环').length} 条。</Typography.Paragraph>}
          <Typography.Paragraph type="secondary">指派：{recipients.join('、') || '暂无负责人/主任'}</Typography.Paragraph>
          <Form.Item label="批示内容" name="txt" rules={[{ required: true, whitespace: true, message: '请填写批示内容' }]}><Input.TextArea rows={3} /></Form.Item>
          <Form.Item name="createIssue" valuePropName="checked"><Checkbox disabled={!canCreateIssue || saving || acknowledged || !canWrite}>同时生成问题闭环条目，指派给项目负责人和科室主任跟进</Checkbox></Form.Item>
          {!canCreateIssue && <Typography.Paragraph type="secondary">当前底单或问题类别权限不支持新增“批示事项”。</Typography.Paragraph>}
        </>}
        {canWrite ? <Space><Button type="primary" loading={saving} onClick={() => void save()}>{selectedRecord ? '保存落实反馈' : '下达批示'}</Button>
          {selectedRecord && <Button onClick={() => { const reset = () => { setSelected(null); form.resetFields(); setDirty(false); setError(''); }; if (dirty) modal.confirm({ title: '当前反馈尚未保存，是否放弃？', okText: '放弃修改', cancelText: '继续填写', onOk: reset }); else reset(); }}>返回新批示</Button>}</Space>
          : <Alert type="info" title="需“下达批示”权限才能新增或回填批示。" />}
      </Form>
    </Card>
    <Typography.Title level={5}>未落实批示（{records.filter((record) => record.st !== '已落实').length}条）</Typography.Title>
    <Space orientation="vertical" style={{ width: '100%' }}>{records.map((record, index) => record.st !== '已落实' && <Card key={index} size="small" title={`${record.by} · ${record.date} · ${record.code}`}
      extra={canWrite && <Button disabled={acknowledged || saving} onClick={() => editFeedback(index)}>回填落实反馈</Button>}><Typography.Paragraph style={{ whiteSpace: 'pre-wrap' }}>{String(record.txt)}</Typography.Paragraph>
      <Typography.Text type="secondary">指派：{String(record.to || '—')}；反馈（{String(record.fbBy || '—')}）：{String(record.fb || '待反馈')}</Typography.Text></Card>)}</Space>
    <Typography.Title level={5}>全部批示历史（{records.length}条）</Typography.Title>
    <Table<BusinessRow> size="small" rowKey={(record) => String(records.indexOf(record))} scroll={{ x: 1000 }} dataSource={records} columns={[
      ...[['code', '项目'], ['txt', '批示内容'], ['by', '批示人'], ['date', '日期'], ['to', '指派给'], ['fb', '落实反馈'], ['fbBy', '反馈人'], ['st', '状态']].map(([field, title]) => ({ title, dataIndex: field, render: (value: unknown) => String(value || '—') })),
      { title: '操作', render: (_value, record) => canWrite && <Button disabled={acknowledged || saving} onClick={() => editFeedback(records.indexOf(record))}>回填</Button> },
    ]} />
  </Modal>;
}
