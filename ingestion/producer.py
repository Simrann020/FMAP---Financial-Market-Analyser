"""Kafka producer that polls Polygon aggregates and publishes OHLCV events."""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import requests
from confluent_kafka import Producer

from ingestion.schemas import OhlcvEvent


def normalize_polygon_api_key(raw: str) -> str:
    key = (raw or "").strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in {"'", '"'}:
        key = key[1:-1].strip()
    return key


POLL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "10"))
BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:29092")
TOPIC_STOCKS = os.getenv("KAFKA_TOPIC_STOCKS", "prices.stocks")
TOPIC_CRYPTO = os.getenv("KAFKA_TOPIC_CRYPTO", "prices.crypto")
POLYGON_API_KEY = normalize_polygon_api_key(os.getenv("POLYGON_API_KEY") or "")
POLYGON_AGG_MULTIPLIER = int(os.getenv("POLYGON_AGG_MULTIPLIER", "1"))
POLYGON_AGG_TIMESPAN = os.getenv("POLYGON_AGG_TIMESPAN", "day").strip().lower()
POLYGON_AGG_LOOKBACK_DAYS = int(os.getenv("POLYGON_AGG_LOOKBACK_DAYS", "7"))
TICKERS = [ticker.strip().upper() for ticker in os.getenv("MARKET_TICKERS", "AAPL,BTC-USD").split(",") if ticker.strip()]


_polygon_cache: dict[str, PolygonAggregate] = {}
_polygon_fetched_mono: dict[str, float] = {}
_polygon_last_http_mono: float | None = None

_POLYGON_FETCH_MAX_TRIES = 6


def polygon_speedrun_enabled() -> bool:
    return os.getenv("POLYGON_SPEEDRUN", "").strip().lower() in {"1", "true", "yes", "on"}


def polygon_http_global_min_interval_seconds() -> float:
    """
    Minimum wall time between *any* two Polygon HTTP calls (all tickers).

    If unset: **0** when ``MARKET_TICKERS`` has at most 5 symbols; otherwise **12** seconds
    so sequential first-pass fetches stay near Polygon free/starter limits (~5 req/min).
    Set ``POLYGON_HTTP_GLOBAL_MIN_INTERVAL_SECONDS=0`` to disable (429 risk with many tickers).

    Parallel fetch (``POLYGON_FETCH_WORKERS`` > 1) is only used when this resolves to **0**;
    otherwise requests stay sequential so the global gap can be enforced.
    """
    raw = os.getenv("POLYGON_HTTP_GLOBAL_MIN_INTERVAL_SECONDS", "").strip()
    if raw:
        return max(0.0, float(raw))
    if len(TICKERS) > 5:
        return 12.0
    return 0.0


def polygon_http_global_min_interval_is_auto_default() -> bool:
    """True when global spacing comes from the built-in 6+ tickers rule, not from env."""
    return (not os.getenv("POLYGON_HTTP_GLOBAL_MIN_INTERVAL_SECONDS", "").strip()) and len(TICKERS) > 5


def polygon_fetch_workers() -> int:
    raw = os.getenv("POLYGON_FETCH_WORKERS", "").strip()
    if raw:
        return max(1, min(32, int(raw)))
    return 1


def _wait_global_polygon_gap() -> None:
    global _polygon_last_http_mono
    gap = polygon_http_global_min_interval_seconds()
    if gap <= 0:
        return
    now = time.monotonic()
    if _polygon_last_http_mono is not None:
        need = gap - (now - _polygon_last_http_mono)
        if need > 0:
            time.sleep(need)


def _mark_polygon_http_done() -> None:
    global _polygon_last_http_mono
    _polygon_last_http_mono = time.monotonic()


def polygon_http_min_interval_seconds() -> int:
    explicit = os.getenv("POLYGON_HTTP_MIN_INTERVAL_SECONDS", "").strip()
    if explicit:
        return max(1, int(explicit))
    if polygon_speedrun_enabled():
        return max(5, POLL_SECONDS)
    if POLYGON_AGG_TIMESPAN == "minute":
        return 15
    if POLYGON_AGG_TIMESPAN == "hour":
        return 120
    return max(120, POLL_SECONDS)


def polygon_api_key_configured() -> bool:
    if not POLYGON_API_KEY:
        return False
    return "your_polygon_api_key" not in POLYGON_API_KEY.lower()


@dataclass(frozen=True)
class PolygonAggregate:
    ticker: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    timestamp_ms: int


def kafka_delivery_report(error, message) -> None:  # noqa: ANN001
    if error is not None:
        print(f"Kafka delivery failed: {error}")


def get_producer() -> Producer:
    return Producer({"bootstrap.servers": BOOTSTRAP_SERVERS, "client.id": "fmap-polygon-producer"})


def is_crypto_ticker(ticker: str) -> bool:
    return "USD" in ticker and "-" in ticker


def polygon_symbol_for_ticker(ticker: str) -> str:
    if is_crypto_ticker(ticker):
        # Polygon crypto symbols are formatted as X:BTCUSD
        return f"X:{ticker.replace('-', '')}"
    return ticker


def _aggregate_date_window(now_utc: datetime) -> tuple[str, str]:
    """Return (from_date, to_date) for Polygon /v2/aggs range endpoints (YYYY-MM-DD)."""
    today = now_utc.strftime("%Y-%m-%d")
    if POLYGON_AGG_TIMESPAN in {"minute", "hour"}:
        return today, today
    start = (now_utc - timedelta(days=max(POLYGON_AGG_LOOKBACK_DAYS, 1))).strftime("%Y-%m-%d")
    return start, today


def _build_aggregate_from_bar(ticker: str, bar: dict[str, Any]) -> PolygonAggregate:
    return PolygonAggregate(
        ticker=ticker,
        open=float(bar["o"]),
        high=float(bar["h"]),
        low=float(bar["l"]),
        close=float(bar["c"]),
        volume=float(bar["v"]),
        timestamp_ms=int(bar["t"]),
    )


def fetch_latest_aggregate_http(ticker: str) -> PolygonAggregate | None:
    """Hits Polygon REST. Handles 429 with Retry-After and exponential backoff."""
    if not polygon_api_key_configured():
        raise ValueError("Set a valid POLYGON_API_KEY in `.env` in this repo (not `.env.example`), then rerun.")

    symbol = polygon_symbol_for_ticker(ticker)
    now_utc = datetime.now(timezone.utc)
    frm, to = _aggregate_date_window(now_utc)
    url = (
        f"https://api.polygon.io/v2/aggs/ticker/{symbol}/range/"
        f"{POLYGON_AGG_MULTIPLIER}/{POLYGON_AGG_TIMESPAN}/"
        f"{frm}/{to}?adjusted=true&sort=desc&limit=1&apiKey={POLYGON_API_KEY}"
    )

    backoff = 5
    last_status: int | None = None
    for attempt in range(_POLYGON_FETCH_MAX_TRIES):
        _wait_global_polygon_gap()
        response = requests.get(url, timeout=15)
        _mark_polygon_http_done()
        last_status = response.status_code

        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "").strip()
            wait_s = float(retry_after) if retry_after.isdigit() else float(backoff)
            wait_s = min(max(wait_s, 2.0), 300.0)
            print(f"Polygon 429 Too Many Requests for {ticker} — backing off {wait_s:.0f}s", flush=True)
            time.sleep(wait_s)
            backoff = min(backoff * 2, 120)
            continue

        if response.status_code == 403:
            raise ValueError(
                "Polygon returned 403 for this aggregates request. Minute/hour bars often require a paid Polygon plan — "
                "set POLYGON_AGG_TIMESPAN=day (and POLYGON_AGG_MULTIPLIER=1) in `.env`, or upgrade your Polygon subscription."
            ) from None

        response.raise_for_status()
        payload: dict[str, Any] = response.json()
        results = payload.get("results", [])
        if not results:
            return None

        aggregate = _build_aggregate_from_bar(ticker=ticker, bar=results[0])
        _polygon_cache[ticker] = aggregate
        _polygon_fetched_mono[ticker] = time.monotonic()
        return aggregate

    if ticker in _polygon_cache:
        print(f"Polygon still rate-limiting {ticker} after retries — reusing cached bar", flush=True)
        return _polygon_cache[ticker]

    raise RuntimeError(f"Polygon request failed repeatedly (last HTTP {last_status}) for ticker={ticker}.")


def fetch_latest_aggregate(ticker: str) -> PolygonAggregate | None:
    min_interval = polygon_http_min_interval_seconds()
    mono = time.monotonic()
    last_mono = _polygon_fetched_mono.get(ticker)

    if (
        ticker in _polygon_cache
        and last_mono is not None
        and mono - last_mono < min_interval
    ):
        return _polygon_cache[ticker]

    return fetch_latest_aggregate_http(ticker=ticker)


def _fetch_one_aggregate(ticker: str) -> tuple[str, PolygonAggregate | None, str | None]:
    try:
        agg = fetch_latest_aggregate(ticker)
        return ticker, agg, None
    except Exception as exc:  # noqa: BLE001
        return ticker, None, str(exc)


def build_event(aggregate: PolygonAggregate) -> OhlcvEvent:
    return OhlcvEvent(
        ticker=aggregate.ticker,
        event_type="crypto" if is_crypto_ticker(aggregate.ticker) else "stock",
        timestamp=datetime.fromtimestamp(aggregate.timestamp_ms / 1000, tz=timezone.utc),
        open=aggregate.open,
        high=aggregate.high,
        low=aggregate.low,
        close=aggregate.close,
        volume=aggregate.volume,
        source="polygon",
    )


def publish_events() -> None:
    if not polygon_api_key_configured():
        raise SystemExit(
            "Set a valid POLYGON_API_KEY in `.env` in this repo root (replace the placeholder copied from `.env.example`). "
            "No spaces around '='. Then run this script again."
        )

    producer = get_producer()
    http_gap = polygon_http_min_interval_seconds()
    global_gap = polygon_http_global_min_interval_seconds()
    workers = polygon_fetch_workers()
    if workers > 1 and global_gap > 0:
        print(
            "Note: POLYGON_FETCH_WORKERS>1 is ignored while POLYGON_HTTP_GLOBAL_MIN_INTERVAL_SECONDS>0 "
            "(parallel + global spacing conflict). Set global gap to 0 for parallel speedrun.",
            flush=True,
        )
        workers = 1

    explicit_http_min = os.getenv("POLYGON_HTTP_MIN_INTERVAL_SECONDS", "").strip()
    if workers > 1 and explicit_http_min:
        try:
            explicit_val = int(explicit_http_min)
        except ValueError:
            explicit_val = 0
        if explicit_val >= 60:
            print(
                "Note: POLYGON_FETCH_WORKERS>1 disabled because POLYGON_HTTP_MIN_INTERVAL_SECONDS>=60 is set. "
                "Parallel cold-cache fetches would still burst many simultaneous Polygon requests (429). "
                "Omit POLYGON_FETCH_WORKERS or set it to 1; use POLYGON_HTTP_GLOBAL_MIN_INTERVAL_SECONDS if you need spacing.",
                flush=True,
            )
            workers = 1

    if workers > 1 and global_gap <= 0 and len(TICKERS) > 10:
        print(
            "Tip: Many tickers + parallel fetch + no global throttle often triggers Polygon 429 on starter/free. "
            "Use POLYGON_HTTP_GLOBAL_MIN_INTERVAL_SECONDS=12 and POLYGON_FETCH_WORKERS=1, or a paid Polygon plan.",
            flush=True,
        )

    mode = f"parallel fetch workers={workers}" if workers > 1 else "sequential fetch"
    if polygon_speedrun_enabled():
        mode += " (POLYGON_SPEEDRUN)"

    print(
        f"Publishing for tickers={TICKERS} every {POLL_SECONDS}s "
        f"(Polygon aggs {POLYGON_AGG_MULTIPLIER}/{POLYGON_AGG_TIMESPAN}, "
        f"window {_aggregate_date_window(datetime.now(timezone.utc))}, "
        f"HTTP refresh ≥{http_gap}s per ticker"
        + (
            f", ≥{global_gap:g}s between any Polygon HTTP call"
            + (
                " (auto for 6+ tickers; POLYGON_HTTP_GLOBAL_MIN_INTERVAL_SECONDS=0 to disable)"
                if polygon_http_global_min_interval_is_auto_default()
                else ""
            )
            if global_gap > 0
            else ""
        )
        + f", {mode})",
        flush=True,
    )
    while True:
        if workers <= 1:
            rows = [_fetch_one_aggregate(t) for t in TICKERS]
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                rows = list(pool.map(_fetch_one_aggregate, TICKERS))

        for ticker, aggregate, err in rows:
            if err is not None:
                print(f"Failed for ticker={ticker}: {err}", flush=True)
                continue
            if aggregate is None:
                print(f"No aggregate returned for {ticker}", flush=True)
                continue

            event = build_event(aggregate)
            topic = TOPIC_CRYPTO if event.event_type == "crypto" else TOPIC_STOCKS
            producer.produce(
                topic=topic,
                key=event.ticker.encode("utf-8"),
                value=json.dumps(event.model_dump(mode="json"), default=str).encode("utf-8"),
                on_delivery=kafka_delivery_report,
            )
            producer.poll(0)
            print(f"Published {event.ticker} to {topic} @ {event.timestamp.isoformat()}", flush=True)

        producer.flush(timeout=5)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    publish_events()
