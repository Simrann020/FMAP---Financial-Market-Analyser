WITH tickers AS (
    SELECT DISTINCT ticker FROM {{ ref('stg_prices') }}
),

ticker_meta AS (
    SELECT * FROM (VALUES
        -- Technology
        ('AAPL',     'Apple Inc.',               'Technology',             'NASDAQ'),
        ('MSFT',     'Microsoft Corporation',     'Technology',             'NASDAQ'),
        ('GOOGL',    'Alphabet Inc.',             'Technology',             'NASDAQ'),
        ('AMZN',     'Amazon.com Inc.',           'Technology',             'NASDAQ'),
        ('META',     'Meta Platforms Inc.',       'Technology',             'NASDAQ'),
        ('NVDA',     'NVIDIA Corporation',        'Technology',             'NASDAQ'),
        ('TSLA',     'Tesla Inc.',                'Technology',             'NASDAQ'),
        ('AMD',      'Advanced Micro Devices',    'Technology',             'NASDAQ'),
        ('INTC',     'Intel Corporation',         'Technology',             'NASDAQ'),
        ('CRM',      'Salesforce Inc.',           'Technology',             'NYSE'),
        ('ORCL',     'Oracle Corporation',        'Technology',             'NYSE'),
        ('ADBE',     'Adobe Inc.',                'Technology',             'NASDAQ'),
        ('QCOM',     'Qualcomm Inc.',             'Technology',             'NASDAQ'),
        ('TXN',      'Texas Instruments',         'Technology',             'NASDAQ'),
        ('IBM',      'IBM Corporation',           'Technology',             'NYSE'),
        -- Financials
        ('JPM',      'JPMorgan Chase',            'Financials',             'NYSE'),
        ('BAC',      'Bank of America',           'Financials',             'NYSE'),
        ('GS',       'Goldman Sachs',             'Financials',             'NYSE'),
        ('MS',       'Morgan Stanley',            'Financials',             'NYSE'),
        ('V',        'Visa Inc.',                 'Financials',             'NYSE'),
        ('MA',       'Mastercard Inc.',           'Financials',             'NYSE'),
        ('WFC',      'Wells Fargo',               'Financials',             'NYSE'),
        ('AXP',      'American Express',          'Financials',             'NYSE'),
        ('BLK',      'BlackRock Inc.',            'Financials',             'NYSE'),
        ('C',        'Citigroup Inc.',            'Financials',             'NYSE'),
        -- Healthcare
        ('JNJ',      'Johnson & Johnson',         'Healthcare',             'NYSE'),
        ('UNH',      'UnitedHealth Group',        'Healthcare',             'NYSE'),
        ('PFE',      'Pfizer Inc.',               'Healthcare',             'NYSE'),
        ('ABBV',     'AbbVie Inc.',               'Healthcare',             'NYSE'),
        ('MRK',      'Merck & Co.',               'Healthcare',             'NYSE'),
        ('LLY',      'Eli Lilly and Company',     'Healthcare',             'NYSE'),
        ('AMGN',     'Amgen Inc.',                'Healthcare',             'NASDAQ'),
        -- Consumer
        ('WMT',      'Walmart Inc.',              'Consumer Staples',       'NYSE'),
        ('HD',       'The Home Depot',            'Consumer Discretionary', 'NYSE'),
        ('MCD',      'McDonald''s Corporation',   'Consumer Discretionary', 'NYSE'),
        ('NKE',      'Nike Inc.',                 'Consumer Discretionary', 'NYSE'),
        ('COST',     'Costco Wholesale',          'Consumer Staples',       'NASDAQ'),
        ('SBUX',     'Starbucks Corporation',     'Consumer Discretionary', 'NASDAQ'),
        ('TGT',      'Target Corporation',        'Consumer Discretionary', 'NYSE'),
        ('DIS',      'The Walt Disney Company',   'Communication Services', 'NYSE'),
        -- Energy
        ('XOM',      'Exxon Mobil Corporation',   'Energy',                 'NYSE'),
        ('CVX',      'Chevron Corporation',        'Energy',                 'NYSE'),
        ('COP',      'ConocoPhillips',             'Energy',                 'NYSE'),
        ('SLB',      'SLB (Schlumberger)',          'Energy',                 'NYSE'),
        ('EOG',      'EOG Resources',              'Energy',                 'NYSE'),
        -- Industrials
        ('BA',       'Boeing Company',             'Industrials',            'NYSE'),
        ('HON',      'Honeywell International',    'Industrials',            'NASDAQ'),
        ('CAT',      'Caterpillar Inc.',           'Industrials',            'NYSE'),
        ('GE',       'GE Aerospace',               'Industrials',            'NYSE'),
        ('MMM',      '3M Company',                 'Industrials',            'NYSE'),
        -- Cryptocurrency
        ('BTC-USD',  'Bitcoin',                   'Cryptocurrency',         'Crypto'),
        ('ETH-USD',  'Ethereum',                  'Cryptocurrency',         'Crypto'),
        ('SOL-USD',  'Solana',                    'Cryptocurrency',         'Crypto'),
        ('BNB-USD',  'BNB',                       'Cryptocurrency',         'Crypto'),
        ('XRP-USD',  'XRP',                       'Cryptocurrency',         'Crypto'),
        ('DOGE-USD', 'Dogecoin',                  'Cryptocurrency',         'Crypto'),
        ('ADA-USD',  'Cardano',                   'Cryptocurrency',         'Crypto'),
        ('AVAX-USD', 'Avalanche',                 'Cryptocurrency',         'Crypto'),
        ('MATIC-USD','Polygon',                   'Cryptocurrency',         'Crypto'),
        ('DOT-USD',  'Polkadot',                  'Cryptocurrency',         'Crypto')
    ) AS t(ticker, name, sector, exchange)
)

SELECT
    t.ticker,
    COALESCE(m.name,     t.ticker)   AS name,
    COALESCE(m.sector,   'Unknown')  AS sector,
    COALESCE(m.exchange, 'Unknown')  AS exchange
FROM tickers t
LEFT JOIN ticker_meta m USING (ticker)
