import { useMemo, useState } from 'react'
import {
  ComposedChart, Area, Line,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  BarChart, Bar, ResponsiveContainer, Cell, ReferenceLine, Brush,
} from 'recharts'
import { motion } from 'framer-motion'
import { useApi } from '../hooks/useApi'
import { api } from '../api'
import Spinner from '../components/Spinner'
import {
  axisTick, chartMarginsWithLegend,
  formatAxisDate, formatTooltipDate,
  gridStroke, gridStrokeSubtle, tooltipStyle,
  chartPanelClass,
} from '../lib/chartTheme'

const TICKER_COLORS = [
  '#38bdf8','#34d399','#a78bfa','#fb923c','#f472b6',
  '#60a5fa','#4ade80','#fbbf24','#f87171','#22d3ee',
]

const DAYS_OPTIONS = [7, 14, 30, 60, 90]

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

/** Full calendar axis from first to last day in the series (UTC) so weekend gaps don’t truncate lines. */
function expandCalendarDays(minIso: string, maxIso: string): string[] {
  const out: string[] = []
  let t = new Date(`${minIso.slice(0, 10)}T12:00:00Z`).getTime()
  const end = new Date(`${maxIso.slice(0, 10)}T12:00:00Z`).getTime()
  if (Number.isNaN(t) || Number.isNaN(end) || t > end) return out
  while (t <= end) {
    out.push(new Date(t).toISOString().slice(0, 10))
    t += 86400000
  }
  return out
}

function ChartCard({ title, sub, children }: { title: string; sub?: string; children: React.ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className={chartPanelClass}
    >
      <div className="mb-4">
        <h2 className="text-sm font-semibold text-slate-200">{title}</h2>
        {sub && <p className="text-[11px] text-slate-500 mt-0.5">{sub}</p>}
      </div>
      {children}
    </motion.div>
  )
}

// Custom tooltip for the returns chart
function ReturnsTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-xl border border-slate-700 p-3 text-xs shadow-2xl"
      style={{ background: '#0c1222', minWidth: 160 }}>
      <div className="text-slate-400 font-medium mb-2">{formatTooltipDate(label)}</div>
      {[...payload]
        .sort((a, b) => (b.value ?? 0) - (a.value ?? 0))
        .slice(0, 6)
        .map((p: any) => (
          <div key={p.dataKey} className="flex items-center justify-between gap-4 py-0.5">
            <span className="flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full inline-block" style={{ background: p.color }} />
              <span className="text-slate-400">{p.dataKey === 'market' ? '⌀ Market' : p.dataKey}</span>
            </span>
            <span className="font-mono font-semibold" style={{ color: p.value >= 0 ? '#34d399' : '#f87171' }}>
              {p.value >= 0 ? '+' : ''}{Number(p.value).toFixed(2)}%
            </span>
          </div>
        ))}
    </div>
  )
}

export default function Overview() {
  const [days, setDays] = useState(30)
  const [lineCap, setLineCap] = useState<10 | 18>(10)
  /** Hide noisy peer lines; market band stays visible. */
  const [showTickerLines, setShowTickerLines] = useState(true)
  const { data: returns, loading: rLoading, error: rError } = useApi(() => api.returns(days), [days])
  const { data: sectors, loading: sLoading } = useApi(api.sectorPerf)

  const tickers = useMemo(
    () => [...new Set(returns?.map(r => r.ticker) ?? [])].sort(),
    [returns],
  )

  // Build date→{ticker: value} map + compute market average
  const { chartData, marketLine } = useMemo(() => {
    const day = (d: string | undefined) => (d == null ? '' : String(d).slice(0, 10))
    const grouped: Record<string, Record<string, number>> = {}
    returns?.forEach(r => {
      const k = day(r.date as string)
      if (!k) return
      if (!grouped[k]) grouped[k] = {}
      const y = r.normalized_return
      if (y != null && Number.isFinite(Number(y))) grouped[k][r.ticker] = Number(y)
    })
    const rawDates = Object.keys(grouped).sort()
    if (rawDates.length === 0) return { chartData: [], marketLine: [] }

    /* Dense daily X-axis (fills weekends) + forward-fill levels so lines run full window. */
    const dates = expandCalendarDays(rawDates[0], rawDates[rawDates.length - 1])

    const last: Record<string, number> = {}
    const chartData = dates.map(dt => {
      const row: Record<string, number | string> = { date: dt }
      for (const t of tickers) {
        const raw = grouped[dt]?.[t]
        if (raw != null && Number.isFinite(raw)) {
          last[t] = raw
          row[t] = raw
        } else if (last[t] !== undefined) {
          row[t] = last[t]
        }
      }
      return row as { date: string } & Record<string, number>
    })

    const marketLine = dates.map((dt, i) => {
      const row = chartData[i]
      const vals = tickers.map(t => row[t]).filter((v): v is number => typeof v === 'number')
      return {
        date: dt,
        market: vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0,
      }
    })
    return { chartData, marketLine }
  }, [returns, tickers])

  /* Padded Y domain so strokes / area stay inside the plot (auto domain clips tight to data). */
  const returnsYDomain = useMemo((): [number, number] | null => {
    if (!chartData.length || !marketLine.length) return null
    let lo = Infinity
    let hi = -Infinity
    const push = (v: unknown) => {
      if (typeof v !== 'number' || !Number.isFinite(v)) return
      lo = Math.min(lo, v)
      hi = Math.max(hi, v)
    }
    for (const pt of marketLine) push(pt.market)
    if (showTickerLines) {
      for (const row of chartData) {
        for (let i = 0; i < lineCap && i < tickers.length; i++) {
          push(row[tickers[i]])
        }
      }
    }
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) return null
    const span = hi - lo
    const pad = Math.max(span * 0.08, 1.5)
    return [lo - pad, hi + pad]
  }, [chartData, marketLine, tickers, lineCap, showTickerLines])

  const showBrush = chartData.length > 36
  const marginReturns = {
    ...chartMarginsWithLegend,
    top: Math.max(chartMarginsWithLegend.top, 22),
    left: 10,
    right: Math.max(chartMarginsWithLegend.right, 18),
    bottom: showBrush ? 56 : chartMarginsWithLegend.bottom,
  }

  const sectorData = useMemo(
    () =>
      (sectors ?? []).map(s => ({
        ...s,
        fill: SECTOR_COLORS[s.sector] ?? '#64748b',
        /* API avg_return uses the same scale as silver daily_return: already percent points (e.g. 1.25 = 1.25%). */
        pct: +(Number(s.avg_return ?? 0)).toFixed(3),
      })),
    [sectors],
  )

  const overviewStats = useMemo(() => {
    const last = marketLine[marketLine.length - 1]?.market
    const first = marketLine[0]?.market
    const drift =
      last != null && first != null && chartData.length > 1 ? last - first : null
    const topSector = sectorData.length
      ? [...sectorData].sort((a, b) => b.pct - a.pct)[0]
      : null
    return { drift, lastMarket: last, topSector }
  }, [marketLine, chartData.length, sectorData])

  const fmtPct = (v: unknown) =>
    `${typeof v === 'number' && isFinite(v) ? (v >= 0 ? '+' : '') + v.toFixed(2) : '—'}%`

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-white">Market Overview</h1>
          <p className="text-xs text-slate-500 mt-0.5">Normalized returns & sector breakdown</p>
        </div>
        <div className="flex items-center gap-2 bg-[#0b1120] border border-slate-800 rounded-xl px-3 py-2">
          <span className="text-xs text-slate-500">Period</span>
          <select value={days} onChange={e => setDays(Number(e.target.value))}
            className="text-xs bg-transparent border-none outline-none text-slate-200 cursor-pointer">
            {DAYS_OPTIONS.map(d => <option key={d} value={d}>{d} days</option>)}
          </select>
        </div>
      </div>

      {!rLoading && chartData.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <span className="inline-flex items-center gap-2 rounded-xl border border-slate-800 bg-[#0c1222] px-3 py-2 text-[11px] text-slate-400">
            <span className="text-slate-600">Universe</span>
            <span className="font-mono font-semibold text-slate-200">{tickers.length} tickers</span>
          </span>
          <span className="inline-flex items-center gap-2 rounded-xl border border-slate-800 bg-[#0c1222] px-3 py-2 text-[11px] text-slate-400">
            <span className="text-slate-600">Sessions</span>
            <span className="font-mono font-semibold text-slate-200">{chartData.length} days</span>
          </span>
          {overviewStats.drift != null && (
            <span className="inline-flex items-center gap-2 rounded-xl border border-sky-500/20 bg-sky-500/5 px-3 py-2 text-[11px]">
              <span className="text-slate-500">Market avg move</span>
              <span
                className={`font-mono font-bold ${
                  overviewStats.drift >= 0 ? 'text-emerald-400' : 'text-red-400'
                }`}
              >
                {overviewStats.drift >= 0 ? '+' : ''}
                {overviewStats.drift.toFixed(2)}%
              </span>
            </span>
          )}
          {overviewStats.topSector && (
            <span className="inline-flex items-center gap-2 rounded-xl border border-violet-500/20 bg-violet-500/5 px-3 py-2 text-[11px]">
              <span className="text-slate-500">Leading sector</span>
              <span className="font-semibold text-violet-300 truncate max-w-[140px]">
                {overviewStats.topSector.sector}
              </span>
              <span className="font-mono text-emerald-400/90">
                +{overviewStats.topSector.pct.toFixed(2)}%
              </span>
            </span>
          )}
        </div>
      )}

      {/* ── Normalized returns: ComposedChart ── */}
      <ChartCard
        title={`Normalized Returns — ${days}d`}
        sub="Rebased to period start · ⌀ market = average cross-section · peers use straight segments (less spline noise); weekends filled from last close"
      >
        <div className="flex flex-wrap items-center justify-end gap-2 mb-3">
          <button
            type="button"
            onClick={() => setShowTickerLines(v => !v)}
            className={`px-3 py-1.5 rounded-lg text-[11px] font-medium border transition-colors ${
              showTickerLines
                ? 'border-slate-700 text-slate-400 hover:text-slate-200'
                : 'bg-sky-500/15 border-sky-500/35 text-sky-400'
            }`}
          >
            {showTickerLines ? 'Market only' : 'Show peer lines'}
          </button>
          {showTickerLines && tickers.length > 10 && (
            <div className="inline-flex rounded-xl border border-slate-800 p-0.5 bg-[#0c1222]">
              {([10, 18] as const).map(n => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setLineCap(n)}
                  className={`px-3 py-1.5 rounded-lg text-[11px] font-medium transition-colors ${
                    lineCap === n
                      ? 'bg-slate-700 text-white shadow-sm'
                      : 'text-slate-500 hover:text-slate-300'
                  }`}
                >
                  {n} lines
                </button>
              ))}
            </div>
          )}
        </div>
        {rError && <p className="text-red-400 text-xs mb-3">{rError}</p>}
        {rLoading ? (
          <div className="flex items-center justify-center h-72"><Spinner size={32} /></div>
        ) : chartData.length === 0 ? (
          <div className="flex items-center justify-center h-72 text-slate-500 text-sm">No data for this window</div>
        ) : (
          <ResponsiveContainer width="100%" height={showBrush ? 400 : 360} debounce={50}>
            <ComposedChart data={chartData} margin={marginReturns}>
              <defs>
                <linearGradient id="mktGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%"  stopColor="#38bdf8" stopOpacity={0.2} />
                  <stop offset="95%" stopColor="#38bdf8" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} strokeOpacity={0.9} />
              <XAxis
                dataKey="date"
                tick={axisTick}
                tickLine={false}
                axisLine={{ stroke: gridStroke }}
                tickFormatter={formatAxisDate}
                minTickGap={28}
                interval="preserveStartEnd"
                padding={{ left: 8, right: 8 }}
              />
              <YAxis
                tick={axisTick}
                tickLine={false}
                axisLine={false}
                tickFormatter={fmtPct}
                width={56}
                domain={returnsYDomain ?? ['auto', 'auto']}
                allowDataOverflow={false}
              />
              <Tooltip content={<ReturnsTooltip />} />
              <Legend verticalAlign="bottom" height={36} iconType="circle"
                wrapperStyle={{ fontSize: 11, paddingTop: 8 }} />
              <ReferenceLine y={0} stroke="#334155" strokeDasharray="4 4" />

              {/* Market average — big gradient area */}
              {marketLine.length > 0 && (
                <Area
                  data={marketLine}
                  type="linear"
                  dataKey="market"
                  stroke="#38bdf8"
                  strokeWidth={2.75}
                  fill="url(#mktGrad)"
                  dot={false}
                  name="⌀ Market"
                  activeDot={{ r: 4, strokeWidth: 0 }}
                  connectNulls
                  isAnimationActive={marketLine.length < 500}
                />
              )}

              {/* Peer lines: linear interpolation reads calmer than monotone splines on noisy cohorts */}
              {showTickerLines &&
                tickers.slice(0, lineCap).map((t, i) => (
                  <Line
                    key={t}
                    type="linear"
                    dataKey={t}
                    stroke={TICKER_COLORS[i % TICKER_COLORS.length]}
                    strokeWidth={lineCap > 12 ? 1 : 1.15}
                    dot={false}
                    strokeOpacity={lineCap > 12 ? 0.32 : 0.42}
                    connectNulls
                    isAnimationActive={chartData.length < 400}
                    activeDot={{ r: 2.5, strokeWidth: 0 }}
                  />
                ))}
              {showBrush && (
                <Brush
                  dataKey="date"
                  height={22}
                  stroke="#334155"
                  fill="#0f172a"
                  tickFormatter={formatAxisDate}
                  travellerWidth={10}
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </ChartCard>

      {/* ── Bottom row: Sector perf + Top/Bottom 5 ── */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">

        {/* Sector performance */}
        <div className="lg:col-span-3">
          <ChartCard title="Sector Performance" sub="Median daily return by sector (latest trading day)">
            {sLoading ? (
              <div className="flex items-center justify-center h-56"><Spinner size={28} /></div>
            ) : (
              <ResponsiveContainer width="100%" height={280} debounce={50}>
                <BarChart data={sectorData} layout="vertical"
                  margin={{ top: 4, right: 60, left: 4, bottom: 4 }}>
                  <defs>
                    {sectorData.map(s => (
                      <linearGradient key={s.sector} id={`sg-${s.sector.replace(/\s+/g,'')}`} x1="0" y1="0" x2="1" y2="0">
                        <stop offset="0%"   stopColor={s.fill} stopOpacity={0.9} />
                        <stop offset="100%" stopColor={s.fill} stopOpacity={0.4} />
                      </linearGradient>
                    ))}
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} horizontal={false} />
                  <XAxis type="number" tick={axisTick} tickLine={false}
                    axisLine={{ stroke: gridStroke }}
                    tickFormatter={v => `${v.toFixed(1)}%`} />
                  <YAxis type="category" dataKey="sector"
                    tick={{ fontSize: 11, fill: '#94a3b8' }} width={128} axisLine={false} tickLine={false} />
                  <Tooltip
                    {...tooltipStyle}
                    formatter={(v: number) => [`${v >= 0 ? '+' : ''}${v.toFixed(3)}%`, 'Median daily return']}
                    cursor={{ fill: 'rgba(148,163,184,0.06)' }}
                  />
                  <ReferenceLine x={0} stroke="#334155" strokeDasharray="3 3" />
                  <Bar dataKey="pct" radius={[0, 6, 6, 0]} maxBarSize={24}>
                    {sectorData.map(s => (
                      <Cell key={s.sector}
                        fill={`url(#sg-${s.sector.replace(/\s+/g,'')})`} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </ChartCard>
        </div>

        {/* Top 5 vs Bottom 5 tickers */}
        <div className="lg:col-span-2">
          <ChartCard title="Best vs Worst" sub={`Cumulative return over ${days}d`}>
            {rLoading ? (
              <div className="flex items-center justify-center h-56"><Spinner size={28} /></div>
            ) : (() => {
              // Compute total return per ticker (last value)
              const totals: { ticker: string; ret: number }[] = tickers.map(t => {
                const vals = returns?.filter(r => r.ticker === t) ?? []
                const last = vals[vals.length - 1]?.normalized_return ?? 0
                return { ticker: t, ret: last }
              })
              totals.sort((a, b) => b.ret - a.ret)
              const top5    = totals.slice(0, 5)
              const bottom5 = totals.slice(-5).reverse()
              const bvwData = [
                ...top5.map(x => ({ ticker: x.ticker, value: +x.ret.toFixed(2), fill: '#34d399' })),
                ...bottom5.map(x => ({ ticker: x.ticker, value: +x.ret.toFixed(2), fill: '#f87171' })),
              ]
              return (
                <ResponsiveContainer width="100%" height={280} debounce={50}>
                  <BarChart data={bvwData} layout="vertical"
                    margin={{ top: 4, right: 56, left: 4, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} horizontal={false} />
                    <XAxis type="number" tick={axisTick} tickLine={false}
                      axisLine={{ stroke: gridStroke }}
                      tickFormatter={v => `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`} />
                    <YAxis type="category" dataKey="ticker"
                      tick={{ fontSize: 11, fill: '#94a3b8' }} width={44} axisLine={false} tickLine={false} />
                    <Tooltip
                      {...tooltipStyle}
                      formatter={(v: number) => [`${v >= 0 ? '+' : ''}${v.toFixed(2)}%`, 'Cumulative return']}
                      cursor={{ fill: 'rgba(148,163,184,0.06)' }}
                    />
                    <ReferenceLine x={0} stroke="#334155" strokeDasharray="3 3" />
                    <Bar dataKey="value" radius={[0, 5, 5, 0]} maxBarSize={20}>
                      {bvwData.map((d, i) => <Cell key={i} fill={d.fill} fillOpacity={0.85} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )
            })()}
          </ChartCard>
        </div>
      </div>
    </div>
  )
}
