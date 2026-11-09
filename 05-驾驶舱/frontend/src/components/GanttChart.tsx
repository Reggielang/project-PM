import { Empty } from 'antd';

interface GanttItem { key: string; label: string; start?: unknown; end?: unknown; fin?: unknown; color?: string; onClick?: () => void }
function timestamp(value: unknown) {
  if (!value) return null;
  const date = new Date(String(value).slice(0, 10) + 'T00:00:00Z');
  return Number.isFinite(date.getTime()) ? date.getTime() : null;
}
export function GanttChart({ rows, cutoff, granularity = 'month' }: { rows: GanttItem[]; cutoff: string; granularity?: 'month' | 'quarter' | 'year' }) {
  if (!rows.length) return <Empty description="暂无进度记录" />;
  const values = rows.flatMap((row) => [timestamp(row.start), timestamp(row.end), timestamp(row.fin)]).filter((value): value is number => value !== null);
  const [year, month] = cutoff.split('-').map(Number);
  const current = /^\d{4}-\d{2}$/.test(cutoff) ? Date.UTC(year, month, 0) : null;
  if (current !== null) values.push(current);
  const minDate = new Date(values.length ? Math.min(...values) : Date.now()), maxDate = new Date(values.length ? Math.max(...values) : Date.now());
  const start = Date.UTC(minDate.getUTCFullYear(), 0, 1), end = Date.UTC(maxDate.getUTCFullYear() + 1, 0, 1);
  const x = (value: number) => 210 + (value - start) / (end - start) * 680;
  const ticks = [];
  const step = granularity === 'year' ? 12 : granularity === 'quarter' ? 3 : 1;
  for (let month = 0; month <= (maxDate.getUTCFullYear() - minDate.getUTCFullYear() + 1) * 12; month += step) {
    const date = new Date(Date.UTC(minDate.getUTCFullYear(), month, 1));
    ticks.push({ position: x(date.getTime()), label: granularity === 'year' ? String(date.getUTCFullYear())
      : granularity === 'quarter' ? `${date.getUTCFullYear()}Q${Math.floor(date.getUTCMonth() / 3) + 1}`
      : `${String(date.getUTCFullYear()).slice(2)}-${String(date.getUTCMonth() + 1).padStart(2, '0')}` });
  }
  return <div className="gantt-scroll" tabIndex={0} aria-label="项目进度甘特，可横向滚动"><svg viewBox={`0 0 930 ${rows.length * 32 + 52}`} role="img" aria-label="进度时间轴">
    {ticks.map((tick, i) => <g key={i}><line x1={tick.position} x2={tick.position} y1={30} y2={rows.length * 32 + 40} stroke="#e6ebf2" />
      <text x={tick.position + 3} y={19} fontSize={10} fill="#65748b">{tick.label}</text></g>)}
    {current !== null && <g><line x1={x(current)} x2={x(current)} y1={27} y2={rows.length * 32 + 40} stroke="#d9534f" strokeDasharray="4 3" />
      <title>财务截止月 {cutoff}</title></g>}
    {rows.map((row, index) => {
      const plan = timestamp(row.end), begin = timestamp(row.start), fin = timestamp(row.fin), y = index * 32 + 47;
      return <g key={row.key} role={row.onClick ? 'button' : undefined} tabIndex={row.onClick ? 0 : undefined} onClick={row.onClick}
        onKeyDown={(event) => { if (row.onClick && ['Enter', ' '].includes(event.key)) { event.preventDefault(); row.onClick(); } }}>
        <title>{row.label}；计划开始 {String(row.start || '未填')}；计划完成 {String(row.end || '未填')}；实际完成 {String(row.fin || '未填')}</title>
        <text x={200} y={y + 3} textAnchor="end" fontSize={12} fill="#41526b">{row.label.length > 22 ? row.label.slice(0, 22) + '…' : row.label}</text>
        {plan !== null && <rect x={begin === null ? 210 : x(begin)} y={y - 8} width={Math.max(4, x(plan) - (begin === null ? 210 : x(begin)))} height={15} rx={3} fill={row.color ?? '#79b3ff'} />}
        {plan !== null && <circle cx={x(plan)} cy={y} r={4} fill="#1677ff" />}
        {fin !== null && <circle cx={x(fin)} cy={y} r={5} fill="#2e9e6b" />}
        {plan === null && <text x={218} y={y + 3} fontSize={12} fill="#8994a6">计划未填</text>}
      </g>;
    })}
  </svg></div>;
}
