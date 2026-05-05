{{
    config(materialized='view')
}}

SELECT
    ticker,
    event_type,
    CAST(timestamp AS TIMESTAMP) AS timestamp,
    CAST(trade_date AS DATE)     AS trade_date,
    CAST(open    AS DOUBLE)      AS open,
    CAST(high    AS DOUBLE)      AS high,
    CAST(low     AS DOUBLE)      AS low,
    CAST(close   AS DOUBLE)      AS close,
    CAST(volume  AS DOUBLE)      AS volume,
    daily_return,
    log_return,
    hl_spread,
    vwap,
    source,
    ingested_at,
    processed_at
FROM delta_scan('{{ var("silver_path") }}')
WHERE close IS NOT NULL
  AND volume IS NOT NULL
  AND volume > 0
