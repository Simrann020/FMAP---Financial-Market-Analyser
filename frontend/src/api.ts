import type {
  Summary, Ticker, PriceBar, ReturnPoint, SectorPerf,
  Correlation, VolatilityPoint, DistributionPoint,
  Prediction, ShapResult, AnomalyResult,
} from './types'
import { cacheGet, cacheSet } from './lib/cache'

/** Build request URL. Local dev: same-origin `/api/...` (Vite proxy → FastAPI). Production: set `VITE_API_URL` to your Render API origin (no trailing slash). */
function apiUrl(path: string): URL {
  const p = path.startsWith('/') ? path : `/${path}`
  const remote = (import.meta.env.VITE_API_URL as string | undefined)?.trim().replace(/\/$/, '')
  if (remote) return new URL(p, `${remote}/`)
  return new URL(`/api${p}`, window.location.origin)
}

async function get<T>(path: string, params?: Record<string, string | number>): Promise<T> {
  const url = apiUrl(path)
  if (params) {
    Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, String(v)))
  }
  const key = url.pathname + url.search

  const cached = cacheGet<T>(key)
  if (cached !== null) return cached

  const res = await fetch(url.toString())
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail ?? res.statusText)
  }
  const data: T = await res.json()
  cacheSet(key, data)
  return data
}

export const api = {
  health:       ()                                           => get<Record<string, string>>('/health'),
  summary:      ()                                           => get<Summary>('/summary'),
  tickers:      ()                                           => get<Ticker[]>('/tickers'),
  prices:       (ticker: string, start: string, end: string) => get<PriceBar[]>('/prices', { ticker, start_date: start, end_date: end }),
  returns:      (days: number)                               => get<ReturnPoint[]>('/returns', { days }),
  sectorPerf:   ()                                           => get<SectorPerf[]>('/sector-performance'),
  correlation:  (window: number)                             => get<Correlation>('/correlation', { window }),
  volatility:   (window: number)                             => get<VolatilityPoint[]>('/volatility', { window }),
  distribution: ()                                           => get<DistributionPoint[]>('/distribution'),
  predict:      (ticker: string)                             => get<Prediction>('/predict', { ticker }),
  shap:         (ticker: string)                             => get<ShapResult>('/shap', { ticker }),
  anomalies:    (days: number, ticker?: string)              => get<AnomalyResult>('/anomalies', ticker ? { days, ticker } : { days }),
}
