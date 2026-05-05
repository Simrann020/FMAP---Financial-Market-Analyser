import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { X, CheckCircle, AlertCircle, Info } from 'lucide-react'

type ToastType = 'success' | 'error' | 'info'
interface Toast { id: number; message: string; type: ToastType }

interface ToastCtx { toast: (message: string, type?: ToastType) => void }
const ToastContext = createContext<ToastCtx>({ toast: () => {} })

export function useToast() { return useContext(ToastContext) }

const ICONS = {
  success: <CheckCircle size={15} className="text-emerald-400 shrink-0" />,
  error:   <AlertCircle size={15} className="text-red-400 shrink-0" />,
  info:    <Info        size={15} className="text-sky-400 shrink-0" />,
}

function ToastItem({ toast, onRemove }: { toast: Toast; onRemove: (id: number) => void }) {
  useEffect(() => {
    const t = setTimeout(() => onRemove(toast.id), 4000)
    return () => clearTimeout(t)
  }, [toast.id, onRemove])

  return (
    <div className="flex items-start gap-3 bg-[#1e293b] border border-slate-700 rounded-xl px-4 py-3 shadow-xl min-w-[280px] max-w-sm animate-in slide-in-from-right-4 duration-200">
      {ICONS[toast.type]}
      <span className="text-sm text-slate-200 flex-1">{toast.message}</span>
      <button onClick={() => onRemove(toast.id)} className="text-slate-500 hover:text-slate-300 transition-colors mt-0.5">
        <X size={13} />
      </button>
    </div>
  )
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const counter = useRef(0)

  const remove = useCallback((id: number) => setToasts(t => t.filter(x => x.id !== id)), [])
  const toast  = useCallback((message: string, type: ToastType = 'info') => {
    const id = ++counter.current
    setToasts(t => [...t, { id, message, type }])
  }, [])

  return (
    <ToastContext.Provider value={{ toast }}>
      {children}
      <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2">
        {toasts.map(t => <ToastItem key={t.id} toast={t} onRemove={remove} />)}
      </div>
    </ToastContext.Provider>
  )
}
