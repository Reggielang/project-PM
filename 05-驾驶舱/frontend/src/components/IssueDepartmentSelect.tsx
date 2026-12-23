import { TreeSelect } from 'antd';
import type { IssueDepartments } from '../api/types';
import { issueDepartments } from '../domain/fields';

interface DepartmentNode {
  title: string;
  value: string;
  disableCheckbox: boolean;
  selectable: boolean;
  children: DepartmentNode[];
}

const trees = new WeakMap<string[][], DepartmentNode[]>();

function departmentTree(paths: string[][]) {
  const cached = trees.get(paths);
  if (cached) return cached;
  const roots: DepartmentNode[] = [];
  const nodes = new Map<string, DepartmentNode>();
  for (const parts of paths) {
    let children = roots;
    let value = '';
    for (const title of parts) {
      value = value ? value + '-' + title : title;
      let node = nodes.get(value);
      if (!node) {
        node = { title, value, disableCheckbox: true, selectable: false, children: [] };
        nodes.set(value, node);
        children.push(node);
      }
      children = node.children;
    }
    // 筛选时祖先只用于定位，不可由子部门反推出父部门也承担了问题。
    const leaf = nodes.get(value)!;
    leaf.disableCheckbox = false;
    leaf.selectable = true;
  }
  trees.set(paths, roots);
  return roots;
}

export function IssueDepartmentSelect({ directory, label, id, value, error, onChange, filterPaths }: {
  directory?: IssueDepartments; label: string; id?: string; value: unknown; error?: string;
  onChange: (selected: string[]) => void; filterPaths?: string[][];
}) {
  const paths = filterPaths ?? directory?.paths ?? [];
  const tree = departmentTree(paths);
  const selected = issueDepartments(value, directory);
  const empty = directory?.paths.length ? '没有匹配的部门' : '暂无钉钉部门，请联系门户管理员同步通讯录';
  return <TreeSelect id={id} aria-label={label} className={filterPaths ? undefined : 'field-control'}
    style={filterPaths ? { minWidth: 108, maxWidth: 220 } : undefined} popupMatchSelectWidth={380}
    treeData={tree} treeCheckable treeCheckStrictly treeDefaultExpandedKeys={tree.map((node) => node.value)}
    showSearch treeNodeFilterProp="value" treeNodeLabelProp="value" allowClear
    placeholder={filterPaths ? '全部部门' : '选择责任部门'} notFoundContent={empty}
    status={error ? 'error' : undefined} maxTagCount={filterPaths ? 1 : 'responsive'}
    value={selected.map((name) => ({ value: name, label: name }))}
    onChange={(items: { value: string }[]) => onChange(items.map((item) => item.value))} />;
}
