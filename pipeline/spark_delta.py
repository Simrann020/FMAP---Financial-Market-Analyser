"""Shared Spark session bootstrap for Delta on MinIO (S3A)."""

from __future__ import annotations

import os

from pyspark.sql import SparkSession

MINIO_ACCESS_KEY = os.getenv("MINIO_ROOT_USER", "minioadmin")
MINIO_SECRET_KEY = os.getenv("MINIO_ROOT_PASSWORD", "minioadmin123")


def resolve_s3a_endpoint() -> str:
    """S3A endpoint for Spark. Host .env often uses localhost:9000; inside Docker that must be minio:9000."""
    override = os.getenv("SPARK_S3A_ENDPOINT", "").strip()
    if override:
        return override
    raw = (os.getenv("S3_ENDPOINT") or "http://minio:9000").strip()
    if os.path.exists("/.dockerenv") and ("localhost" in raw or "127.0.0.1" in raw):
        return "http://minio:9000"
    return raw or "http://minio:9000"


def get_spark_delta(app_name: str) -> SparkSession:
    endpoint = resolve_s3a_endpoint()
    spark = (
        SparkSession.builder.appName(app_name)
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
