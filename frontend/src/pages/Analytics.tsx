import { useMemo, useState } from 'react'
import {
  ScatterChart, Scatter, XAxis, YAxis, ZAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, AreaChart, Area, BarChart, Bar, ReferenceLine,
  Label,
} from 'recharts'
import { motion } from 'framer-motion'
import { useApi } from '../hooks/useApi'
import { api } from '../api'
import Spinner from '../components/Spinner'
import {
  axisTick, chartMargins,
  formatAxisDate, formatTooltipDate,
  gridStrokeSubtle, tooltipCursor, tooltipStyle, chartPanelClass,
} from '../lib/chartTheme'

/* ─── Heatmap color scale ──────────────────────────────────────── */
function corrColor(v: number): string {
  // -1 → red, 0 → neutral, +1 → green
  if (v >= 0.8)  return '#065f46'
  if (v >= 0.5)  return '#047857'
  if (v >= 0.2)  return '#059669'
  if (v >= 0.05) return '#1e293b'
  if (v >= -0.2) return '#1e293b'
  if (v >= -0.5) return '#7f1d1d'
  return '#991b1b'
}
function corrTextColor(v: number): string {
  return Math.abs(v) > 0.4 ? '#e2e8f0' : '#64748b'
}

/* ─── Sector → color map for scatter ──────────────────────────── */
const SECTOR_COLORS: Record<string, string> = {
  Technology:              '#38bdf8',
  Cryptocurrency:          '#fbbf24',
  Financials:              '#a78bfa',
  Healthcare:              '#34d399',
  Energy:                  '#fb923c',
  Industrials:             '#94a3b8',
  'Consumer Discretionary':'#f472b6',
  'Consumer Staples':      '#4ade80',
  'Communication Services':'#60a5fa',
}

function ChartCard({ title, sub, children, action }: {
  title: string; sub?: string; children: React.ReactNode; action?: React.ReactNode
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className={chartPanelClass}
    >
      <div className="flex items-start justify-between mb-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-200">{title}</h2>
          {sub && <p className="text-[11px] text-slate-500 mt-0.5">{sub}</p>}
        </div>
        {action}
      </div>
      {children}
    </motion.div>
  )
}

/* ─── Custom scatter tooltip ───────────────────────────────────── */
function ScatterTip({ active, payload }: any) {
  if (!active || !payload?.length) return null
  const d = payload[0]?.payload
  if (!d) return null
  return (
    <div className="rounded-xl border border-slate-700 p-3 text-xs shadow-2xl" style={{ background: '#0c1222' }}>
      <div className="font-bold text-white mb-1">{d.ticker}</div>
      <div className="text-slate-400">{d.sector}</div>
      <div className="mt-2 space-y-0.5">
        <div className="flex justify-between gap-6">
          <span className="text-slate-500">Volatility</span>
          <span className="text-amber-400 font-mono">{d.vol.toFixed(2)}%</span>
        </div>
        <div className="flex justify-between gap-6">
          <span className="text-slate-500">Avg Return</span>
          <span className={`font-mono ${d.ret >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
            {d.ret >= 0 ? '+' : ''}{d.ret.toFixed(3)}%
          </span>
        </div>
      </div>
    </div>
  )
}

export default function Analytics() {
  const [corrWindow, setCorrWindow] = useState(30)
  const [volWindow,  setVolWindow]  = useState(20)

  const { data: corr,    loading: cLoad } = useApi(() => api.correlation(corrWindow), [corrWindow])
  const { data: vol,     loading: vLoad } = useApi(() => api.volatility(volWindow), [volWindow])
  const { data: dist,    loading: dLoad } = useApi(api.distribution)
  const { data: tickers                 } = useApi(api.tickers)
  const { data: sectors                 } = useApi(api.sectorPerf)

  /* ── Volatility over time (average across tickers) ── */
  const volData = useMemo(() => {
    const byDate: Record<string, number[]> = {}
    vol?.forEach(v => {
      if (!byDate[v.date]) byDate[v.date] = []
      byDate[v.date].push(v.volatility)
    })
    return Object.entries(byDate)
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, vals]) => ({
        date,
        avg: vals.reduce((s, x) => s + x, 0) / vals.length,
      }))
  }, [vol])

  /* ── Return distribution histogram ── */
  const histData = useMemo(() => {
    const all = dist?.map(d => d.daily_return) ?? []
    if (!all.length) return []
    const min = Math.min(...all), max = Math.max(...all)
    const step = (max - min) / 40
    return Array.from({ length: 40 }, (_, i) => {
      const lo = min + i * step
      const hi = lo + step
      return { bucket: +((lo + hi) / 2 * 100).toFixed(2), count: all.filter(r => r >= lo && r < hi).length }
    })
  }, [dist])

  /* ── Risk / Return scatter ── */
  const scatterData = useMemo(() => {
    if (!vol || !dist || !tickers) return []
    const sectorMap: Record<string, string> = {}
    tickers.forEach(t => { sectorMap[t.ticker] = t.sector })

    // Latest vol per ticker
    const latestVol: Record<string, number> = {}
    const latestDate: Record<string, string> = {}
    vol.forEach(v => {
      if (!latestDate[v.ticker] || v.date > latestDate[v.ticker]) {
        latestVol[v.ticker] = v.volatility
        latestDate[v.ticker] = v.date
      }
    })

    // Avg return per ticker
    const sumRet: Record<string, { sum: number; n: number }> = {}
    dist.forEach(d => {
      if (!sumRet[d.ticker]) sumRet[d.ticker] = { sum: 0, n: 0 }
      sumRet[d.ticker].sum += d.daily_return
      sumRet[d.ticker].n++
    })

    return Object.entries(latestVol)
      .filter(([t]) => sumRet[t])
      .map(([t, v]) => ({
        ticker: t,
        sector: sectorMap[t] ?? 'Other',
        vol: +v.toFixed(2),
        ret: +(sumRet[t].sum / sumRet[t].n).toFixed(4),
        fill: SECTOR_COLORS[sectorMap[t]] ?? '#64748b',
      }))
  }, [vol, dist, tickers])

  // Group scatter by sector for separate <Scatter> components
  const sectorGroups = useMemo(() => {
    const g: Record<string, typeof scatterData> = {}
    scatterData.forEach(d => {
      if (!g[d.sector]) g[d.sector] = []
      g[d.sector].push(d)
    })
    return g
  }, [scatterData])

  const displayTickers = (corr?.tickers ?? []).slice(0, 16)

  const windowBtn = (opts: number[], val: number, set: (v: number) => void) => (
    <div className="flex gap-1">
      {opts.map(w => (
        <button key={w} onClick={() => set(w)}
          className={`px-2.5 py-1 rounded-lg text-xs font-medium transition-colors ${
            val === w
              ? 'bg-sky-500/20 text-sky-400 border border-sky-500/30'
              : 'text-slate-500 hover:text-slate-300 border border-transparent'
          }`}>
          {w}d
        </button>
      ))}
    </div>
  )

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-white">Analytics</h1>
        <p className="text-xs text-slate-500 mt-0.5">Correlation · volatility · return distribution · risk/return</p>
      </div>

      {/* ── TOP ROW: Correlation + Vol ── */}
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">

        {/* Correlation heatmap */}
        <div className="xl:col-span-3">
          <ChartCard
            title="Correlation Matrix"
            sub="Log-return pairwise correlation · green = positive · red = negative"
            action={windowBtn([10,20,30,60,90], corrWindow, setCorrWindow)}
          >
            {cLoad ? (
              <div className="flex items-center justify-center h-64"><Spinner size={28} /></div>
            ) : displayTickers.length > 0 ? (
              <div className="overflow-auto">
                <div style={{ minWidth: displayTickers.length * 38 + 96 }}>
                  {/* Column headers */}
                  <div className="flex mb-0.5">
                    <div style={{ width: 96 }} />
                    {displayTickers.map(t => (
                      <div key={t} style={{ width: 38 }}
                        className="text-[9px] text-slate-500 text-center truncate pb-1" title={t}>
                        {t.slice(0, 4)}
                      </div>
                    ))}
                  </div>
                  {/* Rows */}
                  {displayTickers.map((row, i) => (
                    <div key={row} className="flex items-center mb-0.5">
                      <div style={{ width: 96 }}
                        className="text-[10px] text-slate-400 pr-2 text-right truncate">{row}</div>
                      {displayTickers.map((col, j) => {
                        const v = corr?.matrix[i]?.[j] ?? 0
                        const isSelf = i === j
                        return (
                          <div key={col}
                            title={`${row} / ${col}: ${v.toFixed(3)}`}
                            style={{
                              width: 38,
                              height: 30,
                              background: isSelf ? '#1e3a5f' : corrColor(v),
                            }}
                            className="flex items-center justify-center text-[8px] font-semibold rounded-md mx-px border border-slate-900/60 shadow-sm transition-transform hover:scale-[1.06] hover:z-10 hover:ring-1 hover:ring-sky-400/40"
                          >
                            <span style={{ color: isSelf ? '#38bdf8' : corrTextColor(v) }}>
                              {isSelf ? '—' : v.toFixed(2)}
                            </span>
                          </div>
                        )
                      })}
                    </div>
                  ))}
                  {/* Legend */}
                  <div className="flex items-center gap-2 mt-3 pt-3 border-t border-slate-800/60">
                    <span className="text-[10px] text-slate-600">−1</span>
                    <div className="flex-1 h-2 rounded-full"
                      style={{ background: 'linear-gradient(90deg,#991b1b,#1e293b,#065f46)' }} />
                    <span className="text-[10px] text-slate-600">+1</span>
                  </div>
                </div>
              </div>
            ) : (
              <div className="text-slate-500 text-sm text-center py-10">No correlation data</div>
            )}
          </ChartCard>
        </div>

        {/* Volatility area chart */}
        <div className="xl:col-span-2">
          <ChartCard
            title="Average Volatility"
            sub="Annualised rolling volatility (avg across all tickers)"
            action={windowBtn([10,20,30], volWindow, setVolWindow)}
          >
            {vLoad ? (
              <div className="flex items-center justify-center h-64"><Spinner size={28} /></div>
            ) : (
              <ResponsiveContainer width="100%" height={264} debounce={50}>
                <AreaChart data={volData} margin={chartMargins}>
                  <defs>
                    <linearGradient id="volGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%"  stopColor="#f59e0b" stopOpacity={0.4} />
                      <stop offset="95%" stopColor="#f59e0b" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} vertical={false} />
                  <XAxis dataKey="date" tick={axisTick} tickLine={false}
                    axisLine={{ stroke: '#334155' }} tickFormatter={formatAxisDate}
                    minTickGap={24} interval="preserveStartEnd" />
                  <YAxis tick={axisTick} tickLine={false} axisLine={false} width={44}
                    tickFormatter={v => `${v.toFixed(1)}%`} />
                  <Tooltip
                    {...tooltipStyle}
                    formatter={(v: number) => [`${v.toFixed(2)}%`, 'Avg volatility']}
                    labelFormatter={l => formatTooltipDate(String(l))}
                    cursor={tooltipCursor}
                  />
                  <Area type="monotone" dataKey="avg" stroke="#f59e0b" fill="url(#volGrad)"
                    strokeWidth={2.5} dot={false} isAnimationActive={volData.length < 400} />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </ChartCard>
        </div>
      </div>

      {/* ── Risk / Return Scatter ── */}
      <ChartCard
        title="Risk / Return Map"
        sub="Each dot = one ticker · X = annualised volatility · Y = average daily return · coloured by sector"
      >
        {vLoad || dLoad ? (
          <div className="flex items-center justify-center h-80"><Spinner size={32} /></div>
        ) : scatterData.length === 0 ? (
          <div className="flex items-center justify-center h-80 text-slate-500 text-sm">No data</div>
        ) : (
          <div className="flex flex-col lg:flex-row gap-4">
            <ResponsiveContainer width="100%" height={340} debounce={50}>
              <ScatterChart margin={{ top: 16, right: 24, left: 0, bottom: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} />
                <XAxis type="number" dataKey="vol" name="Volatility" tick={axisTick}
                  tickLine={false} axisLine={{ stroke: '#334155' }}
                  tickFormatter={v => `${v.toFixed(0)}%`} domain={['auto','auto']}>
                  <Label value="Annualised Volatility (%)" position="insideBottom" offset={-12}
                    fill="#475569" fontSize={11} />
                </XAxis>
                <YAxis type="number" dataKey="ret" name="Avg Return" tick={axisTick}
                  tickLine={false} axisLine={false} width={52}
                  tickFormatter={v => `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`}>
                  <Label value="Avg Daily Return (%)" angle={-90} position="insideLeft"
                    offset={12} fill="#475569" fontSize={11} />
                </YAxis>
                <ZAxis range={[40, 40]} />
                <Tooltip content={<ScatterTip />} />
                <ReferenceLine y={0} stroke="#334155" strokeDasharray="4 4" />

                {Object.entries(sectorGroups).map(([sector, data]) => (
                  <Scatter
                    key={sector}
                    name={sector}
                    data={data}
                    fill={SECTOR_COLORS[sector] ?? '#64748b'}
                    fillOpacity={0.85}
                    stroke={SECTOR_COLORS[sector] ?? '#64748b'}
                    strokeOpacity={0.4}
                    strokeWidth={1}
                  />
                ))}
              </ScatterChart>
            </ResponsiveContainer>

            {/* Sector legend */}
            <div className="lg:w-44 shrink-0 flex flex-col justify-center gap-1.5">
              <div className="text-[10px] font-semibold text-slate-500 uppercase tracking-wider mb-1">Sectors</div>
              {Object.entries(SECTOR_COLORS).map(([sector, color]) => (
                <div key={sector} className="flex items-center gap-2">
                  <div className="w-2.5 h-2.5 rounded-full shrink-0" style={{ background: color }} />
                  <span className="text-[10px] text-slate-400 truncate">{sector}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </ChartCard>

      {/* ── Return Distribution ── */}
      <ChartCard
        title="Return Distribution"
        sub="Histogram of all daily returns across all 60 tickers"
      >
        {dLoad ? (
          <div className="flex items-center justify-center h-56"><Spinner size={28} /></div>
        ) : (
          <ResponsiveContainer width="100%" height={240} debounce={50}>
            <BarChart data={histData} margin={chartMargins}>
              <defs>
                <linearGradient id="histGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%"  stopColor="#a78bfa" stopOpacity={0.9} />
                  <stop offset="100%" stopColor="#a78bfa" stopOpacity={0.4} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} />
              <XAxis dataKey="bucket" tick={axisTick} tickFormatter={v => `${v}%`}
                interval={7} tickLine={false} axisLine={{ stroke: '#334155' }} />
              <YAxis tick={axisTick} tickLine={false} axisLine={false} width={36} />
              <Tooltip
                {...tooltipStyle}
                labelFormatter={v => `~${v}% daily return`}
                formatter={(c: number) => [c, 'Observations']}
                cursor={{ fill: 'rgba(167,139,250,0.1)' }}
              />
              <Bar dataKey="count" fill="url(#histGrad)" radius={[4, 4, 0, 0]} maxBarSize={36} />
            </BarChart>
          </ResponsiveContainer>
        )}
      </ChartCard>
    </div>
  )
}
