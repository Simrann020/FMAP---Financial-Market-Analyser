"""
Isolation Forest anomaly detector — flags top 1% of bars as anomalies.

Features : daily_return, volume_change_pct, rolling_volatility_20d
Output   : anomaly scores written to fmap_ml.duckdb + logged to MLflow
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb
import mlflow

from ml.mlflow_safe import log_sklearn_model
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

# ── Config ────────────────────────────────────────────────────────────────────

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
FEATURE_COLS = ["daily_return", "volume_change_pct", "rolling_vol_20"]
CONTAMINATION = float(os.getenv("ANOMALY_CONTAMINATION", "0.01"))
N_ESTIMATORS = int(os.getenv("ANOMALY_N_ESTIMATORS", "200"))
MIN_ROWS = 30


def _resolve_gold_db() -> str:
    raw = os.getenv("DBT_DUCKDB_PATH", "fmap_gold.duckdb")
    p = Path(raw)
    if p.is_absolute() and p.exists():
        return str(p)
    if p.exists():
        return str(p.resolve())
    return str(_PROJECT_ROOT / "dbt" / p)


def _resolve_ml_db() -> str:
    raw = os.getenv("FMAP_ML_DB_PATH", "fmap_ml.duckdb")
    p = Path(raw)
    if p.is_absolute():
        return str(p)
    candidate = _PROJECT_ROOT / p
    return str(candidate)


def _setup_mlflow() -> None:
    uri = os.getenv("MLFLOW_TRACKING_URI", str(_PROJECT_ROOT / "mlruns"))
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("fmap_anomaly_detector")


# ── Data loading ──────────────────────────────────────────────────────────────

def load_features(ticker: str) -> pd.DataFrame:
    """
    Load and compute anomaly detection features for one ticker.

    Features
    --------
    daily_return     : pct change from previous close
    volume_change_pct: pct change in volume from previous bar
    rolling_vol_20   : 20-day annualised rolling volatility of log returns
    """
    sql = """
        WITH base AS (
            SELECT
                ticker,
                timestamp,
                trade_date,
                close,
                volume,
                daily_return,
                log_return,
                LAG(volume) OVER (PARTITION BY ticker ORDER BY timestamp) AS prev_volume
            FROM main_marts.fact_prices
            WHERE ticker = ?
            ORDER BY timestamp
        )
        SELECT
            ticker,
            timestamp,
            trade_date,
            close,
            volume,
            daily_return,
            log_return,
            CASE WHEN prev_volume IS NOT NULL AND prev_volume > 0
                 THEN (volume - prev_volume) / prev_volume
                 ELSE NULL
            END AS volume_change_pct,
            STDDEV(log_return) OVER (
                PARTITION BY ticker ORDER BY timestamp
                ROWS BETWEEN 19 PRECEDING AND CURRENT ROW
            ) * SQRT(252) AS rolling_vol_20
        FROM base
        ORDER BY timestamp
    """
    with duckdb.connect(_resolve_gold_db(), read_only=True) as conn:
        return conn.execute(sql, [ticker]).df()


# ── Training + scoring ────────────────────────────────────────────────────────

def train_anomaly_detector(ticker: str) -> dict[str, Any]:
    """
    Fit IsolationForest, score every bar, and persist results to fmap_ml.duckdb.

    Returns a dict with run_id and anomaly summary statistics.
    """
    _setup_mlflow()

    df = load_features(ticker)
    feat_df = df[FEATURE_COLS].dropna()

    if len(feat_df) < MIN_ROWS:
        print(f"[{ticker}] only {len(feat_df)} complete feature rows (need ≥ {MIN_ROWS}). Skipping.")
        return {"ticker": ticker, "skipped": True, "reason": "insufficient_data"}

    scaler = StandardScaler()
    X = scaler.fit_transform(feat_df.values)

    model = IsolationForest(
        n_estimators=N_ESTIMATORS,
        contamination=CONTAMINATION,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(X)

    # Score the full dataset (rows with any NaN feature get score=NaN)
    scores_full = np.full(len(df), np.nan)
    labels_full = np.zeros(len(df), dtype=int)
    valid_idx = df[FEATURE_COLS].dropna().index
    scores_full[valid_idx] = -model.score_samples(X)        # higher = more anomalous
    labels_full[valid_idx] = (model.predict(X) == -1).astype(int)

    df = df.copy()
    df["anomaly_score"] = scores_full
    df["is_anomaly"] = labels_full

    n_anomalies = int(labels_full.sum())
    anomaly_pct = float(n_anomalies / max(len(valid_idx), 1) * 100)

    # Persist to ML DuckDB
    out_df = df[["ticker", "timestamp", "trade_date", "close", "volume",
                 "daily_return", "volume_change_pct", "rolling_vol_20",
                 "anomaly_score", "is_anomaly"]].copy()

    ml_db = _resolve_ml_db()
    with duckdb.connect(ml_db) as conn:
        conn.execute("CREATE SCHEMA IF NOT EXISTS ml")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ml.anomaly_scores (
                ticker          VARCHAR,
                timestamp       TIMESTAMP,
                trade_date      DATE,
                close           DOUBLE,
                volume          DOUBLE,
                daily_return    DOUBLE,
                volume_change_pct DOUBLE,
                rolling_vol_20  DOUBLE,
                anomaly_score   DOUBLE,
                is_anomaly      INTEGER,
                scored_at       TIMESTAMP DEFAULT current_timestamp
            )
        """)
        # Upsert: delete existing rows for this ticker then insert
        conn.execute("DELETE FROM ml.anomaly_scores WHERE ticker = ?", [ticker])
        conn.execute("INSERT INTO ml.anomaly_scores SELECT *, current_timestamp FROM out_df")

    params = {
        "ticker": ticker,
        "n_estimators": N_ESTIMATORS,
        "contamination": CONTAMINATION,
        "n_features": len(FEATURE_COLS),
        "n_samples": len(feat_df),
    }
    with mlflow.start_run(run_name=f"anomaly_{ticker}") as run:
        mlflow.log_params(params)
        mlflow.log_metrics({"n_anomalies": n_anomalies, "anomaly_pct": anomaly_pct})
        log_sklearn_model(
            model,
            name="isolation_forest",
            registered_model_name=f"anomaly_detector_{ticker.replace('-', '_')}",
        )

        print(f"[{ticker}] Anomalies: {n_anomalies}/{len(feat_df)} ({anomaly_pct:.1f}%)  run_id={run.info.run_id}")
        return {
            "ticker": ticker,
            "run_id": run.info.run_id,
            "n_anomalies": n_anomalies,
            "anomaly_pct": anomaly_pct,
        }


def train_all_anomaly_detectors() -> list[dict[str, Any]]:
    tickers = [t.strip().upper() for t in os.getenv("MARKET_TICKERS", "AAPL,BTC-USD").split(",") if t.strip()]
    return [train_anomaly_detector(t) for t in tickers]


def get_anomalies(ticker: str | None = None, limit: int = 100) -> pd.DataFrame:
    """Query anomaly scores from fmap_ml.duckdb."""
    where = f"WHERE ticker = '{ticker}'" if ticker else ""
    sql = f"""
        SELECT * FROM ml.anomaly_scores
        {where}
        ORDER BY anomaly_score DESC
        LIMIT {limit}
    """
    with duckdb.connect(_resolve_ml_db(), read_only=True) as conn:
        return conn.execute(sql).df()


if __name__ == "__main__":
    results = train_all_anomaly_detectors()
    for r in results:
        print(r)
