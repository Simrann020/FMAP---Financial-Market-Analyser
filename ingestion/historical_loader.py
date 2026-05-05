"""Seed historical OHLCV data to local Parquet files via yfinance."""

from __future__ import annotations

import os
import time
from pathlib import Path

# Load .env from project root before reading any env vars
_env_file = Path(__file__).resolve().parent.parent / ".env"
if _env_file.exists():
    try:
        from dotenv import load_dotenv
        load_dotenv(_env_file, override=False)
    except ImportError:
        pass

import pandas as pd
import yfinance as yf

TICKERS = [
    t.strip().upper()
    for t in os.getenv("MARKET_TICKERS", "AAPL,BTC-USD").split(",")
    if t.strip()
]
YEARS_BACK  = int(os.getenv("HISTORICAL_YEARS", "2"))
OUTPUT_ROOT = Path(os.getenv("HISTORICAL_OUTPUT_DIR", "data/historical"))
# Seconds to wait between ticker downloads — avoids yfinance 429s at 50+ tickers
_SLEEP = float(os.getenv("HISTORICAL_SLEEP_SECONDS", "1.5"))
_RETRIES = int(os.getenv("HISTORICAL_RETRIES", "3"))


def download_ticker_history(ticker: str, years_back: int) -> pd.DataFrame:
    for attempt in range(1, _RETRIES + 1):
        try:
            df = yf.download(
                ticker,
                period=f"{years_back}y",
                interval="1d",
                auto_adjust=False,
                progress=False,
            )
            if df.empty:
                return df

            # Flatten MultiIndex columns yfinance sometimes returns
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [str(c[0]).strip() for c in df.columns]
            df.columns = [str(c).lower().strip() for c in df.columns]

            df = df.rename(columns={
                "open": "open", "high": "high", "low": "low",
                "close": "close", "volume": "volume",
            })
            drop = [c for c in df.columns if c.startswith("adj")]
            df = df.drop(columns=drop, errors="ignore")

            df["ticker"]    = ticker
            df["timestamp"] = df.index
            df = df.reset_index(drop=True)

            cols = [c for c in ["ticker", "timestamp", "open", "high", "low", "close", "volume"] if c in df.columns]
            return df[cols]

        except Exception as exc:
            if attempt < _RETRIES:
                wait = _SLEEP * (2 ** attempt)
                print(f"  [{ticker}] attempt {attempt} failed ({exc}); retrying in {wait:.0f}s ...")
                time.sleep(wait)
            else:
                print(f"  [{ticker}] all {_RETRIES} attempts failed: {exc}")
                return pd.DataFrame()

    return pd.DataFrame()


def seed_historical_data() -> None:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    total = len(TICKERS)
    ok, skipped = 0, 0

    print(f"Downloading {total} tickers ({YEARS_BACK}y history) with {_SLEEP}s delay between each ...\n")

    for i, ticker in enumerate(TICKERS, 1):
        print(f"[{i:>3}/{total}] {ticker} ...", end=" ", flush=True)
        df = download_ticker_history(ticker=ticker, years_back=YEARS_BACK)

        if df.empty:
            print("SKIPPED (no data)")
            skipped += 1
        else:
            out = OUTPUT_ROOT / f"ticker={ticker}" / "history.parquet"
            out.parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(out, index=False)
            print(f"{len(df)} rows -> {out}")
            ok += 1

        if i < total:
            time.sleep(_SLEEP)

    print(f"\nDone — {ok} downloaded, {skipped} skipped.")


if __name__ == "__main__":
    seed_historical_data()
