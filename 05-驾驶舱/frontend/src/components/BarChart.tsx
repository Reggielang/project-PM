import { Empty } from 'antd';
import { useEffect, useRef, useState } from 'react';

export interface BarItem { label: string; value: number | null; color?: string; title?: string; onClick?: () => void }
export function BarChart({ items, label }: { items: BarItem[]; label: string }) {
  const wrapper = useRef<HTMLDivElement>(null), [width, setWidth] = useState(640);
  useEffect(() => {
    if (!wrapper.current) return;
    const observer = new ResizeObserver(([entry]) => { if (entry.contentRect.width > 0) setWidth(entry.contentRect.width); });
    observer.observe(wrapper.current);
    return () => observer.disconnect();
  }, [items.length]);
  if (!items.length) return <Empty description="暂无数据" />;
  const maximum = Math.max(1, ...items.map((item) => Number.isFinite(item.value) ? Math.max(0, item.value ?? 0) : 0));
  const labelWidth = Math.min(160, width * .32), barWidth = Math.max(20, width - labelWidth - 70);
  return <div className="svg-chart" ref={wrapper}><svg viewBox={`0 0 ${width} ${items.length * 34 + 12}`} role="img" aria-label={label}>
    {items.map((item, index) => <g key={`${item.label}-${index}`} transform={`translate(0,${index * 34 + 4})`}
      role={item.onClick ? 'button' : undefined} tabIndex={item.onClick ? 0 : undefined}
      aria-label={`${item.label}：${item.value ?? '未填'}`} onClick={item.onClick}
      onKeyDown={(event) => { if (item.onClick && ['Enter', ' '].includes(event.key)) { event.preventDefault(); item.onClick(); } }}>
      <title>{item.title ?? `${item.label}：${item.value ?? '未填'}`}</title>
      <text x={labelWidth - 12} y={20} textAnchor="end" fill="#41526b" fontSize={13}>{item.label.length > Math.floor((labelWidth - 14) / 13) ? item.label.slice(0, Math.floor((labelWidth - 14) / 13)) + '…' : item.label}</text>
      <rect x={labelWidth} y={4} width={barWidth} height={22} rx={3} fill="#f1f4f8" />
      <rect x={labelWidth} y={4} width={Math.max(0, (item.value ?? 0) / maximum * barWidth)} height={22} rx={3} fill={item.color ?? '#1677ff'} />
      <text x={labelWidth + barWidth + 10} y={20} fontSize={13} fill="#172033">{item.value === null ? '—' : Number.isInteger(item.value) ? item.value : item.value.toFixed(1)}</text>
    </g>)}
  </svg></div>;
}
