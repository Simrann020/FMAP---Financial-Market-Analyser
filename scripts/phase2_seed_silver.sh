#!/usr/bin/env bash
# Seed the silver Delta table from local data/historical/*.parquet files.
# Bypasses Kafka/bronze and the 7-day temporal filter so the full history
# is immediately available for dbt and ML training.
set -euo pipefail

cd "$(dirname "$0")/.."

export MINIO_ENDPOINT="${MINIO_ENDPOINT:-localhost:9000}"
export MINIO_ROOT_USER="${MINIO_ROOT_USER:-minioadmin}"
export MINIO_ROOT_PASSWORD="${MINIO_ROOT_PASSWORD:-minioadmin123}"
export SILVER_DELTA_PATH="${SILVER_DELTA_PATH:-s3://market-lake/silver/prices/}"
export HISTORICAL_OUTPUT_DIR="${HISTORICAL_OUTPUT_DIR:-data/historical}"

echo "Phase 2 — seed silver from local Parquet"
echo "  MinIO       : $MINIO_ENDPOINT"
echo "  Silver path : $SILVER_DELTA_PATH"
echo "  Parquet dir : $HISTORICAL_OUTPUT_DIR"
echo ""

python ingestion/seed_silver_from_parquet.py
