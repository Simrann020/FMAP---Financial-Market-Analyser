"""
Analytics module — reads from DuckDB gold layer.

Functions
---------
rolling_correlation  : 30-day rolling pairwise correlations between tickers
volatility_regimes   : rolling volatility with high/low regime labels
trend_decomposition  : Prophet trend + seasonality decomposition
returns_stats        : Sharpe, max drawdown, annualised return & volatility

Each function also has a matching plot_* helper that returns a Plotly Figure.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ── DuckDB connection ─────────────────────────────────────────────────────────

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _resolve_db_path() -> str:
    """Resolve gold DuckDB path from env or default to dbt/fmap_gold.duckdb."""
    raw = os.getenv("DBT_DUCKDB_PATH", "fmap_gold.duckdb")
    p = Path(raw)
    if p.is_absolute():
        return str(p)
    # Relative path: try as-is, then from project root, then from dbt/ dir
    if p.exists():
        return str(p.resolve())
    candidate = _PROJECT_ROOT / "dbt" / p
    if candidate.exists():
        return str(candidate)
    return str(_PROJECT_ROOT / "dbt" / "fmap_gold.duckdb")


def _get_conn() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(_resolve_db_path(), read_only=True)


def _load_prices(tickers: list[str] | None = None, extra_cols: str = "") -> pd.DataFrame:
    """Load fact_prices from DuckDB, optionally filtered to specific tickers."""
    cols = f"ticker, trade_date, close, daily_return, log_return, volume{', ' + extra_cols if extra_cols else ''}"
    where = ""
    if tickers:
        quoted = ", ".join(f"'{t}'" for t in tickers)
        where = f"WHERE ticker IN ({quoted})"
    sql = f"SELECT {cols} FROM main_marts.fact_prices {where} ORDER BY ticker, trade_date"
    with _get_conn() as conn:
        return conn.execute(sql).df()


# ── 1. Rolling correlation ────────────────────────────────────────────────────

def rolling_correlation(tickers: list[str], window: int = 30) -> pd.DataFrame:
    """
    Compute rolling pairwise Pearson correlations of daily returns.

    Parameters
    ----------
    tickers : list of ticker symbols to include
    window  : rolling window in trading days (default 30)

    Returns
    -------
    DataFrame with columns [date, ticker_a, ticker_b, correlation]
    """
    df = _load_prices(tickers)
    if df.empty:
        return pd.DataFrame(columns=["date", "ticker_a", "ticker_b", "correlation"])

    pivot = (
        df.pivot(index="trade_date", columns="ticker", values="log_return")
        .sort_index()
    )

    records: list[dict[str, Any]] = []
    tickers_present = pivot.columns.tolist()

    for i, ta in enumerate(tickers_present):
        for tb in tickers_present[i + 1:]:
            pair = pivot[[ta, tb]].dropna()
            if len(pair) < window:
                continue
            rolling_corr = pair[ta].rolling(window).corr(pair[tb]).dropna()
            for date, corr_val in rolling_corr.items():
                records.append({"date": date, "ticker_a": ta, "ticker_b": tb, "correlation": corr_val})

    return pd.DataFrame(records)


def plot_rolling_correlation(tickers: list[str], window: int = 30) -> go.Figure:
    """Line chart of rolling pairwise correlations."""
    corr_df = rolling_correlation(tickers, window)
    fig = go.Figure()

    if corr_df.empty:
        fig.add_annotation(text="Insufficient data for rolling correlation", showarrow=False, font_size=14)
        return fig

    for _, grp in corr_df.groupby(["ticker_a", "ticker_b"]):
        row = grp.iloc[0]
        label = f"{row['ticker_a']} / {row['ticker_b']}"
        fig.add_trace(go.Scatter(x=grp["date"], y=grp["correlation"], mode="lines", name=label))

    fig.add_hline(y=0, line_dash="dot", line_color="gray")
    fig.update_layout(
        title=f"{window}-Day Rolling Correlation of Returns",
        xaxis_title="Date",
        yaxis_title="Pearson Correlation",
        yaxis={"range": [-1.1, 1.1]},
        template="plotly_dark",
    )
    return fig


# ── 2. Volatility regimes ────��────────────────────────────────────────────────

def volatility_regimes(ticker: str, window: int = 20) -> pd.DataFrame:
    """
    Compute rolling volatility and classify into high/low regimes.

    Rolling volatility = annualised std of log_return over `window` days.
    Regime threshold = 75th percentile of the rolling volatility series.

    Returns
    -------
    DataFrame with columns [trade_date, close, rolling_vol, regime]
    """
    df = _load_prices([ticker])
    if df.empty:
        return pd.DataFrame(columns=["trade_date", "close", "rolling_vol", "regime"])

    df = df.sort_values("trade_date").copy()
    df["rolling_vol"] = df["log_return"].rolling(window).std() * np.sqrt(252)

    threshold = df["rolling_vol"].quantile(0.75)
    df["regime"] = np.where(df["rolling_vol"] >= threshold, "high", "low")

    return df[["trade_date", "close", "rolling_vol", "regime"]].dropna(subset=["rolling_vol"])


def plot_volatility_regimes(ticker: str, window: int = 20) -> go.Figure:
    """Price chart with volatility regime shading + rolling vol subplot."""
    vol_df = volatility_regimes(ticker, window)
    fig = make_subplots(
        rows=2, cols=1, shared_xaxes=True,
        row_heights=[0.65, 0.35],
        subplot_titles=[f"{ticker} Price (regime-shaded)", "Annualised Rolling Volatility"],
    )

    if vol_df.empty:
        fig.add_annotation(text="Insufficient data", showarrow=False, font_size=14)
        return fig

    for regime, color in [("high", "rgba(255,80,80,0.15)"), ("low", "rgba(80,200,120,0.15)")]:
        mask = vol_df["regime"] == regime
        for _, seg in vol_df[mask].groupby((~mask).cumsum()):
            fig.add_vrect(
                x0=seg["trade_date"].iloc[0], x1=seg["trade_date"].iloc[-1],
                fillcolor=color, opacity=1, layer="below", line_width=0, row=1, col=1,
            )

    fig.add_trace(go.Scatter(x=vol_df["trade_date"], y=vol_df["close"], mode="lines",
                             name="Close", line={"color": "#7EB5F5"}), row=1, col=1)
    fig.add_trace(go.Scatter(x=vol_df["trade_date"], y=vol_df["rolling_vol"], mode="lines",
                             name="Rolling Vol", line={"color": "#F5A623"}), row=2, col=1)
    fig.add_hline(
        y=vol_df["rolling_vol"].quantile(0.75),
        line_dash="dash", line_color="red", annotation_text="75th pct",
        row=2, col=1,
    )
    fig.update_layout(title=f"{ticker} — Volatility Regimes ({window}d)", template="plotly_dark", showlegend=False)
    return fig


# ── 3. Trend decomposition (Prophet) ──���──────────────────────────────────────

def trend_decomposition(ticker: str, forecast_periods: int = 30) -> pd.DataFrame:
    """
    Decompose price trend + weekly seasonality using Facebook Prophet.

    Requires `prophet` package. Returns the Prophet forecast DataFrame
    (includes trend, weekly, yhat, yhat_lower, yhat_upper columns).

    Raises RuntimeError if fewer than 30 data points are available.
    """
    try:
        from prophet import Prophet  # noqa: PLC0415
    except ImportError as exc:
        raise ImportError("Install prophet: pip install prophet") from exc

    df = _load_prices([ticker])
    if df.empty:
        raise ValueError(f"No price data found for ticker '{ticker}'.")

    prophet_df = df[["trade_date", "close"]].rename(columns={"trade_date": "ds", "close": "y"})
    prophet_df = prophet_df.dropna().sort_values("ds")

    if len(prophet_df) < 30:
        raise RuntimeError(
            f"Only {len(prophet_df)} rows for {ticker}. Need ≥ 30 for meaningful decomposition. "
            "Run the producer longer or seed historical data with ingestion/historical_loader.py."
        )

    model = Prophet(
        daily_seasonality=False,
        weekly_seasonality=True,
        yearly_seasonality=len(prophet_df) >= 365,
        changepoint_prior_scale=0.05,
    )
    model.fit(prophet_df)

    future = model.make_future_dataframe(periods=forecast_periods)
    forecast = model.predict(future)
    return forecast[["ds", "yhat", "yhat_lower", "yhat_upper", "trend", "weekly"]]


def plot_trend_decomposition(ticker: str, forecast_periods: int = 30) -> go.Figure:
    """Actual price vs Prophet trend + confidence band, plus weekly seasonality subplot."""
    try:
        forecast = trend_decomposition(ticker, forecast_periods)
    except (RuntimeError, ValueError) as exc:
        fig = go.Figure()
        fig.add_annotation(text=str(exc), showarrow=False, font_size=12, xref="paper", yref="paper", x=0.5, y=0.5)
        return fig

    actuals = _load_prices([ticker])[["trade_date", "close"]].rename(columns={"trade_date": "ds"})

    fig = make_subplots(rows=2, cols=1, shared_xaxes=False,
                        subplot_titles=[f"{ticker} — Trend Forecast", "Weekly Seasonality"])

    fig.add_trace(go.Scatter(x=actuals["ds"], y=actuals["close"], mode="markers",
                             name="Actual", marker={"color": "#7EB5F5", "size": 4}), row=1, col=1)
    fig.add_trace(go.Scatter(x=forecast["ds"], y=forecast["yhat"], mode="lines",
                             name="Forecast", line={"color": "#F5A623"}), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=pd.concat([forecast["ds"], forecast["ds"].iloc[::-1]]),
        y=pd.concat([forecast["yhat_upper"], forecast["yhat_lower"].iloc[::-1]]),
        fill="toself", fillcolor="rgba(245,166,35,0.15)", line={"color": "rgba(0,0,0,0)"},
        name="Confidence band",
    ), row=1, col=1)
    fig.add_trace(go.Bar(x=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                         y=forecast["weekly"].iloc[:7].values,
                         name="Weekly effect", marker_color="#A78BFA"), row=2, col=1)

    fig.update_layout(title=f"{ticker} — Prophet Decomposition", template="plotly_dark", showlegend=False)
    return fig


# ── 4. Returns statistics ────��────────────────────────────────────────────────

def returns_stats(ticker: str, risk_free_rate: float = 0.04) -> dict[str, float | str]:
    """
    Compute summary return statistics for a single ticker.

    Parameters
    ----------
    ticker         : ticker symbol
    risk_free_rate : annualised risk-free rate used in Sharpe calculation (default 4%)

    Returns
    -------
    dict with keys:
        ticker, n_days, annualised_return, annualised_volatility,
        sharpe_ratio, max_drawdown, best_day, worst_day, positive_days_pct
    """
    df = _load_prices([ticker])
    if df.empty:
        return {"ticker": ticker, "error": "No data found"}

    df = df.sort_values("trade_date").dropna(subset=["log_return"])
    if len(df) < 2:
        return {"ticker": ticker, "error": f"Only {len(df)} rows — need at least 2"}

    log_ret = df["log_return"].values
    daily_rf = risk_free_rate / 252

    ann_return = float(np.expm1(log_ret.mean() * 252))
    ann_vol = float(log_ret.std() * np.sqrt(252))
    sharpe = float((log_ret.mean() - daily_rf) / log_ret.std() * np.sqrt(252)) if log_ret.std() > 0 else 0.0

    cum = np.exp(np.cumsum(log_ret))
    running_max = np.maximum.accumulate(cum)
    drawdowns = (cum - running_max) / running_max
    max_drawdown = float(drawdowns.min())

    return {
        "ticker": ticker,
        "n_days": len(df),
        "annualised_return": round(ann_return * 100, 2),
        "annualised_volatility": round(ann_vol * 100, 2),
        "sharpe_ratio": round(sharpe, 3),
        "max_drawdown": round(max_drawdown * 100, 2),
        "best_day_pct": round(float(log_ret.max()) * 100, 2),
        "worst_day_pct": round(float(log_ret.min()) * 100, 2),
        "positive_days_pct": round(float((log_ret > 0).mean()) * 100, 1),
    }


def plot_returns_distribution(ticker: str) -> go.Figure:
    """Histogram of daily log returns + Q-Q plot against normal distribution."""
    df = _load_prices([ticker])
    fig = make_subplots(rows=1, cols=2,
                        subplot_titles=["Daily Log Return Distribution", "Q-Q Plot vs Normal"])

    if df.empty or df["log_return"].dropna().empty:
        fig.add_annotation(text="Insufficient data", showarrow=False, font_size=14)
        return fig

    ret = df["log_return"].dropna().values
    mu, sigma = ret.mean(), ret.std()

    # Histogram
    fig.add_trace(go.Histogram(x=ret, nbinsx=40, name="Returns",
                               marker_color="#7EB5F5", opacity=0.75), row=1, col=1)
    x_norm = np.linspace(ret.min(), ret.max(), 200)
    norm_pdf = (np.exp(-0.5 * ((x_norm - mu) / sigma) ** 2) / (sigma * np.sqrt(2 * np.pi))
                * len(ret) * (ret.max() - ret.min()) / 40)
    fig.add_trace(go.Scatter(x=x_norm, y=norm_pdf, mode="lines", name="Normal fit",
                             line={"color": "#F5A623", "dash": "dash"}), row=1, col=1)

    # Q-Q plot
    sorted_ret = np.sort(ret)
    n = len(sorted_ret)
    theoretical_q = np.array([
        mu + sigma * _norm_ppf((i - 0.5) / n)
        for i in range(1, n + 1)
    ])
    fig.add_trace(go.Scatter(x=theoretical_q, y=sorted_ret, mode="markers",
                             name="Q-Q", marker={"color": "#A78BFA", "size": 4}), row=1, col=2)
    qq_range = [min(theoretical_q.min(), sorted_ret.min()), max(theoretical_q.max(), sorted_ret.max())]
    fig.add_trace(go.Scatter(x=qq_range, y=qq_range, mode="lines", name="45° line",
                             line={"color": "#F5A623", "dash": "dash"}), row=1, col=2)

    stats = returns_stats(ticker)
    annotation = (
        f"Ann. Return: {stats.get('annualised_return', '?')}%  |  "
        f"Vol: {stats.get('annualised_volatility', '?')}%  |  "
        f"Sharpe: {stats.get('sharpe_ratio', '?')}  |  "
        f"Max DD: {stats.get('max_drawdown', '?')}%"
    )
    fig.update_layout(title=f"{ticker} — Returns Analysis<br><sub>{annotation}</sub>",
                      template="plotly_dark", showlegend=False)
    return fig


# ── Tiny pure-Python normal quantile (avoids scipy dependency) ────────────────

def _norm_ppf(p: float) -> float:
    """Rational approximation of the normal percent-point function (Beasley-Springer)."""
    if p <= 0 or p >= 1:
        return float("nan")
    c = [2.515517, 0.802853, 0.010328]
    d = [1.432788, 0.189269, 0.001308]
    if p < 0.5:
        t = np.sqrt(-2.0 * np.log(p))
        sign = -1
    else:
        t = np.sqrt(-2.0 * np.log(1 - p))
        sign = 1
    num = c[0] + c[1] * t + c[2] * t ** 2
    den = 1 + d[0] * t + d[1] * t ** 2 + d[2] * t ** 3
    return sign * (t - num / den)
