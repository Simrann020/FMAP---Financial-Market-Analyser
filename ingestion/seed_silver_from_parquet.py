"""
Load local data/historical/*.parquet files directly into the silver Delta table on MinIO.

This bypasses the Kafka → bronze → silver path and the 7-day temporal filter,
so the full 2-year history becomes available for dbt and ML.

Usage:
    python ingestion/seed_silver_from_parquet.py
"""

from __future__ import annotations

import ast
import os
from pathlib import Path
from datetime import timezone

import pandas as pd
import pyarrow as pa
from deltalake import write_deltalake

PROJECT_ROOT = Path(__file__).resolve().parent.parent

HISTORICAL_DIR = Path(os.getenv("HISTORICAL_OUTPUT_DIR", str(PROJECT_ROOT / "data" / "historical")))
SILVER_PATH = os.getenv("SILVER_DELTA_PATH", "s3://market-lake/silver/prices/")
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
MINIO_USER = os.getenv("MINIO_ROOT_USER", "minioadmin")
MINIO_PASSWORD = os.getenv("MINIO_ROOT_PASSWORD", "minioadmin123")

STORAGE_OPTIONS = {
    "endpoint_url": f"http://{MINIO_ENDPOINT}",
    "access_key_id": MINIO_USER,
    "secret_access_key": MINIO_PASSWORD,
    "allow_http": "true",
    "aws_virtual_hosted_style_request": "false",
}


def _normalize_historical_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Flatten yfinance-style columns (MultiIndex or tuple repr strings saved to Parquet)."""
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = [str(col[0]).strip().lower() for col in out.columns]
    else:
        cleaned: list[str] = []
        for c in out.columns:
            if isinstance(c, str) and c.startswith("(") and c.endswith(")"):
                try:
                    tup = ast.literal_eval(c)
                    if isinstance(tup, tuple) and tup:
                        cleaned.append(str(tup[0]).strip().lower())
                    else:
                        cleaned.append(c.strip().lower())
                except (SyntaxError, ValueError, TypeError):
                    cleaned.append(str(c).strip().lower())
            elif isinstance(c, tuple):
                cleaned.append(str(c[0]).strip().lower())
            else:
                cleaned.append(str(c).strip().lower())
        out.columns = cleaned
    return out


def _load_parquets() -> pd.DataFrame:
    frames = []
    for parquet_file in HISTORICAL_DIR.rglob("*.parquet"):
        df = pd.read_parquet(parquet_file)
        df = _normalize_historical_columns(df)

        # ticker may be a column or encoded in the partition path
        if "ticker" not in df.columns:
            # extract from path  data/historical/ticker=AAPL/history.parquet
            for part in parquet_file.parts:
                if part.startswith("ticker="):
                    df["ticker"] = part.split("=", 1)[1]
                    break

        frames.append(df)

    if not frames:
        raise RuntimeError(f"No parquet files found under {HISTORICAL_DIR}")

    return pd.concat(frames, ignore_index=True)


def _enrich(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # Normalise timestamp
    if "timestamp" not in df.columns and "date" in df.columns:
        df = df.rename(columns={"date": "timestamp"})
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["trade_date"] = df["timestamp"].dt.date.astype(str)

    df = df.sort_values(["ticker", "timestamp"]).reset_index(drop=True)

    # Derived metrics (mirror silver_clean.py logic)
    df["prev_close"] = df.groupby("ticker")["close"].shift(1)
    df["daily_return"] = (
        (df["close"] - df["prev_close"]) / df["prev_close"] * 100.0
    ).where(df["prev_close"].notna() & (df["prev_close"] != 0))
    df["log_return"] = (df["close"] / df["prev_close"]).apply(
        lambda x: __import__("math").log(x) if pd.notna(x) and x > 0 else None
    )
    df = df.drop(columns=["prev_close"])

    vwap = (
        df.groupby(["ticker", "trade_date"])
        .apply(lambda g: (g["close"] * g["volume"]).sum() / g["volume"].sum(), include_groups=False)
        .rename("vwap")
        .reset_index()
    )
    df = df.merge(vwap, on=["ticker", "trade_date"], how="left")
    df["hl_spread"] = df["high"] - df["low"]

    # Kafka/stream metadata columns — fill with sentinel values for seed rows
    df["topic"] = "historical_seed"
    df["partition"] = 0
    df["offset"] = -1
    df["published_at"] = df["timestamp"]
    df["event_type"] = df["ticker"].apply(
        lambda t: "crypto" if any(x in t for x in ["-USD", "-BTC", "-ETH"]) else "stock"
    )
    df["source"] = "yfinance"
    now = pd.Timestamp.now(tz=timezone.utc)
    df["ingested_at"] = now
    df["processed_at"] = now

    # Cast types to match silver schema
    for col in ("open", "high", "low", "close"):
        df[col] = df[col].astype(float)
    df["volume"] = df["volume"].astype(float)
    df["partition"] = df["partition"].astype(int)
    df["offset"] = df["offset"].astype(int)

    # Drop rows with null close or zero volume (same filter as silver_clean)
    df = df[df["close"].notna() & (df["volume"] > 0)].reset_index(drop=True)

    return df


def main() -> None:
    print(f"Loading parquets from {HISTORICAL_DIR} ...")
    raw = _load_parquets()
    print(f"  Raw rows: {len(raw):,}  |  tickers: {sorted(raw['ticker'].unique())}")

    df = _enrich(raw)
    print(f"  Enriched rows: {len(df):,}")

    print(f"Writing to silver Delta at {SILVER_PATH} ...")
    table = pa.Table.from_pandas(df, preserve_index=False)
    write_deltalake(
        SILVER_PATH,
        table,
        mode="overwrite",
        storage_options=STORAGE_OPTIONS,
    )
    print("Silver seed complete.")
    print(f"  Date range : {df['trade_date'].min()} → {df['trade_date'].max()}")
    print(f"  Tickers    : {sorted(df['ticker'].unique())}")
    print(f"  Total rows : {len(df):,}")
    print()
    print("Next steps:")
    print("  ./scripts/phase4_run_dbt.sh")
    print("  ./scripts/phase6_train_models.sh")


if __name__ == "__main__":
    main()
