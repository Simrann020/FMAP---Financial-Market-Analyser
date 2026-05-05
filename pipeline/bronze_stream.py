"""Structured Streaming Kafka -> Delta Bronze with dead-letter handling."""

from __future__ import annotations

import os

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import col, current_timestamp, from_json
from pyspark.sql.types import DoubleType, StringType, StructField, StructType, TimestampType

from pipeline.spark_delta import resolve_s3a_endpoint

KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:29092")
TOPICS = os.getenv("KAFKA_BRONZE_TOPICS", "prices.stocks,prices.crypto")
BRONZE_PATH = os.getenv("BRONZE_DELTA_PATH", "s3a://market-lake/bronze/prices/")
DEAD_LETTER_PATH = os.getenv("DEAD_LETTER_PATH", "s3a://market-lake/bronze/dead-letter/")
CHECKPOINT_ROOT = os.getenv("CHECKPOINT_ROOT", "s3a://market-lake/checkpoints")
MINIO_ACCESS_KEY = os.getenv("MINIO_ROOT_USER", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_ROOT_PASSWORD", "minioadmin123")


EVENT_SCHEMA = StructType(
    [
        StructField("ticker", StringType(), nullable=False),
        StructField("event_type", StringType(), nullable=False),
        StructField("timestamp", TimestampType(), nullable=False),
        StructField("open", DoubleType(), nullable=False),
        StructField("high", DoubleType(), nullable=False),
        StructField("low", DoubleType(), nullable=False),
        StructField("close", DoubleType(), nullable=False),
        StructField("volume", DoubleType(), nullable=True),
        StructField("source", StringType(), nullable=True),
        StructField("ingested_at", TimestampType(), nullable=True),
    ]
)


def get_spark() -> SparkSession:
    endpoint = resolve_s3a_endpoint()
    spark = (
        SparkSession.builder.appName("fmap-bronze-stream")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .config("spark.hadoop.fs.s3a.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
        .config("spark.hadoop.fs.s3a.aws.credentials.provider", "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider")
        .config("spark.hadoop.fs.s3a.endpoint", endpoint)
        .config("spark.hadoop.fs.s3a.access.key", MINIO_ACCESS_KEY)
        .config("spark.hadoop.fs.s3a.secret.key", MINIO_SECRET_KEY)
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def split_valid_and_invalid(parsed_stream: DataFrame) -> tuple[DataFrame, DataFrame]:
    valid_stream = (
        parsed_stream.where(col("event").isNotNull())
        .select("topic", "partition", "offset", "published_at", "event.*")
        .withColumn("processed_at", current_timestamp())
    )
    invalid_stream = parsed_stream.where(col("event").isNull()).select(
        "topic", "partition", "offset", "published_at", col("raw_payload").alias("malformed_payload")
    )
    return valid_stream, invalid_stream


def run() -> None:
    spark = get_spark()

    kafka_stream = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP_SERVERS)
        .option("subscribe", TOPICS)
        .option("startingOffsets", "latest")
        .option("failOnDataLoss", "false")
        .load()
    )

    parsed_stream = (
        kafka_stream.selectExpr(
            "CAST(topic AS STRING) AS topic",
            "CAST(partition AS INT) AS partition",
            "CAST(offset AS BIGINT) AS offset",
            "CAST(timestamp AS TIMESTAMP) AS published_at",
            "CAST(value AS STRING) AS raw_payload",
        )
        .withColumn("event", from_json(col("raw_payload"), EVENT_SCHEMA))
    )

    valid_stream, invalid_stream = split_valid_and_invalid(parsed_stream=parsed_stream)

    valid_query = (
        valid_stream.writeStream.format("delta")
        .outputMode("append")
        .option("checkpointLocation", f"{CHECKPOINT_ROOT}/bronze-prices")
        .option("mergeSchema", "true")
        .start(BRONZE_PATH)
    )

    invalid_query = (
        invalid_stream.writeStream.format("json")
        .outputMode("append")
        .option("checkpointLocation", f"{CHECKPOINT_ROOT}/dead-letter")
        .start(DEAD_LETTER_PATH)
    )

    valid_query.awaitTermination()
    invalid_query.awaitTermination()


if __name__ == "__main__":
    run()
