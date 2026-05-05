WITH RECURSIVE

-- ── Base data from fact_prices ────────────────────────────────────────────
base AS (
    SELECT
        ticker,
        trade_date,
        timestamp,
        open,
        high,
        low,
        close,
        volume,
        daily_return,
        log_return,
        vwap,
        hl_spread
    FROM {{ ref('fact_prices') }}
),

-- Row number per ticker ordered by time — used as join key in recursive CTEs
numbered AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY timestamp) AS rn
    FROM base
),

-- ── Bollinger Bands — 20-day SMA ± 2σ (pure window functions, no recursion) ──
bollinger AS (
    SELECT
        ticker,
        timestamp,
        AVG(close)        OVER w20                              AS bb_mid,
        AVG(close)        OVER w20 + 2 * STDDEV_SAMP(close) OVER w20 AS bb_upper,
        AVG(close)        OVER w20 - 2 * STDDEV_SAMP(close) OVER w20 AS bb_lower
    FROM numbered
    WINDOW w20 AS (
        PARTITION BY ticker ORDER BY timestamp
        ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
    )
),

-- ── RSI(14) — Wilder smoothing ────────────────────────────────────────────
price_changes AS (
    SELECT
        ticker, timestamp, rn,
        close - LAG(close) OVER (PARTITION BY ticker ORDER BY timestamp) AS chg
    FROM numbered
),

gains_losses AS (
    SELECT
        ticker, timestamp, rn,
        GREATEST(chg, 0.0)     AS gain,
        ABS(LEAST(chg, 0.0))   AS loss
    FROM price_changes
),

-- Seed: SMA of first 14 gains/losses (rn = 14)
rsi_seed AS (
    SELECT
        ticker, timestamp, rn, gain, loss,
        AVG(gain) OVER (
            PARTITION BY ticker ORDER BY timestamp
            ROWS BETWEEN 13 PRECEDING AND CURRENT ROW
        ) AS avg_gain,
        AVG(loss) OVER (
            PARTITION BY ticker ORDER BY timestamp
            ROWS BETWEEN 13 PRECEDING AND CURRENT ROW
        ) AS avg_loss
    FROM gains_losses
),

-- Recursive Wilder smoothing: avg_gain = (prev * 13 + current_gain) / 14
rsi_wilder AS (
    SELECT ticker, timestamp, rn, gain, loss, avg_gain, avg_loss
    FROM rsi_seed
    WHERE rn = 14

    UNION ALL

    SELECT
        gl.ticker, gl.timestamp, gl.rn, gl.gain, gl.loss,
        (rw.avg_gain * 13 + gl.gain) / 14,
        (rw.avg_loss * 13 + gl.loss) / 14
    FROM gains_losses gl
    JOIN rsi_wilder rw
      ON gl.ticker = rw.ticker AND gl.rn = rw.rn + 1
),

-- ── EMA(12) for MACD ─────────────────────────────────────────────────────
ema12_seed AS (
    SELECT ticker, timestamp, rn,
        AVG(close) OVER (
            PARTITION BY ticker ORDER BY timestamp
            ROWS BETWEEN 11 PRECEDING AND CURRENT ROW
        ) AS sma
    FROM numbered
),

ema12 AS (
    SELECT ticker, timestamp, rn, sma AS ema12
    FROM ema12_seed WHERE rn = 12

    UNION ALL

    SELECT n.ticker, n.timestamp, n.rn,
        n.close * (2.0 / 13.0) + e.ema12 * (11.0 / 13.0)
    FROM numbered n
    JOIN ema12 e ON n.ticker = e.ticker AND n.rn = e.rn + 1
),

-- ── EMA(26) for MACD ─────────────────────────────────────────────────────
ema26_seed AS (
    SELECT ticker, timestamp, rn,
        AVG(close) OVER (
            PARTITION BY ticker ORDER BY timestamp
            ROWS BETWEEN 25 PRECEDING AND CURRENT ROW
        ) AS sma
    FROM numbered
),

ema26 AS (
    SELECT ticker, timestamp, rn, sma AS ema26
    FROM ema26_seed WHERE rn = 26

    UNION ALL

    SELECT n.ticker, n.timestamp, n.rn,
        n.close * (2.0 / 27.0) + e.ema26 * (25.0 / 27.0)
    FROM numbered n
    JOIN ema26 e ON n.ticker = e.ticker AND n.rn = e.rn + 1
),

-- ── EMA(50) ───────────────────────────────────────────────────────────────
ema50_seed AS (
    SELECT ticker, timestamp, rn,
        AVG(close) OVER (
            PARTITION BY ticker ORDER BY timestamp
            ROWS BETWEEN 49 PRECEDING AND CURRENT ROW
        ) AS sma
    FROM numbered
),

ema50 AS (
    SELECT ticker, timestamp, rn, sma AS ema50
    FROM ema50_seed WHERE rn = 50

    UNION ALL

    SELECT n.ticker, n.timestamp, n.rn,
        n.close * (2.0 / 51.0) + e.ema50 * (49.0 / 51.0)
    FROM numbered n
    JOIN ema50 e ON n.ticker = e.ticker AND n.rn = e.rn + 1
),

-- ── MACD line = EMA12 − EMA26 ─────────────────────────────────────────────
macd_line AS (
    SELECT
        e12.ticker,
        e12.timestamp,
        e12.ema12,
        e26.ema26,
        e12.ema12 - e26.ema26                                   AS macd,
        -- Sequential row number within MACD results (starts at rn=26)
        ROW_NUMBER() OVER (PARTITION BY e12.ticker ORDER BY e12.timestamp) AS macd_rn
    FROM ema12 e12
    JOIN ema26 e26 ON e12.ticker = e26.ticker AND e12.timestamp = e26.timestamp
),

-- ── Signal line = EMA(9) of MACD ─────────────────────────────────────────
signal_seed AS (
    SELECT
        ticker, timestamp, macd_rn, macd, ema12, ema26,
        AVG(macd) OVER (
            PARTITION BY ticker ORDER BY timestamp
            ROWS BETWEEN 8 PRECEDING AND CURRENT ROW
        ) AS sma9
    FROM macd_line
),

signal_line AS (
    SELECT ticker, timestamp, macd_rn, macd, ema12, ema26, sma9 AS macd_signal
    FROM signal_seed WHERE macd_rn = 9

    UNION ALL

    SELECT
        ml.ticker, ml.timestamp, ml.macd_rn, ml.macd, ml.ema12, ml.ema26,
        ml.macd * (2.0 / 10.0) + sl.macd_signal * (8.0 / 10.0)
    FROM macd_line ml
    JOIN signal_line sl ON ml.ticker = sl.ticker AND ml.macd_rn = sl.macd_rn + 1
),

-- ── Final assembly ────────────────────────────────────────────────────────
rsi_final AS (
    SELECT
        ticker, timestamp,
        CASE
            WHEN avg_loss = 0 THEN 100.0
            ELSE 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
        END AS rsi_14
    FROM rsi_wilder
)

SELECT
    b.ticker,
    b.trade_date,
    b.timestamp,
    b.open,
    b.high,
    b.low,
    b.close,
    b.volume,
    b.daily_return,
    b.log_return,
    b.vwap,
    b.hl_spread,

    -- Bollinger Bands
    bb.bb_mid,
    bb.bb_upper,
    bb.bb_lower,
    bb.bb_upper - bb.bb_lower                                  AS bb_bandwidth,

    -- RSI
    rsi.rsi_14,
    CASE
        WHEN rsi.rsi_14 >= 70 THEN 'overbought'
        WHEN rsi.rsi_14 <= 30 THEN 'oversold'
        ELSE 'neutral'
    END                                                         AS rsi_signal,

    -- MACD
    sl.ema12,
    sl.ema26,
    sl.macd                                                     AS macd,
    sl.macd_signal,
    sl.macd - sl.macd_signal                                   AS macd_histogram,
    CASE
        WHEN sl.macd > sl.macd_signal THEN 'bullish'
        WHEN sl.macd < sl.macd_signal THEN 'bearish'
        ELSE 'neutral'
    END                                                         AS macd_signal_label,

    -- EMA(50)
    e50.ema50,
    CASE
        WHEN b.close > e50.ema50 THEN 'above_ema50'
        WHEN b.close < e50.ema50 THEN 'below_ema50'
        ELSE 'at_ema50'
    END                                                         AS ema50_position

FROM base b
LEFT JOIN bollinger   bb  ON b.ticker = bb.ticker  AND b.timestamp = bb.timestamp
LEFT JOIN rsi_final   rsi ON b.ticker = rsi.ticker AND b.timestamp = rsi.timestamp
LEFT JOIN signal_line sl  ON b.ticker = sl.ticker  AND b.timestamp = sl.timestamp
LEFT JOIN ema50       e50 ON b.ticker = e50.ticker AND b.timestamp = e50.timestamp
