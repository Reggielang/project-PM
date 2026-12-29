import { useRef, useState } from 'react';
import { Alert, App, Button, Form, Input, Modal, Select, Typography } from 'antd';
import { request } from '../api/client';
import type { BusinessRow, UiSnapshot } from '../api/types';
import { datasets, projectEditorColumns, staffDatasets } from '../domain/datasets';
import { fieldOptions, fieldRule, goalCompletionError, issueDepartmentEdit, issueDepartments, valueError } from '../domain/fields';
import type { BoundRow } from '../domain/records';
import { FieldEditor } from './FieldEditor';
import { DeleteRow } from './DeleteRow';
import { auditEntry, changesAudit, writeAudit } from '../domain/audit';

export function RowEditor({ dataset, snapshot, row: suppliedRow, refresh, onClose, defaults, lockedFields = [], business = false }: {
  dataset: string; snapshot: UiSnapshot; row?: BoundRow; refresh: () => Promise<void>; onClose: () => void;
  defaults?: BusinessRow; lockedFields?: string[]; business?: boolean;
}) {
  const { message } = App.useApp();
  const [source] = useState(snapshot);
  const [row] = useState(suppliedRow);
  const [form] = Form.useForm();
  const values = Form.useWatch([], form) as BusinessRow | undefined;
  const busy = useRef(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [needsReload, setNeedsReload] = useState(false), [deleting, setDeleting] = useState(false);
  const creating = !row;
  const definition = datasets[dataset] ?? staffDatasets[dataset];
  const lockedDept = creating && dataset === 'projects' && source.context.bootstrap.scope === 'dept';
  const initial = row?.value ?? { ...(dataset === 'it_projects' ? { projectStatus: '正常' } : {}),
    ...defaults, ...(lockedDept ? { dept: source.context.bootstrap.dept } : {}) };
  const current = { ...initial, ...values };
  const creatable = source.context.createFields[dataset] ?? [];
  const writable = source.context.writableDatasets.includes(dataset);
  const businessFields: Record<string, string[]> = {
    goals: ['planLast', 'fin', 'status'], issues: ['prog', 'status', 'targetYm', 'prio', 'inPerf', 'detail'],
    risks: ['type', 'code', 'owner', 'level', 'prob', 'impact', 'status', 'desc'],
    deviation: ['delay', 'cause', 'actDept', 'actOwner', 'actDue', 'actDueRaw', 'actPct', 'reason', 'rdAct', 'njAct', 'promote', 'actProg'],
    depts: ['dept', 'director', 'n', 'inEff'], people: ['no', 'name', 'dept', 'pos', 'inEff'],
  };
  const allFields = creating ? definition.columns.filter((column) => creatable.includes(column.field) && column.field !== 'id')
    : dataset === 'projects' ? projectEditorColumns : business && ['depts','people'].includes(dataset) ? [...definition.columns.map((column) => column.field === 'n' ? {...column,title:'总人数（人效比分母）'} : column),{field:'inEff',title:'是否计入人效分母'}] : definition.columns;
  const fields = business && !creating && dataset === 'projects' ? allFields.filter((column) => column.field !== 'code') : business && !creating && businessFields[dataset] ? businessFields[dataset].flatMap((field) => allFields.filter((column) => column.field === field)) : allFields;
  function fieldClass(field: string) {
    if (dataset.startsWith('staff_efficiency_') && ['sourceStage','remark','capacityNote'].includes(field)) return 'field-full';
    if (business && !creating) {
      if (dataset === 'projects' && ['name','tech','qa','pharm'].includes(field) || dataset === 'risks' && field === 'desc') return 'field-double';
      if (dataset === 'goals' && field === 'status' || dataset === 'issues' && ['inPerf','detail'].includes(field) || dataset === 'deviation' && ['reason','rdAct','njAct','promote','actProg'].includes(field)) return 'field-full';
    }
    return undefined;
  }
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
      if (creating || ['status', 'fin'].some((field) => entered[field] !== initial[field])) {
        const completionError = goalCompletionError(dataset, { ...initial, ...entered });
        if (completionError) throw new Error(completionError);
      }
      const payload = Object.fromEntries(fields.filter((column) => !readonly(column.field) || creating)
        .map((column) => [column.field, typeof entered[column.field] === 'string'
          ? (entered[column.field] as string).trim() : entered[column.field]]));
      if (dataset === 'issues' && Object.hasOwn(payload, 'respDept')) {
        if (!creating) payload.respDept = issueDepartmentEdit(initial.respDept, entered.respDept, source.context.issueDepartments);
        else if (payload.respDept) payload.respDept = issueDepartments(payload.respDept, source.context.issueDepartments).join('、');
      }
      if (dataset === 'goals' && (creating ? creatable.includes('ontime') : !readonly('ontime'))
        && ['fin', 'planLast'].some((field) => Object.hasOwn(payload, field) && payload[field] !== initial[field])) {
        const dates = { ...initial, ...payload }, finished = String(dates.fin || ''), planned = String(dates.planLast || '');
        payload.ontime = finished ? planned ? finished <= planned ? '按期' : '逾期' : '无计划日期' : '';
      }
      let entries;
      const page = window.location.hash.slice(2).split('/')[0] || 'data';
      if (creating) {
        const result = await request<{ code?: string; rowKey?: string }>(dataset === 'projects' ? '/api/projects' : '/api/rows', {
          method: 'POST', body: dataset === 'projects' ? { payload, year: source.context.annual?.year } : { dataset, payload, year: source.context.annual?.year },
        });
        entries = [auditEntry(source.context.bootstrap, page, dataset === 'projects' ? '新增项目' : '底单新增行',
          `${definition.title} · ${result.code ?? result.rowKey ?? payload.code ?? ''}`)];
      }
      else {
        if (row.rowKey === null || row.version === null) throw new Error('行身份不完整，不能保存。');
        const patch = Object.fromEntries(Object.entries(payload).filter(([field, value]) =>
          JSON.stringify(value) !== JSON.stringify(initial[field])));
        if (!Object.keys(patch).length) { onClose(); return; }
        const changes = [{ dataset, rowKey: row.rowKey, version: row.version, patch, financeVersion: row.value.financeVersion }];
        await request('/api/edits', { method: 'POST', body: { changes, year: source.context.annual?.year } });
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
  const businessTitles: Record<string, string> = { goals: '编辑年度目标进度', issues: '编辑问题反馈进度', risks: '编辑风险评估', projects: `编辑项目信息 · ${initial.code}`, depts: `编辑科室编制 · ${initial.dept}`, people: `编辑人员 · ${initial.name}`, deviation: `编辑纠偏措施 · ${initial.code}`, staff_efficiency_depts: `编辑人效比 · ${initial.dept}`, staff_efficiency_projects: `编辑人效比 · ${initial.sourceCode || initial.dept}` };
  return <><Modal open centered className={`row-editor ${dataset.startsWith('staff_efficiency_') ? 'staff-row-editor' : business && !creating && ['goals', 'issues', 'deviation'].includes(dataset) ? 'business-row-editor' : ''}`} width={creating || dataset.startsWith('staff_efficiency_') || ['projects','risks','issues','deviation'].includes(dataset) ? 1240 : 1000} title={business && creating && defaults?.code ? `新增${({nodes:'关键节点',goals:'年度目标',issues:'问题',deviation:'纠偏措施'} as Record<string,string>)[dataset] ?? definition.title} · ${defaults.code}` : business && !creating ? businessTitles[dataset] ?? `编辑${definition.title}` : `${creating ? '新增 · ' : '编辑'}${definition.title}`}
    onCancel={onClose} closable={!saving} mask={{ closable: !saving }} keyboard={!saving}
    footer={<>{dataset.startsWith('staff_efficiency_') && <Button disabled={saving} onClick={onClose}>取消</Button>}<Button type="primary" loading={saving} disabled={!writable} onClick={() => void submit()}>{needsReload ? '重新读取' : creating ? '新增' : '保存'}</Button>{business && creating && defaults?.code && <Button disabled={saving} onClick={onClose}>← 返回项目详情</Button>}{business && !creating && ['issues','risks'].includes(dataset) && source.context.deletableDatasets.includes(dataset) && <Button danger disabled={saving} onClick={() => setDeleting(true)}>{dataset === 'issues' ? '删除这条问题' : '删除这条风险'}</Button>}{!creating && !business && !dataset.startsWith('staff_efficiency_') && <Button disabled={saving} onClick={onClose}>取消</Button>}</>}>
    {error && <Alert type="error" showIcon title={error} />}
    {creating && dataset === 'projects' && <div className="drill-summary">新建的项目会立刻出现在所有人的看板上。<br /><small>代码一旦建好就不能改——它是这个项目在所有底单里的主键。</small></div>}
    {dataset.startsWith('staff_efficiency_') && <div className="km-chain-note">{String(initial.dept || '')}{initial.sourceCode ? ` · ${initial.sourceCode} · ${initial.projectName}` : ''}</div>}
    {business && !creating && ['projects','goals','issues','risks','deviation'].includes(dataset) && <div className="drill-summary">
      <b>{String(initial.code || '')}</b> {String(initial.name || '')}
      {dataset === 'goals' && <><br />年度目标：<b>{String(initial.goal || '')}</b></>}
      {dataset === 'issues' && <> · {String(initial.cat || '')} ｜ 责任人：{String(initial.resp || '')}</>}
      {dataset === 'risks' && <><br />填好 等级 / 发生概率 / 影响程度 后，风险矩阵与排序立即生效。</>}
      {dataset === 'projects' && <><br />带「待补」的是源数据里没有的字段，可直接填。完成度、绩效得分、预算使用率、团队人数为系统计算，不在此编辑。</>}
    </div>}
    {business && !creating && dataset === 'issues' && <div className="directive-text">{String(initial.desc || '')}</div>}
    <Form form={form} layout="vertical" initialValues={initial} onFinish={() => void submit()}>
      <div className="row-editor-fields">
        {fields.map((column) => readonly(column.field) ? <Form.Item key={column.field} className={fieldClass(column.field)} label={<>{column.title}{business && dataset === 'projects' && ['yrS','totS'].includes(column.field) && Object.hasOwn(source.context.spendSources, String(initial.code)) && <small className="project-finance-hint">（财务来源，只读）</small>}</>}>
          {column.field === 'inEff' ? <Select disabled aria-label={`是否计入人效分母 ${row?.rowKey}`} value={initial.inEff ? '是' : '否'} options={[{value:'是',label:'是'},{value:'否',label:'否'}]} /> : <Input readOnly aria-label={`${column.title} ${row?.rowKey ?? '新增'}`} value={Array.isArray(initial[column.field]) ? (initial[column.field] as string[]).join('、') : String(initial[column.field] ?? '')} style={{background:'#eef2f6',color:'#6b7c8f'}} />}
          {!business && dataset === 'projects' && ['yrS', 'totS'].includes(column.field) && Object.hasOwn(source.context.spendSources, String(initial.code))
            && <div><Typography.Text type="secondary">由财务基数或月度投入计算，不可手填。</Typography.Text></div>}
          </Form.Item>
          : <Form.Item key={column.field} className={fieldClass(column.field)} label={column.title} name={column.field}
            rules={[{ required: (source.context.requiredFields[dataset] ?? []).includes(column.field),
              message: `请填写${column.title}` }, { validator: (_rule, value) => {
              if (!creating && JSON.stringify(value) === JSON.stringify(initial[column.field])) return Promise.resolve();
              const message = valueError(fieldRule(source.context.fieldRules, dataset, column.field), value);
              return message ? Promise.reject(new Error(message)) : Promise.resolve();
            } }]}>
            {creating && dataset === 'projects' && column.field === 'code' ? <Input aria-label="项目代码 新增" />
              : <FormField snapshot={source} dataset={dataset} field={column.field} title={column.title}
                rowKey={row?.rowKey ?? '新增'} row={current} singleLineList={business && !creating && dataset === 'projects'} textRows={dataset.startsWith('staff_efficiency_') && ['sourceStage','remark','capacityNote'].includes(column.field) ? 3 : business && !creating ? dataset === 'issues' && column.field === 'detail' ? 4 : dataset === 'deviation' && ['reason','rdAct','njAct','promote','actProg'].includes(column.field) ? 3 : undefined : undefined} />}
          </Form.Item>)}
      </div>
    </Form>
    {dataset === 'staff_efficiency_projects' && <div className="table-hint">项目阶段是文字说明，统计仍按阶段归类。项目总人数独立维护，修改两个人员分列不会自动覆盖；阶段系数和难度系数仅作参考。</div>}
    {creating && <div className="km-chain-note">{dataset === 'projects' ? '先填这 6 项即可。预算、人员、规格等其余列，建好之后在这张网格里直接补。' : `这几列（${fields.filter((column) => !source.context.editableFields[dataset]?.includes(column.field)).map((column) => column.title).join('、') || '无'}）只有新增这一次能填，建好之后不可改。`}新增会立即写入数据库。</div>}
    {business && !creating && dataset === 'deviation' && <div className="km-chain-note">预计完成时间填得出日子就填上面那格；「已完成」「持续进行」这类写法填下面那格。保存即写入数据库，项目详情与滞后清单会一起刷新。</div>}
    {business && !creating && dataset === 'goals' && <div className="km-chain-note">点击保存后更新到服务器。选择「已完成」或「滞后完成」必须填写实际完成日期。「已取消」单独展示，不计入滞后、完成率和绩效。未完成目标自身或同项目未完成任务为「进行中」时保留进行中状态；计划完成日期早于今天（北京时间）则同时显示「已逾期」，与财务截止月无关；没有进行中依据且逾期时显示「滞后」。底单保留手填状态。</div>}
    {business && !creating && dataset === 'risks' && <div className="km-chain-note">综合风险值 = 发生概率 × 影响程度 ÷ 100，由系统计算。</div>}
    {business && !creating && dataset === 'projects' && <div className="km-chain-note">保存后自动重算：立项/年度预算使用率、团队与团队人数、完成度与绩效得分、年度预算归属。</div>}
  </Modal>{deleting && row && <DeleteRow dataset={dataset} snapshot={source} row={row} refresh={async () => { await refresh(); onClose(); }} onClose={() => setDeleting(false)} />}</>;
}

function FormField({ value, onChange, textRows, singleLineList, ...props }: {
  snapshot: UiSnapshot; dataset: string; field: string; title: string; rowKey: string;
  row: BusinessRow; textRows?: number; singleLineList?: boolean; id?: string; value?: unknown; onChange?: (value: unknown) => void;
}) {
  const { errors } = Form.Item.useStatus();
  const rule = fieldRule(props.snapshot.context.fieldRules, props.dataset, props.field);
  if (rule.kind === 'text' && fieldOptions(props.snapshot, props.dataset, props.field, props.row) === undefined) {
    const input = { id: props.id, 'aria-label': `${props.title} ${props.rowKey}`, value: String(value ?? ''), onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => onChange?.(event.target.value) };
    return textRows ? <Input.TextArea {...input} rows={textRows} /> : <Input {...input} />;
  }
  return <FieldEditor {...props} singleLine={singleLineList} value={value} onChange={(next) => onChange?.(next)}
    error={typeof errors[0] === 'string' ? errors[0] : undefined} />;
}
