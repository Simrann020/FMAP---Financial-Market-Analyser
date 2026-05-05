"""
FastAPI serving layer for the Financial Market Analytics Platform.

Endpoints
---------
GET /health
GET /summary
GET /tickers
GET /prices?ticker&start_date&end_date
GET /returns?days
GET /sector-performance
GET /correlation?window
GET /volatility?window
GET /distribution
GET /predict?ticker
GET /anomalies?ticker&days
GET /shap?ticker
"""

from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

app = FastAPI(
    title="FMAP API",
    description="Financial Market Analytics Platform",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

_DIST = _PROJECT_ROOT / "frontend" / "dist"


# ── DB helpers ────────────────────────────────────────────────────────────────

def _gold_db() -> str:
    raw = os.getenv("DBT_DUCKDB_PATH", "fmap_gold.duckdb")
    p = Path(raw)
    if p.is_absolute() and p.exists():
        return str(p)
    if p.exists():
        return str(p.resolve())
    return str(_PROJECT_ROOT / "dbt" / p)


def _ml_db() -> str:
    raw = os.getenv("FMAP_ML_DB_PATH", "fmap_ml.duckdb")
    p = Path(raw)
    if p.is_absolute():
        return str(p)
    candidate = _PROJECT_ROOT / raw
    return str(candidate) if candidate.exists() else str(p.resolve())


def _gold(sql: str, params: list | None = None) -> pd.DataFrame:
    with duckdb.connect(_gold_db(), read_only=True) as conn:
        return conn.execute(sql, params or []).df()


def _ml_q(sql: str, params: list | None = None) -> pd.DataFrame:
    with duckdb.connect(_ml_db(), read_only=True) as conn:
        return conn.execute(sql, params or []).df()


# ── /health ───────────────────────────────────────────────────────────────────

@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "gold_db": "available" if Path(_gold_db()).exists() else "missing",
        "ml_db":   "available" if Path(_ml_db()).exists()   else "missing",
    }


# ── /summary ──────────────────────────────────────────────────────────────────

@app.get("/summary")
def summary() -> dict[str, Any]:
    try:
        latest_date = _gold("SELECT MAX(trade_date) FROM main_marts.fact_prices").iloc[0, 0]
        top_movers  = _gold("""
            SELECT ticker, close, ROUND(daily_return,2) AS daily_return_pct, sector
            FROM main_marts.fact_prices
            WHERE trade_date = ?
            ORDER BY ABS(daily_return) DESC NULLS LAST LIMIT 5
        """, [latest_date]).to_dict("records")
        n_tickers = int(_gold("SELECT COUNT(DISTINCT ticker) FROM main_marts.fact_prices").iloc[0, 0])
    except Exception as exc:
        raise HTTPException(503, f"Gold DB unavailable: {exc}") from exc

    anomaly_count = 0
    try:
        anomaly_count = int(_ml_q("""
            SELECT COUNT(*) FROM ml.anomaly_scores
            WHERE trade_date >= current_date - INTERVAL '7 days' AND is_anomaly = 1
        """).iloc[0, 0])
    except Exception:
        pass

    return {
        "report_date":       str(latest_date),
        "n_tickers":         n_tickers,
        "top_movers":        top_movers,
        "anomaly_count_7d":  anomaly_count,
    }


# ── /tickers ──────────────────────────────────────────────────────────────────

@app.get("/tickers")
def list_tickers() -> list[dict[str, str]]:
    try:
        df = _gold("""
            SELECT ticker, name, sector, exchange
            FROM main_marts.dim_tickers
            ORDER BY sector, ticker
        """)
        return df.to_dict("records")
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc


# ── /prices ───────────────────────────────────────────────────────────────────

@app.get("/prices")
def prices(
    ticker:     str = Query(...),
    start_date: str = Query(str(date.today() - timedelta(days=365))),
    end_date:   str = Query(str(date.today())),
) -> list[dict[str, Any]]:
    try:
        df = _gold("""
            SELECT trade_date AS date,
                   open, high, low, close, volume,
                   rsi_14, rsi_signal,
                   macd, macd_signal, macd_histogram, macd_signal_label,
                   bb_upper, bb_lower, bb_mid, bb_bandwidth,
                   ema12, ema26, ema50, ema50_position
            FROM main_reporting.mart_technical_indicators
            WHERE ticker = ? AND trade_date BETWEEN ? AND ?
            ORDER BY trade_date
        """, [ticker.upper(), start_date, end_date])
        return df.to_dict("records")
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc


# ── /returns ──────────────────────────────────────────────────────────────────

@app.get("/returns")
def returns(days: int = Query(30, ge=7, le=365)) -> list[dict[str, Any]]:
    try:
        # DuckDB + bound params with ``INTERVAL ? DAY`` often returns empty or errors; pass a cutoff date explicitly.
        cutoff = date.today() - timedelta(days=days)
        df = _gold("""
            SELECT ticker, trade_date AS date, close
            FROM main_marts.fact_prices
            WHERE trade_date >= CAST(? AS DATE)
            ORDER BY ticker, trade_date
        """, [cutoff.isoformat()])
        if df.empty:
            return []
        rows = []
        for ticker, grp in df.groupby("ticker"):
            grp = grp.sort_values("date")
            base = grp["close"].iloc[0]
            if base and base != 0:
                grp = grp.copy()
                grp["normalized_return"] = (grp["close"] / base - 1) * 100
                rows.extend(grp[["ticker", "date", "normalized_return"]].to_dict("records"))
        return rows
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc


# ── /sector-performance ───────────────────────────────────────────────────────

@app.get("/sector-performance")
def sector_performance() -> list[dict[str, Any]]:
    try:
        latest = _gold("SELECT MAX(trade_date) FROM main_marts.fact_prices").iloc[0, 0]
        # daily_return is stored as percent points (*100 in silver). Use median so one bad tick doesn't distort sectors.
        df = _gold("""
            SELECT sector,
                   ROUND(median(daily_return), 3) AS avg_return,
                   COUNT(DISTINCT ticker)          AS n_tickers
            FROM main_marts.fact_prices
            WHERE trade_date = ?
            GROUP BY sector ORDER BY avg_return DESC
        """, [latest])
        return df.to_dict("records")
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc


# ── /correlation ──────────────────────────────────────────────────────────────

@app.get("/correlation")
def correlation(window: int = Query(30, ge=10, le=252)) -> dict[str, Any]:
    try:
        df = _gold("""
            SELECT ticker, trade_date AS date, log_return
            FROM main_marts.fact_prices
            WHERE log_return IS NOT NULL
            ORDER BY ticker, date
        """)
        if df.empty or df["ticker"].nunique() < 2:
            return {"tickers": [], "matrix": []}

        pivot = (
            df.pivot(index="date", columns="ticker", values="log_return")
            .dropna()
            .tail(window)
        )
        corr = pivot.corr().round(3)
        tickers = corr.columns.tolist()
        return {
            "tickers": tickers,
            "matrix":  corr.values.tolist(),
        }
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc


# ── /volatility ───────────────────────────────────────────────────────────────

@app.get("/volatility")
def volatility(window: int = Query(30, ge=10, le=252)) -> list[dict[str, Any]]:
    try:
        df = _gold("""
            SELECT ticker, trade_date AS date, log_return
            FROM main_marts.fact_prices
            WHERE log_return IS NOT NULL
            ORDER BY ticker, date
        """)
        rows = []
        for ticker, grp in df.groupby("ticker"):
            grp = grp.sort_values("date").copy()
            grp["volatility"] = (
                grp["log_return"].rolling(window).std() * np.sqrt(252) * 100
            ).round(2)
            grp = grp.dropna(subset=["volatility"])
            grp["ticker"] = ticker
            rows.extend(grp[["ticker", "date", "volatility"]].to_dict("records"))
        return rows
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc


# ── /distribution ─────────────────────────────────────────────────────────────

@app.get("/distribution")
def distribution() -> list[dict[str, Any]]:
    try:
        df = _gold("""
            SELECT ticker, ROUND(daily_return, 2) AS daily_return
            FROM main_marts.fact_prices
            WHERE daily_return IS NOT NULL
            ORDER BY ticker, daily_return
        """)
        return df.to_dict("records")
    except Exception as exc:
        raise HTTPException(503, str(exc)) from exc


# ── /predict ──────────────────────────────────────────────────────────────────

@app.get("/predict")
def predict(ticker: str = Query(...)) -> dict[str, Any]:
    ticker = ticker.strip().upper()
    try:
        from ml.lstm_model import load_features, make_sequences
        from ml.shap_explainer import load_lstm
        import torch

        df = load_features(ticker)
        if len(df) < 31:
            return {"ticker": ticker, "prediction": None,
                    "message": f"Only {len(df)} rows — need >= 31."}

        X, _, _ = make_sequences(df)
        if len(X) == 0:
            return {"ticker": ticker, "prediction": None, "message": "No sequences."}

        model = load_lstm(ticker)
        if model is None:
            return {"ticker": ticker, "prediction": None,
                    "message": "No trained LSTM. Run phase6 first."}

        model.eval()
        with torch.no_grad():
            prob = float(model(torch.from_numpy(X[-1:]))[0])

        return {
            "ticker":          ticker,
            "probability_up":  round(prob, 4),
            "direction":       "bullish" if prob > 0.5 else "bearish",
            "confidence":      round(abs(prob - 0.5) * 2, 4),
        }
    except ImportError as exc:
        raise HTTPException(503, f"ML deps missing: {exc}") from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


# ── /anomalies ────────────────────────────────────────────────────────────────

@app.get("/anomalies")
def anomalies(
    ticker: str | None = Query(None),
    days:   int        = Query(7, ge=1, le=365),
) -> dict[str, Any]:
    try:
        cutoff = date.today() - timedelta(days=days)
        ticker_filter = f"AND ticker = '{ticker.strip().upper()}'" if ticker else ""
        df = _ml_q(f"""
            SELECT ticker, trade_date, close, daily_return,
                   volume_change_pct, rolling_vol_20,
                   ROUND(anomaly_score, 4) AS anomaly_score
            FROM ml.anomaly_scores
            WHERE trade_date >= '{cutoff}'
              AND is_anomaly = 1
              {ticker_filter}
            ORDER BY trade_date DESC, anomaly_score DESC
            LIMIT 500
        """)
        return {"days": days, "ticker": ticker, "count": len(df),
                "anomalies": df.to_dict("records")}
    except Exception as exc:
        raise HTTPException(503, f"ML DB unavailable: {exc}") from exc


# ── /shap ─────────────────────────────────────────────────────────────────────

@app.get("/shap")
def shap_endpoint(ticker: str = Query(...)) -> dict[str, Any]:
    ticker = ticker.strip().upper()
    try:
        from ml.shap_explainer import explain_model
        result = explain_model(ticker)
        if "error" in result:
            return {"ticker": ticker, "features": [], "error": result["error"]}
        features = [
            {"feature": f, "importance": round(float(v), 5)}
            for f, v in zip(result["feature_names"], result["mean_abs_shap"])
        ]
        features.sort(key=lambda x: x["importance"], reverse=True)
        return {"ticker": ticker, "features": features}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


# ── Serve React frontend (must be LAST — catch-all) ──────────────────────────
if _DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(_DIST / "assets")), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str = ""):
        return FileResponse(str(_DIST / "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.main:app", host="0.0.0.0",
                port=int(os.getenv("PORT", "8000")), reload=True)
