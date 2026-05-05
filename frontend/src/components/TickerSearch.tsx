import { useState, useRef, useEffect } from 'react'
import { Search, ChevronDown } from 'lucide-react'
import type { Ticker } from '../types'

interface Props {
  tickers: Ticker[]
  value: string
  onChange: (ticker: string) => void
  className?: string
}

export default function TickerSearch({ tickers, value, onChange, className = '' }: Props) {
  const [open, setOpen]       = useState(false)
  const [query, setQuery]     = useState('')
  const inputRef              = useRef<HTMLInputElement>(null)
  const containerRef          = useRef<HTMLDivElement>(null)

  const selected = tickers.find(t => t.ticker === value)
  const filtered = query.trim()
    ? tickers.filter(t =>
        t.ticker.toLowerCase().includes(query.toLowerCase()) ||
        t.name.toLowerCase().includes(query.toLowerCase()) ||
        t.sector.toLowerCase().includes(query.toLowerCase())
      )
    : tickers

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
        setQuery('')
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  function select(ticker: string) {
    onChange(ticker)
    setOpen(false)
    setQuery('')
  }

  return (
    <div ref={containerRef} className={`relative ${className}`}>
      {/* Trigger */}
      <button
        type="button"
        onClick={() => { setOpen(o => !o); setTimeout(() => inputRef.current?.focus(), 50) }}
        className="flex items-center gap-2 bg-[#0f172a] border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-200 hover:border-sky-500/50 transition-colors w-full min-w-[200px]"
      >
        <span className="flex-1 text-left">
          {selected ? (
            <span>
              <span className="font-semibold text-sky-400">{selected.ticker}</span>
              <span className="text-slate-500 ml-1.5 text-xs">{selected.name}</span>
            </span>
          ) : (
            <span className="text-slate-500">Select ticker…</span>
          )}
        </span>
        <ChevronDown size={14} className={`text-slate-500 transition-transform ${open ? 'rotate-180' : ''}`} />
      </button>

      {/* Dropdown */}
      {open && (
        <div className="absolute z-50 top-full mt-1 left-0 w-72 bg-[#0f172a] border border-slate-700 rounded-xl shadow-2xl overflow-hidden">
          {/* Search input */}
          <div className="flex items-center gap-2 px-3 py-2.5 border-b border-slate-800">
            <Search size={13} className="text-slate-500 shrink-0" />
            <input
              ref={inputRef}
              type="text"
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder="Search ticker or name…"
              className="bg-transparent border-none outline-none text-sm text-slate-200 placeholder-slate-600 w-full"
            />
          </div>

          {/* Options list */}
          <div className="max-h-64 overflow-y-auto">
            {filtered.length === 0 ? (
              <div className="px-4 py-3 text-sm text-slate-500">No results</div>
            ) : (
              filtered.map(t => (
                <button
                  key={t.ticker}
                  type="button"
                  onClick={() => select(t.ticker)}
                  className={`w-full flex items-center gap-3 px-4 py-2.5 text-left hover:bg-sky-500/10 transition-colors ${
                    t.ticker === value ? 'bg-sky-500/10' : ''
                  }`}
                >
                  <span className="font-mono text-sm font-semibold text-sky-400 w-16 shrink-0">{t.ticker}</span>
                  <span className="text-xs text-slate-400 flex-1 truncate">{t.name}</span>
                  <span className="text-[10px] text-slate-600 shrink-0">{t.sector}</span>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
