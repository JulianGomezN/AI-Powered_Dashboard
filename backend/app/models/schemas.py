"""Modelos Pydantic de entrada y salida de la API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthOut(BaseModel):
    status: str = "ok"
    data_points: int
    data_from: datetime | None = None
    data_to: datetime | None = None


class SummaryOut(BaseModel):
    count: int
    current: int | None
    current_ts: datetime | None
    max: int | None
    min: int | None
    avg: float | None


class TimeseriesPoint(BaseModel):
    ts: datetime
    value: float


class TimeseriesOut(BaseModel):
    granularity: Literal["raw", "hour", "day"]
    points: list[TimeseriesPoint]


class DropOut(BaseModel):
    from_ts: datetime
    to_ts: datetime
    prev_value: int
    value: int
    delta: int
    drop_pct: float


class DropsOut(BaseModel):
    threshold: float
    drops: list[DropOut]


class CompareDaysOut(BaseModel):
    series: dict[str, list[dict]]


class ChatIn(BaseModel):
    message: str = Field(..., min_length=1)


class ToolCallInfo(BaseModel):
    tool: str
    arguments: dict


class ChatOut(BaseModel):
    answer: str
    tool_calls_usados: list[ToolCallInfo] = []
    llm_used: bool


class ErrorOut(BaseModel):
    error: str
    detail: str | None = None
    retry_after: int | None = None
