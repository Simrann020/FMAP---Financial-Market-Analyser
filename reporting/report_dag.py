"""Airflow DAG: daily 7am UTC — SQL → OpenAI → PDF → email."""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator

default_args = {
    "owner": "fmap",
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}


def _pull_summary(**context) -> None:
    import sys
    sys.path.insert(0, "/opt/fmap")
    from reporting.daily_brief import pull_market_summary
    summary = pull_market_summary()
    # Push to XCom (strip the non-serialisable candle DataFrame)
    context["ti"].xcom_push(key="summary", value={k: v for k, v in summary.items() if not k.startswith("_")})
    print(f"Summary pulled for date: {summary['report_date']}")


def _generate_narrative(**context) -> None:
    import sys
    sys.path.insert(0, "/opt/fmap")
    from reporting.daily_brief import generate_narrative
    summary = context["ti"].xcom_pull(key="summary", task_ids="pull_market_summary")
    narrative = generate_narrative(summary)
    context["ti"].xcom_push(key="narrative", value=narrative)
    print(f"Narrative generated ({len(narrative)} chars)")


def _build_and_send(**context) -> None:
    import sys
    sys.path.insert(0, "/opt/fmap")
    from reporting.daily_brief import (
        build_pdf,
        export_top_mover_chart,
        pull_market_summary,
        send_email,
    )

    summary = context["ti"].xcom_pull(key="summary", task_ids="pull_market_summary")
    narrative = context["ti"].xcom_pull(key="narrative", task_ids="generate_narrative")

    # Re-pull candle data (XCom can't carry DataFrames reliably)
    full_summary = pull_market_summary()
    chart_path = export_top_mover_chart(full_summary["_candle_df"], full_summary.get("top_ticker") or "")
    pdf_path = build_pdf(summary, narrative, chart_path)
    send_email(pdf_path)
    print(f"Report complete: {pdf_path}")


with DAG(
    dag_id="daily_market_brief",
    description="Daily market brief: SQL → OpenAI GPT-4o → FPDF2 PDF → SMTP",
    schedule_interval="0 7 * * *",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    default_args=default_args,
    tags=["fmap", "reporting", "ai"],
) as dag:

    pull = PythonOperator(
        task_id="pull_market_summary",
        python_callable=_pull_summary,
    )

    narrative = PythonOperator(
        task_id="generate_narrative",
        python_callable=_generate_narrative,
    )

    build_send = PythonOperator(
        task_id="build_and_send_pdf",
        python_callable=_build_and_send,
    )

    pull >> narrative >> build_send
