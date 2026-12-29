import { chartAction } from './SvgCharts';

interface GanttItem { key: string; label: string; start?: unknown; end?: unknown; fin?: unknown; color?: string; status?: string; ontime?: unknown; overdue?: boolean; onClick?: () => void }
export function GanttChart({ rows, year=2026, granularity = 'month' }: { year?: number; rows: GanttItem[]; cutoff: string; granularity?: 'month' | 'quarter' | 'year' }) {
  if (!rows.length) return <div className="chart-empty">无符合筛选条件的目标</div>;
  const labels = granularity === 'year' ? [year+'年'] : granularity === 'quarter' ? ['Q1', 'Q2', 'Q3', 'Q4'] : Array.from({ length: 12 }, (_, i) => `${i + 1}月`);
  const cols = labels.length, lw = 200, cw = granularity === 'month' ? 62 : granularity === 'quarter' ? 168 : 660, rh = 25;
  const width = lw + cw * cols + 14, height = rows.length * rh + 8;
  const position = (value: unknown) => {
    if (!value) return null;
    const date = new Date(String(value)), y = date.getFullYear();
    if (y !== year) return y < year ? 0 : cols;
    return (date.getMonth() + (date.getDate() - 1) / new Date(year, date.getMonth() + 1, 0).getDate()) / 12 * cols;
  };
  return <><div className="gantt-scroll" tabIndex={0} aria-label="项目进度甘特，可横向滚动">
    <svg className="gantt-header" width="100%" height={26} viewBox={`0 0 ${width} 26`} style={{ minWidth: width }} aria-label="进度时间轴表头" role="img">
      <rect width={width} height={26} fill="#eaf3fb" />
      {labels.map((label, i) => <g key={label}><line x1={lw + i * cw} x2={lw + i * cw} y1={0} y2={26} stroke="#cddff0" />
        <text x={lw + (i + .5) * cw} y={17} textAnchor="middle" fontSize={11} fill="#1f5c99" fontWeight={600}>{label}</text></g>)}
      <text x={lw - 8} y={17} textAnchor="end" fontSize={11} fill="#1f5c99" fontWeight={600}>项目 / 年度目标</text><line x1={0} x2={width} y1={25.5} y2={25.5} stroke="#c3d8ee" />
    </svg>
    <svg className="board-svg" width="100%" height={height} viewBox={`0 0 ${width} ${height}`} style={{ minWidth: width }} role="img" aria-label="进度时间轴" data-chart="gantt">
      {Array.from({ length: cols + 1 }, (_, i) => <line key={i} x1={lw + i * cw} x2={lw + i * cw} y1={0} y2={height} stroke="#e3ecf5" />)}
      {rows.map((row, i) => {
        const plan = position(row.end), actual = position(row.fin), y = 4 + i * rh;
        const color = row.color ?? (row.fin ? row.ontime === '逾期' ? '#e8a33d' : '#2e9e6b' : row.overdue ? '#d9534f' : '#4f91c9');
        const end = plan === null ? 0 : lw + plan * cw, start = Math.max(lw + (actual === null ? plan ?? 0 : Math.min(actual, plan ?? 0)) * cw - 44, lw);
        return <g key={row.key} {...chartAction(row.onClick)} aria-label={row.label}>
          {i % 2 === 1 && <rect x={0} y={y} width={width} height={rh} fill="#fafcfe" />}
          <rect x={0} y={y} width={width} height={rh} fill="transparent"><title>{row.label}{row.status ? ` · ${row.status}` : ''}（点击查看项目详情）</title></rect>
          <text x={lw - 8} y={y + rh / 2 + 4} textAnchor="end" fontSize={11} fill="#39485a">{row.label.length > 24 ? row.label.slice(0, 23) + '…' : row.label}</text>
          {plan !== null && <><rect x={start} y={y + 6} width={Math.max(end - start, 5)} height={rh - 12} rx={3} fill={color} fillOpacity={.85} />
            <line x1={end} x2={end} y1={y + 3} y2={y + rh - 3} stroke="#1f5c99" strokeWidth={1.6} /></>}
          {actual !== null && <circle cx={lw + actual * cw} cy={y + rh / 2} r={4.2} fill="#fff" stroke={row.ontime === '逾期' ? '#e8a33d' : '#2e9e6b'} strokeWidth={2} />}
        </g>;
      })}
    </svg>
  </div><div className="chart-legend">{[['按期','#2e9e6b'],['滞后完成','#e8a33d'],['已逾期','#d9534f'],['进行中','#4f91c9'],['已取消','#9bb0c4']].map(([name,color]) => <span key={name}><i style={{ background: color }} />{name}</span>)}
    <span>│ 竖线=计划完成日，圆点=实际完成日 │ 点任意行看项目详情</span></div></>;
}
