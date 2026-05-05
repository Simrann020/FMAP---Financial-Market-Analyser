import { TrendingUp, TrendingDown } from 'lucide-react'
import type { TopMover } from '../types'

interface Props {
  movers: TopMover[]
}

function Chip({ m }: { m: TopMover }) {
  const up = m.daily_return_pct >= 0
  return (
    <span className="inline-flex items-center gap-2 px-5 shrink-0">
      <span className="font-mono font-semibold text-slate-200 text-xs">{m.ticker}</span>
      <span className="text-slate-600 text-xs">${m.close.toFixed(2)}</span>
      <span className={`flex items-center gap-0.5 text-xs font-semibold ${up ? 'text-emerald-400' : 'text-red-400'}`}>
        {up ? <TrendingUp size={11} /> : <TrendingDown size={11} />}
        {up ? '+' : ''}{m.daily_return_pct.toFixed(2)}%
      </span>
      <span className="text-slate-800 text-lg">·</span>
    </span>
  )
}

export default function TickerTape({ movers }: Props) {
  if (!movers.length) return null
  // Duplicate the array so the scroll loop is seamless
  const items = [...movers, ...movers, ...movers, ...movers]

  return (
    <div className="ticker-wrap border-b border-slate-800/60 bg-[#080d1a]/90 backdrop-blur-md py-2 text-[11px]">
      <div className="ticker-inner">
        {items.map((m, i) => <Chip key={`${m.ticker}-${i}`} m={m} />)}
      </div>
    </div>
  )
}
