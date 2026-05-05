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
export FMAP_ML_DB_PATH="${FMAP_ML_DB_PATH:-fmap_ml.duckdb}"
export REPORT_OUTPUT_DIR="${REPORT_OUTPUT_DIR:-reports}"

echo "Phase 7 — Daily market brief"
echo "  Gold DuckDB  : $DBT_DUCKDB_PATH"
echo "  ML DuckDB    : $FMAP_ML_DB_PATH"
echo "  Output dir   : $REPORT_OUTPUT_DIR"
echo "  OpenAI model : ${OPENAI_MODEL:-gpt-4o-mini}"
echo ""

python -m reporting.daily_brief
