import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { motion, type Variants } from 'framer-motion'
import {
  TrendingUp, BarChart3, BrainCircuit, AlertTriangle,
  LineChart, Filter, RefreshCw, ArrowUpRight,
  Sparkles, Calendar, Shield, Activity,
} from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../api'
import { SkeletonCard } from '../components/Skeleton'
import KPICard from '../components/KPICard'
import TickerTape from '../components/TickerTape'

const REFRESH_INTERVAL = 30_000

const fadeUp: Variants = {
  hidden: { opacity: 0, y: 20 },
  show:   { opacity: 1, y: 0 },
}
const stagger: Variants = {
  hidden: {},
  show:   { transition: { staggerChildren: 0.07 } },
}

const features = [
  { icon: LineChart,    title: 'Price Explorer',  to: '/prices',    desc: 'Candlestick · RSI · MACD · Bollinger Bands', grad: 'from-violet-500 to-indigo-500', light: 'bg-violet-500/10 text-violet-300 border-violet-500/20' },
  { icon: TrendingUp,   title: 'Market Overview', to: '/overview',  desc: 'Normalized returns · Sector performance',     grad: 'from-emerald-500 to-teal-500',  light: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20' },
  { icon: Filter,       title: 'Stock Screener',  to: '/screener',  desc: '60 tickers sorted by return & volatility',   grad: 'from-amber-500 to-orange-500',  light: 'bg-amber-500/10 text-amber-300 border-amber-500/20' },
  { icon: BrainCircuit, title: 'ML Insights',     to: '/ml',        desc: 'LSTM predictions · SHAP explainability',     grad: 'from-pink-500 to-rose-500',     light: 'bg-pink-500/10 text-pink-300 border-pink-500/20' },
  { icon: BarChart3,    title: 'Analytics',       to: '/analytics', desc: 'Correlation · Volatility regime · Distribution', grad: 'from-cyan-500 to-sky-500',  light: 'bg-cyan-500/10 text-cyan-300 border-cyan-500/20' },
  { icon: AlertTriangle,title: 'Anomaly Log',     to: '/anomalies', desc: 'Isolation Forest detection · All tickers',   grad: 'from-red-500 to-rose-600',     light: 'bg-red-500/10 text-red-300 border-red-500/20' },
]

function MiniChart() {
  return (
    <svg viewBox="0 0 300 90" fill="none" className="w-full h-full">
      <defs>
        <linearGradient id="cg1" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%"  stopColor="#38bdf8" />
          <stop offset="100%" stopColor="#818cf8" />
        </linearGradient>
        <linearGradient id="cg2" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%"  stopColor="#38bdf8" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#38bdf8" stopOpacity="0" />
        </linearGradient>
      </defs>
      {[22,45,68].map(y=><line key={y} x1="0" y1={y} x2="300" y2={y} stroke="#1e293b" strokeWidth="0.8"/>)}
      <path d="M0 75 C40 65 70 50 100 40 C130 30 145 52 175 38 C205 24 220 12 255 8 C275 5 288 7 300 4 L300 90 L0 90Z" fill="url(#cg2)"/>
      <path d="M0 75 C40 65 70 50 100 40 C130 30 145 52 175 38 C205 24 220 12 255 8 C275 5 288 7 300 4"
        stroke="url(#cg1)" strokeWidth="2.5" strokeLinecap="round"
        strokeDasharray="800" strokeDashoffset="800"
        style={{animation:'draw-line 2.2s ease forwards 0.3s'}}/>
      <circle cx="300" cy="4" r="4" fill="#818cf8"/>
      <circle cx="300" cy="4" r="9" fill="#818cf8" fillOpacity="0.2" style={{animation:'pulse 2s ease-in-out infinite'}}/>
    </svg>
  )
}

function SectionLabel({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-3 mb-5">
      <span className="text-[11px] font-bold text-slate-500 uppercase tracking-[0.14em]">{label}</span>
      <div className="flex-1 h-px bg-gradient-to-r from-slate-800 to-transparent" />
    </div>
  )
}

export default function Home() {
  const navigate = useNavigate()
  const [liveMode, setLiveMode] = useState(false)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)

  const { data: summary, loading, error, refetch } = useApi(api.summary)

  useEffect(() => { if (summary) setLastUpdated(new Date()) }, [summary])
  useEffect(() => {
    if (!liveMode) return
    const id = setInterval(() => refetch(), REFRESH_INTERVAL)
    return () => clearInterval(id)
  }, [liveMode, refetch])

  const handleRefresh = useCallback(() => { refetch(); setLastUpdated(new Date()) }, [refetch])

  return (
    <div className="flex flex-col gap-8 w-full pb-8">

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-amber-500/35 bg-amber-950/35 px-4 py-3 text-sm text-amber-100/95"
        >
          <p className="font-semibold text-amber-50">Market data unavailable</p>
          <p className="mt-1 text-[13px] text-amber-200/80">{error}</p>
          <p className="mt-2 text-[11px] text-slate-500">
            Deploy FastAPI with DuckDB at <code className="text-slate-400">DBT_DUCKDB_PATH</code> (persistent disk), run your pipeline, then refresh.
          </p>
        </div>
      )}

      {/* ── Ticker tape ─────────────────────────────────────────── */}
      {summary?.top_movers && (
        <div className="-mx-4 lg:-mx-6 -mt-4 lg:-mt-0">
          <TickerTape movers={summary.top_movers} />
        </div>
      )}

      {/* ══════════════════════════════════════════════════════════
          HERO — full width
      ══════════════════════════════════════════════════════════ */}
      <motion.section
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5 }}
        className="relative w-full rounded-3xl overflow-hidden"
        style={{
          background: 'radial-gradient(ellipse at 20% 50%, rgba(56,189,248,0.06) 0%, transparent 60%), radial-gradient(ellipse at 80% 20%, rgba(129,140,248,0.08) 0%, transparent 55%), #060d1f',
          border: '1px solid rgba(255,255,255,0.05)',
          minHeight: 320,
        }}
      >
        {/* Dot grid */}
        <div className="absolute inset-0 pointer-events-none"
          style={{
            backgroundImage: 'radial-gradient(circle, rgba(148,163,184,0.07) 1px, transparent 1px)',
            backgroundSize: '32px 32px',
          }} />

        {/* Bottom fade */}
        <div className="absolute bottom-0 inset-x-0 h-16 bg-gradient-to-t from-[#080d1a] to-transparent pointer-events-none z-10" />

        <div className="relative z-20 flex flex-col lg:flex-row lg:items-center gap-10 p-8 lg:p-12 xl:p-16">

          {/* ── Left: copy ── */}
          <div className="flex-1 space-y-7 min-w-0">

            <motion.div
              initial={{ opacity: 0, x: -12 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: 0.15 }}
              className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full
                bg-sky-500/10 border border-sky-500/20 text-sky-400 text-xs font-semibold w-fit"
            >
              <Sparkles size={11} />
              End-to-end ML Analytics Platform
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.22 }}
            >
              <h1 className="text-5xl xl:text-7xl font-black leading-[0.95] tracking-[-0.03em] text-white">
                Financial
              </h1>
              <h1
                className="text-5xl xl:text-7xl font-black leading-[0.95] tracking-[-0.03em] mt-1"
                style={{
                  background: 'linear-gradient(135deg,#38bdf8 0%,#818cf8 50%,#c084fc 100%)',
                  WebkitBackgroundClip: 'text',
                  WebkitTextFillColor: 'transparent',
                  backgroundClip: 'text',
                }}
              >
                Analytics
              </h1>
            </motion.div>

            <motion.p
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.32 }}
              className="text-slate-400 text-base leading-7 max-w-md"
            >
              Medallion architecture ingesting 60 live tickers — powering LSTM
              price prediction, Isolation Forest anomaly detection & interactive
              dashboards from a single FastAPI backend.
            </motion.p>

            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.4 }}
              className="flex items-center gap-3 flex-wrap"
            >
              <motion.button
                whileHover={{ scale: 1.06 }} whileTap={{ scale: 0.94 }}
                onClick={handleRefresh}
                className="p-2.5 rounded-xl bg-white/5 border border-white/8
                  text-slate-400 hover:text-white hover:bg-white/10 transition-all"
                title="Refresh"
              >
                <RefreshCw size={14} />
              </motion.button>
              <motion.button
                whileHover={{ scale: 1.03 }} whileTap={{ scale: 0.97 }}
                onClick={() => setLiveMode(l => !l)}
                className={`flex items-center gap-2.5 px-4 py-2.5 rounded-xl text-xs font-semibold
                  border transition-all ${liveMode
                    ? 'bg-emerald-500/15 border-emerald-400/30 text-emerald-400 shadow-lg shadow-emerald-500/10'
                    : 'bg-white/5 border-white/8 text-slate-400 hover:text-white hover:bg-white/10'}`}
              >
                <span className={`w-2 h-2 rounded-full ${liveMode ? 'bg-emerald-400 animate-pulse' : 'bg-slate-600'}`} />
                {liveMode ? 'Live — 30s refresh' : 'Enable auto-refresh'}
              </motion.button>
              {lastUpdated && (
                <span className="text-[11px] text-slate-600">Updated {lastUpdated.toLocaleTimeString()}</span>
              )}
            </motion.div>
          </div>

          {/* ── Right: live chart card ── */}
          <motion.div
            initial={{ opacity: 0, x: 32 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.28, duration: 0.55 }}
            className="lg:w-96 xl:w-[440px] shrink-0 animate-float"
          >
            <div className="rounded-2xl p-6"
              style={{
                background: 'rgba(255,255,255,0.03)',
                border: '1px solid rgba(255,255,255,0.07)',
                backdropFilter: 'blur(16px)',
              }}
            >
              {/* Header */}
              <div className="flex items-center justify-between mb-5">
                <div className="flex items-center gap-2">
                  <Activity size={13} className="text-emerald-400" />
                  <span className="text-[11px] text-slate-300 font-semibold tracking-wide">Market Performance</span>
                </div>
                <span className="text-[10px] font-bold text-emerald-400 bg-emerald-500/10
                  px-2.5 py-1 rounded-full border border-emerald-500/20 tracking-wider">● LIVE</span>
              </div>

              {/* Chart */}
              <div className="h-28 mb-5">
                <MiniChart />
              </div>

              {/* Stats */}
              <div className="grid grid-cols-3 gap-4 pt-4 border-t border-white/5">
                {[
                  { label: 'Tickers', value: summary?.n_tickers ?? '—', color: 'text-sky-400' },
                  { label: 'Top Mover', value: summary?.top_movers?.[0]?.ticker ?? '—',
                    color: (summary?.top_movers?.[0]?.daily_return_pct ?? 0) >= 0 ? 'text-emerald-400' : 'text-red-400' },
                  { label: 'Anomalies 7d', value: summary?.anomaly_count_7d ?? '—', color: 'text-amber-400' },
                ].map(s => (
                  <div key={s.label}>
                    <div className="text-[10px] text-slate-600 mb-1">{s.label}</div>
                    <div className={`text-lg font-black ${s.color}`}>{s.value}</div>
                  </div>
                ))}
              </div>
            </div>
          </motion.div>
        </div>
      </motion.section>

      {/* ══════════════════════════════════════════════════════════
          KPI CARDS
      ══════════════════════════════════════════════════════════ */}
      {loading ? (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => <SkeletonCard key={i} />)}
        </div>
      ) : summary ? (
        <motion.div variants={stagger} initial="hidden" animate="show"
          className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <motion.div variants={fadeUp}>
            <KPICard label="Report Date"     value={summary.report_date.slice(0,10)}
              icon={<Calendar size={14}/>} color="sky"/>
          </motion.div>
          <motion.div variants={fadeUp}>
            <KPICard label="Tickers Tracked" value={summary.n_tickers}
              icon={<BarChart3 size={14}/>} color="emerald"/>
          </motion.div>
          <motion.div variants={fadeUp}>
            <KPICard label="Top Mover"
              value={summary.top_movers?.[0]?.ticker ?? '—'}
              sub={summary.top_movers?.[0]
                ? `${summary.top_movers[0].daily_return_pct>0?'+':''}${summary.top_movers[0].daily_return_pct.toFixed(2)}%`
                : undefined}
              trend={summary.top_movers?.[0]?.daily_return_pct > 0 ? 'up' : 'down'}
              icon={<TrendingUp size={14}/>}
              color={summary.top_movers?.[0]?.daily_return_pct > 0 ? 'emerald' : 'red'}/>
          </motion.div>
          <motion.div variants={fadeUp}>
            <KPICard label="Anomalies (7d)"  value={summary.anomaly_count_7d}
              trend={summary.anomaly_count_7d > 0 ? 'down' : 'neutral'}
              icon={<Shield size={14}/>}
              color={summary.anomaly_count_7d > 5 ? 'red' : 'amber'}/>
          </motion.div>
        </motion.div>
      ) : null}

      {/* ══════════════════════════════════════════════════════════
          TOP MOVERS  +  FEATURE CARDS (side by side on lg+)
      ══════════════════════════════════════════════════════════ */}
      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">

        {/* Top movers — narrower column */}
        {summary?.top_movers && summary.top_movers.length > 0 && (
          <div className="xl:col-span-2">
            <SectionLabel label="Top Movers Today" />
            <motion.div variants={stagger} initial="hidden" animate="show"
              className="flex flex-col gap-3">
              {summary.top_movers.slice(0, 5).map(m => {
                const up = m.daily_return_pct >= 0
                return (
                  <motion.button
                    key={m.ticker}
                    variants={fadeUp}
                    whileHover={{ x: 4 }}
                    whileTap={{ scale: 0.98 }}
                    onClick={() => navigate(`/prices?ticker=${m.ticker}`)}
                    className={`flex items-center justify-between rounded-2xl px-4 py-3.5 border
                      text-left transition-all group
                      ${up
                        ? 'bg-emerald-950/30 border-emerald-900/40 hover:border-emerald-600/40'
                        : 'bg-red-950/30 border-red-900/40 hover:border-red-600/40'}`}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`w-8 h-8 rounded-xl flex items-center justify-center text-[11px] font-black
                        ${up ? 'bg-emerald-500/15 text-emerald-400' : 'bg-red-500/15 text-red-400'}`}>
                        {m.ticker.slice(0,2)}
                      </div>
                      <div>
                        <div className="text-sm font-bold text-white">{m.ticker}</div>
                        <div className="text-[10px] text-slate-600">{m.sector}</div>
                      </div>
                    </div>
                    <div className="text-right">
                      <div className={`text-sm font-black ${up ? 'text-emerald-400' : 'text-red-400'}`}>
                        {up?'+':''}{m.daily_return_pct.toFixed(2)}%
                      </div>
                      <div className="text-[10px] text-slate-600 font-mono">${m.close.toFixed(2)}</div>
                    </div>
                    <ArrowUpRight size={12} className="text-slate-700 group-hover:text-slate-400 ml-2 transition-colors" />
                  </motion.button>
                )
              })}
            </motion.div>
          </div>
        )}

        {/* Feature cards — wider column */}
        <div className="xl:col-span-3">
          <SectionLabel label="Explore" />
          <motion.div variants={stagger} initial="hidden" animate="show"
            className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-2 2xl:grid-cols-3 gap-3">
            {features.map(f => {
              const Icon = f.icon
              return (
                <motion.button
                  key={f.to}
                  variants={fadeUp}
                  whileHover={{ y: -4, scale: 1.01 }}
                  whileTap={{ scale: 0.97 }}
                  onClick={() => navigate(f.to)}
                  className="relative rounded-2xl bg-[#0b1120] border border-slate-800/70
                    text-left p-4 group overflow-hidden transition-shadow"
                >
                  {/* Gradient top line on hover */}
                  <div className={`absolute inset-x-0 top-0 h-[2px] bg-gradient-to-r ${f.grad}
                    opacity-0 group-hover:opacity-100 transition-opacity duration-300`} />

                  <div className={`w-9 h-9 rounded-xl border flex items-center justify-center mb-3
                    ${f.light} transition-transform group-hover:scale-110 duration-200`}>
                    <Icon size={17} />
                  </div>
                  <div className="text-sm font-semibold text-slate-200 group-hover:text-white mb-1 transition-colors">
                    {f.title}
                  </div>
                  <p className="text-[11px] text-slate-500 leading-relaxed">{f.desc}</p>
                  <div className="flex items-center gap-1 mt-3 text-[11px] font-medium text-slate-600
                    group-hover:text-slate-400 transition-colors">
                    Open <ArrowUpRight size={10} />
                  </div>
                </motion.button>
              )
            })}
          </motion.div>
        </div>
      </div>

      {/* ══════════════════════════════════════════════════════════
          TECH STACK
      ══════════════════════════════════════════════════════════ */}
      <div>
        <SectionLabel label="Powered by" />
        <motion.div variants={stagger} initial="hidden" animate="show"
          className="flex flex-wrap gap-2">
          {[
            ['FastAPI','text-emerald-400','border-emerald-800/40 bg-emerald-500/5'],
            ['DuckDB','text-amber-400','border-amber-800/40 bg-amber-500/5'],
            ['Delta Lake','text-sky-400','border-sky-800/40 bg-sky-500/5'],
            ['MLflow','text-purple-400','border-purple-800/40 bg-purple-500/5'],
            ['PyTorch','text-red-400','border-red-800/40 bg-red-500/5'],
            ['dbt','text-orange-400','border-orange-800/40 bg-orange-500/5'],
            ['MinIO','text-pink-400','border-pink-800/40 bg-pink-500/5'],
            ['Kafka','text-cyan-400','border-cyan-800/40 bg-cyan-500/5'],
            ['React','text-blue-400','border-blue-800/40 bg-blue-500/5'],
            ['Vite','text-violet-400','border-violet-800/40 bg-violet-500/5'],
          ].map(([name,text,bg]) => (
            <motion.span key={name} variants={fadeUp}
              whileHover={{ y: -2, scale: 1.05 }}
              className={`px-3 py-1.5 rounded-xl border text-xs font-semibold cursor-default ${text} ${bg}`}>
              {name}
            </motion.span>
          ))}
        </motion.div>
      </div>
    </div>
  )
}
