import { Button, Select } from 'antd';
import type { UiSnapshot } from '../api/types';
import { rowsOf, sortedOptions } from '../domain/fields';
import type { ProjectFilters as FilterState } from '../domain/projectViews';

export function ProjectFilters({ source, value, onChange, withGoals = false, count }: {
  source: UiSnapshot; value: FilterState; onChange: (next: FilterState) => void; withGoals?: boolean; count?: number;
}) {
  const types = source.data.meta.subtypes as Record<string, string[]> | undefined;
  const definitions: { key: keyof FilterState; label: string; options: string[] }[] = [
    { key: 'dept', label: '科室', options: sortedOptions(rowsOf(source, 'depts').map((row) => row.dept), true) },
    { key: 'big', label: '项目大类', options: ['制剂', '原料药'] },
    { key: 'sub', label: '项目子类', options: types ? [...(types.制剂 ?? []), ...(types.原料药 ?? [])] : sortedOptions(rowsOf(source, 'projects').map((row) => row.sub)) },
    ...(withGoals ? [{ key: 'goal' as const, label: '年度目标', options: sortedOptions(rowsOf(source, 'achieve').map((row) => row.goal)) }] : []),
    { key: 'category', label: '排序类别', options: ['（待）已申报', '在研'] },
    { key: 'market', label: '申报市场', options: ['中国', '欧洲', '美国'] },
  ];
  const placeholders: Record<string,string> = { dept:'全部科室',big:'全部大类',sub:'全部子类',goal:'全部目标',category:'全部类别',market:'全部市场' };
  return <div className="filter-bar">{definitions.map((definition) => <label className="filter-field" key={definition.key}>
    <span>{definition.label}</span><Select aria-label={definition.label} mode="multiple" allowClear placeholder={placeholders[definition.key]} style={{ minWidth: 98, maxWidth: 240 }}
      maxTagCount={1} value={value[definition.key] ?? []} options={definition.options.map((option) => ({ value: option, label: option }))}
      onChange={(selected) => onChange({ ...value, [definition.key]: selected })} />
  </label>)}<span className="filter-summary">{count !== undefined && <>{withGoals ? '当前筛选出' : '筛选出'} <b>{count}</b> {withGoals ? '项年度目标' : '个项目'}</>}
    {Object.values(value).some((values) => values.length) && <Button type="link" onClick={() => onChange({})}>清除筛选</Button>}</span></div>;
}
