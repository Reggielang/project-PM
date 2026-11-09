import { Button, Flex, Select, Typography } from 'antd';
import type { UiSnapshot } from '../api/types';
import { rowsOf, sortedOptions } from '../domain/fields';
import type { ProjectFilters as FilterState } from '../domain/projectViews';

export function ProjectFilters({ source, value, onChange, withGoals = false }: {
  source: UiSnapshot; value: FilterState; onChange: (next: FilterState) => void; withGoals?: boolean;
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
  return <Flex gap="small" wrap align="center">{definitions.map((definition) => <Flex key={definition.key} vertical gap={4}>
    <Typography.Text type="secondary">{definition.label}</Typography.Text>
    <Select aria-label={definition.label} mode="multiple" allowClear placeholder={`全部${definition.label}`} style={{ minWidth: 160, maxWidth: 300 }}
      value={value[definition.key] ?? []} options={definition.options.map((option) => ({ value: option, label: option }))}
      onChange={(selected) => onChange({ ...value, [definition.key]: selected })} />
  </Flex>)}<Button onClick={() => onChange({})}>清除筛选</Button></Flex>;
}
