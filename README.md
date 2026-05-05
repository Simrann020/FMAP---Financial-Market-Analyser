# Financial Market Analytics Platform

End-to-end local platform for streaming, processing, modeling, and reporting on market data.

---

## Architecture

```
Polygon.io REST API
        │
        ▼
  Kafka (confluent)          yfinance (historical seed)
        │                           │
        ▼                           ▼
  Spark Structured Streaming   data/historical/*.parquet
        │
        ▼
  Delta Lake — Bronze  (s3a://market-lake/bronze/prices/)
        │
        │  Great Expectations gate
        ▼
  Delta Lake — Silver  (s3a://market-lake/silver/prices/)
        │
        │  dbt + DuckDB
        ▼
  Gold Layer — fmap_gold.duckdb
  ├── dim_tickers / dim_dates
  ├── fact_prices
  └── mart_technical_indicators  (RSI, MACD, BB, EMA)
        │
   ┌────┴────────────────────────┐
   │                             │
   ▼                             ▼
ML Models (PyTorch LSTM,    Analytics module
Isolation Forest, SHAP)     (rolling corr, volatility,
   │                         Prophet, returns stats)
   ▼                             │
MLflow registry                  │
   │                             │
   └────────────┬────────────────┘
                │
          ┌─────┴──────┐
          │             │
          ▼             ▼
    FastAPI API    Plotly Dash      Airflow DAGs
    /predict       4-page app       (dbt, ML retrain,
    /anomalies     Overview         daily brief)
    /summary       Price Explorer        │
                   ML Insights           ▼
                   Anomaly Log    OpenAI GPT-4o
                                  + FPDF2 PDF report
                                  + SMTP email
```

---

## Stack

| Layer | Tool | Purpose |
|---|---|---|
| Ingestion | Kafka + Polygon.io | Live OHLCV streaming |
| Ingestion | yfinance | Historical data seed |
| Storage | Delta Lake on MinIO | Bronze / Silver medallion |
| Processing | Apache Spark | Structured Streaming + batch |
| Data Quality | Great Expectations 1.1 | Bronze → Silver gate |
| Gold Layer | dbt-core + DuckDB | Star schema + technical indicators |
| ML | PyTorch LSTM | Next-day price direction |
| ML | Isolation Forest | Anomaly detection |
| ML | SHAP + GBM surrogate | Feature explainability |
| Tracking | MLflow | Experiment logging + model registry |
| Analytics | Prophet + Pandas | Trend decomposition, returns stats |
| AI Reporting | OpenAI GPT-4o-mini | 3-paragraph daily market brief |
| PDF | FPDF2 | Formatted daily report with charts |
| API | FastAPI | /predict, /anomalies, /summary |
| Dashboard | Plotly Dash | 4-page interactive UI |
| BI | Metabase | KPI cards on DuckDB gold |
| Orchestration | Apache Airflow | Daily + weekly DAGs |
| Infra | Docker Compose | Full local stack |
| CI | GitHub Actions | dbt tests on every PR |
| Deploy | Render | FastAPI + Dash public URL |

---

## Quick Start

### 1. Clone and configure

```bash
git clone <your-repo-url>
cd financial-market-analytics-platform
cp .env.example .env
# Edit .env — set POLYGON_API_KEY and OPENAI_API_KEY
```

### 2. Start the stack

```bash
docker compose up -d
python health_check.py        # verify all 7 services are up
```

### 3. Run Phase 2 — bronze streaming

```bash
./scripts/phase2_bootstrap.sh   # create Kafka topics + MinIO bucket
./scripts/phase2_run_stream.sh  # start Spark bronze stream
./scripts/phase2_run_producer.sh # start Polygon producer
```

### 4. Seed historical data (recommended for ML)

```bash
python ingestion/historical_loader.py   # downloads 2 years via yfinance
```

### 5. Run Phase 3 — silver promotion

```bash
./scripts/phase3_run_silver.sh
```

### 6. Run Phase 4 — dbt gold layer

```bash
pip install dbt-core dbt-duckdb
./scripts/phase4_run_dbt.sh
```

### 7. Train ML models (Phase 6)

```bash
pip install torch scikit-learn mlflow shap
./scripts/phase6_train_models.sh
mlflow ui --backend-store-uri mlruns   # view experiments at localhost:5000
```

### 8. Generate daily report (Phase 7)

```bash
pip install fpdf2 openai kaleido
./scripts/phase7_run_report.sh
# PDF written to reports/market_brief_YYYY-MM-DD.pdf
```

### 9. Launch dashboard

```bash
pip install dash dash-bootstrap-components
python dashboard/app.py
# Open http://localhost:8050
```

### 10. Launch API

```bash
pip install fastapi uvicorn
python api/main.py
# Open http://localhost:8000/docs
```

---

## Services

| Service | URL |
|---|---|
| Kafka | `localhost:29092` |
| MinIO API | `localhost:9000` |
| MinIO Console | `localhost:9001` |
| Spark Master UI | `localhost:8080` |
| Airflow UI | `localhost:8081` |
| Metabase | `localhost:3000` |
| FastAPI | `localhost:8000` |
| Plotly Dash | `localhost:8050` |
| MLflow UI | `localhost:5000` (run manually) |

---

## Phase Scripts

| Script | Phase | What it does |
|---|---|---|
| `scripts/phase2_bootstrap.sh` | 2 | Kafka topics + MinIO bucket |
| `scripts/phase2_run_stream.sh` | 2 | Spark bronze stream |
| `scripts/phase2_run_producer.sh` | 2 | Polygon Kafka producer |
| `scripts/phase3_run_silver.sh` | 3 | Silver clean + GE gate |
| `scripts/phase4_run_dbt.sh` | 4 | dbt gold layer |
| `scripts/phase5_run_analytics.sh` | 5 | Analytics smoke-test |
| `scripts/phase6_train_models.sh` | 6 | LSTM + Isolation Forest + SHAP |
| `scripts/phase7_run_report.sh` | 7 | Daily PDF report |

---

## Environment Variables

Copy `.env.example` to `.env` and fill in:

| Variable | Required | Description |
|---|---|---|
| `POLYGON_API_KEY` | Yes | Polygon.io API key for live prices |
| `OPENAI_API_KEY` | Yes | OpenAI key for AI market brief |
| `MINIO_ROOT_USER` | Yes | MinIO credentials (default: minioadmin) |
| `MINIO_ROOT_PASSWORD` | Yes | MinIO password |
| `MARKET_TICKERS` | No | Comma-separated tickers (default: AAPL,BTC-USD) |
| `SLACK_WEBHOOK_URL` | No | Slack alert on GE failures |
| `SMTP_HOST` | No | Email dispatch for daily report |

---

## Deployment (Render)

```bash
# Push fmap_gold.duckdb + fmap_ml.duckdb to Render persistent disk
# Then deploy using render.yaml
render deploy
```

See [render.yaml](render.yaml) for the service configuration.

---

## Troubleshooting

**Polygon 403 Forbidden** — Minute/hour bars require a paid plan. Set `POLYGON_AGG_TIMESPAN=day` in `.env`.

**Polygon 429 Too Many Requests** — Increase `POLYGON_HTTP_MIN_INTERVAL_SECONDS` in `.env`.

**Silver has 0 rows** — Run `python ingestion/historical_loader.py` to seed historical data, then re-run phase 3.

**ML models skip (insufficient data)** — Need ≥ 40 bars per ticker in `mart_technical_indicators`. Seed historical data first.

**dbt delta_scan error** — Ensure MinIO is running and `MINIO_ENDPOINT=localhost:9000` is set in `.env`.
