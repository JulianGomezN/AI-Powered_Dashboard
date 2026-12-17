"""Verifica que MetricsService es seguro bajo acceso concurrente.

Antes del arreglo (lock + cursor por consulta), varios hilos usando la misma
DuckDBPyConnection a la vez provocaban corrupción nativa ("Bus error"). Este test
dispara muchas consultas mezcladas en paralelo y comprueba que todas devuelven
resultados correctos sin fallar.
"""

from __future__ import annotations

import random
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import duckdb

from app.services.metrics import MetricsService

TZ = timezone(timedelta(hours=-5))


def _build_metrics(tmp_path) -> MetricsService:
    db_path = str(tmp_path / "conc.duckdb")
    con = duckdb.connect(db_path)
    con.execute("CREATE TABLE availability (ts TIMESTAMPTZ, visible_stores BIGINT)")
    base = datetime(2026, 2, 1, 6, 0, 0, tzinfo=TZ)
    rows = [(base + timedelta(seconds=10 * i), 100 + (i % 50)) for i in range(5000)]
    con.executemany("INSERT INTO availability VALUES (?, ?)", rows)
    con.close()
    return MetricsService(db_path)


def test_concurrent_queries_do_not_crash(tmp_path):
    metrics = _build_metrics(tmp_path)

    def worker(n: int):
        choice = n % 4
        if choice == 0:
            r = metrics.summary()
            assert r["count"] == 5000
        elif choice == 1:
            r = metrics.timeseries(granularity="hour")
            assert len(r) > 0
        elif choice == 2:
            metrics.drops(threshold=0.01)
        else:
            r = metrics.summary(frm=datetime(2026, 2, 1, 6, 0, 0, tzinfo=TZ))
            assert r["count"] >= 1
        return True

    order = list(range(200))
    random.shuffle(order)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(worker, order))

    assert all(results)
    assert len(results) == 200
