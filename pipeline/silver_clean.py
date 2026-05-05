"""Bronze Delta → silver Delta: cleansing, enrichment, GE gate, Slack on failure."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone

from pyspark.sql import Window
from pyspark.sql import functions as F

from pipeline.dq_suite import notify_slack, run_promotion_validator
from pipeline.spark_delta import get_spark_delta

BRONZE_PATH = os.getenv("BRONZE_DELTA_PATH", "s3a://market-lake/bronze/prices/")
SILVER_PATH = os.getenv("SILVER_DELTA_PATH", "s3a://market-lake/silver/prices/")
PROMOTION_LOOKBACK_DAYS = int(os.getenv("SILVER_PROMOTION_LOOKBACK_DAYS", "7"))
ALLOWED_TICKERS = [
    t.strip().upper()
    for t in os.getenv("MARKET_TICKERS", "AAPL,BTC-USD").split(",")
    if t.strip()
]


def build_silver_tables(bronze_path: str):
    print("Starting Spark session for silver job...", flush=True)
    spark = get_spark_delta("fmap-silver-clean")

    print(f"Loading bronze Delta from {bronze_path} (first I/O may take 30–120s)...", flush=True)
    bronze = spark.read.format("delta").load(bronze_path)
    print("Bronze table reference ready; building transforms...", flush=True)

    w_dedupe = Window.partitionBy("ticker", "timestamp").orderBy(
        F.col("processed_at").desc_nulls_last(),
        F.col("offset").desc_nulls_last(),
    )

    cleaned = bronze.withColumn("_rn", F.row_number().over(w_dedupe)).filter(F.col("_rn") == 1).drop("_rn")

    for col_name in ("open", "high", "low", "close", "volume"):
        cleaned = cleaned.withColumn(col_name, F.col(col_name).cast("double"))
    cleaned = cleaned.withColumn("timestamp", F.col("timestamp").cast("timestamp"))

    w_ff = Window.partitionBy("ticker").orderBy("timestamp").rowsBetween(Window.unboundedPreceding, 0)
    for col_name in ("open", "high", "low", "close", "volume"):
        cleaned = cleaned.withColumn(
            col_name,
            F.last(F.when(F.col(col_name).isNotNull(), F.col(col_name)), ignorenulls=True).over(w_ff),
        )

    cleaned = cleaned.filter(F.col("volume").isNotNull() & (F.col("volume") > F.lit(0.0)))

    cleaned = cleaned.withColumn("trade_date", F.to_date(F.col("timestamp")))
    w_row = Window.partitionBy("ticker").orderBy("timestamp")
    cleaned = cleaned.withColumn("prev_close", F.lag("close", 1).over(w_row))

    cleaned = cleaned.withColumn(
        "daily_return",
        F.when(F.col("prev_close").isNull() | (F.col("prev_close") == F.lit(0.0)), None).otherwise(
            (F.col("close") - F.col("prev_close")) / F.col("prev_close") * F.lit(100.0)
        ),
    )
    cleaned = cleaned.withColumn(
        "log_return",
        F.when(F.col("prev_close").isNull() | (F.col("prev_close") == F.lit(0.0)), None).otherwise(
            F.log(F.col("close") / F.col("prev_close"))
        ),
    )

    vwap_df = cleaned.groupBy("ticker", "trade_date").agg(
        (F.sum(F.col("close") * F.col("volume")) / F.sum("volume")).alias("vwap")
    )

    enriched = cleaned.join(vwap_df, on=["ticker", "trade_date"], how="left").drop("prev_close")
    enriched = enriched.withColumn("hl_spread", F.col("high") - F.col("low"))

    cutoff = datetime.now(timezone.utc) - timedelta(days=PROMOTION_LOOKBACK_DAYS)
    gated = enriched.filter(F.col("timestamp") >= F.lit(cutoff))

    order_cols = [
        "topic",
        "partition",
        "offset",
        "published_at",
        "ticker",
        "event_type",
        "timestamp",
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "daily_return",
        "log_return",
        "hl_spread",
        "vwap",
        "source",
        "ingested_at",
        "processed_at",
    ]
    present_gated = [c for c in order_cols if c in gated.columns]
    present_all = [c for c in order_cols if c in enriched.columns]

    candidates = gated.select(*present_gated)
    enriched_out = enriched.select(*present_all)
    print("Transform plan built; next step counts promotion-window rows.", flush=True)
    return spark, candidates, enriched_out


def run() -> int:
    print(f"Phase 3 — silver clean + GE gate | bronze={BRONZE_PATH} | silver={SILVER_PATH}", flush=True)

    spark, candidate_df, enriched_all = build_silver_tables(BRONZE_PATH)

    print("Running Spark action: count() on promotion-window rows...", flush=True)
    cnt = candidate_df.count()
    print(f"Silver candidate rows (last {PROMOTION_LOOKBACK_DAYS}d window): {cnt}")

    if cnt == 0:
        notify_slack("Great Expectations gate failed: silver candidate DataFrame empty after temporal filter.")
        print("Promotion blocked: zero rows.")
        spark.stop()
        return 1

    ok, summary = run_promotion_validator(
        spark=spark,
        candidate_df=candidate_df,
        allowed_tickers=ALLOWED_TICKERS,
    )
    print(f"Great Expectations: {summary}")

    if ok:
        print(f"Writing silver Delta to {SILVER_PATH}")
        enriched_all.write.format("delta").mode("overwrite").save(SILVER_PATH)
        print("Silver promotion succeeded.")
        spark.stop()
        return 0

    notify_slack(f"Silver promotion blocked — Great Expectations gate failed. {summary}")
    print("Silver promotion FAILED — Slack notified (if webhook configured).")
    spark.stop()
    return 1


if __name__ == "__main__":
    sys.exit(run())
