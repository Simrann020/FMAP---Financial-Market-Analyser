import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowUpDown, ArrowUp, ArrowDown, ExternalLink } from 'lucide-react'
import { useApi } from '../hooks/useApi'
import { api } from '../api'
import { SkeletonRow } from '../components/Skeleton'

type SortKey = 'ticker' | 'sector' | 'avg_return' | 'volatility' | 'anomaly_count'
type SortDir = 'asc' | 'desc'

interface Row {
  ticker: string
  name: string
  sector: string
  exchange: string
  avg_return: number | null
  volatility: number | null
  anomaly_count: number
}

function SortIcon({ col, active, dir }: { col: string; active: boolean; dir: SortDir }) {
  if (!active) return <ArrowUpDown size={12} className="text-slate-600" />
  return dir === 'asc'
    ? <ArrowUp size={12} className="text-sky-400" />
    : <ArrowDown size={12} className="text-sky-400" />
}

function Th({ label, col, sort, dir, onSort }: { label: string; col: SortKey; sort: SortKey; dir: SortDir; onSort: (c: SortKey) => void }) {
  return (
    <th
      onClick={() => onSort(col)}
      className="text-left px-4 py-3 text-xs text-slate-500 uppercase tracking-wider font-medium cursor-pointer hover:text-slate-300 transition-colors select-none whitespace-nowrap"
    >
      <span className="inline-flex items-center gap-1.5">
        {label}
        <SortIcon col={col} active={sort === col} dir={dir} />
      </span>
    </th>
  )
}

const SECTOR_COLORS: Record<string, string> = {
  Technology:      'bg-sky-500/15 text-sky-400',
  Finance:         'bg-violet-500/15 text-violet-400',
  Healthcare:      'bg-emerald-500/15 text-emerald-400',
  'Consumer':      'bg-amber-500/15 text-amber-400',
  Energy:          'bg-orange-500/15 text-orange-400',
  Industrial:      'bg-slate-500/15 text-slate-400',
  Cryptocurrency:  'bg-yellow-500/15 text-yellow-400',
}
function sectorBadge(sector: string) {
  return SECTOR_COLORS[sector] ?? 'bg-slate-700/50 text-slate-400'
}

export default function Screener() {
  const navigate  = useNavigate()
  const [sort, setSort]         = useState<SortKey>('avg_return')
  const [dir, setDir]           = useState<SortDir>('desc')
  const [sectorFilter, setSector] = useState('')
  const [search, setSearch]     = useState('')

  const { data: tickers, loading: tLoad } = useApi(api.tickers)
  const { data: sectors }                 = useApi(api.sectorPerf)
  const { data: vol }                     = useApi(() => api.volatility(20), [])
  const { data: anomalyResult }           = useApi(() => api.anomalies(30), [])

  const rows = useMemo<Row[]>(() => {
    if (!tickers) return []

    // Latest volatility per ticker (last date available)
    const latestVol: Record<string, number> = {}
    vol?.forEach(v => { latestVol[v.ticker] = v.volatility })

    // Anomaly count per ticker
    const anomalyCount: Record<string, number> = {}
    anomalyResult?.anomalies.forEach(a => {
      anomalyCount[a.ticker] = (anomalyCount[a.ticker] ?? 0) + 1
    })

    // Sector avg return lookup
    const sectorReturn: Record<string, number> = {}
    sectors?.forEach(s => { sectorReturn[s.sector] = s.avg_return })

    return tickers.map(t => ({
      ticker:        t.ticker,
      name:          t.name,
      sector:        t.sector,
      exchange:      t.exchange,
      avg_return:    sectorReturn[t.sector] ?? null,
      volatility:    latestVol[t.ticker] ?? null,
      anomaly_count: anomalyCount[t.ticker] ?? 0,
    }))
  }, [tickers, vol, anomalyResult, sectors])

  const allSectors = [...new Set(rows.map(r => r.sector))].sort()

  const filtered = useMemo(() => {
    let r = rows
    if (sectorFilter) r = r.filter(x => x.sector === sectorFilter)
    if (search.trim()) {
      const q = search.toLowerCase()
      r = r.filter(x => x.ticker.toLowerCase().includes(q) || x.name.toLowerCase().includes(q))
    }
    return [...r].sort((a, b) => {
      const av = a[sort] ?? (dir === 'asc' ? Infinity : -Infinity)
      const bv = b[sort] ?? (dir === 'asc' ? Infinity : -Infinity)
      if (typeof av === 'string' && typeof bv === 'string')
        return dir === 'asc' ? av.localeCompare(bv) : bv.localeCompare(av)
      return dir === 'asc' ? (av as number) - (bv as number) : (bv as number) - (av as number)
    })
  }, [rows, sectorFilter, search, sort, dir])

  function toggleSort(col: SortKey) {
    if (sort === col) setDir(d => d === 'asc' ? 'desc' : 'asc')
    else { setSort(col); setDir('desc') }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h1 className="text-xl font-bold text-slate-100">Screener</h1>
        <div className="flex flex-wrap gap-2">
          <input
            type="text"
            value={search}
            onChange={e => setSearch(e.target.value)}
            placeholder="Search ticker / name…"
            className="text-sm w-48"
          />
          <select value={sectorFilter} onChange={e => setSector(e.target.value)} className="text-sm">
            <option value="">All sectors</option>
            {allSectors.map(s => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      </div>

      <div className="rounded-xl bg-[#0f172a] border border-slate-800 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-slate-800">
              <tr>
                <Th label="Ticker"       col="ticker"        sort={sort} dir={dir} onSort={toggleSort} />
                <th className="text-left px-4 py-3 text-xs text-slate-500 uppercase tracking-wider">Name</th>
                <Th label="Sector"       col="sector"        sort={sort} dir={dir} onSort={toggleSort} />
                <Th label="Sector Avg Ret" col="avg_return"  sort={sort} dir={dir} onSort={toggleSort} />
                <Th label="Volatility"   col="volatility"    sort={sort} dir={dir} onSort={toggleSort} />
                <Th label="Anomalies 30d" col="anomaly_count" sort={sort} dir={dir} onSort={toggleSort} />
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody>
              {tLoad
                ? [...Array(10)].map((_, i) => (
                    <tr key={i}><td colSpan={7}><SkeletonRow /></td></tr>
                  ))
                : filtered.map(row => (
                    <tr
                      key={row.ticker}
                      className="border-b border-slate-800/60 hover:bg-slate-800/30 transition-colors"
                    >
                      <td className="px-4 py-3">
                        <span className="font-mono font-semibold text-sky-400">{row.ticker}</span>
                      </td>
                      <td className="px-4 py-3 text-slate-400 text-xs max-w-[160px] truncate">{row.name}</td>
                      <td className="px-4 py-3">
                        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${sectorBadge(row.sector)}`}>
                          {row.sector}
                        </span>
                      </td>
                      <td className={`px-4 py-3 font-medium tabular-nums ${
                        row.avg_return == null ? 'text-slate-600' :
                        row.avg_return >= 0 ? 'text-emerald-400' : 'text-red-400'
                      }`}>
                        {row.avg_return != null
                          ? `${row.avg_return >= 0 ? '+' : ''}${(row.avg_return * 100).toFixed(3)}%`
                          : '—'}
                      </td>
                      <td className="px-4 py-3 text-slate-300 tabular-nums">
                        {row.volatility != null ? `${(row.volatility * 100).toFixed(2)}%` : '—'}
                      </td>
                      <td className="px-4 py-3">
                        {row.anomaly_count > 0
                          ? <span className="text-red-400 font-semibold">{row.anomaly_count}</span>
                          : <span className="text-slate-600">0</span>}
                      </td>
                      <td className="px-4 py-3">
                        <button
                          onClick={() => navigate(`/prices?ticker=${row.ticker}`)}
                          className="text-slate-600 hover:text-sky-400 transition-colors"
                          title="Open in Price Explorer"
                        >
                          <ExternalLink size={13} />
                        </button>
                      </td>
                    </tr>
                  ))}
            </tbody>
          </table>

          {!tLoad && filtered.length === 0 && (
            <div className="text-center py-10 text-slate-500 text-sm">No tickers match your filters.</div>
          )}
        </div>

        <div className="px-4 py-3 border-t border-slate-800 text-xs text-slate-600">
          {filtered.length} ticker{filtered.length !== 1 ? 's' : ''}
          {sectorFilter || search ? ` (filtered from ${rows.length})` : ''}
        </div>
      </div>
    </div>
  )
}
