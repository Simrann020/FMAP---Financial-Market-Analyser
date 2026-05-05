#!/usr/bin/env bash
set -euo pipefail

if [[ -f ".env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
else
  echo ".env file not found. Run: cp .env.example .env"
  exit 1
fi

export DBT_DUCKDB_PATH="${DBT_DUCKDB_PATH:-dbt/fmap_gold.duckdb}"

echo "Phase 5 — Analytics smoke-test"
echo "  DuckDB: $DBT_DUCKDB_PATH"
echo ""

python - <<'EOF'
import os, sys
sys.path.insert(0, ".")
from analytics.market_analysis import returns_stats, rolling_correlation, volatility_regimes

tickers = [t.strip() for t in os.getenv("MARKET_TICKERS", "AAPL,BTC-USD").split(",") if t.strip()]

print("── returns_stats ───────────────────────────────")
for t in tickers:
    stats = returns_stats(t)
    print(f"  {t}: {stats}")

print("\n── rolling_correlation ─────────────────────────")
corr = rolling_correlation(tickers, window=2)
if corr.empty:
    print("  (insufficient data for rolling correlation window — need more rows)")
else:
    print(corr.tail(5).to_string(index=False))

print("\n── volatility_regimes ──────────────────────────")
for t in tickers:
    vol = volatility_regimes(t, window=2)
    if vol.empty:
        print(f"  {t}: (no data)")
    else:
        print(f"  {t}: {len(vol)} rows, regimes: {vol['regime'].value_counts().to_dict()}")

print("\nPhase 5 analytics module OK.")
print("Note: trend_decomposition (Prophet) requires ≥ 30 rows per ticker.")
print("Seed more data with: python ingestion/historical_loader.py")
EOF
