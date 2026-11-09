import type { BusinessRow } from '../../api/types';
import type { KmModule } from './types';

export function normalizeChain(value: unknown, length: number): string[] {
  return Array.from({ length }, (_, i) => {
    const item = Array.isArray(value) ? value[i] : null;
    return typeof item === 'string' ? item.trim() : item && typeof item === 'object' ? String(item.date || item.d || '').trim() : '';
  });
}
export function validDate(value: string, month = false): boolean {
  if (!value) return true;
  if (month) return /^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(value);
  if (!/^[1-9]\d{3}-\d{2}-\d{2}$/.test(value)) return false;
  const [year, mon, day] = value.split('-').map(Number), date = new Date(year, mon - 1, day);
  return date.getFullYear() === year && date.getMonth() === mon - 1 && date.getDate() === day;
}
export function rowValues(module: KmModule, entered: BusinessRow, original?: BusinessRow) {
  const values: BusinessRow = {};
  for (const field of module.fields) {
    if (field.kind === 'attach' || field.key === module.chainGateField) continue;
    if (field.kind === 'chain') {
      const chain = normalizeChain(entered[field.key], module.chain.length);
      if (chain.some((date) => !validDate(date))) throw new Error(`${field.label}含无效完成日期，请使用YYYY-MM-DD。`);
      values[field.key] = chain;
    } else {
      const text = String(entered[field.key] ?? '').trim();
      if (field.required && !text) throw new Error(`请填写${field.label}。`);
      if (text.length > 4000) throw new Error(`${field.label}不能超过4000字。`);
      if (field.kind === 'num' && text && !Number.isFinite(Number(text))) throw new Error(`${field.label}必须是有限数字。`);
      if ((field.kind === 'date' || field.kind === 'month') && !validDate(text, field.kind === 'month')) throw new Error(`${field.label}不是有效${field.kind === 'date' ? '日期' : '月份'}。`);
      if (field.kind === 'enum' && text && !field.options.includes(text)
        && (!original || String(original[field.key] ?? '').trim() !== text)) throw new Error(`${field.label}请选择标准选项。`);
      values[field.key] = text;
    }
  }
  if (original) for (const key of Object.keys(values)) {
    const field = module.fields.find((item) => item.key === key)!;
    const before = field.kind === 'chain' ? normalizeChain(original[key], module.chain.length) : String(original[key] ?? '').trim();
    if (JSON.stringify(values[key]) === JSON.stringify(before)) delete values[key];
  }
  return values;
}
