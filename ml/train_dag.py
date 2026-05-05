"""Airflow DAG: weekly retrain of LSTM + anomaly detector + SHAP explainer."""

from __future__ import annotations

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator

default_args = {
    "owner": "fmap",
    "retries": 1,
    "retry_delay": timedelta(minutes=10),
}


def _retrain_lstm() -> None:
    import sys
    sys.path.insert(0, "/opt/fmap")
    from ml.lstm_model import train_all_tickers
    results = train_all_tickers()
    for r in results:
        print(r)


def _retrain_anomaly() -> None:
    import sys
    sys.path.insert(0, "/opt/fmap")
    from ml.anomaly_detector import train_all_anomaly_detectors
    results = train_all_anomaly_detectors()
    for r in results:
        print(r)


def _run_shap() -> None:
    import sys
    sys.path.insert(0, "/opt/fmap")
    from ml.shap_explainer import explain_latest_model
    results = explain_latest_model()
    for r in results:
        print(r)


with DAG(
    dag_id="ml_weekly_retrain",
    description="Weekly retrain: LSTM direction classifier + Isolation Forest anomaly detector + SHAP",
    schedule_interval="0 2 * * 0",  # every Sunday at 02:00 UTC
    start_date=datetime(2024, 1, 1),
    catchup=False,
    default_args=default_args,
    tags=["fmap", "ml", "retrain"],
) as dag:

    retrain_lstm = PythonOperator(
        task_id="retrain_lstm",
        python_callable=_retrain_lstm,
    )

    retrain_anomaly = PythonOperator(
        task_id="retrain_anomaly_detector",
        python_callable=_retrain_anomaly,
    )

    run_shap = PythonOperator(
        task_id="run_shap_explainer",
        python_callable=_run_shap,
    )

    [retrain_lstm, retrain_anomaly] >> run_shap
