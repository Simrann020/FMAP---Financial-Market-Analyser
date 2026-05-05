export interface Ticker {
  ticker: string
  name: string
  sector: string
  exchange: string
}

export interface TopMover {
  ticker: string
  close: number
  daily_return_pct: number
  sector: string
}

export interface Summary {
  report_date: string
  n_tickers: number
  top_movers: TopMover[]
  anomaly_count_7d: number
}

export interface PriceBar {
  date: string
  open: number
  high: number
  low: number
  close: number
  volume: number
  rsi_14: number | null
  rsi_signal: string | null
  macd: number | null
  macd_signal: number | null
  macd_histogram: number | null
  macd_signal_label: string | null
  bb_upper: number | null
  bb_lower: number | null
  bb_mid: number | null
  ema50: number | null
  ema50_position: string | null
}

export interface ReturnPoint {
  ticker: string
  date: string
  normalized_return: number
}

export interface SectorPerf {
  sector: string
  avg_return: number
  n_tickers: number
}

export interface Correlation {
  tickers: string[]
  matrix: number[][]
}

export interface VolatilityPoint {
  ticker: string
  date: string
  volatility: number
}

export interface DistributionPoint {
  ticker: string
  daily_return: number
}

export interface Prediction {
  ticker: string
  probability_up: number | null
  direction: 'bullish' | 'bearish' | null
  confidence: number | null
  message?: string
}

export interface ShapFeature {
  feature: string
  importance: number
}

export interface ShapResult {
  ticker: string
  features: ShapFeature[]
  error?: string
}

export interface Anomaly {
  ticker: string
  trade_date: string
  close: number
  daily_return: number
  volume_change_pct: number
  rolling_vol_20: number
  anomaly_score: number
}

export interface AnomalyResult {
  days: number
  ticker: string | null
  count: number
  anomalies: Anomaly[]
}
