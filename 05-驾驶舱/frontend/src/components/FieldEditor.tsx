import { useEffect, useRef, useState } from 'react';
import { AutoComplete, DatePicker, Input, Select, Space } from 'antd';
import dayjs from 'dayjs';
import customParseFormat from 'dayjs/plugin/customParseFormat';
import type { BusinessRow, FieldRule, UiSnapshot } from '../api/types';
import { stageOf } from '../domain/itOverview';
import { coerceValue, fieldOptions, fieldRule, multipleFields, splitValues, valueError } from '../domain/fields';
import { IssueDepartmentSelect } from './IssueDepartmentSelect';

dayjs.extend(customParseFormat);

export function FieldEditor({ snapshot, dataset, field, title, rowKey, row, value, error, onChange, id, singleLine }: {
  snapshot: UiSnapshot; dataset: string; field: string; title: string; rowKey: string; id?: string; singleLine?: boolean;
  row: BusinessRow; value: unknown; error?: string; onChange: (value: unknown) => void;
}) {
  const rule = fieldRule(snapshot.context.fieldRules, dataset, field);
  const label = `${title} ${rowKey}`;
  const status = error ? 'error' as const : undefined;
  if (dataset === 'issues' && field === 'respDept') return <IssueDepartmentSelect id={id} label={label}
    directory={snapshot.context.issueDepartments} value={value} error={error}
    onChange={(selected) => onChange(selected.join('、'))} />;
  const options = fieldOptions(snapshot, dataset, field, row);
  const multiple = multipleFields.has(`${dataset}.${field}`) || rule.multi;
  if (multiple) return <Select id={id} aria-label={label} status={status} mode="multiple" className="field-control"
    value={splitValues(value)} options={options?.map((option) => ({ value: option, label: option }))}
    onChange={(selected: string[]) => onChange([...new Set(selected)].join('、'))} showSearch
    optionFilterProp="label" maxTagCount="responsive" />;
  if (dataset === 'achieve' && ['goal', 'group'].includes(field)) return <AutoComplete id={id} aria-label={label}
    status={status} className="field-control" value={String(value ?? '')}
    options={options?.map((option) => ({ value: option }))} onChange={onChange} />;
  if (options !== undefined) return <Select id={id} aria-label={label} status={status} className="field-control"
    value={value === '' || value === null || value === undefined ? undefined : String(value)} allowClear showSearch
    options={options.map((option) => ({ value: option,
      label: dataset === 'it_projects' && field === 'currentStage' && !(rule.values ?? []).includes(option)
        ? `${stageOf(option)}（历史原文：${option}）` : option }))} optionFilterProp="label"
    onChange={(selected) => onChange(selected ?? '')} />;
  if (['date', 'month'].includes(rule.kind)) {
    const format = rule.kind === 'month' ? 'YYYY-MM' : 'YYYY-MM-DD';
    return <Space.Compact className="field-control date-field">
      <BufferedField id={id} label={label} rule={rule} value={value} error={error} onChange={onChange} />
      <DatePicker aria-label={`选择${label}`} status={status} className="calendar-trigger" inputReadOnly allowClear={false}
        value={value && !valueError(rule, value) ? dayjs(String(value), format, true) : null} format={format}
        picker={rule.kind === 'month' ? 'month' : 'date'} placeholder="" onChange={(_date, text) => onChange(text)} />
    </Space.Compact>;
  }
  return <BufferedField id={id} label={label} rule={rule} value={value} error={error} onChange={onChange} singleLine={singleLine} />;
}

function BufferedField({ label, rule, value, error, onChange, id, singleLine }: {
  label: string; rule: FieldRule; id?: string; singleLine?: boolean; value: unknown; error?: string; onChange: (value: unknown) => void;
}) {
  const display = (item: unknown) => Array.isArray(item) ? item.join('、') : String(item ?? '');
  const [raw, setRaw] = useState(() => display(value));
  const emitted = useRef(JSON.stringify(value));
  const serialized = JSON.stringify(value);
  useEffect(() => {
    if (serialized !== emitted.current) {
      emitted.current = serialized;
      setRaw(display(value));
    }
  }, [serialized, value]);
  function change(text: string) {
    setRaw(text);
    const next = coerceValue(rule, text);
    emitted.current = JSON.stringify(next);
    onChange(next);
  }
  const props = {
    id, 'aria-label': label, title: raw, status: error ? 'error' as const : undefined, value: raw,
    onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => change(event.target.value),
    onBlur: () => setRaw(display(coerceValue(rule, raw))),
  };
  if (!singleLine && (rule.kind === 'list' || (rule.kind === 'text' && (rule.max ?? 0) >= 1000)))
    return <Input.TextArea {...props} rows={rule.kind === 'list' ? 2 : 1} className="grid-long-input" />;
  return <Input {...props} inputMode={['num', 'int'].includes(rule.kind) ? 'decimal' : undefined} />;
}
