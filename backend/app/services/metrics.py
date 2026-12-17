"""Capa de métricas: ÚNICO lugar donde se calculan las cifras.

Tanto los endpoints del dashboard como las tools del chatbot usan estas funciones.
Trabaja sobre la tabla DuckDB `availability(ts TIMESTAMPTZ, visible_stores BIGINT)`.

Interpretación de datos (aprobada): `visible_stores` es una serie temporal agregada
y continua = número de tiendas visibles muestreado cada 10s. NO son eventos por tienda.

Concurrencia: FastAPI atiende los endpoints en un threadpool, así que varias peticiones
llegan a la vez. Compartir una misma DuckDBPyConnection (o sus cursores) entre hilos NO es
seguro en este build de DuckDB: provoca corrupción nativa ("Bus error" / "Segmentation
fault"), incluso con un lock. La solución robusta es que **cada consulta abra su propia
conexión de solo lectura** al fichero DuckDB en disco; abrir/cerrar es barato y no comparte
estado nativo entre hilos.
"""

from __future__ import annotations

from datetime import datetime

import duckdb


class MetricsService:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path

    # ------------------------------------------------------------------ helpers
    def _fetchone(self, sql: str, params: list | None = None):
        con = duckdb.connect(self._db_path, read_only=True)
        try:
            return con.execute(sql, params or []).fetchone()
        finally:
            con.close()

    def _fetchall(self, sql: str, params: list | None = None):
        con = duckdb.connect(self._db_path, read_only=True)
        try:
            return con.execute(sql, params or []).fetchall()
        finally:
            con.close()

    def _where(self, frm: datetime | None, to: datetime | None) -> tuple[str, list]:
        # IMPORTANTE: no pasamos objetos datetime como parámetros bind. Hacerlo contra
        # una columna TIMESTAMPTZ provocaba un fallo nativo (Segmentation fault) en el
        # entorno de despliegue. En su lugar pasamos el timestamp como texto ISO y lo
        # casteamos a TIMESTAMPTZ dentro del SQL, que es estable.
        clauses: list[str] = []
        params: list = []
        if frm is not None:
            clauses.append("ts >= CAST(? AS TIMESTAMPTZ)")
            params.append(frm.isoformat())
        if to is not None:
            clauses.append("ts <= CAST(? AS TIMESTAMPTZ)")
            params.append(to.isoformat())
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return where, params

    def data_range(self) -> dict:
        """Rango total disponible en los datos y conteo de puntos."""
        row = self._fetchone("SELECT MIN(ts), MAX(ts), COUNT(*) FROM availability")
        if row is None:
            return {"from": None, "to": None, "count": 0}
        return {"from": row[0], "to": row[1], "count": row[2]}

    # ------------------------------------------------------------------ summary
    def summary(self, frm: datetime | None = None, to: datetime | None = None) -> dict:
        """Valor actual (última lectura), max, min, avg y conteo en el rango."""
        where, params = self._where(frm, to)
        agg = self._fetchone(
            f"SELECT COUNT(*), MAX(visible_stores), MIN(visible_stores), "
            f"AVG(visible_stores) FROM availability{where}",
            params,
        )
        empty = {
            "count": 0, "current": None, "max": None, "min": None,
            "avg": None, "current_ts": None,
        }
        if agg is None or agg[0] == 0:
            return empty
        latest = self._fetchone(
            f"SELECT ts, visible_stores FROM availability{where} "
            f"ORDER BY ts DESC LIMIT 1",
            params,
        )
        if latest is None:
            return empty
        return {
            "count": agg[0],
            "current": int(latest[1]),
            "current_ts": latest[0],
            "max": int(agg[1]),
            "min": int(agg[2]),
            "avg": round(float(agg[3]), 2),
        }

    # --------------------------------------------------------------- timeseries
    def timeseries(
        self,
        frm: datetime | None = None,
        to: datetime | None = None,
        granularity: str = "raw",
    ) -> list[dict]:
        """Serie temporal. granularity: raw | hour | day (promedio por bucket)."""
        where, params = self._where(frm, to)
        if granularity == "raw":
            rows = self._fetchall(
                f"SELECT ts, visible_stores FROM availability{where} ORDER BY ts",
                params,
            )
            return [{"ts": r[0], "value": int(r[1])} for r in rows]

        if granularity not in ("hour", "day"):
            raise ValueError("granularity debe ser raw, hour o day")

        rows = self._fetchall(
            f"SELECT date_trunc('{granularity}', ts) AS bucket, "
            f"AVG(visible_stores) AS v FROM availability{where} "
            f"GROUP BY bucket ORDER BY bucket",
            params,
        )
        return [{"ts": r[0], "value": round(float(r[1]), 2)} for r in rows]

    # -------------------------------------------------------------------- drops
    def drops(
        self,
        frm: datetime | None = None,
        to: datetime | None = None,
        threshold: float = 0.05,
    ) -> list[dict]:
        """Caídas: pares consecutivos donde (prev - curr)/prev >= threshold.

        threshold es una fracción (0.05 = 5%).
        """
        if threshold <= 0:
            raise ValueError("threshold debe ser > 0")
        where, params = self._where(frm, to)
        rows = self._fetchall(
            f"WITH ordered AS ("
            f"  SELECT ts, visible_stores, "
            f"         LAG(ts) OVER (ORDER BY ts) AS prev_ts, "
            f"         LAG(visible_stores) OVER (ORDER BY ts) AS prev_v "
            f"  FROM availability{where}"
            f") "
            f"SELECT prev_ts, ts, prev_v, visible_stores "
            f"FROM ordered "
            f"WHERE prev_v IS NOT NULL AND prev_v > 0 "
            f"  AND (CAST(prev_v AS DOUBLE) - visible_stores) / prev_v >= ? "
            f"ORDER BY ts",
            [*params, threshold],
        )
        result = []
        for prev_ts, ts, prev_v, curr_v in rows:
            delta = int(prev_v) - int(curr_v)
            result.append({
                "from_ts": prev_ts,
                "to_ts": ts,
                "prev_value": int(prev_v),
                "value": int(curr_v),
                "delta": delta,
                "drop_pct": round(delta / int(prev_v) * 100, 2),
            })
        return result

    # ------------------------------------------------------------- compare days
    def compare_days(self, days: list[str]) -> dict:
        """Compara varios días (YYYY-MM-DD) alineados por hora-del-día (promedio)."""
        series: dict[str, list[dict]] = {}
        for day in days:
            rows = self._fetchall(
                "SELECT EXTRACT(hour FROM ts) AS h, AVG(visible_stores) AS v "
                "FROM availability "
                "WHERE CAST(ts AS DATE) = CAST(? AS DATE) "
                "GROUP BY h ORDER BY h",
                [day],
            )
            series[day] = [{"hour": int(r[0]), "value": round(float(r[1]), 2)} for r in rows]
        return series
