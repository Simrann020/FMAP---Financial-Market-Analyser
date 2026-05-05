"""
Daily market brief pipeline.

Steps
-----
1. pull_market_summary  — SQL against DuckDB gold + ML layers
2. generate_narrative   — OpenAI GPT-4o structured prompt → 3-paragraph brief
3. export_top_mover_chart — Plotly candlestick → PNG (requires kaleido)
4. build_pdf            — FPDF2 report (cover + KPI table + chart + narrative)
5. send_email           — smtplib SMTP dispatch
6. generate_daily_brief — full orchestration
"""

from __future__ import annotations

import json
import os
import smtplib
import tempfile
from datetime import date, datetime, timedelta
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import plotly.graph_objects as go
from fpdf import FPDF
from openai import OpenAI

# ── Config ────────────────────────────────────────────────────────────────────

_PROJECT_ROOT = Path(__file__).resolve().parent.parent

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
REPORT_RECIPIENTS = [r.strip() for r in os.getenv("REPORT_RECIPIENTS", "").split(",") if r.strip()]
REPORT_OUTPUT_DIR = Path(os.getenv("REPORT_OUTPUT_DIR", str(_PROJECT_ROOT / "reports")))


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
    return str(_PROJECT_ROOT / p)


# ── 1. Data pull ──────────────────────────────────────────────────────────────

def pull_market_summary() -> dict[str, Any]:
    """Run all SQL queries and return a structured summary dict."""
    gold = _resolve_gold_db()
    ml_db = _resolve_ml_db()

    with duckdb.connect(gold, read_only=True) as conn:
        # Latest trade date
        latest_date: date = conn.execute(
            "SELECT MAX(trade_date) FROM main_marts.fact_prices"
        ).fetchone()[0]

        # Top 5 movers by absolute daily return
        top_movers: pd.DataFrame = conn.execute("""
            SELECT ticker, trade_date, open, high, low, close, volume,
                   ROUND(daily_return, 2) AS daily_return_pct,
                   sector, exchange
            FROM main_marts.fact_prices
            WHERE trade_date = ?
            ORDER BY ABS(daily_return) DESC NULLS LAST
            LIMIT 5
        """, [latest_date]).df()

        # Average RSI by sector (latest available RSI date per ticker)
        rsi_by_sector: pd.DataFrame = conn.execute("""
            SELECT f.sector,
                   ROUND(AVG(t.rsi_14), 1) AS avg_rsi_14,
                   COUNT(DISTINCT t.ticker)  AS n_tickers
            FROM main_reporting.mart_technical_indicators t
            JOIN main_marts.fact_prices f
              ON t.ticker = f.ticker AND t.trade_date = f.trade_date
            WHERE t.rsi_14 IS NOT NULL
            GROUP BY f.sector
            ORDER BY avg_rsi_14 DESC NULLS LAST
        """).df()

        # 7-day price change summary
        week_ago = (datetime.now() - timedelta(days=7)).date()
        weekly_perf: pd.DataFrame = conn.execute("""
            SELECT ticker,
                   FIRST(close ORDER BY trade_date ASC)  AS close_start,
                   LAST(close  ORDER BY trade_date ASC)  AS close_end,
                   ROUND((LAST(close ORDER BY trade_date ASC) -
                           FIRST(close ORDER BY trade_date ASC)) /
                          NULLIF(FIRST(close ORDER BY trade_date ASC), 0) * 100, 2) AS week_return_pct
            FROM main_marts.fact_prices
            WHERE trade_date >= ?
            GROUP BY ticker
            ORDER BY week_return_pct DESC NULLS LAST
        """, [week_ago]).df()

        # Candlestick history for top mover (last 30 days)
        top_ticker: str = top_movers["ticker"].iloc[0] if not top_movers.empty else None
        candle_df: pd.DataFrame = pd.DataFrame()
        if top_ticker:
            candle_df = conn.execute("""
                SELECT trade_date, open, high, low, close, volume
                FROM main_marts.fact_prices
                WHERE ticker = ?
                ORDER BY trade_date
                LIMIT 30
            """, [top_ticker]).df()

    # Anomaly count from ML DB (graceful skip if not available)
    anomaly_count = 0
    recent_anomalies: list[dict] = []
    try:
        with duckdb.connect(ml_db, read_only=True) as conn:
            anomaly_count = conn.execute("""
                SELECT COUNT(*) FROM ml.anomaly_scores
                WHERE trade_date >= current_date - INTERVAL '7 days'
                  AND is_anomaly = 1
            """).fetchone()[0]
            recent_anomalies = conn.execute("""
                SELECT ticker, trade_date, anomaly_score, daily_return
                FROM ml.anomaly_scores
                WHERE trade_date >= current_date - INTERVAL '7 days'
                  AND is_anomaly = 1
                ORDER BY anomaly_score DESC
                LIMIT 5
            """).df().to_dict("records")
    except Exception:  # noqa: BLE001
        pass

    return {
        "report_date": str(latest_date) if latest_date else str(date.today()),
        "top_movers": top_movers.to_dict("records"),
        "rsi_by_sector": rsi_by_sector.to_dict("records"),
        "weekly_performance": weekly_perf.to_dict("records"),
        "anomaly_count_7d": anomaly_count,
        "recent_anomalies": recent_anomalies,
        "top_ticker": top_ticker,
        "_candle_df": candle_df,  # kept for chart export, stripped before LLM call
    }


# ── 2. OpenAI narrative ───────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are a concise, professional market analyst writing a daily brief for portfolio managers.
Write exactly 3 paragraphs:
1. What happened today — highlight top movers, notable returns, overall sentiment.
2. ML signals — summarise anomaly detections and any RSI / indicator signals worth noting.
3. What to watch tomorrow — key levels, events, or tickers that warrant attention.

Use plain language, no jargon. Be specific about numbers from the data provided.
Do not use bullet points or headers — pure flowing prose only.
Keep the total response under 220 words."""


def generate_narrative(summary: dict[str, Any]) -> str:
    """
    Send market summary to OpenAI and return a 3-paragraph market brief.

    Falls back to a placeholder if OPENAI_API_KEY is not set.
    """
    # Strip internal chart data before sending to the API
    payload = {k: v for k, v in summary.items() if not k.startswith("_")}

    if not OPENAI_API_KEY or "your_openai" in OPENAI_API_KEY.lower():
        return (
            "AI narrative unavailable — set OPENAI_API_KEY in .env.\n\n"
            f"Report date: {payload.get('report_date', 'N/A')}. "
            f"Top mover: {payload['top_movers'][0]['ticker'] if payload['top_movers'] else 'N/A'}. "
            f"Anomalies detected (7d): {payload['anomaly_count_7d']}."
        )

    client = OpenAI(api_key=OPENAI_API_KEY)
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": f"Market data for {payload['report_date']}:\n\n{json.dumps(payload, default=str, indent=2)}"},
        ],
        temperature=0.4,
        max_tokens=400,
    )
    return response.choices[0].message.content.strip()


# ── 3. Chart export ───────────────────────────────────────────────────────────

def export_top_mover_chart(candle_df: pd.DataFrame, ticker: str) -> Path | None:
    """Render a candlestick + volume chart for the top mover and save as PNG."""
    if candle_df.empty:
        return None

    try:
        import kaleido  # noqa: F401 — confirms kaleido is available
    except ImportError:
        print("kaleido not installed — skipping chart export. Run: pip install kaleido")
        return None

    from plotly.subplots import make_subplots

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.75, 0.25],
                        vertical_spacing=0.03)

    fig.add_trace(go.Candlestick(
        x=candle_df["trade_date"],
        open=candle_df["open"], high=candle_df["high"],
        low=candle_df["low"],   close=candle_df["close"],
        name=ticker,
        increasing_line_color="#26A69A", decreasing_line_color="#EF5350",
    ), row=1, col=1)

    fig.add_trace(go.Bar(
        x=candle_df["trade_date"], y=candle_df["volume"],
        name="Volume", marker_color="#5C6BC0", opacity=0.6,
    ), row=2, col=1)

    fig.update_layout(
        title=f"{ticker} - 30-Day Price History",
        template="plotly_white",
        xaxis_rangeslider_visible=False,
        showlegend=False,
        height=500, width=900,
        margin={"t": 60, "b": 40, "l": 60, "r": 30},
    )

    out_dir = REPORT_OUTPUT_DIR / "charts"
    out_dir.mkdir(parents=True, exist_ok=True)
    chart_path = out_dir / f"{ticker}_{date.today()}.png"
    fig.write_image(str(chart_path))
    return chart_path


# ── 4. PDF generation ─────────────────────────────────────────────────────────

class _ReportPDF(FPDF):
    def __init__(self, report_date: str) -> None:
        super().__init__()
        self._report_date = report_date

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 8, f"Financial Market Analytics Platform  |  {self._report_date}", align="L")
        self.ln(2)
        self.set_draw_color(200, 200, 200)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)
        self.set_text_color(0, 0, 0)

    def footer(self) -> None:
        self.set_y(-13)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f"Page {self.page_no()}  |  Generated {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}", align="C")


def build_pdf(summary: dict[str, Any], narrative: str, chart_path: Path | None) -> Path:
    """Assemble the full PDF report and return its path."""
    report_date = summary["report_date"]
    top_movers = summary["top_movers"]
    rsi_sectors = summary["rsi_by_sector"]
    weekly = summary["weekly_performance"]
    anomaly_count = summary["anomaly_count_7d"]

    pdf = _ReportPDF(report_date)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_margins(20, 20, 20)

    # ── Cover page ────────────────────────────────────────────────────────────
    pdf.add_page()
    pdf.set_fill_color(30, 41, 59)
    pdf.rect(0, 0, 210, 297, "F")

    pdf.set_y(80)
    pdf.set_font("Helvetica", "B", 28)
    pdf.set_text_color(248, 250, 252)
    pdf.cell(0, 14, "Daily Market Brief", align="C")
    pdf.ln(10)

    pdf.set_font("Helvetica", "", 16)
    pdf.set_text_color(148, 163, 184)
    pdf.cell(0, 10, report_date, align="C")
    pdf.ln(8)

    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 8, "Financial Market Analytics Platform", align="C")
    pdf.ln(6)
    pdf.cell(0, 8, "AI-Powered  ·  Automated  ·  Daily", align="C")

    # KPI strip
    pdf.set_y(200)
    kpis = [
        ("Tickers Tracked", str(len({m["ticker"] for m in top_movers}))),
        ("7d Anomalies", str(anomaly_count)),
        ("Top Mover", top_movers[0]["ticker"] if top_movers else "-"),
        ("Best Return", f"{top_movers[0].get('daily_return_pct', 0):+.2f}%" if top_movers else "-"),
    ]
    col_w = (210 - 40) / len(kpis)
    for label, value in kpis:
        x = pdf.get_x()
        pdf.set_font("Helvetica", "B", 18)
        pdf.set_text_color(99, 179, 237)
        pdf.cell(col_w, 10, value, align="C")
        pdf.set_x(x)
        pdf.set_y(pdf.get_y() + 10)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(col_w, 6, label, align="C")
        pdf.set_y(pdf.get_y() - 16)
        pdf.set_x(x + col_w)

    # ── KPI / data page ───────────────────────────────────────────────────────
    pdf.add_page()
    pdf.set_text_color(0, 0, 0)

    def _section_title(text: str) -> None:
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_fill_color(30, 41, 59)
        pdf.set_text_color(255, 255, 255)
        pdf.cell(0, 8, f"  {text}", fill=True, ln=True)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(2)

    def _table(headers: list[str], rows: list[list[str]], col_widths: list[float]) -> None:
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_fill_color(51, 65, 85)
        pdf.set_text_color(255, 255, 255)
        for h, w in zip(headers, col_widths):
            pdf.cell(w, 7, h, border=0, fill=True, align="C")
        pdf.ln()
        pdf.set_font("Helvetica", "", 9)
        for i, row in enumerate(rows):
            pdf.set_fill_color(248, 250, 252) if i % 2 == 0 else pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(30, 41, 59)
            for cell, w in zip(row, col_widths):
                pdf.cell(w, 6, str(cell), border=0, fill=True, align="C")
            pdf.ln()
        pdf.ln(4)

    # Top movers table
    _section_title("Top Movers")
    _table(
        ["Ticker", "Sector", "Close", "Daily Return %", "Volume"],
        [[m.get("ticker",""), m.get("sector",""), f"${m.get('close',0):.2f}",
          f"{m.get('daily_return_pct',0):+.2f}%", f"{m.get('volume',0):,.0f}"]
         for m in top_movers],
        [25, 55, 30, 35, 30],
    )

    # Weekly performance
    _section_title("7-Day Performance")
    _table(
        ["Ticker", "Start Price", "End Price", "Week Return %"],
        [[w.get("ticker",""), f"${w.get('close_start',0):.2f}",
          f"${w.get('close_end',0):.2f}", f"{w.get('week_return_pct',0):+.2f}%"]
         for w in weekly[:8]],
        [35, 45, 45, 45],
    )

    # RSI by sector
    if rsi_sectors:
        _section_title("Average RSI by Sector")
        _table(
            ["Sector", "Avg RSI(14)", "Tickers"],
            [[r.get("sector",""), str(r.get("avg_rsi_14","N/A")), str(r.get("n_tickers",""))]
             for r in rsi_sectors],
            [90, 40, 30],
        )

    # Anomaly callout
    _section_title("Anomaly Detection (7-Day)")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 7, f"  {anomaly_count} anomalous bar(s) detected in the past 7 days.", ln=True)
    pdf.ln(2)

    # ── Chart page ────────────────────────────────────────────────────────────
    if chart_path and chart_path.exists():
        pdf.add_page()
        _section_title(f"Price Chart - {summary.get('top_ticker', '')}")
        pdf.ln(4)
        avail_w = pdf.w - pdf.l_margin - pdf.r_margin
        pdf.image(str(chart_path), x=pdf.l_margin, w=avail_w)

    # ── AI narrative page ─────────────────────────────────────────────────────
    pdf.add_page()
    _section_title("AI Market Brief")
    pdf.ln(4)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(30, 41, 59)
    _LATIN1_SUBS = str.maketrans({"—": " - ", "–": " - ", "‘": "'", "’": "'", "“": '"', "”": '"'})
    for para in narrative.split("\n\n"):
        para = para.strip().translate(_LATIN1_SUBS)
        if para:
            pdf.multi_cell(0, 6, para)
            pdf.ln(5)

    # Write PDF
    REPORT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = REPORT_OUTPUT_DIR / f"market_brief_{report_date}.pdf"
    pdf.output(str(out_path))
    print(f"PDF written → {out_path}")
    return out_path


# ── 5. Email dispatch ─────────────────────────────────────────────────────────

def send_email(pdf_path: Path) -> None:
    """Send the PDF report via SMTP. Silently skips if SMTP is not configured."""
    if not SMTP_HOST or "smtp.example" in SMTP_HOST or not REPORT_RECIPIENTS:
        print("SMTP not configured — skipping email dispatch.")
        return

    msg = MIMEMultipart()
    msg["From"] = SMTP_USERNAME
    msg["To"] = ", ".join(REPORT_RECIPIENTS)
    msg["Subject"] = f"Daily Market Brief - {date.today()}"

    body = MIMEText(
        f"Please find today's automated market brief attached.\n\n"
        f"Generated by the Financial Market Analytics Platform on {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}.",
        "plain",
    )
    msg.attach(body)

    with pdf_path.open("rb") as f:
        attachment = MIMEApplication(f.read(), _subtype="pdf")
        attachment.add_header("Content-Disposition", "attachment", filename=pdf_path.name)
        msg.attach(attachment)

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(SMTP_USERNAME, SMTP_PASSWORD)
            server.sendmail(SMTP_USERNAME, REPORT_RECIPIENTS, msg.as_string())
        print(f"Report emailed to: {', '.join(REPORT_RECIPIENTS)}")
    except Exception as exc:  # noqa: BLE001
        print(f"Email failed: {exc}")


# ── 6. Orchestration ──────────────────────────────────────────────────────────

def generate_daily_brief() -> Path:
    """Run the full pipeline and return the path to the generated PDF."""
    print(f"[{datetime.now():%H:%M:%S}] Pulling market summary...")
    summary = pull_market_summary()

    print(f"[{datetime.now():%H:%M:%S}] Generating AI narrative ({OPENAI_MODEL})...")
    narrative = generate_narrative(summary)

    print(f"[{datetime.now():%H:%M:%S}] Exporting chart for {summary['top_ticker']}...")
    chart_path = export_top_mover_chart(summary["_candle_df"], summary["top_ticker"] or "")

    print(f"[{datetime.now():%H:%M:%S}] Building PDF...")
    pdf_path = build_pdf(summary, narrative, chart_path)

    print(f"[{datetime.now():%H:%M:%S}] Dispatching email...")
    send_email(pdf_path)

    return pdf_path


if __name__ == "__main__":
    path = generate_daily_brief()
    print(f"\nDone — {path}")
