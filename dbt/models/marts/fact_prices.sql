WITH prices AS (
    SELECT * FROM {{ ref('stg_prices') }}
),

tickers AS (
    SELECT ticker, name, sector, exchange
    FROM {{ ref('dim_tickers') }}
),

dates AS (
    SELECT date, day_of_week, day_name, week_of_year, month, quarter, year, is_market_day
    FROM {{ ref('dim_dates') }}
)

SELECT
    -- Keys
    p.ticker,
    p.trade_date,
    p.timestamp,

    -- Ticker dimension
    t.name         AS ticker_name,
    t.sector,
    t.exchange,

    -- Date dimension
    d.day_of_week,
    d.day_name,
    d.week_of_year,
    d.month,
    d.quarter,
    d.year,
    d.is_market_day,

    -- OHLCV
    p.open,
    p.high,
    p.low,
    p.close,
    p.volume,

    -- Derived metrics from silver
    p.daily_return,
    p.log_return,
    p.hl_spread,
    p.vwap,

    -- Metadata
    p.event_type,
    p.source,
    p.ingested_at,
    p.processed_at

FROM prices p
LEFT JOIN tickers t ON p.ticker = t.ticker
LEFT JOIN dates   d ON p.trade_date = d.date
