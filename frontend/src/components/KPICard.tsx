import { useEffect, useRef, useState } from 'react'
import { motion } from 'framer-motion'

interface KPICardProps {
  label: string
  value: string | number
  sub?: string
  trend?: 'up' | 'down' | 'neutral'
  icon?: React.ReactNode
  color?: 'sky' | 'emerald' | 'red' | 'purple' | 'amber'
}

/** Animates from 0 to `target` over ~1 second when first mounted */
function CountUp({ target }: { target: number }) {
  const [count, setCount] = useState(0)
  const rafRef = useRef<number>(0)

  useEffect(() => {
    const duration = 900
    const start    = performance.now()
    const tick = (now: number) => {
      const elapsed = Math.min((now - start) / duration, 1)
      const eased   = 1 - Math.pow(1 - elapsed, 3)
      setCount(Math.round(eased * target))
      if (elapsed < 1) rafRef.current = requestAnimationFrame(tick)
    }
    rafRef.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(rafRef.current)
  }, [target])

  return <>{count.toLocaleString()}</>
}

const ACCENT: Record<string, { ring: string; icon: string; glow: string }> = {
  sky:     { ring: 'border-sky-500/20',     icon: 'bg-sky-500/10 text-sky-400',     glow: 'shadow-sky-500/10' },
  emerald: { ring: 'border-emerald-500/20', icon: 'bg-emerald-500/10 text-emerald-400', glow: 'shadow-emerald-500/10' },
  red:     { ring: 'border-red-500/20',     icon: 'bg-red-500/10 text-red-400',     glow: 'shadow-red-500/10' },
  purple:  { ring: 'border-purple-500/20',  icon: 'bg-purple-500/10 text-purple-400',  glow: 'shadow-purple-500/10' },
  amber:   { ring: 'border-amber-500/20',   icon: 'bg-amber-500/10 text-amber-400',   glow: 'shadow-amber-500/10' },
}

export default function KPICard({ label, value, sub, trend, icon, color = 'sky' }: KPICardProps) {
  const accent = ACCENT[color]
  const trendColor =
    trend === 'up' ? 'text-emerald-400' : trend === 'down' ? 'text-red-400' : 'text-slate-400'
  const trendArrow = trend === 'up' ? '▲' : trend === 'down' ? '▼' : ''
  const isNumber   = typeof value === 'number'

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: 'easeOut' }}
      whileHover={{ y: -3, transition: { duration: 0.15 } }}
      className={`relative rounded-2xl bg-[#0c1525] border ${accent.ring} p-5 flex flex-col gap-2
        shadow-lg ${accent.glow} overflow-hidden cursor-default`}
    >
      {/* Subtle top gradient stripe */}
      <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-sky-500/30 to-transparent" />

      <div className="flex items-center justify-between">
        <span className="text-[10px] font-semibold text-slate-500 uppercase tracking-widest">{label}</span>
        {icon && (
          <span className={`w-7 h-7 rounded-lg flex items-center justify-center text-sm ${accent.icon}`}>
            {icon}
          </span>
        )}
      </div>

      <div className="text-2xl font-bold text-white tracking-tight">
        {isNumber ? <CountUp target={value as number} /> : value}
      </div>

      {sub && (
        <div className={`text-xs font-semibold ${trendColor} flex items-center gap-1`}>
          {trendArrow && <span>{trendArrow}</span>}
          {sub}
        </div>
      )}
    </motion.div>
  )
}
