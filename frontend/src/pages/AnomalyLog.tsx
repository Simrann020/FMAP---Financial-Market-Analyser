import { useMemo, useState } from 'react'
import {
  ScatterChart, Scatter, XAxis, YAxis, ZAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, ReferenceLine, BarChart, Bar, Label,
} from 'recharts'
import { motion } from 'framer-motion'
import { AlertTriangle, TrendingDown, TrendingUp } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../api'
import Spinner from '../components/Spinner'
import { axisTick, tooltipStyle, gridStrokeSubtle, chartPanelClass } from '../lib/chartTheme'

const DAYS_OPTIONS = [7, 14, 30, 60]

function scoreColor(score: number) {
  if (score > 0.5) return '#f87171'
  if (score > 0.2) return '#fbbf24'
  return '#34d399'
}

/* ─── Scatter tooltip ──────────────────────────────────────────── */
function AnomalyTip({ active, payload }: any) {
  if (!active || !payload?.length) return null
  const d = payload[0]?.payload
  if (!d) return null
  const up = d.daily_return >= 0
  return (
    <div className="rounded-xl border border-slate-700 p-3 text-xs shadow-2xl" style={{ background: '#0c1222', minWidth: 180 }}>
      <div className="flex items-center justify-between mb-2">
        <span className="font-bold text-white text-sm">{d.ticker}</span>
        <span className="text-slate-500 font-mono">{d.dateStr}</span>
      </div>
      <div className="space-y-1">
        <div className="flex justify-between gap-6">
          <span className="text-slate-500">Anomaly score</span>
          <span className="font-mono font-bold" style={{ color: scoreColor(d.score) }}>{d.score.toFixed(4)}</span>
        </div>
        <div className="flex justify-between gap-6">
          <span className="text-slate-500">Daily return</span>
          <span className={`font-mono font-semibold ${up ? 'text-emerald-400' : 'text-red-400'}`}>
            {up ? '+' : ''}{(d.daily_return * 100).toFixed(2)}%
          </span>
        </div>
        <div className="flex justify-between gap-6">
          <span className="text-slate-500">Close</span>
          <span className="text-slate-300 font-mono">${d.close.toFixed(2)}</span>
        </div>
        <div className="flex justify-between gap-6">
          <span className="text-slate-500">Rolling vol</span>
          <span className="text-amber-400 font-mono">{(d.rolling_vol_20 * 100).toFixed(2)}%</span>
        </div>
      </div>
    </div>
  )
}

/* ─── Summary KPI ──────────────────────────────────────────────── */
function KPI({ label, value, color }: { label: string; value: string | number; color?: string }) {
  return (
    <div className={chartPanelClass}>
      <div className="text-[10px] text-slate-500 uppercase tracking-wider mb-1.5">{label}</div>
      <div className={`text-2xl font-black ${color ?? 'text-white'}`}>{value}</div>
    </div>
  )
}

export default function AnomalyLog() {
  const { data: tickers } = useApi(api.tickers)
  const [days, setDays]     = useState(14)
  const [ticker, setTicker] = useState('')

  const { data: result, loading, error } = useApi(
    () => api.anomalies(days, ticker || undefined),
    [days, ticker],
  )

  /* Build scatter data */
  const scatterPoints = useMemo(() => {
    if (!result?.anomalies) return []
    return result.anomalies.map(a => ({
      ...a,
      dateStr: String(a.trade_date).slice(0, 10),
      ts: new Date(String(a.trade_date).slice(0, 10)).getTime(),
      score: a.anomaly_score,
      size: Math.max(30, Math.min(200, Math.abs(a.daily_return) * 400)),
    }))
  }, [result])

  // Unique dates for the x-axis ticks
  const dateTicks = useMemo(() => {
    const dates = [...new Set(scatterPoints.map(p => p.ts))].sort()
    // pick at most 8 ticks
    if (dates.length <= 8) return dates
    const step = Math.floor(dates.length / 7)
    return dates.filter((_, i) => i % step === 0)
  }, [scatterPoints])

  const highSeverity = scatterPoints.filter(p => p.score > 0.5).length
  const positiveAnomalies = scatterPoints.filter(p => p.daily_return >= 0).length

  const dailyFrequency = useMemo(() => {
    const m: Record<string, number> = {}
    scatterPoints.forEach(p => {
      m[p.dateStr] = (m[p.dateStr] ?? 0) + 1
    })
    return Object.entries(m)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, count]) => ({
        date,
        count,
        ts: new Date(`${date}T12:00:00`).getTime(),
      }))
  }, [scatterPoints])

  return (
    <div className="space-y-6">
      {/* Header + filters */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">Anomaly Log</h1>
          <p className="text-xs text-slate-500 mt-0.5">Isolation Forest · flagged market anomalies</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <label className="block text-[10px] text-slate-500 uppercase tracking-wider mb-1">Ticker</label>
            <select value={ticker} onChange={e => setTicker(e.target.value)}
              className="text-sm w-36 rounded-xl">
              <option value="">All tickers</option>
              {(tickers ?? []).map(t => <option key={t.ticker} value={t.ticker}>{t.ticker}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-[10px] text-slate-500 uppercase tracking-wider mb-1">Period</label>
            <div className="flex gap-1">
              {DAYS_OPTIONS.map(d => (
                <button key={d} onClick={() => setDays(d)}
                  className={`px-3 py-2 rounded-xl text-xs font-medium border transition-colors ${
                    days === d
                      ? 'bg-red-500/15 border-red-500/30 text-red-400'
                      : 'border-slate-700 text-slate-500 hover:text-slate-300'
                  }`}>
                  {d}d
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* KPI row */}
      {result && (
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          className="grid grid-cols-2 md:grid-cols-4 gap-4"
        >
          <KPI label="Total Anomalies"
            value={result.count}
            color={result.count > 0 ? 'text-red-400' : 'text-emerald-400'} />
          <KPI label="High Severity (>0.5)"
            value={highSeverity}
            color={highSeverity > 0 ? 'text-orange-400' : 'text-emerald-400'} />
          <KPI label="Positive Returns"
            value={positiveAnomalies}
            color="text-emerald-400" />
          <KPI label="Window"
            value={`${result.days} days`}
            color="text-sky-400" />
        </motion.div>
      )}

      {loading && (
        <div className="flex items-center justify-center h-64"><Spinner size={32} /></div>
      )}
      {error && !loading && (
        <div className="rounded-2xl bg-red-500/10 border border-red-500/20 p-6 text-red-400 text-sm">{error}</div>
      )}

      {!loading && result && (
        <>
          {/* ── Scatter timeline chart ── */}
          {scatterPoints.length > 0 ? (
            <>
            {dailyFrequency.length > 0 && (
              <motion.div
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                className={chartPanelClass}
              >
                <h2 className="text-sm font-semibold text-slate-200 mb-0.5">Anomalies per day</h2>
                <p className="text-[11px] text-slate-500 mb-4">Clustering helps spot regime shifts</p>
                <ResponsiveContainer width="100%" height={140} debounce={50}>
                  <BarChart data={dailyFrequency} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
                    <defs>
                      <linearGradient id="anomDayGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="#f87171" stopOpacity={0.85} />
                        <stop offset="100%" stopColor="#f87171" stopOpacity={0.25} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={axisTick}
                      tickLine={false}
                      axisLine={{ stroke: '#334155' }}
                      tickFormatter={d => new Date(`${String(d)}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
                      minTickGap={24}
                    />
                    <YAxis tick={axisTick} tickLine={false} axisLine={false} width={28} allowDecimals={false} />
                    <Tooltip
                      {...tooltipStyle}
                      formatter={(c: number) => [c, 'Events']}
                      labelFormatter={d => String(d)}
                    />
                    <Bar dataKey="count" fill="url(#anomDayGrad)" radius={[4, 4, 0, 0]} maxBarSize={48} />
                  </BarChart>
                </ResponsiveContainer>
              </motion.div>
            )}
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              className={chartPanelClass}
            >
              <h2 className="text-sm font-semibold text-slate-200 mb-0.5">Anomaly Timeline</h2>
              <p className="text-[11px] text-slate-500 mb-4">
                Each dot = one anomalous event · size = |return| · red = negative · green = positive
              </p>
              <ResponsiveContainer width="100%" height={280} debounce={50}>
                <ScatterChart margin={{ top: 12, right: 24, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} />
                  <XAxis
                    type="number"
                    dataKey="ts"
                    domain={['dataMin', 'dataMax']}
                    ticks={dateTicks}
                    tick={axisTick}
                    tickLine={false}
                    axisLine={{ stroke: '#334155' }}
                    tickFormatter={ts => new Date(ts).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
                    name="Date"
                  >
                    <Label value="Date" position="bottom" offset={0} fill="#64748b" fontSize={11} />
                  </XAxis>
                  <YAxis
                    type="number"
                    dataKey="score"
                    domain={[0, 1]}
                    tick={axisTick}
                    tickLine={false}
                    axisLine={false}
                    width={44}
                    tickFormatter={v => v.toFixed(2)}
                    name="Anomaly Score"
                  >
                    <Label value="Score" angle={-90} position="insideLeft" fill="#64748b" fontSize={11} />
                  </YAxis>
                  <ZAxis type="number" dataKey="size" range={[30, 220]} />
                  <Tooltip content={<AnomalyTip />} />
                  <ReferenceLine y={0.5} stroke="#f87171" strokeDasharray="4 4" strokeOpacity={0.5} />

                  {/* Negative anomalies */}
                  <Scatter
                    name="Negative return"
                    data={scatterPoints.filter(p => p.daily_return < 0)}
                    fill="#f87171"
                    fillOpacity={0.75}
                    stroke="#f87171"
                    strokeWidth={1}
                    strokeOpacity={0.3}
                  />
                  {/* Positive anomalies */}
                  <Scatter
                    name="Positive return"
                    data={scatterPoints.filter(p => p.daily_return >= 0)}
                    fill="#34d399"
                    fillOpacity={0.75}
                    stroke="#34d399"
                    strokeWidth={1}
                    strokeOpacity={0.3}
                  />
                </ScatterChart>
              </ResponsiveContainer>
              {/* Legend */}
              <div className="flex items-center gap-6 mt-3 pt-3 border-t border-slate-800/60">
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <div className="w-3 h-3 rounded-full bg-red-400" />
                  <TrendingDown size={12} className="text-red-400" /> Negative return
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <div className="w-3 h-3 rounded-full bg-emerald-400" />
                  <TrendingUp size={12} className="text-emerald-400" /> Positive return
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <AlertTriangle size={11} className="text-red-400/60" />
                  Dashed line = severity threshold 0.5
                </div>
              </div>
            </motion.div>
            </>
          ) : (
            <div className="rounded-2xl bg-[#0b1120] border border-slate-800/70 p-12 text-center">
              <div className="w-12 h-12 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center mx-auto mb-3">
                <AlertTriangle size={20} className="text-emerald-400" />
              </div>
              <div className="text-slate-300 font-semibold mb-1">No anomalies detected</div>
              <div className="text-slate-600 text-sm">Clean window — no flagged events in this period</div>
            </div>
          )}

          {/* ── Table ── */}
          {result.anomalies.length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.1 }}
              className="rounded-2xl bg-[#0b1120] border border-slate-800/70 overflow-hidden"
            >
              <div className="px-5 py-4 border-b border-slate-800/60">
                <h2 className="text-sm font-semibold text-slate-200">Event Log</h2>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-[10px] text-slate-500 uppercase tracking-widest border-b border-slate-800/60">
                      <th className="text-left px-5 py-3">Ticker</th>
                      <th className="text-left px-5 py-3">Date</th>
                      <th className="text-right px-5 py-3">Close</th>
                      <th className="text-right px-5 py-3">Return</th>
                      <th className="text-right px-5 py-3">Vol Δ</th>
                      <th className="text-right px-5 py-3">Roll Vol</th>
                      <th className="text-right px-5 py-3">Score</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.anomalies.map((a, i) => {
                      const sc = scoreColor(a.anomaly_score)
                      const up = a.daily_return >= 0
                      return (
                        <motion.tr
                          key={`${a.ticker}-${a.trade_date}-${i}`}
                          initial={{ opacity: 0, x: -8 }}
                          animate={{ opacity: 1, x: 0 }}
                          transition={{ delay: i * 0.03 }}
                          className="border-b border-slate-800/40 hover:bg-slate-800/20 transition-colors"
                        >
                          <td className="px-5 py-3">
                            <span className="font-mono font-bold text-sky-400">{a.ticker}</span>
                          </td>
                          <td className="px-5 py-3 text-slate-400 font-mono text-xs">
                            {String(a.trade_date).slice(0, 10)}
                          </td>
                          <td className="px-5 py-3 text-right text-slate-200 font-mono">
                            ${a.close.toFixed(2)}
                          </td>
                          <td className={`px-5 py-3 text-right font-mono font-semibold ${up ? 'text-emerald-400' : 'text-red-400'}`}>
                            <span className="flex items-center justify-end gap-1">
                              {up ? <TrendingUp size={11}/> : <TrendingDown size={11}/>}
                              {up ? '+' : ''}{(a.daily_return * 100).toFixed(2)}%
                            </span>
                          </td>
                          <td className="px-5 py-3 text-right text-slate-300 font-mono text-xs">
                            {a.volume_change_pct != null ? `${a.volume_change_pct.toFixed(1)}%` : '—'}
                          </td>
                          <td className="px-5 py-3 text-right text-amber-400 font-mono text-xs">
                            {(a.rolling_vol_20 * 100).toFixed(2)}%
                          </td>
                          <td className="px-5 py-3 text-right">
                            <span className="font-mono font-black text-sm" style={{ color: sc }}>
                              {a.anomaly_score.toFixed(3)}
                            </span>
                          </td>
                        </motion.tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              <div className="px-5 py-3 border-t border-slate-800/60 text-[11px] text-slate-600">
                {result.anomalies.length} events · sorted by score desc
              </div>
            </motion.div>
          )}
        </>
      )}
    </div>
  )
}
