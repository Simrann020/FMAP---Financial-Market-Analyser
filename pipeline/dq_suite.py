"""Great Expectations gate for bronze → silver promotion."""

from __future__ import annotations

import os

import requests
import great_expectations as gx
from great_expectations.core.batch import Batch, LegacyBatchDefinition
from great_expectations.core.expectation_suite import ExpectationSuite
from great_expectations.core.id_dict import IDDict
from great_expectations.execution_engine.sparkdf_batch_data import SparkDFBatchData
from great_expectations.execution_engine.sparkdf_execution_engine import SparkDFExecutionEngine
from great_expectations.validator.validator import Validator
from pyspark.sql import DataFrame
from pyspark.sql import SparkSession


def notify_slack(message: str) -> None:
    url = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    if not url or "hooks.slack.com/services/your" in url:
        return
    try:
        requests.post(url, json={"text": message[:3900]}, timeout=15)
    except requests.RequestException as exc:
        print(f"Slack notify failed: {exc}")


def _promotion_expectations(allowed_tickers: list[str]) -> list[dict]:
    """GX 1.x suite payload uses keys `type` + `kwargs` per expectation."""

    specs: list[dict] = [
        {"type": "expect_table_row_count_to_be_between", "kwargs": {"min_value": 1}},
        {"type": "expect_column_values_to_not_be_null", "kwargs": {"column": "open"}},
        {"type": "expect_column_values_to_not_be_null", "kwargs": {"column": "high"}},
        {"type": "expect_column_values_to_not_be_null", "kwargs": {"column": "low"}},
        {"type": "expect_column_values_to_not_be_null", "kwargs": {"column": "close"}},
        {"type": "expect_column_values_to_not_be_null", "kwargs": {"column": "volume"}},
        {"type": "expect_column_values_to_not_be_null", "kwargs": {"column": "ticker"}},
        {"type": "expect_column_values_to_not_be_null", "kwargs": {"column": "hl_spread"}},
        {
            "type": "expect_column_values_to_be_between",
            "kwargs": {"column": "close", "min_value": 0, "strict_min": True, "mostly": 1.0},
        },
        {
            "type": "expect_column_values_to_be_between",
            "kwargs": {"column": "volume", "min_value": 0, "strict_min": True, "mostly": 1.0},
        },
        {
            "type": "expect_column_values_to_be_between",
            "kwargs": {"column": "hl_spread", "min_value": 0, "mostly": 1.0},
        },
    ]
    if allowed_tickers:
        specs.append(
            {
                "type": "expect_column_values_to_be_in_set",
                "kwargs": {"column": "ticker", "value_set": allowed_tickers, "mostly": 1.0},
            }
        )
    return specs


def run_promotion_validator(spark: SparkSession, candidate_df: DataFrame, allowed_tickers: list[str]) -> tuple[bool, str]:
    # GX 1.1 Validator.validate() consults project_manager; without a context you get DataContextRequiredError.
    gx.get_context(mode="ephemeral")

    suite = ExpectationSuite(
        name="silver_prices_promotion",
        expectations=_promotion_expectations(allowed_tickers=allowed_tickers),
    )

    execution_engine = SparkDFExecutionEngine(spark=spark)
    batch_definition = LegacyBatchDefinition(
        datasource_name="fmap_pipeline",
        data_connector_name="runtime",
        data_asset_name="silver_prices_candidate",
        batch_identifiers=IDDict({"stage": "silver_promotion"}),
    )
    batch_data = SparkDFBatchData(execution_engine, candidate_df)
    gx_batch = Batch(data=batch_data, batch_definition=batch_definition)

    validator = Validator(
        execution_engine=execution_engine,
        batches=[gx_batch],
        expectation_suite=suite,
    )

    results = validator.validate()
    summary = (
        f"success={results.success}, evaluated_expectations={results.statistics.get('evaluated_expectations')}, "
        f"successful_expectations={results.statistics.get('successful_expectations')}"
    )
    return bool(results.success), summary
