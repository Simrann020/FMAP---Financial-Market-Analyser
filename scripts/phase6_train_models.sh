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
export MLFLOW_TRACKING_URI="${MLFLOW_TRACKING_URI:-mlruns}"

echo "Phase 6 — ML training"
echo "  Gold DuckDB : $DBT_DUCKDB_PATH"
echo "  ML DuckDB   : $FMAP_ML_DB_PATH"
echo "  MLflow URI  : $MLFLOW_TRACKING_URI"
echo ""

echo "▶ Training LSTM direction classifier..."
python -m ml.lstm_model

echo ""
echo "▶ Training Isolation Forest anomaly detector..."
python -m ml.anomaly_detector

echo ""
echo "▶ Running SHAP explainer..."
python -m ml.shap_explainer

echo ""
echo "Phase 6 complete."
echo "View experiments: mlflow ui --backend-store-uri $MLFLOW_TRACKING_URI"
