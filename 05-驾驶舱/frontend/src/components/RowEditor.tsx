import { useRef, useState } from 'react';
import { Alert, App, Button, Form, Input, Modal, Typography } from 'antd';
import { request } from '../api/client';
import type { BusinessRow, UiSnapshot } from '../api/types';
import { datasets, projectEditorColumns, staffDatasets } from '../domain/datasets';
import { fieldRule, valueError } from '../domain/fields';
import type { BoundRow } from '../domain/records';
import { FieldEditor } from './FieldEditor';
import { auditEntry, changesAudit, writeAudit } from '../domain/audit';

export function RowEditor({ dataset, snapshot, row: suppliedRow, refresh, onClose, defaults, lockedFields = [] }: {
  dataset: string; snapshot: UiSnapshot; row?: BoundRow; refresh: () => Promise<void>; onClose: () => void;
  defaults?: BusinessRow; lockedFields?: string[];
}) {
  const { message } = App.useApp();
  const [source] = useState(snapshot);
  const [row] = useState(suppliedRow);
  const [form] = Form.useForm();
  const values = Form.useWatch([], form) as BusinessRow | undefined;
  const busy = useRef(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [needsReload, setNeedsReload] = useState(false);
  const creating = !row;
  const definition = datasets[dataset] ?? staffDatasets[dataset];
  const lockedDept = creating && dataset === 'projects' && source.context.bootstrap.scope === 'dept';
  const initial = row?.value ?? { ...(dataset === 'it_projects' ? { projectStatus: '正常' } : {}),
    ...defaults, ...(lockedDept ? { dept: source.context.bootstrap.dept } : {}) };
  const current = { ...initial, ...values };
  const creatable = source.context.createFields[dataset] ?? [];
  const writable = source.context.writableDatasets.includes(dataset);
  const fields = creating ? definition.columns.filter((column) => creatable.includes(column.field) && column.field !== 'id')
    : dataset === 'projects' ? projectEditorColumns : definition.columns;
  function readonly(field: string) {
    if (lockedFields.includes(field)) return true;
    if (lockedDept && field === 'dept') return true;
    if (creating) return false;
    return !source.context.editableFields[dataset]?.includes(field)
      || (dataset === 'projects' && ['yrS', 'totS'].includes(field) && Object.hasOwn(source.context.spendSources, String(initial.code)));
  }
  async function submit() {
    if (busy.current || !writable) return;
    busy.current = true; setSaving(true); setError('');
    let acknowledged = false;
    try {
      if (needsReload) { await refresh(); onClose(); return; }
      await form.validateFields();
      const entered = form.getFieldsValue(true) as BusinessRow;
      const payload = Object.fromEntries(fields.filter((column) => !readonly(column.field) || creating)
        .map((column) => [column.field, typeof entered[column.field] === 'string'
          ? (entered[column.field] as string).trim() : entered[column.field]]));
      if (dataset === 'goals' && (creating ? creatable.includes('ontime') : !readonly('ontime'))
        && ['fin', 'planLast'].some((field) => Object.hasOwn(payload, field) && payload[field] !== initial[field])) {
        const dates = { ...initial, ...payload }, finished = String(dates.fin || ''), planned = String(dates.planLast || '');
        payload.ontime = finished ? planned ? finished <= planned ? '按期' : '逾期' : '无计划日期' : '';
      }
      let entries;
      const page = window.location.hash.slice(2).split('/')[0] || 'data';
      if (creating) {
        const result = await request<{ code?: string; rowKey?: string }>(dataset === 'projects' ? '/api/projects' : '/api/rows', {
          method: 'POST', body: dataset === 'projects' ? { payload } : { dataset, payload },
        });
        entries = [auditEntry(source.context.bootstrap, page, dataset === 'projects' ? '新增项目' : '底单新增行',
          `${definition.title} · ${result.code ?? result.rowKey ?? payload.code ?? ''}`)];
      }
      else {
        if (row.rowKey === null || row.version === null) throw new Error('行身份不完整，不能保存。');
        const patch = Object.fromEntries(Object.entries(payload).filter(([field, value]) =>
          JSON.stringify(value) !== JSON.stringify(initial[field])));
        if (!Object.keys(patch).length) { onClose(); return; }
        const changes = [{ dataset, rowKey: row.rowKey, version: row.version, patch }];
        await request('/api/edits', { method: 'POST', body: { changes } });
        entries = changesAudit(source.context.bootstrap, page, changes, { [dataset]: { [row.rowKey]: initial } });
      }
      acknowledged = true;
      const warning = await writeAudit(entries);
      if (warning) void message.warning(warning);
      await refresh(); onClose();
    } catch (failure) {
      if (failure instanceof Error) setError(acknowledged
        ? `数据已保存，但刷新失败，请重新读取：${failure.message}` : failure.message);
      setNeedsReload(acknowledged);
    } finally { busy.current = false; setSaving(false); }
  }
  return <Modal open width={800} title={`${creating ? '新增' : '编辑'}${definition.title}`}
    onCancel={onClose} closable={!saving} mask={{ closable: !saving }} keyboard={!saving}
    footer={<><Button disabled={saving} onClick={onClose}>取消</Button>
      <Button type="primary" loading={saving} disabled={!writable} onClick={() => void submit()}>{needsReload ? '重新读取' : '保存'}</Button></>}>
    {error && <Alert type="error" showIcon title={error} />}
    {dataset === 'staff_efficiency_projects' && <Alert type="info" title="项目总人数独立维护，不由两个人员分列相加覆盖；阶段系数和难度系数仅作参考，统计仍按阶段归类。" />}
    <Form form={form} layout="vertical" initialValues={initial} onFinish={() => void submit()}>
      <div className="row-editor-fields">
        {fields.map((column) => readonly(column.field) ? <Form.Item key={column.field} label={column.title}>
          <Typography.Text>{Array.isArray(initial[column.field]) ? (initial[column.field] as string[]).join('、')
            : String(initial[column.field] ?? '—')}</Typography.Text>
          {dataset === 'projects' && ['yrS', 'totS'].includes(column.field) && Object.hasOwn(source.context.spendSources, String(initial.code))
            && <div><Typography.Text type="secondary">由财务基数或月度投入计算，不可手填。</Typography.Text></div>}
          </Form.Item>
          : <Form.Item key={column.field} label={column.title} name={column.field}
            rules={[{ required: (source.context.requiredFields[dataset] ?? []).includes(column.field),
              message: `请填写${column.title}` }, { validator: (_rule, value) => {
              if (!creating && JSON.stringify(value) === JSON.stringify(initial[column.field])) return Promise.resolve();
              const message = valueError(fieldRule(source.context.fieldRules, dataset, column.field), value);
              return message ? Promise.reject(new Error(message)) : Promise.resolve();
            } }]}>
            {creating && dataset === 'projects' && column.field === 'code' ? <Input aria-label="项目代码 新增" />
              : <FormField snapshot={source} dataset={dataset} field={column.field} title={column.title}
                rowKey={row?.rowKey ?? '新增'} row={current} />}
          </Form.Item>)}
      </div>
    </Form>
  </Modal>;
}

function FormField({ value, onChange, ...props }: {
  snapshot: UiSnapshot; dataset: string; field: string; title: string; rowKey: string;
  row: BusinessRow; id?: string; value?: unknown; onChange?: (value: unknown) => void;
}) {
  const { errors } = Form.Item.useStatus();
  return <FieldEditor {...props} value={value} onChange={(next) => onChange?.(next)}
    error={typeof errors[0] === 'string' ? errors[0] : undefined} />;
}
