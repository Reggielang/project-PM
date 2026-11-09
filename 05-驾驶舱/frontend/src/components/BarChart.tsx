import { chartAction, chartNumber, chartPalette } from './SvgCharts';

export interface BarItem { label: string; value: number | null; color?: string; title?: string; onClick?: () => void }
export function BarChart({ items, label, labelWidth = 150, rowHeight = 23, decimals, suffix = '' }: {
  items: BarItem[]; label: string; labelWidth?: number; rowHeight?: number; decimals?: number; suffix?: string;
}) {
  if (!items.length) return <div className="chart-empty">无数据</div>;
  const width = 620, height = items.length * rowHeight + 12, maximum = Math.max(...items.map((item) => item.value ?? 0)) || 1;
  return <svg className="board-svg" width="100%" height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label={label} data-chart="horizontal">
    {items.map((item, index) => {
      const y = 6 + index * rowHeight, value = item.value ?? 0, bar = Math.max((width - labelWidth - 74) * value / maximum, value > 0 ? 2 : 0);
      return <g key={index} {...chartAction(item.onClick)} aria-label={`${item.label}：${chartNumber(item.value)}`}>
        <title>{item.title ?? `${item.label}：${chartNumber(item.value)}${item.onClick ? '（点击查看明细）' : ''}`}</title>
        <text x={labelWidth - 7} y={y + rowHeight / 2 + 3.5} textAnchor="end" fill="#39485a" fontSize={11}>{item.label}</text>
        <rect x={labelWidth} y={y + 4} width={bar} height={rowHeight - 10} rx={3} fill={item.color ?? chartPalette[index % 4]} />
        <text x={labelWidth + bar + 6} y={y + rowHeight / 2 + 3.5} fontSize={10.5} fill="#55677a">{chartNumber(item.value, decimals)}{suffix}</text>
      </g>;
    })}
  </svg>;
}
