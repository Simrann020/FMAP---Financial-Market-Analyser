import { motion } from 'framer-motion'

function Pulse({ className, style }: { className?: string; style?: React.CSSProperties }) {
  return (
    <motion.div
      className={`rounded-lg animate-shimmer ${className ?? ''}`}
      style={style}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.3 }}
    />
  )
}

export function SkeletonCard({ className = '' }: { className?: string }) {
  return (
    <div className={`rounded-2xl bg-[#0c1525] border border-slate-800/60 p-5 space-y-3 overflow-hidden relative ${className}`}>
      <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-slate-700/30 to-transparent" />
      <Pulse className="h-3 w-20" />
      <Pulse className="h-7 w-28" />
      <Pulse className="h-2.5 w-16" />
    </div>
  )
}

export function SkeletonChart({ height = 320 }: { height?: number }) {
  return (
    <div className="rounded-2xl bg-[#0c1525] border border-slate-800/60 p-5 space-y-4" style={{ height: height + 48 }}>
      <Pulse className="h-4 w-32" />
      <div className="flex items-end gap-2" style={{ height }}>
        {[65, 45, 80, 55, 90, 40, 70, 85, 60, 75, 50, 88].map((h, i) => (
          <Pulse key={i} className="flex-1" style={{ height: `${h}%` }} />
        ))}
      </div>
    </div>
  )
}

export function SkeletonRow() {
  return (
    <div className="flex items-center gap-4 px-4 py-3 border-b border-slate-800/50">
      <Pulse className="h-3 w-14" />
      <Pulse className="h-3 w-28 flex-1" />
      <Pulse className="h-3 w-20" />
      <Pulse className="h-3 w-16" />
      <Pulse className="h-3 w-14" />
    </div>
  )
}
