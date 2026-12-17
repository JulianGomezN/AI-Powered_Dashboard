"""Tests de la capa de métricas con series conocidas."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import duckdb
import pytest

from app.services.metrics import MetricsService

TZ = timezone(timedelta(hours=-5))


@pytest.fixture
def con(tmp_path):
    db_path = str(tmp_path / "test.duckdb")
    c = duckdb.connect(db_path)
    c.execute("CREATE TABLE availability (ts TIMESTAMPTZ, visible_stores BIGINT)")
    # Serie conocida: 100, 120, 90 (caída), 200
    base = datetime(2026, 2, 1, 6, 0, 0, tzinfo=TZ)
    data = [
        (base, 100),
        (base + timedelta(seconds=10), 120),
        (base + timedelta(seconds=20), 90),
        (base + timedelta(seconds=30), 200),
    ]
    c.executemany("INSERT INTO availability VALUES (?, ?)", data)
    c.close()
    return db_path


def test_summary(con):
    m = MetricsService(con)
    s = m.summary()
    assert s["count"] == 4
    assert s["current"] == 200  # última lectura
    assert s["max"] == 200
    assert s["min"] == 90
    assert s["avg"] == pytest.approx((100 + 120 + 90 + 200) / 4, rel=1e-6)


def test_summary_empty_range(con):
    m = MetricsService(con)
    s = m.summary(frm=datetime(2030, 1, 1, tzinfo=TZ))
    assert s["count"] == 0
    assert s["current"] is None


def test_timeseries_raw(con):
    m = MetricsService(con)
    pts = m.timeseries(granularity="raw")
    assert [p["value"] for p in pts] == [100, 120, 90, 200]


def test_timeseries_hour(con):
    m = MetricsService(con)
    pts = m.timeseries(granularity="hour")
    assert len(pts) == 1
    assert pts[0]["value"] == pytest.approx(127.5, rel=1e-6)


def test_drops_detects_known_drop(con):
    m = MetricsService(con)
    # 120 -> 90 es una caída del 25%.
    drops = m.drops(threshold=0.05)
    assert len(drops) == 1
    d = drops[0]
    assert d["prev_value"] == 120
    assert d["value"] == 90
    assert d["delta"] == 30
    assert d["drop_pct"] == pytest.approx(25.0, rel=1e-6)


def test_drops_threshold_too_high(con):
    m = MetricsService(con)
    assert m.drops(threshold=0.5) == []  # la caída de 25% no supera 50%


def test_drops_invalid_threshold(con):
    m = MetricsService(con)
    with pytest.raises(ValueError):
        m.drops(threshold=0)
