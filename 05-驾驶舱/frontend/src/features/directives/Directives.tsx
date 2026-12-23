import { useEffect, useRef, useState } from 'react';
import { Alert, App, Button, Checkbox, Form, Input, Modal, Select, Table } from 'antd';
import type { BusinessRow, RowChange, UiSnapshot } from '../../api/types';
import { ApiError, request } from '../../api/client';
import { exportDate } from '../../api/files';
import { fieldOptions, issueDepartments, rowsOf } from '../../domain/fields';
import { addMonth, names, projectStats } from '../../domain/business';
import { budgetRate } from '../../domain/projectViews';
import { auditEntry, writeAudit } from '../../domain/audit';
import { bindRows } from '../../domain/records';

interface Values { code: string; txt: string; createIssue: boolean; feedback: string }
export function Directives({ snapshot, refresh, onClose, initialIndex = null }: { snapshot: UiSnapshot; refresh: () => Promise<void>; onClose: () => void; initialIndex?: number | null }) {
  const [base] = useState(snapshot), [selected, setSelected] = useState<number | null>(initialIndex), [form] = Form.useForm<Values>();
  const [dirty, setDirty] = useState(false), [saving, setSaving] = useState(false), [acknowledged, setAcknowledged] = useState(false), [error, setError] = useState('');
  const working = useRef(false), { modal, message } = App.useApp();
  const identity = base.context.bootstrap, records = base.context.directives, projects = rowsOf(base, 'projects');
  const canWrite = snapshot.context.bootstrap.flags.direct;
  const canCreateIssue = base.context.writableDatasets.includes('issues') && base.context.createFields.issues?.includes('desc')
    && (base.data.meta.issueCats as string[] | undefined)?.includes('批示事项');
  const code = Form.useWatch('code', form) ?? '全部';
  const project = projects.find((row) => row.code === code), director = rowsOf(base, 'depts').find((row) => String(project?.dept ?? '').includes(String(row.dept)))?.director;
  const linking = Form.useWatch('createIssue', form);
  const deptNames = issueDepartments(project ? project.dept : '化学药物研究所', base.context.issueDepartments);
  const official = canCreateIssue ? fieldOptions(base, 'issues', 'respDept', {}) : undefined;
  const respDept = deptNames.every((name) => official?.includes(name)) ? deptNames.join('、') : '';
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
          respDept, resp: recipients.join('、'), raiseYm: base.context.defaultMonth,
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
  const pending = records.map((record, index) => ({ record, index })).filter(({ record }) => record.st !== '已落实');
  return <Modal open centered width={selectedRecord ? 1000 : 1240} className="directives-modal" title={selectedRecord ? '回填落实反馈' : '批示意见通道'} onCancel={close} closable={!saving} mask={{ closable: !saving }} keyboard={!saving} footer={acknowledged ? <Button onClick={() => void refresh().then(onClose).catch((failure: Error) => setError(failure.message))}>重新读取</Button> : null}>
    {error && <Alert type="error" showIcon title={error} />}
    {!selectedRecord && <>{pending.length ? <><h4 className="detail-section-heading">待我关注的批示（{pending.length}）</h4>{pending.map(({record,index}) => <div className="directive-card" key={index}>
      <div className="detail-muted">{String(record.by)} · {String(record.date)} · 项目 <b>{String(record.code)}</b> <span className="business-tag business-tag-warn">{String(record.st)}</span></div>
      <div>{String(record.txt)}</div>{record.fb ? <div className="directive-feedback">落实反馈（{String(record.fbBy)}）：{String(record.fb)}</div> : null}
      <Button size="small" disabled={acknowledged || saving} onClick={() => editFeedback(index)}>回填落实反馈</Button>
    </div>)}</> : <div className="chart-empty">当前没有需要你关注的未落实批示。</div>}
    <h4 className="detail-section-heading">下达新批示</h4></>}
    {selectedRecord && <><div className="drill-summary">{String(selectedRecord.by)} · {String(selectedRecord.date)} · 项目 <b>{String(selectedRecord.code)}</b>{selectedRecord.to ? ` ｜ 指派给 ${selectedRecord.to}` : ''}</div><div className="directive-text">{String(selectedRecord.txt)}</div></>}
    <Form form={form} layout="vertical" disabled={saving || acknowledged || !canWrite} initialValues={{ code: '全部', txt: '', createIssue: !!canCreateIssue, feedback: String(selectedRecord?.fb ?? '') }} onValuesChange={() => setDirty(true)}>
      {selectedRecord ? <><Form.Item label="落实反馈" name="feedback"><Input.TextArea rows={4} /></Form.Item><Form.Item label="反馈人"><Input aria-label="反馈人" readOnly value={String(selectedRecord.fbBy || identity.displayName)} /></Form.Item></> : canWrite && <>
        <div className="directive-form-pair"><Form.Item label="批示对象（下拉选择项目）" name="code"><Select aria-label="批示对象" options={[{ value: '全部', label: '全部项目 —— 全所通用批示' }, ...[...projects].sort((a,b) => String(a.code).localeCompare(String(b.code))).map((row) => ({ value: String(row.code), label: `${row.code} — ${row.name}（${row.owner || '无负责人'} / ${String(row.dept || '').replace('化学研究','')}）` }))]} /></Form.Item>
        <Form.Item label="批示人"><Input aria-label="批示人" readOnly value={identity.displayName} /></Form.Item></div>
        <div className="directive-project-info">{project ? <><b>{String(project.code)}</b>　{String(project.name)}<br />负责人 <b>{String(project.owner || '—')}</b>　科室 {String(project.dept || '—')}　主任 <b>{String(director || '—')}</b>　阶段 {String(project.stage || '—')}<br />年度目标 {projectStats(base, code).total} 项（已完成 {projectStats(base, code).done}）　立项预算 {String(project.totB ?? '—')} 万元（使用率 {budgetRate(project.totB, project.totS)?.toFixed(1) ?? '—'}%）　未闭环问题 {rowsOf(base,'issues').filter((row) => row.code === code && row.status !== '已闭环').length} 条<br />批示将提醒：<b>{recipients.join('、')}</b></> : <><b>全所通用批示</b>　将提醒全部 {recipients.length} 位科室主任：{recipients.join('、')}</>}</div>
        <Form.Item label="批示内容" name="txt" rules={[{ required: true, whitespace: true, message: '请填写批示内容' }]}><Input.TextArea rows={3} placeholder="例：四季度冲刺获批，所有处于申报/发补节点项目倒排计划，资源优先保障。" /></Form.Item>
        <Form.Item name="createIssue" valuePropName="checked"><Checkbox disabled={!canCreateIssue || saving || acknowledged}>同时生成问题闭环条目，自动指派给项目负责人与科室主任跟进</Checkbox></Form.Item>
        {linking && canCreateIssue && !respDept && <Alert type="warning" showIcon title="钉钉中未匹配到唯一部门，关联问题将保留责任人，责任部门留空。可在问题底单中补选。" />}
      </>}
      {canWrite ? <Button type="primary" aria-label={selectedRecord ? '保存落实反馈' : '下达批示'} loading={saving} onClick={() => void save()}>{selectedRecord ? '保存并标记已落实' : '下达批示'}</Button> : <div className="km-chain-note">需「下达批示」权限才能下达批示。</div>}
    </Form>
    {!selectedRecord && <><h4 className="detail-section-heading">全部批示历史（{records.length}）</h4>
      {records.length ? <Table<BusinessRow> size="small" rowKey={(record) => String(records.indexOf(record))} scroll={{ x: 'max-content', y: 520 }} pagination={false} dataSource={records} onRow={(record) => ({ onClick: () => editFeedback(records.indexOf(record)) })} columns={[
        ...[['code', '项目'], ['txt', '批示内容'], ['by', '批示人'], ['date', '日期'], ['to', '指派给'], ['fb', '落实反馈'], ['st', '状态']].map(([field, title]) => ({ title, dataIndex: field, render: (value: unknown) => String(value || (field === 'fb' ? '待反馈' : '—')) })),
      ]} /> : <div className="chart-empty">暂无批示记录。</div>}
    </>}
  </Modal>;
}
