/**
 * Shared Recharts + layout tokens for consistent, readable financial charts.
 */

/** Card shell used across dashboard chart panels */
export const chartPanelClass =
  'rounded-2xl bg-[#0b1120] border border-slate-800/70 p-5 shadow-xl shadow-black/25 ring-1 ring-white/[0.04]'

export const chartMargins = { top: 16, right: 20, left: 6, bottom: 8 }
export const chartMarginsTight = { top: 8, right: 12, left: 2, bottom: 4 }
export const chartMarginsWithLegend = { top: 16, right: 20, left: 6, bottom: 48 }

export const gridStroke = '#334155'
export const gridStrokeSubtle = '#1e293b'
export const axisTick = { fill: '#94a3b8', fontSize: 11 }
export const axisTickSm = { fill: '#94a3b8', fontSize: 10 }

export const tooltipCursor = { stroke: '#64748b', strokeWidth: 1, strokeDasharray: '4 4' as const }

export const tooltipStyle = {
  contentStyle: {
    background: '#0c1222',
    border: '1px solid #334155',
    borderRadius: 10,
    boxShadow: '0 10px 15px -3px rgb(0 0 0 / 0.45), 0 4px 6px -2px rgb(0 0 0 / 0.25)',
  },
  labelStyle: { color: '#e2e8f0', fontSize: 12, fontWeight: 600, marginBottom: 4 },
  itemStyle: { fontSize: 12, color: '#cbd5e1', paddingTop: 2 },
}

/** Short date for axis crowding (e.g. "Jan 4") */
export function formatAxisDate(iso: string | undefined): string {
  if (!iso) return ''
  const day = String(iso).includes('T') ? String(iso).slice(0, 10) : String(iso).slice(0, 10)
  const d = new Date(`${day}T12:00:00`)
  if (Number.isNaN(d.getTime())) return String(iso)
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

/** Longer label for tooltips (e.g. "Mon, Jan 4, 2026") */
export function formatTooltipDate(iso: string | undefined): string {
  if (!iso) return '—'
  const day = String(iso).includes('T') ? String(iso).slice(0, 10) : String(iso).slice(0, 10)
  const d = new Date(`${day}T12:00:00`)
  if (Number.isNaN(d.getTime())) return String(iso)
  return d.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric', year: 'numeric' })
}
