/**
 * Tiny in-memory cache for API responses.
 * Prevents re-fetching the same data when switching between pages.
 */

interface CacheEntry<T> {
  data: T
  ts: number
}

const store = new Map<string, CacheEntry<unknown>>()

const TTL: Record<string, number> = {
  '/tickers':             5 * 60_000,   // 5 min — rarely changes
  '/summary':             30_000,       // 30 s  — refreshed on home
  '/sector-performance':  2 * 60_000,   // 2 min
  '/distribution':        2 * 60_000,
  default:                60_000,       // 1 min for everything else
}

function ttlFor(key: string): number {
  for (const [prefix, ms] of Object.entries(TTL)) {
    if (key.startsWith(prefix)) return ms
  }
  return TTL.default
}

export function cacheGet<T>(key: string): T | null {
  const entry = store.get(key) as CacheEntry<T> | undefined
  if (!entry) return null
  if (Date.now() - entry.ts > ttlFor(key)) { store.delete(key); return null }
  return entry.data
}

export function cacheSet<T>(key: string, data: T): void {
  store.set(key, { data, ts: Date.now() })
}

export function cacheInvalidate(prefix: string): void {
  for (const key of store.keys()) {
    if (key.startsWith(prefix)) store.delete(key)
  }
}
