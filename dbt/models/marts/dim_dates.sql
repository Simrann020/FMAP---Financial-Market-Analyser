WITH date_bounds AS (
    SELECT
        MIN(trade_date) AS min_date,
        MAX(trade_date) AS max_date
    FROM {{ ref('stg_prices') }}
),

date_spine AS (
    SELECT UNNEST(
        generate_series(
            (SELECT min_date FROM date_bounds),
            (SELECT max_date FROM date_bounds),
            INTERVAL '1 day'
        )
    )::DATE AS date
)

SELECT
    date,
    DAYOFWEEK(date)                          AS day_of_week,      -- 0=Sun … 6=Sat
    DAYNAME(date)                            AS day_name,
    WEEKOFYEAR(date)                         AS week_of_year,
    MONTH(date)                              AS month,
    MONTHNAME(date)                          AS month_name,
    QUARTER(date)                            AS quarter,
    YEAR(date)                               AS year,
    -- Market day = Mon–Fri (ignores public holidays)
    DAYOFWEEK(date) NOT IN (0, 6)            AS is_market_day
FROM date_spine
