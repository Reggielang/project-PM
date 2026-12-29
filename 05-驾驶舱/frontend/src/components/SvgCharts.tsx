import type { KeyboardEvent, ReactNode } from 'react';
import type { BarItem } from './BarChart';

export const chartPalette = ['#2e75b6', '#4f91c9', '#7bb0dc', '#a5cbe9', '#1f5c99', '#6ba3d6', '#93bfe3', '#c2ddf2'];
export const chartNumber = (value: number | null, decimals?: number) => value === null ? '—' : value.toLocaleString('zh-CN', {
  minimumFractionDigits: decimals ?? 0, maximumFractionDigits: decimals ?? 1,
});
export function chartAction(onClick?: () => void) {
  return { onClick, role: onClick ? 'button' as const : undefined, tabIndex: onClick ? 0 : undefined,
    onKeyDown: (event: KeyboardEvent) => { if (onClick && ['Enter', ' '].includes(event.key)) { event.preventDefault(); onClick(); } } };
}
function ChartText({ x, y, children, size = 10.5, color = '#6b7c8f', anchor = 'middle', weight }: {
  x: number; y: number; children: ReactNode; size?: number; color?: string; anchor?: 'start' | 'middle' | 'end'; weight?: number;
}) { return <text x={x} y={y} fontSize={size} fill={color} textAnchor={anchor} fontWeight={weight}>{children}</text>; }

export function ColumnChart({ items, label, height = 210, decimals = 0 }: { items: BarItem[]; label: string; height?: number; decimals?: number }) {
  if (!items.length) return <div className="chart-empty">无数据</div>;
  const w = 640, pl = 38, pr = 12, pt = 16, pb = 44, iw = w - pl - pr, ih = height - pt - pb;
  const max = (Math.max(...items.map((item) => item.value ?? 0)) || 1) * 1.15;
  const bw = iw / items.length, bar = Math.min(bw * .58, 46);
  return <svg className="board-svg" width="100%" height={height} viewBox={`0 0 ${w} ${height}`} role="img" aria-label={label} data-chart="column">
    {[0, 1, 2, 3, 4].map((i) => <g key={i}><line x1={pl} x2={w - pr} y1={pt + ih - ih * i / 4} y2={pt + ih - ih * i / 4} stroke="#eef4fa" />
      <ChartText x={pl - 6} y={pt + ih - ih * i / 4 + 3.5} size={10} anchor="end">{chartNumber(max * i / 4, 0)}</ChartText></g>)}
    {items.map((item, i) => {
      const v = item.value ?? 0, bh = Math.max(v / max * ih, v > 0 ? 2 : 0), x = pl + bw * i + (bw - bar) / 2, y = pt + ih - bh;
      return <g key={i} {...chartAction(item.onClick)} aria-label={`${item.label.replace(/\n/g, ' ')}：${chartNumber(v)}`}>
        <title>{item.title ?? `${item.label.replace(/\n/g, ' ')}：${chartNumber(v)}${item.onClick ? '（点击查看明细）' : ''}`}</title>
        <rect x={x} y={y} width={bar} height={bh} rx={3} fill={item.color ?? chartPalette[i % chartPalette.length]} />
        <ChartText x={x + bar / 2} y={y - 4} color="#2e75b6" weight={600}>{chartNumber(v, decimals)}</ChartText>
        {item.label.split('\n').map((line, k) => <ChartText key={k} x={x + bar / 2} y={pt + ih + 15 + k * 12} color="#55677a">{line}</ChartText>)}
      </g>;
    })}
  </svg>;
}

export function DonutChart({ items, label, size = 190, center, sub = '合计' }: { items: BarItem[]; label: string; size?: number; center?: string; sub?: string }) {
  const total = items.reduce((acc, item) => acc + (item.value ?? 0), 0), r = size / 2 - 6, ir = r * .6, c = size / 2;
  if (!total) return <div className="chart-empty">无数据</div>;
  let angle = -Math.PI / 2;
  return <div className="donut-chart"><svg className="board-svg" width="100%" height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={label} data-chart="donut">
    {items.map((item, i) => {
      const value = item.value ?? 0;
      if (!value) return null;
      const a = angle, arc = value / total * Math.PI * 2, e = a + arc, large = arc > Math.PI ? 1 : 0;
      angle = e;
      const path = `M ${c + r * Math.cos(a)} ${c + r * Math.sin(a)} A ${r} ${r} 0 ${large} 1 ${c + r * Math.cos(e)} ${c + r * Math.sin(e)} L ${c + ir * Math.cos(e)} ${c + ir * Math.sin(e)} A ${ir} ${ir} 0 ${large} 0 ${c + ir * Math.cos(a)} ${c + ir * Math.sin(a)} Z`;
      return <g key={i} {...chartAction(item.onClick)} aria-label={`${item.label}：${chartNumber(value)}`}>
        <title>{`${item.label}：${chartNumber(value)} (${(value / total * 100).toFixed(1)}%)${item.onClick ? ' 点击查看' : ''}`}</title>
        {value === total ? <circle cx={c} cy={c} r={(r + ir) / 2} fill="none" strokeWidth={r - ir} stroke={item.color ?? chartPalette[i % chartPalette.length]} />
          : <path d={path} fill={item.color ?? chartPalette[i % chartPalette.length]} />}
      </g>;
    })}
    <ChartText x={c} y={c - 2} size={21} color="#1f5c99" weight={700}>{center ?? chartNumber(total)}</ChartText>
    <ChartText x={c} y={c + 14}>{sub}</ChartText>
  </svg><div className="chart-legend">{items.map((item, i) => <span key={i} {...chartAction(item.onClick)}>
    <i style={{ background: item.color ?? chartPalette[i % chartPalette.length] }} />{item.label} {chartNumber(item.value)}</span>)}</div></div>;
}

export function GaugeChart({ value, label }: { value: number | null; label: string }) {
  const v = Math.max(0, Math.min(100, value ?? 0)), c = v >= 90 ? '#d9534f' : v >= 70 ? '#e8a33d' : '#2e9e6b';
  const angle = Math.PI * (1 - v / 100), x = 100 + 74 * Math.cos(angle), y = 96 - 74 * Math.sin(angle);
  return <svg className="board-svg" width="100%" height={124} viewBox="0 0 200 124" role="img" aria-label="年度预算使用率仪表" data-chart="gauge">
    <path d="M26 96 A74 74 0 0 1 174 96" fill="none" stroke="#e8eff7" strokeWidth={13} strokeLinecap="round" />
    {v > 0 && <path d={`M26 96 A74 74 0 0 1 ${x} ${y}`} fill="none" stroke={c} strokeWidth={13} strokeLinecap="round" />}
    <ChartText x={100} y={84} size={22} color={c} weight={700}>{value===null ? '—' : v.toFixed(1)+'%'}</ChartText>
    <ChartText x={100} y={116} size={11}>{label}</ChartText>
  </svg>;
}

export function BubbleChart({ points, label, height = 300 }: { points: { x: number; y: number; label: string; tag?: string; color?: string; onClick?: () => void }[]; label: string; height?: number }) {
  const w = 640, pl = 46, pb = 40, pt = 14, pr = 14, iw = w - pl - pr, ih = height - pt - pb;
  return <svg className="board-svg" width="100%" height={height} viewBox={`0 0 ${w} ${height}`} role="img" aria-label={label} data-chart="bubble">
    {[0, 1, 2, 3, 4].map((i) => <g key={i}>
      <line x1={pl} x2={w - pr} y1={pt + ih * i / 4} y2={pt + ih * i / 4} stroke="#eef4fa" />
      <line x1={pl + iw * i / 4} x2={pl + iw * i / 4} y1={pt} y2={pt + ih} stroke="#eef4fa" />
      <ChartText x={pl - 7} y={pt + ih - ih * i / 4 + 3.5} size={10} anchor="end">{i * 25}</ChartText>
      <ChartText x={pl + iw * i / 4} y={pt + ih + 15} size={10}>{i * 25}</ChartText>
    </g>)}
    <ChartText x={pl + iw / 2} y={height - 6} size={11} color="#55677a">发生概率 %</ChartText>
    <text x={13} y={pt + ih / 2} fontSize={11} fill="#55677a" textAnchor="middle" transform={`rotate(-90 13 ${pt + ih / 2})`}>影响程度</text>
    {points.map((point, i) => {
      const x = pl + Math.max(0, Math.min(100, point.x)) / 100 * iw, y = pt + ih - Math.max(0, Math.min(100, point.y)) / 100 * ih;
      return <g key={i} {...chartAction(point.onClick)} aria-label={point.label}><title>{point.label}</title>
        <circle cx={x} cy={y} r={9} fill={point.color ?? '#2e75b6'} fillOpacity={.62} stroke={point.color ?? '#2e75b6'} />
        {point.tag && <ChartText x={x} y={y - 13} size={9.5} color="#39485a">{point.tag}</ChartText>}
      </g>;
    })}
  </svg>;
}
