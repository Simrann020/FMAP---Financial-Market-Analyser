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

# DuckDB connects to MinIO directly; needs host-facing endpoint
export MINIO_ENDPOINT="${MINIO_ENDPOINT:-localhost:9000}"
export DBT_DUCKDB_PATH="${DBT_DUCKDB_PATH:-$(pwd)/fmap_gold.duckdb}"
SILVER_DELTA_PATH="${SILVER_DELTA_PATH:-s3://market-lake/silver/prices/}"

echo "Running Phase 4 — dbt gold layer"
echo "  DuckDB path : $DBT_DUCKDB_PATH"
echo "  MinIO       : $MINIO_ENDPOINT"
echo "  Silver path : $SILVER_DELTA_PATH (dbt var silver_path in dbt/dbt_project.yml)"
echo ""

cd dbt

echo "▶ dbt deps"
dbt deps --profiles-dir .

echo "▶ dbt run"
dbt run --profiles-dir . --target dev

echo "▶ dbt test"
dbt test --profiles-dir . --target dev

echo ""
echo "Phase 4 complete. Gold DuckDB: $DBT_DUCKDB_PATH"
