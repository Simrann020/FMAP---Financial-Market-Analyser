import { useState, useRef, useEffect, useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import { createChart, ColorType } from 'lightweight-charts'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, ReferenceLine,
} from 'recharts'
import { Download, Plus, X } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../api'
import Spinner from '../components/Spinner'
import TickerSearch from '../components/TickerSearch'
import type { PriceBar } from '../types'
import {
  axisTick,
  chartMarginsTight,
  formatAxisDate,
  formatTooltipDate,
  gridStrokeSubtle,
  tooltipCursor,
  tooltipStyle,
} from '../lib/chartTheme'

function toISODate(d: Date) { return d.toISOString().slice(0, 10) }
function toChartDay(raw: string | undefined): string {
  if (!raw) return ''
  const s = String(raw)
  return s.includes('T') ? s.slice(0, 10) : s.slice(0, 10)
}
function finite(n: unknown): n is number { return typeof n === 'number' && Number.isFinite(n) }

const COMPARE_COLORS = ['#38bdf8', '#a78bfa', '#f87171', '#fbbf24', '#34d399']

function downloadCSV(bars: PriceBar[], ticker: string) {
  const header = 'date,open,high,low,close,volume,rsi_14,macd,macd_signal'
  const rows = bars.map(b =>
    [b.date, b.open, b.high, b.low, b.close, b.volume, b.rsi_14 ?? '', b.macd ?? '', b.macd_signal ?? ''].join(',')
  )
  const blob = new Blob([[header, ...rows].join('\n')], { type: 'text/csv' })
  const url  = URL.createObjectURL(blob)
  const a    = document.createElement('a')
  a.href = url; a.download = `${ticker}_prices.csv`; a.click()
  URL.revokeObjectURL(url)
}

export default function PriceExplorer() {
  const [searchParams] = useSearchParams()
  const { data: tickers } = useApi(api.tickers)

  const [ticker, setTicker]     = useState(searchParams.get('ticker') ?? 'AAPL')
  const [start, setStart]       = useState(() => toISODate(new Date(Date.now() - 90 * 86400000)))
  const [end, setEnd]           = useState(() => toISODate(new Date()))
  const [showRSI, setShowRSI]   = useState(true)
  const [showMACD, setShowMACD] = useState(false)
  const [compareTo, setCompareTo] = useState<string[]>([])
  const [compareInput, setCompareInput] = useState('')

  const { data: bars, loading, error } = useApi(
    () => api.prices(ticker, start, end),
    [ticker, start, end],
  )

  // Comparison series — one fetch per extra ticker
  const compareBars: Record<string, PriceBar[]> = {}
  const compare0 = useApi(() => compareTo[0] ? api.prices(compareTo[0], start, end) : Promise.resolve(null), [compareTo[0], start, end])
  const compare1 = useApi(() => compareTo[1] ? api.prices(compareTo[1], start, end) : Promise.resolve(null), [compareTo[1], start, end])
  const compare2 = useApi(() => compareTo[2] ? api.prices(compareTo[2], start, end) : Promise.resolve(null), [compareTo[2], start, end])
  if (compareTo[0] && compare0.data) compareBars[compareTo[0]] = compare0.data
  if (compareTo[1] && compare1.data) compareBars[compareTo[1]] = compare1.data
  if (compareTo[2] && compare2.data) compareBars[compareTo[2]] = compare2.data

  const containerRef  = useRef<HTMLDivElement>(null)
  const chartRef      = useRef<ReturnType<typeof createChart> | null>(null)
  const candleRef     = useRef<any>(null)
  const ema50Ref      = useRef<any>(null)
  const bbUpperRef    = useRef<any>(null)
  const bbLowerRef    = useRef<any>(null)
  const compareRefs   = useRef<any[]>([])

  // Create chart once on mount
  useEffect(() => {
    if (!containerRef.current) return
    const chart = createChart(containerRef.current, {
      layout: { background: { type: ColorType.Solid, color: '#0f172a' }, textColor: '#94a3b8', fontSize: 11 },
      grid: {
        vertLines: { color: '#273549', style: 1 },
        horzLines: { color: '#273549', style: 1 },
      },
      crosshair: {
        mode: 1,
        vertLine: { color: '#64748b', width: 1, style: 2, labelBackgroundColor: '#1e293b' },
        horzLine: { color: '#64748b', width: 1, style: 2, labelBackgroundColor: '#1e293b' },
      },
      rightPriceScale: { borderColor: '#334155', scaleMargins: { top: 0.08, bottom: 0.08 } },
      timeScale: { borderColor: '#334155', timeVisible: true, secondsVisible: false, rightOffset: 2 },
      localization: { locale: 'en-US' },
      width: containerRef.current.clientWidth,
      height: 380,
    })
    chartRef.current  = chart
    candleRef.current = chart.addCandlestickSeries({
      upColor: '#34d399', downColor: '#f87171',
      borderUpColor: '#34d399', borderDownColor: '#f87171',
      wickUpColor: '#34d399', wickDownColor: '#f87171',
    })
    ema50Ref.current   = chart.addLineSeries({ color: '#a78bfa', lineWidth: 1, priceLineVisible: false })
    bbUpperRef.current = chart.addLineSeries({ color: '#fbbf24', lineWidth: 1, priceLineVisible: false, lineStyle: 2 })
    bbLowerRef.current = chart.addLineSeries({ color: '#fbbf24', lineWidth: 1, priceLineVisible: false, lineStyle: 2 })
    // Pre-create up to 3 comparison line series
    compareRefs.current = COMPARE_COLORS.slice(1).map(color =>
      chart.addLineSeries({ color, lineWidth: 2 as any, priceLineVisible: false, lastValueVisible: true })
    )
    const ro = new ResizeObserver(() => {
      if (containerRef.current) chart.applyOptions({ width: containerRef.current.clientWidth })
    })
    ro.observe(containerRef.current)
    return () => {
      ro.disconnect(); chart.remove()
      chartRef.current = candleRef.current = ema50Ref.current = bbUpperRef.current = bbLowerRef.current = null
    }
  }, [])

  // Update main series
  useEffect(() => {
    if (!bars || !candleRef.current) return
    const sorted = [...bars].sort((a, b) => String(a.date).localeCompare(String(b.date)))
    const candles = sorted
      .map(b => ({ time: toChartDay(b.date), open: b.open, high: b.high, low: b.low, close: b.close }))
      .filter(r => r.time && finite(r.open) && finite(r.high) && finite(r.low) && finite(r.close))
    try {
      candleRef.current.setData(candles)
      ema50Ref.current?.setData(sorted.filter(b => finite(b.ema50)).map(b => ({ time: toChartDay(b.date), value: b.ema50 as number })))
      bbUpperRef.current?.setData(sorted.filter(b => finite(b.bb_upper)).map(b => ({ time: toChartDay(b.date), value: b.bb_upper as number })))
      bbLowerRef.current?.setData(sorted.filter(b => finite(b.bb_lower)).map(b => ({ time: toChartDay(b.date), value: b.bb_lower as number })))
      chartRef.current?.timeScale().fitContent()
    } catch (e) { console.warn('chart setData error:', e) }
  }, [bars])

  // Update comparison series
  useEffect(() => {
    compareRefs.current.forEach((ref, i) => {
      const t = compareTo[i]
      const data = t ? compareBars[t] : null
      if (!ref) return
      if (!data) { try { ref.setData([]) } catch {} return }
      const sorted = [...data].sort((a, b) => String(a.date).localeCompare(String(b.date)))
      try {
        ref.setData(sorted.filter(b => finite(b.close)).map(b => ({ time: toChartDay(b.date), value: b.close })))
      } catch {}
    })
  }, [compareTo, compare0.data, compare1.data, compare2.data])

  const addCompare = useCallback(() => {
    const t = compareInput.trim().toUpperCase()
    if (!t || compareTo.includes(t) || t === ticker || compareTo.length >= 3) return
    setCompareTo(prev => [...prev, t])
    setCompareInput('')
  }, [compareInput, compareTo, ticker])

  const removeCompare = useCallback((t: string) => {
    setCompareTo(prev => prev.filter(x => x !== t))
  }, [])

  const rsiData  = bars?.filter(b => finite(b.rsi_14)).map(b => ({ date: toChartDay(b.date), rsi: b.rsi_14 as number })) ?? []
  const macdData = bars?.filter(b => finite(b.macd) && finite(b.macd_signal)).map(b => ({
    date: toChartDay(b.date), macd: b.macd as number, signal: b.macd_signal as number,
  })) ?? []

  return (
    <div className="space-y-5">
      {/* Controls row */}
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className="block text-xs text-slate-500 mb-1">Ticker</label>
          <TickerSearch
            tickers={tickers ?? []}
            value={ticker}
            onChange={setTicker}
          />
        </div>
        <div>
          <label className="block text-xs text-slate-500 mb-1">Start</label>
          <input type="date" value={start} onChange={e => setStart(e.target.value)} className="text-sm" />
        </div>
        <div>
          <label className="block text-xs text-slate-500 mb-1">End</label>
          <input type="date" value={end} onChange={e => setEnd(e.target.value)} className="text-sm" />
        </div>
        <div className="flex gap-3 text-xs text-slate-400 pb-1.5">
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={showRSI} onChange={e => setShowRSI(e.target.checked)} className="accent-sky-400" /> RSI
          </label>
          <label className="flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={showMACD} onChange={e => setShowMACD(e.target.checked)} className="accent-sky-400" /> MACD
          </label>
        </div>
        {bars && (
          <button
            onClick={() => downloadCSV(bars, ticker)}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-700 text-xs text-slate-400 hover:text-slate-200 hover:border-slate-500 transition-colors pb-1.5 self-end"
          >
            <Download size={12} /> CSV
          </button>
        )}
      </div>

      {/* Comparison mode */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs text-slate-500">Compare:</span>
        {compareTo.map((t, i) => (
          <span
            key={t}
            className="flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold"
            style={{ background: `${COMPARE_COLORS[i + 1]}20`, color: COMPARE_COLORS[i + 1] }}
          >
            {t}
            <button onClick={() => removeCompare(t)} className="ml-0.5 opacity-70 hover:opacity-100">
              <X size={10} />
            </button>
          </span>
        ))}
        {compareTo.length < 3 && (
          <div className="flex items-center gap-1">
            <input
              type="text"
              value={compareInput}
              onChange={e => setCompareInput(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && addCompare()}
              placeholder="Add ticker…"
              className="text-xs w-24 py-1"
            />
            <button
              onClick={addCompare}
              className="p-1 rounded text-slate-500 hover:text-sky-400 transition-colors"
            >
              <Plus size={14} />
            </button>
          </div>
        )}
      </div>

      {/* Chart card */}
      <div className="rounded-xl bg-[#0f172a] border border-slate-800 p-4">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-slate-300">
            {ticker}{compareTo.length > 0 ? ` vs ${compareTo.join(', ')}` : ''} — Candlestick
          </h2>
          <div className="flex gap-3 text-[10px] text-slate-500">
            <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-purple-400 inline-block" /> EMA50</span>
            <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-yellow-400 inline-block" /> BB</span>
          </div>
        </div>
        <div className="relative" style={{ height: 380 }}>
          <div ref={containerRef} style={{ width: '100%', height: '100%' }} />
          {loading && (
            <div className="absolute inset-0 flex items-center justify-center bg-[#0f172a]/80 rounded-lg">
              <Spinner size={32} />
            </div>
          )}
          {!loading && error && (
            <div className="absolute inset-0 flex items-center justify-center">
              <span className="text-red-400 text-sm">{error}</span>
            </div>
          )}
        </div>
      </div>

      {/* RSI */}
      {showRSI && rsiData.length > 0 && (
        <div className="rounded-xl bg-[#0f172a] border border-slate-800 p-4">
          <h2 className="text-sm font-semibold text-slate-400 mb-1">RSI (14)</h2>
          <p className="text-[10px] text-slate-600 mb-2">Overbought / oversold guide: 70 / 30</p>
          <div className="w-full min-w-0" style={{ height: 160 }}>
            <ResponsiveContainer width="100%" height="100%" minHeight={160} debounce={50}>
              <LineChart data={rsiData} margin={chartMarginsTight}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} vertical={false} strokeOpacity={0.85} />
                <XAxis
                  dataKey="date"
                  tickFormatter={formatAxisDate}
                  minTickGap={22}
                  tick={axisTick}
                  tickLine={false}
                  axisLine={{ stroke: '#334155' }}
                  height={26}
                />
                <YAxis
                  domain={[0, 100]}
                  tick={axisTick}
                  tickLine={false}
                  axisLine={false}
                  width={36}
                  tickCount={6}
                />
                <Tooltip
                  {...tooltipStyle}
                  formatter={(v: number) => [`${Number(v).toFixed(2)}`, 'RSI']}
                  labelFormatter={(label) => formatTooltipDate(String(label))}
                  cursor={tooltipCursor}
                />
                <ReferenceLine y={70} stroke="#f87171" strokeDasharray="4 4" strokeOpacity={0.75} />
                <ReferenceLine y={30} stroke="#34d399" strokeDasharray="4 4" strokeOpacity={0.75} />
                <Line type="monotone" dataKey="rsi" stroke="#38bdf8" dot={false} strokeWidth={2} isAnimationActive={rsiData.length < 500} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* MACD */}
      {showMACD && macdData.length > 0 && (
        <div className="rounded-xl bg-[#0f172a] border border-slate-800 p-4">
          <h2 className="text-sm font-semibold text-slate-400 mb-3">MACD</h2>
          <div className="w-full min-w-0" style={{ height: 160 }}>
            <ResponsiveContainer width="100%" height="100%" minHeight={160} debounce={50}>
              <LineChart data={macdData} margin={chartMarginsTight}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridStrokeSubtle} vertical={false} strokeOpacity={0.85} />
                <XAxis
                  dataKey="date"
                  tickFormatter={formatAxisDate}
                  minTickGap={22}
                  tick={axisTick}
                  tickLine={false}
                  axisLine={{ stroke: '#334155' }}
                  height={26}
                />
                <YAxis tick={axisTick} tickLine={false} axisLine={false} width={44} tickFormatter={v => v.toFixed(3)} />
                <Tooltip
                  {...tooltipStyle}
                  formatter={(value: number, name: string) => [Number(value).toFixed(4), name]}
                  labelFormatter={(label) => formatTooltipDate(String(label))}
                  cursor={tooltipCursor}
                />
                <ReferenceLine y={0} stroke="#64748b" strokeDasharray="4 4" />
                <Line type="monotone" dataKey="macd"   stroke="#38bdf8" dot={false} strokeWidth={2} isAnimationActive={macdData.length < 500} />
                <Line type="monotone" dataKey="signal" stroke="#f87171" dot={false} strokeWidth={2} isAnimationActive={macdData.length < 500} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </div>
  )
}
