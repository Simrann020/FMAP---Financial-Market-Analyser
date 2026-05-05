import { useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { motion, AnimatePresence } from 'framer-motion'
import {
  LayoutDashboard, LineChart, BrainCircuit, BarChart3,
  AlertTriangle, TrendingUp, Filter, Menu, X, Activity,
} from 'lucide-react'

const links = [
  { to: '/',           label: 'Home',          icon: LayoutDashboard, color: 'text-sky-400' },
  { to: '/overview',   label: 'Overview',       icon: TrendingUp,      color: 'text-emerald-400' },
  { to: '/prices',     label: 'Price Explorer', icon: LineChart,       color: 'text-violet-400' },
  { to: '/screener',   label: 'Screener',       icon: Filter,          color: 'text-amber-400' },
  { to: '/ml',         label: 'ML Insights',    icon: BrainCircuit,    color: 'text-pink-400' },
  { to: '/analytics',  label: 'Analytics',      icon: BarChart3,       color: 'text-cyan-400' },
  { to: '/anomalies',  label: 'Anomalies',      icon: AlertTriangle,   color: 'text-red-400' },
]

function NavLinks({ onNav }: { onNav?: () => void }) {
  const location = useLocation()

  return (
    <nav className="flex-1 px-3 py-4 space-y-0.5 overflow-y-auto">
      {links.map(({ to, label, icon: Icon, color }) => {
        const isActive = to === '/'
          ? location.pathname === '/'
          : location.pathname.startsWith(to)

        return (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            onClick={onNav}
            className="relative flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors group"
          >
            {/* Active background */}
            {isActive && (
              <motion.div
                layoutId="sidebar-active"
                className="absolute inset-0 rounded-xl bg-slate-800/80"
                transition={{ type: 'spring', stiffness: 400, damping: 35 }}
              />
            )}

            {/* Icon */}
            <span className={`relative z-10 transition-colors duration-150 ${isActive ? color : 'text-slate-500 group-hover:text-slate-300'}`}>
              <Icon size={16} />
            </span>

            {/* Label */}
            <span className={`relative z-10 transition-colors duration-150 ${isActive ? 'text-slate-100' : 'text-slate-400 group-hover:text-slate-200'}`}>
              {label}
            </span>

            {/* Active left bar */}
            {isActive && (
              <motion.div
                layoutId="sidebar-bar"
                className={`absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-5 rounded-full ${color.replace('text-', 'bg-')}`}
                transition={{ type: 'spring', stiffness: 400, damping: 35 }}
              />
            )}
          </NavLink>
        )
      })}
    </nav>
  )
}

function Logo() {
  return (
    <div className="flex items-center gap-3">
      <motion.div
        className="w-8 h-8 rounded-xl bg-gradient-to-br from-sky-500 to-blue-600 flex items-center justify-center shrink-0 shadow-lg shadow-sky-500/25"
        whileHover={{ scale: 1.08, rotate: 5 }}
        transition={{ type: 'spring', stiffness: 300 }}
      >
        <Activity size={15} className="text-white" />
      </motion.div>
      <div>
        <div className="text-sm font-bold text-white leading-tight tracking-tight">FMAP</div>
        <div className="text-[10px] text-slate-500 font-medium">Market Analytics</div>
      </div>
    </div>
  )
}

function DesktopSidebar() {
  return (
    <aside className="hidden lg:flex fixed left-0 top-0 h-screen w-56 bg-[#080e1c] border-r border-slate-800/60 flex-col z-40">
      {/* Top gradient accent */}
      <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-sky-500/30 to-transparent" />

      <div className="px-5 py-6 border-b border-slate-800/60">
        <Logo />
      </div>

      <NavLinks />

      <div className="px-5 py-4 border-t border-slate-800/60 space-y-1">
        <div className="flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
          <span className="text-[10px] text-slate-500">Live data connected</span>
        </div>
        <div className="text-[10px] text-slate-700">Powered by FastAPI · DuckDB</div>
      </div>
    </aside>
  )
}

function MobileSidebar() {
  const [open, setOpen] = useState(false)

  return (
    <>
      <motion.button
        onClick={() => setOpen(true)}
        className="lg:hidden fixed top-4 left-4 z-50 p-2 rounded-xl bg-[#080e1c] border border-slate-800 text-slate-400"
        whileHover={{ scale: 1.05 }}
        whileTap={{ scale: 0.95 }}
      >
        <Menu size={18} />
      </motion.button>

      <AnimatePresence>
        {open && (
          <>
            <motion.div
              key="backdrop"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="lg:hidden fixed inset-0 z-40 bg-black/70 backdrop-blur-sm"
              onClick={() => setOpen(false)}
            />
            <motion.aside
              key="drawer"
              initial={{ x: '-100%' }}
              animate={{ x: 0 }}
              exit={{ x: '-100%' }}
              transition={{ type: 'spring', stiffness: 300, damping: 30 }}
              className="lg:hidden fixed left-0 top-0 h-screen w-56 bg-[#080e1c] border-r border-slate-800/60 flex flex-col z-50"
            >
              <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-sky-500/30 to-transparent" />
              <div className="px-5 py-6 border-b border-slate-800/60 flex items-center justify-between">
                <Logo />
                <button onClick={() => setOpen(false)} className="text-slate-500 hover:text-slate-300 transition-colors">
                  <X size={16} />
                </button>
              </div>
              <NavLinks onNav={() => setOpen(false)} />
              <div className="px-5 py-4 border-t border-slate-800/60">
                <div className="flex items-center gap-1.5">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  <span className="text-[10px] text-slate-500">Live data connected</span>
                </div>
              </div>
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </>
  )
}

export default function Sidebar() {
  return (
    <>
      <DesktopSidebar />
      <MobileSidebar />
    </>
  )
}
