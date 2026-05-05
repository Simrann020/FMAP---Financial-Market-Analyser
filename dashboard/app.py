"""
Plotly Dash — Financial Market Analytics Platform dashboard.

Tabs
----
1. Home          — hero landing page, feature cards, live mini-stats
2. Overview      — KPI cards (with delta), 30-day returns, sector performance
3. Price Explorer — candlestick + RSI + MACD
4. ML Insights   — LSTM direction gauge + SHAP feature importance
5. Analytics     — rolling correlation heatmap + volatility regime chart
6. Anomaly Log   — sortable / filterable DataTable
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from pathlib import Path

import dash
import dash_bootstrap_components as dbc
import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, dash_table, dcc, html
from plotly.subplots import make_subplots

# ── Config ────────────────────────────────────────────────────────────────────

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

GOLD_DB = os.getenv("DBT_DUCKDB_PATH", str(_PROJECT_ROOT / "fmap_gold.duckdb"))
ML_DB   = os.getenv("FMAP_ML_DB_PATH",  str(_PROJECT_ROOT / "fmap_ml.duckdb"))

for _env, _attr, _sub in [
    ("DBT_DUCKDB_PATH", "GOLD_DB", "dbt"),
    ("FMAP_ML_DB_PATH", "ML_DB",   ""),
]:
    _val = os.getenv(_env, "")
    if _val and not Path(_val).is_absolute():
        for _candidate in [_PROJECT_ROOT / _val, _PROJECT_ROOT / _sub / _val]:
            if _candidate.exists():
                globals()[_attr] = str(_candidate)
                break

APP_TITLE = "FMAP"

ACCENT   = "#63B3ED"
GREEN    = "#26A69A"
RED      = "#EF5350"
PURPLE   = "#A78BFA"
YELLOW   = "#F5A623"
BG_DARK  = "#0f172a"
BG_CARD  = "#1e293b"
BG_LINE  = "#334155"
TEXT_MUT = "#94a3b8"

# ── DB helpers ────────────────────────────────────────────────────────────────

def _gold(sql: str, params: list | None = None) -> pd.DataFrame:
    try:
        with duckdb.connect(GOLD_DB, read_only=True) as conn:
            return conn.execute(sql, params or []).df()
    except Exception:
        return pd.DataFrame()


def _ml(sql: str, params: list | None = None) -> pd.DataFrame:
    try:
        with duckdb.connect(ML_DB, read_only=True) as conn:
            return conn.execute(sql, params or []).df()
    except Exception:
        return pd.DataFrame()


def _tickers() -> list[str]:
    df = _gold("SELECT DISTINCT ticker FROM main_marts.fact_prices ORDER BY ticker")
    return df["ticker"].tolist() if not df.empty else []


# ── UI components ─────────────────────────────────────────────────────────────

def _kpi_card(
    title: str,
    value: str,
    subtitle: str = "",
    color: str = ACCENT,
    delta: str | None = None,
    delta_positive: bool | None = None,
) -> dbc.Card:
    delta_el = []
    if delta is not None:
        arrow = "▲" if delta_positive else "▼"
        d_color = GREEN if delta_positive else RED
        delta_el = [html.Span(f" {arrow} {delta}", style={"color": d_color, "fontSize": "0.78rem", "fontWeight": "600"})]

    return dbc.Card(
        dbc.CardBody([
            html.P(title, className="mb-1",
                   style={"fontSize": "0.7rem", "letterSpacing": "0.08em",
                          "textTransform": "uppercase", "color": TEXT_MUT}),
            html.Div([
                html.H3(value, className="mb-0 d-inline",
                        style={"color": color, "fontWeight": "700"}),
                *delta_el,
            ]),
            html.P(subtitle, className="mb-0 mt-1",
                   style={"fontSize": "0.78rem", "color": TEXT_MUT}),
        ]),
        className="h-100",
        style={"background": BG_CARD, "border": f"1px solid {BG_LINE}", "borderRadius": "10px"},
    )


def _feature_card(icon: str, title: str, desc: str, tab_id: str) -> dbc.Col:
    return dbc.Col(
        dbc.Card([
            dbc.CardBody([
                html.Div(icon, style={"fontSize": "2rem", "marginBottom": "10px"}),
                html.H5(title, style={"color": "#f1f5f9", "fontWeight": "700"}),
                html.P(desc, style={"color": TEXT_MUT, "fontSize": "0.85rem"}),
                dbc.Button("Open", id=f"home-btn-{tab_id}", color="primary",
                           size="sm", outline=True, className="mt-2"),
            ]),
        ], style={
            "background": BG_CARD,
            "border": f"1px solid {BG_LINE}",
            "borderRadius": "12px",
            "height": "100%",
            "transition": "border-color 0.2s",
        }),
        width=12, md=4, className="mb-3",
    )


# ── Navbar ────────────────────────────────────────────────────────────────────

navbar = dbc.Navbar(
    dbc.Container([
        html.A(
            html.Div([
                html.Span("◈", style={"color": ACCENT, "fontSize": "1.4rem", "marginRight": "8px"}),
                html.Span("FMAP", style={"fontWeight": "800", "fontSize": "1.1rem", "color": ACCENT, "letterSpacing": "0.05em"}),
                html.Span("  Financial Market Analytics Platform",
                          style={"color": TEXT_MUT, "fontSize": "0.8rem", "marginLeft": "8px"}),
            ], className="d-flex align-items-center"),
            style={"textDecoration": "none"},
        ),
        html.Div([
            html.Div(id="api-health-dot", className="me-3 d-flex align-items-center"),
            html.Div(id="nav-clock",
                     style={"color": TEXT_MUT, "fontSize": "0.8rem", "fontFamily": "monospace"}),
        ], className="ms-auto d-flex align-items-center"),
        dcc.Interval(id="nav-interval", interval=5_000, n_intervals=0),
    ], fluid=True),
    color=BG_DARK,
    dark=True,
    sticky="top",
    style={"borderBottom": f"1px solid {BG_LINE}", "padding": "8px 0"},
)


# ── Tab layouts ───────────────────────────────────────────────────────────────

def _home_layout() -> html.Div:
    return html.Div([
        # Hero
        html.Div([
            html.Div([
                dbc.Badge("Live Platform", color="primary", className="mb-3",
                          style={"fontSize": "0.75rem", "letterSpacing": "0.1em"}),
                html.H1("Financial Market\nAnalytics Platform",
                        style={"fontWeight": "800", "fontSize": "2.8rem",
                               "lineHeight": "1.15", "color": "#f1f5f9",
                               "whiteSpace": "pre-line"}),
                html.P(
                    "End-to-end market intelligence: streaming ingestion, Delta Lake medallion "
                    "architecture, technical indicators, LSTM price direction forecasting, "
                    "anomaly detection, and AI-generated daily briefs.",
                    style={"color": TEXT_MUT, "fontSize": "1rem", "maxWidth": "620px",
                           "lineHeight": "1.7", "marginTop": "16px"},
                ),
                html.Div([
                    dbc.Button("Explore Markets", id="hero-btn-price-explorer",
                               color="primary", size="lg", className="me-3"),
                    dbc.Button("ML Insights", id="hero-btn-ml-insights",
                               color="secondary", size="lg", outline=True),
                ], className="mt-4"),
            ], style={"padding": "60px 0 40px"}),
        ]),

        # Live mini-stats row
        html.Div(id="home-live-stats", className="mb-5"),

        # Feature cards
        html.H5("Platform Modules", className="mb-3", style={"color": TEXT_MUT, "letterSpacing": "0.05em"}),
        dbc.Row([
            _feature_card("📊", "Price Explorer",
                          "Candlestick charts with Bollinger Bands, RSI, and MACD across any date range.",
                          "price-explorer"),
            _feature_card("🤖", "ML Insights",
                          "LSTM next-day direction probability gauge and SHAP feature importance via GBM surrogate.",
                          "ml-insights"),
            _feature_card("📈", "Analytics",
                          "Rolling correlation heatmap, volatility regimes, and annualised risk metrics.",
                          "analytics"),
            _feature_card("🔍", "Anomaly Log",
                          "Isolation Forest flagged bars with anomaly scores, volume spikes, and return outliers.",
                          "anomaly-log"),
            _feature_card("🌐", "Overview",
                          "Live KPI dashboard: tickers, top movers, 30-day normalised returns, sector performance.",
                          "overview"),
        ], className="g-3"),

        # Stack badges
        html.Div([
            html.P("Powered by", className="text-muted small mb-2"),
            html.Div([
                dbc.Badge(t, color="secondary", className="me-2 mb-2",
                          style={"fontSize": "0.72rem", "fontWeight": "400"})
                for t in [
                    "Kafka", "Apache Spark", "Delta Lake", "MinIO",
                    "Great Expectations", "dbt + DuckDB", "PyTorch LSTM",
                    "Isolation Forest", "SHAP", "MLflow",
                    "OpenAI GPT-4o-mini", "FPDF2", "FastAPI", "Plotly Dash",
                ]
            ]),
        ], className="mt-5 pt-4", style={"borderTop": f"1px solid {BG_LINE}"}),

        dcc.Interval(id="home-interval", interval=60_000, n_intervals=0),
    ])


def _overview_layout() -> html.Div:
    return html.Div([
        dbc.Row([dbc.Col(html.H5("Market Overview", className="mb-3",
                                  style={"color": TEXT_MUT, "letterSpacing": "0.04em"}))]),
        dbc.Row(id="overview-kpis", className="g-3 mb-4"),
        dbc.Row([
            dbc.Col(dcc.Graph(id="overview-returns-chart",
                              config={"displayModeBar": False}), width=8),
            dbc.Col(dcc.Graph(id="overview-sector-chart",
                              config={"displayModeBar": False}), width=4),
        ], className="mb-4"),
        dcc.Interval(id="overview-interval", interval=60_000, n_intervals=0),
    ])


def _price_explorer_layout() -> html.Div:
    tickers = _tickers()
    default = tickers[0] if tickers else None
    return html.Div([
        dbc.Row([
            dbc.Col([
                html.Label("Ticker", className="text-muted small"),
                dcc.Dropdown(
                    id="pe-ticker",
                    options=[{"label": t, "value": t} for t in tickers],
                    value=default, clearable=False,
                    style={"background": BG_CARD},
                ),
            ], width=3),
            dbc.Col([
                html.Label("Date range", className="text-muted small"),
                dcc.DatePickerRange(
                    id="pe-dates",
                    start_date=str(date.today() - timedelta(days=180)),
                    end_date=str(date.today()),
                    display_format="YYYY-MM-DD",
                ),
            ], width=5),
        ], className="mb-3 align-items-end"),
        dcc.Graph(id="pe-chart", style={"height": "620px"}),
    ])


def _ml_insights_layout() -> html.Div:
    tickers = _tickers()
    default = tickers[0] if tickers else None
    return html.Div([
        dbc.Row([
            dbc.Col([
                html.Label("Ticker", className="text-muted small"),
                dcc.Dropdown(
                    id="ml-ticker",
                    options=[{"label": t, "value": t} for t in tickers],
                    value=default, clearable=False,
                    style={"background": BG_CARD},
                ),
            ], width=3),
            dbc.Col(
                dbc.Button("Run SHAP Explainer", id="ml-shap-btn",
                           color="primary", size="sm"),
                width="auto", className="d-flex align-items-end",
            ),
        ], className="mb-4"),
        dbc.Row([
            dbc.Col(dcc.Graph(id="ml-prediction-gauge",
                              config={"displayModeBar": False}), width=4),
            dbc.Col(dcc.Graph(id="ml-shap-chart",
                              config={"displayModeBar": False}), width=8),
        ]),
        dbc.Row([dbc.Col(html.Div(id="ml-status", className="text-muted small mt-2"))]),
    ])


def _analytics_layout() -> html.Div:
    tickers = _tickers()
    return html.Div([
        html.H5("Analytics", className="mb-3",
                style={"color": TEXT_MUT, "letterSpacing": "0.04em"}),
        dbc.Row([
            dbc.Col([
                html.Label("Rolling window (days)", className="text-muted small"),
                dcc.Slider(id="an-window", min=10, max=90, step=10, value=30,
                           marks={d: str(d) for d in [10, 20, 30, 60, 90]},
                           tooltip={"placement": "bottom"}),
            ], width=5),
            dbc.Col(
                dbc.Button("Refresh", id="an-refresh-btn", color="secondary", size="sm"),
                width="auto", className="d-flex align-items-end",
            ),
        ], className="mb-4"),
        dbc.Row([
            dbc.Col(dcc.Graph(id="an-corr-chart",
                              config={"displayModeBar": False},
                              style={"height": "380px"}), width=6),
            dbc.Col(dcc.Graph(id="an-vol-chart",
                              config={"displayModeBar": False},
                              style={"height": "380px"}), width=6),
        ], className="mb-4"),
        dbc.Row([
            dbc.Col(dcc.Graph(id="an-returns-dist",
                              config={"displayModeBar": False},
                              style={"height": "320px"}), width=12),
        ]),
        dcc.Interval(id="an-interval", interval=300_000, n_intervals=0),
    ])


def _anomaly_log_layout() -> html.Div:
    tickers = _tickers()
    return html.Div([
        dbc.Row([
            dbc.Col([
                html.Label("Ticker filter", className="text-muted small"),
                dcc.Dropdown(
                    id="anom-ticker",
                    options=[{"label": "All tickers", "value": ""}] +
                            [{"label": t, "value": t} for t in tickers],
                    value="", clearable=False,
                    style={"background": BG_CARD},
                ),
            ], width=3),
            dbc.Col([
                html.Label("Look-back (days)", className="text-muted small"),
                dcc.Slider(id="anom-days", min=7, max=365, step=7, value=90,
                           marks={d: str(d) for d in [7, 30, 90, 180, 365]}),
            ], width=5),
            dbc.Col(
                dbc.Button("Refresh", id="anom-refresh-btn",
                           color="secondary", size="sm"),
                width="auto", className="d-flex align-items-end",
            ),
        ], className="mb-4"),
        html.Div(id="anom-table-container"),
    ])


# ── App init ──────────────────────────────────────────────────────────────────

app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.DARKLY],
    title=APP_TITLE,
    suppress_callback_exceptions=True,
)
server = app.server

# ── Root layout ───────────────────────────────────────────────────────────────

app.layout = html.Div([
    navbar,
    dbc.Container([
        dbc.Tabs([
            dbc.Tab(_home_layout(),           label="Home",          tab_id="home"),
            dbc.Tab(_overview_layout(),       label="Overview",      tab_id="overview"),
            dbc.Tab(_price_explorer_layout(), label="Price Explorer",tab_id="price-explorer"),
            dbc.Tab(_ml_insights_layout(),    label="ML Insights",   tab_id="ml-insights"),
            dbc.Tab(_analytics_layout(),      label="Analytics",     tab_id="analytics"),
            dbc.Tab(_anomaly_log_layout(),    label="Anomaly Log",   tab_id="anomaly-log"),
        ], id="tabs", active_tab="home",
           className="mt-3"),
    ], fluid=True, style={"padding": "0 24px"}),
], style={"backgroundColor": BG_DARK, "minHeight": "100vh", "color": "#f1f5f9"})


# ── Callbacks: Navbar ─────────────────────────────────────────────────────────

@app.callback(
    [Output("nav-clock", "children"),
     Output("api-health-dot", "children")],
    Input("nav-interval", "n_intervals"),
)
def update_navbar(_):
    now = datetime.now().strftime("%Y-%m-%d  %H:%M:%S")

    # Quick health check — just test if gold DB is readable
    db_ok = Path(GOLD_DB).exists()
    dot_color = GREEN if db_ok else RED
    dot_label = "Live" if db_ok else "DB offline"
    dot = html.Div([
        html.Span("●", style={"color": dot_color, "fontSize": "0.7rem", "marginRight": "5px"}),
        html.Span(dot_label, style={"fontSize": "0.75rem", "color": dot_color}),
    ], className="d-flex align-items-center")

    return now, dot


# ── Callbacks: Tab navigation from Home buttons ───────────────────────────────

@app.callback(
    Output("tabs", "active_tab"),
    [Input("hero-btn-price-explorer", "n_clicks"),
     Input("hero-btn-ml-insights",    "n_clicks"),
     Input("home-btn-price-explorer", "n_clicks"),
     Input("home-btn-ml-insights",    "n_clicks"),
     Input("home-btn-analytics",      "n_clicks"),
     Input("home-btn-anomaly-log",    "n_clicks"),
     Input("home-btn-overview",       "n_clicks")],
    prevent_initial_call=True,
)
def navigate_from_home(*_):
    ctx = dash.callback_context
    if not ctx.triggered:
        return dash.no_update
    btn_id = ctx.triggered[0]["prop_id"].split(".")[0]
    mapping = {
        "hero-btn-price-explorer": "price-explorer",
        "hero-btn-ml-insights":    "ml-insights",
        "home-btn-price-explorer": "price-explorer",
        "home-btn-ml-insights":    "ml-insights",
        "home-btn-analytics":      "analytics",
        "home-btn-anomaly-log":    "anomaly-log",
        "home-btn-overview":       "overview",
    }
    return mapping.get(btn_id, dash.no_update)


# ── Callbacks: Home live stats ────────────────────────────────────────────────

@app.callback(
    Output("home-live-stats", "children"),
    Input("home-interval", "n_intervals"),
)
def update_home_stats(_):
    latest_df = _gold("SELECT MAX(trade_date) FROM main_marts.fact_prices")
    latest_date = latest_df.iloc[0, 0] if not latest_df.empty else None

    movers = _gold("""
        SELECT ticker, close, ROUND(daily_return, 2) AS ret, sector
        FROM main_marts.fact_prices WHERE trade_date = ?
        ORDER BY ABS(daily_return) DESC NULLS LAST
    """, [latest_date]) if latest_date else pd.DataFrame()

    anom_df = _ml("SELECT COUNT(*) AS n FROM ml.anomaly_scores WHERE is_anomaly=1")
    total_anom = int(anom_df.iloc[0, 0]) if not anom_df.empty else 0

    cards = []
    for _, row in movers.iterrows():
        ret = row["ret"] if pd.notna(row["ret"]) else 0
        is_pos = ret >= 0
        cards.append(dbc.Col(
            dbc.Card(dbc.CardBody([
                html.Div([
                    html.Span(row["ticker"], style={"fontWeight": "700", "fontSize": "1rem", "color": "#f1f5f9"}),
                    html.Span(f"  {'▲' if is_pos else '▼'} {ret:+.2f}%",
                              style={"color": GREEN if is_pos else RED,
                                     "fontSize": "0.85rem", "fontWeight": "600"}),
                ]),
                html.P(f"${row['close']:,.2f}  ·  {row['sector']}",
                       className="mb-0", style={"color": TEXT_MUT, "fontSize": "0.78rem"}),
            ]),
            style={"background": BG_CARD, "border": f"1px solid {BG_LINE}", "borderRadius": "8px"}),
            width=12, md=3, className="mb-2",
        ))

    # summary badge row
    summary = dbc.Row([
        dbc.Col(html.Div([
            html.Span("Data as of  ", style={"color": TEXT_MUT, "fontSize": "0.8rem"}),
            html.Span(str(latest_date), style={"color": ACCENT, "fontWeight": "600", "fontSize": "0.85rem"}),
            html.Span(f"   ·   {total_anom} total anomalies detected",
                      style={"color": TEXT_MUT, "fontSize": "0.8rem"}),
        ]), className="mb-3"),
    ])

    return html.Div([summary, dbc.Row(cards, className="g-2")])


# ── Callbacks: Overview ───────────────────────────────────────────────────────

@app.callback(
    [Output("overview-kpis", "children"),
     Output("overview-returns-chart", "figure"),
     Output("overview-sector-chart", "figure")],
    Input("overview-interval", "n_intervals"),
)
def update_overview(_):
    latest = _gold("SELECT MAX(trade_date) FROM main_marts.fact_prices")
    latest_date = latest.iloc[0, 0] if not latest.empty else None

    prev_date_df = _gold(
        "SELECT MAX(trade_date) FROM main_marts.fact_prices WHERE trade_date < ?",
        [latest_date]
    ) if latest_date else pd.DataFrame()
    prev_date = prev_date_df.iloc[0, 0] if not prev_date_df.empty else None

    movers = _gold("""
        SELECT ticker, ROUND(daily_return, 2) AS ret, close, sector
        FROM main_marts.fact_prices WHERE trade_date = ?
        ORDER BY ABS(daily_return) DESC NULLS LAST LIMIT 1
    """, [latest_date]) if latest_date else pd.DataFrame()

    n_tickers = _gold("SELECT COUNT(DISTINCT ticker) FROM main_marts.fact_prices")

    anom_df = _ml("""
        SELECT COUNT(*) AS n FROM ml.anomaly_scores
        WHERE trade_date >= current_date - INTERVAL '7 days' AND is_anomaly = 1
    """)

    prev_anom_df = _ml("""
        SELECT COUNT(*) AS n FROM ml.anomaly_scores
        WHERE trade_date >= current_date - INTERVAL '14 days'
          AND trade_date < current_date - INTERVAL '7 days'
          AND is_anomaly = 1
    """)

    top_ticker = movers["ticker"].iloc[0] if not movers.empty else "N/A"
    top_ret    = movers["ret"].iloc[0] if not movers.empty else 0.0
    n_t        = int(n_tickers.iloc[0, 0]) if not n_tickers.empty else 0
    anom_n     = int(anom_df.iloc[0, 0]) if not anom_df.empty else 0
    prev_anom  = int(prev_anom_df.iloc[0, 0]) if not prev_anom_df.empty else 0

    top_ret_str = f"{top_ret:+.2f}%" if pd.notna(top_ret) else "N/A"
    anom_delta_pos = anom_n <= prev_anom

    cards = dbc.Row([
        dbc.Col(_kpi_card("Tickers Tracked", str(n_t),
                          f"as of {latest_date}", ACCENT), width=3),
        dbc.Col(_kpi_card("Anomalies (7d)", str(anom_n),
                          "vs prior 7 days", RED,
                          delta=str(abs(anom_n - prev_anom)),
                          delta_positive=anom_delta_pos), width=3),
        dbc.Col(_kpi_card("Top Mover", top_ticker,
                          f"return {top_ret_str}",
                          GREEN if (pd.notna(top_ret) and top_ret >= 0) else RED), width=3),
        dbc.Col(_kpi_card("Latest Bar", str(latest_date),
                          "most recent trade date", PURPLE), width=3),
    ], className="g-3")

    # 30-day normalised returns
    week_df = _gold("""
        SELECT ticker, trade_date, close
        FROM main_marts.fact_prices
        WHERE trade_date >= current_date - INTERVAL '30 days'
        ORDER BY ticker, trade_date
    """)
    ret_fig = go.Figure()
    if not week_df.empty:
        palette = [ACCENT, GREEN, PURPLE, YELLOW, "#F687B3", "#81E6D9"]
        for i, (ticker, grp) in enumerate(week_df.groupby("ticker")):
            grp = grp.sort_values("trade_date")
            base = grp["close"].iloc[0]
            norm = (grp["close"] / base - 1) * 100
            ret_fig.add_trace(go.Scatter(
                x=grp["trade_date"], y=norm, mode="lines",
                name=ticker, line={"width": 2, "color": palette[i % len(palette)]},
            ))
    ret_fig.add_hline(y=0, line_dash="dot", line_color="rgba(255,255,255,0.15)")
    ret_fig.update_layout(
        title="30-Day Normalised Return (%)",
        template="plotly_dark", paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        yaxis_title="Return %", xaxis_title=None,
        legend={"orientation": "h", "y": -0.15},
        margin={"t": 50, "b": 50, "l": 60, "r": 20},
    )

    # Sector performance
    sector_df = _gold("""
        SELECT sector, ROUND(AVG(daily_return), 2) AS avg_return
        FROM main_marts.fact_prices
        WHERE trade_date = ?
        GROUP BY sector ORDER BY avg_return DESC
    """, [latest_date]) if latest_date else pd.DataFrame()

    sec_fig = go.Figure()
    if not sector_df.empty:
        colors = [GREEN if r >= 0 else RED for r in sector_df["avg_return"]]
        sec_fig.add_trace(go.Bar(
            x=sector_df["avg_return"],
            y=sector_df["sector"],
            orientation="h",
            marker_color=colors,
            text=[f"{r:+.2f}%" for r in sector_df["avg_return"]],
            textposition="outside",
        ))
    sec_fig.update_layout(
        title="Sector Performance (today)",
        template="plotly_dark", paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        xaxis_title="Avg Return %",
        margin={"t": 50, "b": 40, "l": 20, "r": 60},
        showlegend=False,
    )

    return cards, ret_fig, sec_fig


# ── Callbacks: Price Explorer ─────────────────────────────────────────────────

@app.callback(
    Output("pe-chart", "figure"),
    [Input("pe-ticker", "value"),
     Input("pe-dates", "start_date"),
     Input("pe-dates", "end_date")],
)
def update_price_chart(ticker, start_date, end_date):
    if not ticker:
        return go.Figure()

    df = _gold("""
        SELECT t.trade_date, t.open, t.high, t.low, t.close, t.volume,
               t.rsi_14, t.macd, t.macd_signal, t.bb_upper, t.bb_lower, t.bb_mid
        FROM main_reporting.mart_technical_indicators t
        WHERE t.ticker = ? AND t.trade_date BETWEEN ? AND ?
        ORDER BY t.trade_date
    """, [ticker, start_date, end_date])

    if df.empty:
        fig = go.Figure()
        fig.add_annotation(text=f"No data for {ticker} in selected range",
                           showarrow=False, font_size=14)
        fig.update_layout(template="plotly_dark", paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK)
        return fig

    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True,
        row_heights=[0.60, 0.20, 0.20],
        vertical_spacing=0.03,
        subplot_titles=[f"{ticker} Price & Bollinger Bands", "RSI(14)", "MACD"],
    )

    fig.add_trace(go.Candlestick(
        x=df["trade_date"],
        open=df["open"], high=df["high"], low=df["low"], close=df["close"],
        name=ticker, increasing_line_color=GREEN, decreasing_line_color=RED,
    ), row=1, col=1)

    if df["bb_upper"].notna().any():
        fig.add_trace(go.Scatter(
            x=df["trade_date"], y=df["bb_upper"], mode="lines",
            line={"color": f"rgba(167,139,250,0.5)", "width": 1},
            name="BB Upper", showlegend=True,
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=df["trade_date"], y=df["bb_lower"], mode="lines",
            line={"color": f"rgba(167,139,250,0.5)", "width": 1},
            name="BB Lower", fill="tonexty",
            fillcolor="rgba(167,139,250,0.06)", showlegend=True,
        ), row=1, col=1)
        if df["bb_mid"].notna().any():
            fig.add_trace(go.Scatter(
                x=df["trade_date"], y=df["bb_mid"], mode="lines",
                line={"color": "rgba(167,139,250,0.3)", "width": 1, "dash": "dot"},
                name="BB Mid", showlegend=False,
            ), row=1, col=1)

    if df["rsi_14"].notna().any():
        fig.add_trace(go.Scatter(
            x=df["trade_date"], y=df["rsi_14"], mode="lines",
            line={"color": YELLOW, "width": 1.5}, name="RSI",
        ), row=2, col=1)
        fig.add_hrect(y0=70, y1=100, fillcolor="rgba(239,83,80,0.08)",
                      line_width=0, row=2, col=1)
        fig.add_hrect(y0=0, y1=30, fillcolor="rgba(38,166,154,0.08)",
                      line_width=0, row=2, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color="rgba(239,83,80,0.4)", row=2, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color="rgba(38,166,154,0.4)", row=2, col=1)

    if df["macd"].notna().any():
        hist = df["macd"] - df["macd_signal"]
        colors = [GREEN if v >= 0 else RED for v in hist]
        fig.add_trace(go.Bar(x=df["trade_date"], y=hist, marker_color=colors,
                             name="MACD Hist", showlegend=False), row=3, col=1)
        fig.add_trace(go.Scatter(x=df["trade_date"], y=df["macd"], mode="lines",
                                 line={"color": ACCENT, "width": 1.5}, name="MACD"), row=3, col=1)
        fig.add_trace(go.Scatter(x=df["trade_date"], y=df["macd_signal"], mode="lines",
                                 line={"color": "#FC8181", "width": 1.5}, name="Signal"), row=3, col=1)

    fig.update_layout(
        template="plotly_dark", paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        xaxis_rangeslider_visible=False,
        legend={"orientation": "h", "y": -0.07, "font": {"size": 10}},
        margin={"t": 60, "b": 40, "l": 60, "r": 20},
    )
    return fig


# ── Callbacks: ML Insights ────────────────────────────────────────────────────

@app.callback(
    [Output("ml-prediction-gauge", "figure"),
     Output("ml-shap-chart", "figure"),
     Output("ml-status", "children")],
    Input("ml-shap-btn", "n_clicks"),
    State("ml-ticker", "value"),
    prevent_initial_call=False,
)
def update_ml_insights(_, ticker):
    if not ticker:
        empty = go.Figure()
        empty.update_layout(template="plotly_dark", paper_bgcolor=BG_DARK)
        return empty, empty, "Select a ticker."

    prob = 0.5
    status_msg = ""
    try:
        import sys
        sys.path.insert(0, str(_PROJECT_ROOT))
        from ml.lstm_model import load_features, make_sequences
        from ml.shap_explainer import load_lstm
        import torch

        df_feat = load_features(ticker)
        if len(df_feat) >= 31:
            X, _, _ = make_sequences(df_feat)
            model = load_lstm(ticker)
            if model and len(X):
                model.eval()
                with torch.no_grad():
                    prob = float(model(torch.from_numpy(X[-1:]))[0])
                direction = "Bullish" if prob > 0.5 else "Bearish"
                conf = abs(prob - 0.5) * 200
                status_msg = f"{direction} signal for {ticker}  ·  P(up) = {prob:.3f}  ·  confidence {conf:.1f}%"
            else:
                status_msg = "No trained LSTM found. Run ./scripts/phase6_train_models.sh first."
        else:
            status_msg = f"Only {len(df_feat)} feature rows for {ticker} — need >= 31."
    except Exception as exc:
        status_msg = f"Prediction error: {exc}"

    direction_label = "Bullish" if prob > 0.5 else "Bearish"
    gauge_color = GREEN if prob > 0.5 else RED

    gauge = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=round(prob * 100, 1),
        number={"suffix": "%", "font": {"size": 38, "color": gauge_color}},
        title={"text": f"<b>{ticker}</b><br><span style='font-size:0.8em;color:{TEXT_MUT}'>Next-day P(up) · {direction_label}</span>"},
        delta={"reference": 50, "valueformat": ".1f"},
        gauge={
            "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": TEXT_MUT},
            "bar": {"color": gauge_color, "thickness": 0.25},
            "bgcolor": BG_CARD,
            "bordercolor": BG_LINE,
            "steps": [
                {"range": [0, 35],  "color": "rgba(239,83,80,0.12)"},
                {"range": [35, 65], "color": "rgba(255,255,255,0.04)"},
                {"range": [65, 100],"color": "rgba(38,166,154,0.12)"},
            ],
            "threshold": {
                "line": {"color": "rgba(255,255,255,0.5)", "width": 2},
                "value": 50,
            },
        },
    ))
    gauge.update_layout(
        template="plotly_dark", paper_bgcolor=BG_DARK,
        margin={"t": 80, "b": 20, "l": 20, "r": 20},
        height=320,
    )

    shap_fig = go.Figure()
    try:
        from ml.shap_explainer import explain_model
        result = explain_model(ticker)
        if "error" not in result:
            feats = result["feature_names"]
            imps  = result["mean_abs_shap"]
            order = sorted(range(len(feats)), key=lambda i: imps[i], reverse=True)[:6]
            shap_fig.add_trace(go.Bar(
                x=[float(imps[i]) for i in reversed(order)],
                y=[feats[i] for i in reversed(order)],
                orientation="h",
                marker={"color": [PURPLE] * 6,
                        "line": {"color": BG_LINE, "width": 0.5}},
                text=[f"{float(imps[i]):.4f}" for i in reversed(order)],
                textposition="outside",
            ))
            shap_fig.update_layout(
                title=f"{ticker} — Feature Importances (SHAP via GBM surrogate)",
                xaxis_title="Mean |SHAP|",
                template="plotly_dark", paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
                margin={"t": 60, "b": 40, "l": 120, "r": 60},
            )
        else:
            shap_fig.add_annotation(text=result["error"], showarrow=False, font_size=12,
                                    xref="paper", yref="paper", x=0.5, y=0.5)
            shap_fig.update_layout(template="plotly_dark", paper_bgcolor=BG_DARK)
    except Exception as exc:
        shap_fig.add_annotation(text=f"SHAP unavailable: {exc}", showarrow=False,
                                font_size=11, xref="paper", yref="paper", x=0.5, y=0.5)
        shap_fig.update_layout(template="plotly_dark", paper_bgcolor=BG_DARK)

    return gauge, shap_fig, status_msg


# ── Callbacks: Analytics ──────────────────────────────────────────────────────

@app.callback(
    [Output("an-corr-chart", "figure"),
     Output("an-vol-chart", "figure"),
     Output("an-returns-dist", "figure")],
    [Input("an-refresh-btn", "n_clicks"),
     Input("an-interval", "n_intervals"),
     Input("an-window", "value")],
)
def update_analytics(_, __, window):
    window = window or 30

    price_df = _gold("""
        SELECT ticker, trade_date, log_return, daily_return, close
        FROM main_marts.fact_prices
        ORDER BY ticker, trade_date
    """)

    # ── Correlation heatmap ───────────────────────────────────────────────────
    corr_fig = go.Figure()
    if not price_df.empty and price_df["ticker"].nunique() > 1:
        pivot = price_df.pivot(index="trade_date", columns="ticker", values="log_return").dropna()
        if len(pivot) >= window:
            corr = pivot.tail(window).corr()
            tickers = corr.columns.tolist()
            z = corr.values
            text = [[f"{v:.2f}" for v in row] for row in z]
            corr_fig.add_trace(go.Heatmap(
                z=z, x=tickers, y=tickers,
                text=text, texttemplate="%{text}",
                colorscale=[
                    [0.0, "#EF5350"], [0.5, "#1e293b"], [1.0, "#26A69A"]
                ],
                zmid=0, zmin=-1, zmax=1,
                colorbar={"len": 0.8, "thickness": 12, "tickfont": {"size": 10}},
            ))
        corr_fig.update_layout(
            title=f"Rolling {window}-Day Return Correlation",
            template="plotly_dark", paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
            margin={"t": 50, "b": 40, "l": 80, "r": 20},
        )
    else:
        corr_fig.add_annotation(text="Need >= 2 tickers for correlation",
                                showarrow=False, font_size=13,
                                xref="paper", yref="paper", x=0.5, y=0.5)
        corr_fig.update_layout(template="plotly_dark", paper_bgcolor=BG_DARK)

    # ── Volatility regime ─────────────────────────────────────────────────────
    vol_fig = go.Figure()
    if not price_df.empty:
        palette = [ACCENT, GREEN, PURPLE, YELLOW]
        for i, (ticker, grp) in enumerate(price_df.groupby("ticker")):
            grp = grp.sort_values("trade_date").dropna(subset=["log_return"])
            if len(grp) < 20:
                continue
            rolling_vol = grp["log_return"].rolling(window).std() * np.sqrt(252) * 100
            color = palette[i % len(palette)]
            vol_fig.add_trace(go.Scatter(
                x=grp["trade_date"], y=rolling_vol,
                mode="lines", name=f"{ticker} Vol",
                line={"width": 2, "color": color},
            ))
            # High-vol threshold line (75th pct)
            threshold = rolling_vol.quantile(0.75)
            vol_fig.add_hline(
                y=threshold, line_dash="dot",
                line_color=color, opacity=0.35,
                annotation_text=f"{ticker} high-vol",
                annotation_position="right",
            )

    vol_fig.update_layout(
        title=f"Rolling {window}-Day Annualised Volatility (%)",
        template="plotly_dark", paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        yaxis_title="Ann. Vol %", xaxis_title=None,
        legend={"orientation": "h", "y": -0.15},
        margin={"t": 50, "b": 50, "l": 60, "r": 80},
    )

    # ── Returns distribution ──────────────────────────────────────────────────
    dist_fig = go.Figure()
    if not price_df.empty:
        palette = [ACCENT, GREEN, PURPLE, YELLOW]
        for i, (ticker, grp) in enumerate(price_df.groupby("ticker")):
            rets = grp["daily_return"].dropna()
            if rets.empty:
                continue
            dist_fig.add_trace(go.Histogram(
                x=rets, name=ticker, opacity=0.65,
                nbinsx=60,
                marker_color=palette[i % len(palette)],
            ))
    dist_fig.update_layout(
        title="Daily Return Distribution (%)",
        barmode="overlay",
        template="plotly_dark", paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        xaxis_title="Daily Return %", yaxis_title="Count",
        legend={"orientation": "h", "y": -0.2},
        margin={"t": 50, "b": 60, "l": 60, "r": 20},
    )

    return corr_fig, vol_fig, dist_fig


# ── Callbacks: Anomaly Log ────────────────────────────────────────────────────

@app.callback(
    Output("anom-table-container", "children"),
    [Input("anom-refresh-btn", "n_clicks"),
     Input("anom-ticker", "value"),
     Input("anom-days", "value")],
)
def update_anomaly_table(_, ticker, days):
    ticker_filter = f"AND ticker = '{ticker}'" if ticker else ""
    df = _ml(f"""
        SELECT ticker,
               CAST(trade_date AS VARCHAR) AS trade_date,
               ROUND(close, 2)                AS close,
               ROUND(daily_return, 2)         AS daily_return_pct,
               ROUND(volume_change_pct * 100, 1) AS volume_chg_pct,
               ROUND(rolling_vol_20 * 100, 1) AS ann_vol_pct,
               ROUND(anomaly_score, 4)        AS anomaly_score
        FROM ml.anomaly_scores
        WHERE trade_date >= current_date - INTERVAL '{days} days'
          AND is_anomaly = 1
          {ticker_filter}
        ORDER BY trade_date DESC, anomaly_score DESC
        LIMIT 500
    """)

    if df.empty:
        return dbc.Alert(
            [html.Strong("No anomalies found "),
             "for the selected filters. Historical data covers up to ~2 years; "
             "widen the look-back window or run the anomaly detector: ",
             html.Code("./scripts/phase6_train_models.sh")],
            color="info",
        )

    summary = dbc.Row([
        dbc.Col(html.Div([
            dbc.Badge(f"{len(df)} anomalies", color="danger", className="me-2"),
            html.Span(f"in the last {days} days", style={"color": TEXT_MUT, "fontSize": "0.85rem"}),
        ]), className="mb-3"),
    ])

    table = dash_table.DataTable(
        data=df.to_dict("records"),
        columns=[{"name": c.replace("_", " ").title(), "id": c} for c in df.columns],
        sort_action="native",
        filter_action="native",
        page_size=20,
        style_table={"overflowX": "auto"},
        style_header={"backgroundColor": BG_CARD, "color": TEXT_MUT,
                      "fontWeight": "600", "border": f"1px solid {BG_LINE}",
                      "fontSize": "0.8rem", "textTransform": "uppercase",
                      "letterSpacing": "0.05em"},
        style_data={"backgroundColor": BG_DARK, "color": "#f1f5f9",
                    "border": f"1px solid {BG_CARD}"},
        style_data_conditional=[
            {"if": {"row_index": "odd"}, "backgroundColor": BG_CARD},
            {"if": {"filter_query": "{anomaly_score} > 0.5"},
             "color": "#FC8181", "fontWeight": "600"},
            {"if": {"filter_query": "{daily_return_pct} < -3"},
             "color": RED},
            {"if": {"filter_query": "{daily_return_pct} > 3"},
             "color": GREEN},
        ],
        style_filter={"backgroundColor": BG_CARD, "color": "#f1f5f9"},
    )

    return html.Div([summary, table])


if __name__ == "__main__":
    port  = int(os.getenv("DASH_PORT", "8050"))
    debug = os.getenv("DASH_DEBUG", "true").lower() == "true"
    app.run(debug=debug, host="0.0.0.0", port=port)
