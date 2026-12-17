"""Capa de métricas: ÚNICO lugar donde se calculan las cifras.

Tanto los endpoints del dashboard como las tools del chatbot usan estas funciones.

Interpretación de datos (aprobada): `visible_stores` es una serie temporal agregada
y continua = número de tiendas visibles muestreado cada 10s. NO son eventos por tienda.

Diseño: los datos (~67k puntos) se mantienen en memoria como una lista ordenada de
tuplas (ts, valor) y TODAS las métricas se calculan con Python puro. No se usa DuckDB en
tiempo de petición. Motivo: usar DuckDB desde el threadpool de FastAPI (varias peticiones
a la vez) provocaba fallos nativos ("Bus error" / "Segmentation fault"), tanto con una
conexión compartida como abriendo una por consulta. Con estructuras Python inmutables, el
acceso concurrente de solo lectura es intrínsecamente seguro.
"""

from __future__ import annotations

import bisect
from collections import defaultdict
from datetime import UTC, datetime


class MetricsService:
    def __init__(self, rows: list[tuple[datetime, int]]) -> None:
        # Se asume rows ya ordenada ascendente por ts (lo garantiza el loader).
        self._ts: list[datetime] = [r[0] for r in rows]
        self._val: list[int] = [int(r[1]) for r in rows]

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _as_utc(dt: datetime) -> datetime:
        # Normaliza a aware-UTC para comparar de forma homogénea. Un datetime naive
        # (p. ej. de un "2026-02-01") se interpreta como UTC.
        if dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)

    def _slice(self, frm: datetime | None, to: datetime | None) -> tuple[int, int]:
        """Índices [lo, hi) de los puntos dentro del rango [frm, to]."""
        lo = 0
        hi = len(self._ts)
        if frm is not None:
            lo = bisect.bisect_left(self._ts, self._as_utc(frm))
        if to is not None:
            hi = bisect.bisect_right(self._ts, self._as_utc(to))
        return lo, hi

    def data_range(self) -> dict:
        """Rango total disponible en los datos y conteo de puntos."""
        if not self._ts:
            return {"from": None, "to": None, "count": 0}
        return {"from": self._ts[0], "to": self._ts[-1], "count": len(self._ts)}

    # ------------------------------------------------------------------ summary
    def summary(self, frm: datetime | None = None, to: datetime | None = None) -> dict:
        lo, hi = self._slice(frm, to)
        count = hi - lo
        if count <= 0:
            return {
                "count": 0, "current": None, "max": None, "min": None,
                "avg": None, "current_ts": None,
            }
        window = self._val[lo:hi]
        return {
            "count": count,
            "current": window[-1],
            "current_ts": self._ts[hi - 1],
            "max": max(window),
            "min": min(window),
            "avg": round(sum(window) / count, 2),
        }

    # --------------------------------------------------------------- timeseries
    def timeseries(
        self,
        frm: datetime | None = None,
        to: datetime | None = None,
        granularity: str = "raw",
    ) -> list[dict]:
        lo, hi = self._slice(frm, to)
        if granularity == "raw":
            return [{"ts": self._ts[i], "value": self._val[i]} for i in range(lo, hi)]

        if granularity not in ("hour", "day"):
            raise ValueError("granularity debe ser raw, hour o day")

        buckets: dict[datetime, list[int]] = defaultdict(list)
        for i in range(lo, hi):
            t = self._ts[i]
            if granularity == "hour":
                key = t.replace(minute=0, second=0, microsecond=0)
            else:  # day
                key = t.replace(hour=0, minute=0, second=0, microsecond=0)
            buckets[key].append(self._val[i])
        out = []
        for key in sorted(buckets):
            vals = buckets[key]
            out.append({"ts": key, "value": round(sum(vals) / len(vals), 2)})
        return out

    # -------------------------------------------------------------------- drops
    def drops(
        self,
        frm: datetime | None = None,
        to: datetime | None = None,
        threshold: float = 0.05,
    ) -> list[dict]:
        """Caídas: pares consecutivos donde (prev - curr)/prev >= threshold."""
        if threshold <= 0:
            raise ValueError("threshold debe ser > 0")
        lo, hi = self._slice(frm, to)
        result = []
        for i in range(lo + 1, hi):
            prev_v = self._val[i - 1]
            curr_v = self._val[i]
            if prev_v > 0 and (prev_v - curr_v) / prev_v >= threshold:
                delta = prev_v - curr_v
                result.append({
                    "from_ts": self._ts[i - 1],
                    "to_ts": self._ts[i],
                    "prev_value": prev_v,
                    "value": curr_v,
                    "delta": delta,
                    "drop_pct": round(delta / prev_v * 100, 2),
                })
        return result

    # ------------------------------------------------------------- compare days
    def compare_days(self, days: list[str]) -> dict:
        """Compara varios días (YYYY-MM-DD) alineados por hora-del-día (promedio)."""
        wanted = set(days)
        per_day_hour: dict[str, dict[int, list[int]]] = {d: defaultdict(list) for d in days}
        for t, v in zip(self._ts, self._val, strict=True):
            day_str = t.strftime("%Y-%m-%d")
            if day_str in wanted:
                per_day_hour[day_str][t.hour].append(v)
        series: dict[str, list[dict]] = {}
        for day in days:
            hours = per_day_hour[day]
            series[day] = [
                {"hour": h, "value": round(sum(hours[h]) / len(hours[h]), 2)}
                for h in sorted(hours)
            ]
        return series
