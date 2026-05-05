"""Shared event schemas for ingestion and streaming."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


AssetType = Literal["stock", "crypto"]


class OhlcvEvent(BaseModel):
    """Normalized OHLCV event published to Kafka topics."""

    ticker: str = Field(..., min_length=1, description="Ticker symbol")
    event_type: AssetType
    timestamp: datetime
    open: float = Field(..., gt=0)
    high: float = Field(..., gt=0)
    low: float = Field(..., gt=0)
    close: float = Field(..., gt=0)
    volume: float = Field(..., ge=0)
    source: str = Field(default="polygon")
    ingested_at: datetime = Field(default_factory=datetime.utcnow)

    @field_validator("ticker")
    @classmethod
    def normalize_ticker(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("high")
    @classmethod
    def validate_high(cls, value: float, values) -> float:
        if "low" in values.data and value < values.data["low"]:
            raise ValueError("high must be >= low")
        return value
