import type { BusinessRow } from '../api/types';

const colors: Record<string, string> = { 已完成: '#2e9e6b', 进行中: '#2e75b6', 计划中: '#7bb0dc', 待启动: '#9bb0c4', 未启动: '#c3cfda', 未完成: '#e8a33d', 暂停: '#d9534f' };
function month(value: unknown) { const date = new Date(String(value)); return date.getFullYear() * 12 + date.getMonth(); }
export function NodeTimeline({ rows, cutoff }: { rows: BusinessRow[]; cutoff: string }) {
  const dates = rows.flatMap((row) => [row.st, row.en].filter(Boolean).map(month));
  if (!dates.length) return <div className="chart-empty">该项目的关键节点均无可解析的计划日期</div>;
  const lo = Math.min(...dates) - 1, hi = Math.max(...dates) + 1, span = hi - lo + 1;
  const lw = 210, cw = span > 30 ? 17 : span > 18 ? 24 : 34, rh = 24, width = lw + span * cw + 16, height = 46 + rows.length * rh + 10;
  const months = Array.from({ length: span }, (_, i) => lo + i), years = [...new Set(months.map((value) => Math.floor(value / 12)))];
  const current = month(cutoff + '-01'), currentX = lw + (current - lo + 1) * cw;
  return <><div className="node-timeline"><svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`} style={{ minWidth: width }} role="img" aria-label="项目总进度时间轴" data-chart="timeline">
    <rect x={lw} width={span * cw} height={44} fill="#eaf3fb" />
    {months.map((value, i) => <g key={value}><line x1={lw + i * cw} x2={lw + i * cw} y1={value % 12 === 0 || i === 0 ? 0 : 22} y2={height} stroke={value % 12 === 0 || i === 0 ? '#c3d8ee' : '#f0f5fa'} />
      {(cw >= 24 || value % 3 === 0) && <text x={lw + (i + .5) * cw} y={38} textAnchor="middle" fontSize={9} fill="#6b7c8f">{value % 12 + 1}</text>}</g>)}
    {years.map((year) => <text key={year} x={lw + (months.findIndex((value) => Math.floor(value / 12) === year) + months.filter((value) => Math.floor(value / 12) === year).length / 2) * cw}
      y={15} textAnchor="middle" fontSize={11} fill="#1f5c99" fontWeight={700}>{year} 年</text>)}
    <text x={lw - 8} y={28} textAnchor="end" fontSize={11} fill="#1f5c99" fontWeight={700}>关键节点</text><line x1={0} x2={width} y1={44} y2={44} stroke="#c3d8ee" />
    {current >= lo && current <= hi && <g><line x1={currentX} x2={currentX} y1={44} y2={height} stroke="#d9534f" strokeWidth={1.4} strokeDasharray="3,3" />
      <text x={currentX} y={54} textAnchor="middle" fontSize={9} fill="#d9534f">截止 {cutoff}</text></g>}
    {rows.map((row, i) => {
      const y = 48 + i * rh, name = String(row.node ?? ''), color = colors[String(row.status)] ?? '#9bb0c4';
      const tip = `${name}\n计划：${row.st || '—'} → ${row.en || '—'}\n状态：${row.status || '未标注'}${row.statusRaw ? `（${row.statusRaw}）` : ''}${row.bud != null ? `\n节点预算：${row.bud} 万元` : ''}${row.spend != null ? `\n累计支出：${row.spend} 万元` : ''}${row.raw ? `\n起止时间：${row.raw}` : ''}`;
      const endX = lw + (month(row.en) - lo + .5) * cw, centerY = y + rh / 2;
      return <g key={i}>{i % 2 === 1 && <rect x={0} y={y} width={width} height={rh} fill="#fafcfe" />}
        <text x={lw - 8} y={y + rh / 2 + 4} textAnchor="end" fontSize={10.5} fill="#39485a">{name.length > 15 ? name.slice(0, 14) + '…' : name}</text>
        {row.st && row.en ? <rect x={lw + (month(row.st) - lo) * cw} y={y + 6} width={Math.max((month(row.en) - month(row.st) + 1) * cw, 6)} height={rh - 12} rx={3} fill={color} fillOpacity={.85}><title>{tip}</title></rect>
          : row.en ? <polygon points={`${endX},${centerY - 6} ${endX + 6},${centerY} ${endX},${centerY + 6} ${endX - 6},${centerY}`} fill={color}><title>{tip}</title></polygon>
          : row.st ? <rect x={lw + (month(row.st) - lo) * cw} y={y + 6} width={Math.max(cw, 8)} height={rh - 12} rx={3} fill={color} fillOpacity={.55}><title>{tip}</title></rect>
          : <text x={lw + 6} y={y + rh / 2 + 4} fontSize={9.5} fill="#9bb0c4">（无计划日期）{String(row.raw || '').slice(0, 30)}</text>}
      </g>;
    })}
  </svg></div><div className="chart-legend">{Object.entries(colors).map(([name, color]) => <span key={name}><i style={{ background: color }} />{name}</span>)}<span>│ 条=有起止的节点，菱形=只标了完成日的节点，红虚线=当前截止月</span></div></>;
}
