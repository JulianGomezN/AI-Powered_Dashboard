"""Rutas del dashboard: métricas de disponibilidad."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings
from app.models.schemas import (
    CompareDaysOut,
    DropsOut,
    SummaryOut,
    TimeseriesOut,
)
from app.services.state import state

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


def _metrics():
    if state.metrics is None:
        raise HTTPException(status_code=503, detail="Datos no inicializados")
    return state.metrics


@router.get("/summary", response_model=SummaryOut)
def get_summary(
    frm: datetime | None = Query(None, alias="from"),
    to: datetime | None = None,
) -> SummaryOut:
    return SummaryOut(**_metrics().summary(frm, to))


@router.get("/timeseries", response_model=TimeseriesOut)
def get_timeseries(
    frm: datetime | None = Query(None, alias="from"),
    to: datetime | None = None,
    granularity: str = "raw",
) -> TimeseriesOut:
    if granularity not in ("raw", "hour", "day"):
        raise HTTPException(
            status_code=422, detail="granularity debe ser raw, hour o day"
        )
    points = _metrics().timeseries(frm, to, granularity)
    return TimeseriesOut(granularity=granularity, points=points)


@router.get("/drops", response_model=DropsOut)
def get_drops(
    frm: datetime | None = Query(None, alias="from"),
    to: datetime | None = None,
    threshold: float | None = None,
) -> DropsOut:
    thr = threshold if threshold is not None else get_settings().drop_threshold_default
    if thr <= 0 or thr >= 1:
        raise HTTPException(
            status_code=422, detail="threshold debe estar entre 0 y 1 (exclusivo)"
        )
    drops = _metrics().drops(frm, to, thr)
    return DropsOut(threshold=thr, drops=drops)


@router.get("/compare-days", response_model=CompareDaysOut)
def compare_days(
    days: str = Query(..., description="Fechas separadas por coma YYYY-MM-DD"),
) -> CompareDaysOut:
    day_list = [d.strip() for d in days.split(",") if d.strip()]
    if not day_list:
        raise HTTPException(status_code=422, detail="Se requiere al menos un día")
    return CompareDaysOut(series=_metrics().compare_days(day_list))
