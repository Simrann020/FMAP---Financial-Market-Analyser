import { useEffect, useRef, useState } from 'react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell, ReferenceLine } from 'recharts'
import { motion, useSpring, useTransform } from 'framer-motion'
import { useApi } from '../hooks/useApi'
import { api } from '../api'
import Spinner from '../components/Spinner'
import TickerSearch from '../components/TickerSearch'
import { axisTick, tooltipStyle, chartPanelClass } from '../lib/chartTheme'

/* ─── Animated probability arc gauge ──────────────────────────── */
const R = 80         // radius
const CX = 110       // center x
const CY = 105       // center y
const STROKE = 14    // track width
const ARC_DEG = 200  // total sweep in degrees
const START_DEG = 270 - ARC_DEG / 2  // -10°

function degToRad(d: number) { return (d * Math.PI) / 180 }

function arcPoint(angle: number) {
  const rad = degToRad(angle)
  return { x: CX + R * Math.cos(rad), y: CY + R * Math.sin(rad) }
}

function describeArc(startDeg: number, endDeg: number) {
  const s = arcPoint(startDeg)
  const e = arcPoint(endDeg)
  const large = endDeg - startDeg > 180 ? 1 : 0
  return `M ${s.x} ${s.y} A ${R} ${R} 0 ${large} 1 ${e.x} ${e.y}`
}

function ProbabilityGauge({ prob }: { prob: number | null }) {
  const displayProb = prob ?? 0.5
  const pct = displayProb * 100

  // Spring-animate the arc fill degree
  const spring = useSpring(0, { stiffness: 60, damping: 18 })
  useEffect(() => { spring.set(displayProb) }, [displayProb, spring])

  const fillEnd = useTransform(spring, p => START_DEG + p * ARC_DEG)

  const isBullish  = displayProb > 0.5
  const isStrong   = Math.abs(displayProb - 0.5) > 0.2
  const trackColor = isBullish ? '#34d399' : '#f87171'
  const label      = prob == null ? '—' : isBullish ? 'BULLISH' : 'BEARISH'

  const [arcPath, setArcPath] = useState(describeArc(START_DEG, START_DEG))

  useEffect(() => {
    return fillEnd.on('change', v => setArcPath(describeArc(START_DEG, v)))
  }, [fillEnd])

  return (
    <div className="relative flex flex-col items-center">
      <div
        className="pointer-events-none absolute inset-x-10 top-0 h-24 rounded-full opacity-40 blur-3xl"
        style={{
          background: `radial-gradient(ellipse at center, ${trackColor}55 0%, transparent 70%)`,
        }}
      />
      <svg viewBox="0 0 220 140" className="relative w-60 h-36" aria-label="Probability gauge">
        {/* Track */}
        <path
          d={describeArc(START_DEG, START_DEG + ARC_DEG)}
          fill="none"
          stroke="#1e293b"
          strokeWidth={STROKE}
          strokeLinecap="round"
        />
        {/* Fill */}
        <path
          d={arcPath}
          fill="none"
          stroke={trackColor}
          strokeWidth={STROKE}
          strokeLinecap="round"
          style={{ filter: `drop-shadow(0 0 6px ${trackColor}80)` }}
        />
        {/* Tick marks */}
        {[0, 0.25, 0.5, 0.75, 1].map(p => {
          const angle = START_DEG + p * ARC_DEG
          const inner = { x: CX + (R - STROKE / 2 - 4) * Math.cos(degToRad(angle)), y: CY + (R - STROKE / 2 - 4) * Math.sin(degToRad(angle)) }
          const outer = { x: CX + (R + STROKE / 2 + 4) * Math.cos(degToRad(angle)), y: CY + (R + STROKE / 2 + 4) * Math.sin(degToRad(angle)) }
          return <line key={p} x1={inner.x} y1={inner.y} x2={outer.x} y2={outer.y}
            stroke="#334155" strokeWidth={1.5} strokeLinecap="round" />
        })}
        {/* Center label */}
        <text x={CX} y={CY - 8} textAnchor="middle" fill="#f8fafc" fontSize={26} fontWeight={800} fontFamily="Inter, sans-serif">
          {prob != null ? `${pct.toFixed(1)}%` : '—'}
        </text>
        <text x={CX} y={CY + 16} textAnchor="middle" fill={trackColor} fontSize={11} fontWeight={700} fontFamily="Inter, sans-serif" letterSpacing={2}>
          {label}
        </text>
        {/* Axis labels */}
        {[['0%', START_DEG], ['50%', START_DEG + ARC_DEG/2], ['100%', START_DEG + ARC_DEG]].map(([lbl, deg]) => {
          const pt = arcPoint(Number(deg))
          const isLeft = Number(deg) < START_DEG + ARC_DEG / 2
          return (
            <text key={String(lbl)}
              x={pt.x + (isLeft ? -18 : lbl === '50%' ? 0 : 18)}
              y={pt.y + (lbl === '50%' ? -18 : 18)}
              textAnchor="middle"
              fill="#475569" fontSize={9} fontFamily="Inter, sans-serif">
              {lbl}
            </text>
          )
        })}
      </svg>

      {/* Confidence badge */}
      {prob != null && (
        <motion.div
          initial={{ opacity: 0, scale: 0.8 }}
          animate={{ opacity: 1, scale: 1 }}
          className={`mt-1 px-4 py-1.5 rounded-full text-xs font-bold border ${
            isStrong
              ? isBullish
                ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-400'
                : 'bg-red-500/15 border-red-500/30 text-red-400'
              : 'bg-slate-700/30 border-slate-700 text-slate-400'
          }`}
        >
          {isStrong ? 'High conviction' : 'Low conviction'} — {Math.abs(pct - 50).toFixed(1)}% from neutral
        </motion.div>
      )}
    </div>
  )
}

/* ─── SHAP tooltip ─────────────────────────────────────────────── */
function ShapTip({ active, payload }: any) {
  if (!active || !payload?.length) return null
  const d = payload[0]
  return (
    <div className="rounded-xl border border-slate-700 p-3 text-xs shadow-2xl" style={{ background: '#0c1222' }}>
      <div className="text-slate-300 font-medium">{d.payload.feature}</div>
      <div className={`font-mono font-bold mt-1 ${d.value >= 0 ? 'text-sky-400' : 'text-red-400'}`}>
        {d.value >= 0 ? '+' : ''}{Number(d.value).toFixed(5)}
      </div>
      <div className="text-slate-600 text-[10px] mt-1">mean |SHAP| importance</div>
    </div>
  )
}

/* ─── Page ─────────────────────────────────────────────────────── */
export default function MLInsights() {
  const { data: tickers } = useApi(api.tickers)
  const [ticker, setTicker] = useState('AAPL')

  const { data: pred, loading: pLoad, error: pErr } = useApi(() => api.predict(ticker), [ticker])
  const { data: shap, loading: sLoad, error: sErr } = useApi(() => api.shap(ticker), [ticker])

  const shapSorted = [...(shap?.features ?? [])]
    .sort((a, b) => Math.abs(b.importance) - Math.abs(a.importance))
    .slice(0, 12)

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-white">ML Insights</h1>
          <p className="text-xs text-slate-500 mt-0.5">LSTM price direction · SHAP feature importance</p>
        </div>
        <TickerSearch tickers={tickers ?? []} value={ticker} onChange={setTicker} />
      </div>

      {/* ── Top row: Gauge + SHAP ── */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">

        {/* Prediction gauge */}
        <div className="lg:col-span-2">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            className={`${chartPanelClass} h-full`}
          >
            <div className="mb-4">
              <h2 className="text-sm font-semibold text-slate-200">Price Direction — {ticker}</h2>
              <p className="text-[11px] text-slate-500 mt-0.5">LSTM model · next-day probability of UP move</p>
            </div>

            {pLoad ? (
              <div className="flex items-center justify-center h-48">
                <div className="text-center space-y-3">
                  <Spinner size={28} />
                  <p className="text-xs text-slate-500">Running inference…</p>
                </div>
              </div>
            ) : pErr ? (
              <div className="rounded-xl bg-red-500/10 border border-red-500/20 p-4 text-red-400 text-sm">{pErr}</div>
            ) : pred ? (
              <div className="space-y-4">
                <ProbabilityGauge prob={pred.probability_up} />

                {pred.message && (
                  <div className="rounded-xl bg-amber-500/10 border border-amber-500/20 p-3 text-amber-400 text-xs">
                    {pred.message}
                  </div>
                )}

                {/* Detail row */}
                {pred.probability_up != null && (
                  <div className="grid grid-cols-2 gap-3 pt-4 border-t border-slate-800/60">
                    <div className="rounded-xl bg-slate-800/30 p-3">
                      <div className="text-[10px] text-slate-500 mb-1">P(Up)</div>
                      <div className="text-lg font-black text-sky-400">
                        {(pred.probability_up * 100).toFixed(1)}%
                      </div>
                    </div>
                    <div className="rounded-xl bg-slate-800/30 p-3">
                      <div className="text-[10px] text-slate-500 mb-1">Confidence</div>
                      <div className="text-lg font-black text-purple-400">
                        {pred.confidence != null ? `${(pred.confidence * 100).toFixed(1)}%` : '—'}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            ) : null}
          </motion.div>
        </div>

        {/* SHAP importance */}
        <div className="lg:col-span-3">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.1 }}
            className={`${chartPanelClass} h-full`}
          >
            <div className="mb-4">
              <h2 className="text-sm font-semibold text-slate-200">Feature Importance (SHAP)</h2>
              <p className="text-[11px] text-slate-500 mt-0.5">Mean absolute SHAP value per input feature for {ticker}</p>
            </div>

            {sLoad ? (
              <div className="flex items-center justify-center h-64"><Spinner size={28} /></div>
            ) : sErr ? (
              <div className="text-red-400 text-sm">{sErr}</div>
            ) : shap?.error ? (
              <div className="rounded-xl bg-amber-500/10 border border-amber-500/20 p-4 text-amber-400 text-sm">{shap.error}</div>
            ) : shapSorted.length > 0 ? (
              <ResponsiveContainer width="100%" height={320} debounce={50}>
                <BarChart data={shapSorted} layout="vertical"
                  margin={{ top: 4, right: 72, left: 4, bottom: 4 }}>
                  <defs>
                    <linearGradient id="shapPos" x1="1" y1="0" x2="0" y2="0">
                      <stop offset="0%"  stopColor="#38bdf8" stopOpacity={0.9} />
                      <stop offset="100%" stopColor="#38bdf8" stopOpacity={0.4} />
                    </linearGradient>
                    <linearGradient id="shapNeg" x1="1" y1="0" x2="0" y2="0">
                      <stop offset="0%"  stopColor="#f87171" stopOpacity={0.9} />
                      <stop offset="100%" stopColor="#f87171" stopOpacity={0.4} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
                  <XAxis type="number" tick={axisTick} tickLine={false}
                    axisLine={{ stroke: '#334155' }}
                    tickFormatter={v => v.toFixed(3)} />
                  <YAxis type="category" dataKey="feature"
                    tick={{ fontSize: 10, fill: '#94a3b8' }} width={124}
                    axisLine={false} tickLine={false} />
                  <Tooltip content={<ShapTip />} />
                  <ReferenceLine x={0} stroke="#334155" strokeDasharray="3 3" />
                  <Bar dataKey="importance" radius={[0, 5, 5, 0]} maxBarSize={22}>
                    {shapSorted.map((f, i) => (
                      <Cell key={f.feature}
                        fill={`url(#${f.importance >= 0 ? 'shapPos' : 'shapNeg'})`} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-slate-500 text-sm text-center py-16">
                No SHAP data available for {ticker}
              </div>
            )}
          </motion.div>
        </div>
      </div>
    </div>
  )
}
