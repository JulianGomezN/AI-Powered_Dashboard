"""Ingesta y limpieza de los CSV de disponibilidad hacia una tabla larga en DuckDB.

Formato de entrada (matriz ancha):
    Plot name,metric (sf_metric),Value Prefix,Value Suffix,<ts_1>,<ts_2>,...
    NOW,synthetic_monitoring_visible_stores,,,<v_1>,<v_2>,...

Particularidades confirmadas en los datos:
- Un archivo puede contener MÚLTIPLES BLOQUES (varios pares header/datos). Se recorre por bloques.
- Los timestamps vienen como "Sun Feb 01 2026 06:11:20 GMT-0500 (hora estándar de Colombia)".
- Las ventanas de archivos distintos se SOLAPAN: deduplicar por timestamp (última lectura gana).
- La métrica única es synthetic_monitoring_visible_stores.

Salida: tabla DuckDB `availability(ts TIMESTAMPTZ, visible_stores BIGINT)`, deduplicada y ordenada.
"""

from __future__ import annotations

import csv
import logging
import re
from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import duckdb

logger = logging.getLogger(__name__)

METRIC_NAME = "synthetic_monitoring_visible_stores"
_METADATA_COLS = 4  # Plot name, metric, Value Prefix, Value Suffix

_MONTHS = {
    "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
    "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
}

# "Sun Feb 01 2026 06:11:20 GMT-0500 (hora estándar de Colombia)"
_TS_RE = re.compile(
    r"^[A-Za-z]{3}\s+"           # día de la semana
    r"([A-Za-z]{3})\s+"          # mes (grupo 1)
    r"(\d{1,2})\s+"              # día (grupo 2)
    r"(\d{4})\s+"                # año (grupo 3)
    r"(\d{2}):(\d{2}):(\d{2})\s+"  # hh:mm:ss (grupos 4,5,6)
    r"GMT([+-])(\d{2})(\d{2})"   # offset signo/hh/mm (grupos 7,8,9)
)


def parse_timestamp(raw: str) -> datetime | None:
    """Parsea un encabezado de tiempo al tipo datetime con tz. None si no matchea."""
    m = _TS_RE.match(raw.strip())
    if not m:
        return None
    month_str, day, year, hh, mm, ss, sign, off_h, off_m = m.groups()
    month = _MONTHS.get(month_str)
    if month is None:
        return None
    offset = timedelta(hours=int(off_h), minutes=int(off_m))
    if sign == "-":
        offset = -offset
    return datetime(
        int(year), month, int(day), int(hh), int(mm), int(ss),
        tzinfo=timezone(offset),
    )


def _is_header_row(row: list[str]) -> bool:
    return len(row) > _METADATA_COLS and row[0].strip() == "Plot name"


def _is_data_row(row: list[str]) -> bool:
    return len(row) > _METADATA_COLS and row[1].strip() == METRIC_NAME


def iter_records(csv_path: Path) -> Iterator[tuple[datetime, int]]:
    """Produce (ts, visible_stores) recorriendo un CSV por bloques.

    Maneja múltiples bloques por archivo: mantiene el último header visto y lo
    empareja con la siguiente fila de datos.
    """
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.reader(fh)
        current_timestamps: list[datetime | None] = []
        for row in reader:
            if not row:
                continue
            if _is_header_row(row):
                current_timestamps = [parse_timestamp(c) for c in row[_METADATA_COLS:]]
                continue
            if _is_data_row(row):
                values = row[_METADATA_COLS:]
                for ts, raw_val in zip(current_timestamps, values, strict=False):
                    if ts is None:
                        continue
                    raw_val = raw_val.strip()
                    if not raw_val:
                        continue
                    try:
                        yield ts, int(float(raw_val))
                    except ValueError:
                        continue


def discover_csv_files(data_dir: Path) -> list[Path]:
    if not data_dir.exists():
        logger.warning("DATA_DIR no existe: %s", data_dir)
        return []
    files = sorted(p for p in data_dir.glob("*.csv") if p.is_file())
    return files


def load_into_duckdb(con: duckdb.DuckDBPyConnection, data_dir: Path) -> int:
    """Carga todos los CSV en la tabla `availability` deduplicada y ordenada.

    Devuelve el número de puntos finales (tras dedupe).
    """
    con.execute("DROP TABLE IF EXISTS availability")

    files = discover_csv_files(data_dir)
    logger.info("Descubiertos %d archivos CSV en %s", len(files), data_dir)

    # Insertar datetimes tz-aware uno a uno es lento. En su lugar guardamos el
    # timestamp como texto ISO 8601 en una tabla temporal VARCHAR y lo casteamos a
    # TIMESTAMPTZ una sola vez en SQL (inmediato).
    con.execute("DROP TABLE IF EXISTS _raw_availability")
    con.execute(
        "CREATE TABLE _raw_availability ("
        "  ts_str VARCHAR NOT NULL,"
        "  visible_stores BIGINT NOT NULL,"
        "  src_order BIGINT NOT NULL"
        ")"
    )

    total_raw = 0
    src_order = 0
    batch: list[tuple[str, int, int]] = []
    for path in files:
        for ts, value in iter_records(path):
            batch.append((ts.isoformat(), value, src_order))
            src_order += 1
            total_raw += 1
            if len(batch) >= 20_000:
                con.executemany("INSERT INTO _raw_availability VALUES (?, ?, ?)", batch)
                batch.clear()
    if batch:
        con.executemany("INSERT INTO _raw_availability VALUES (?, ?, ?)", batch)
        batch.clear()

    # Dedupe por timestamp (última lectura = mayor src_order), cast a TIMESTAMPTZ y orden.
    con.execute(
        "CREATE TABLE availability AS "
        "SELECT CAST(ts_str AS TIMESTAMPTZ) AS ts, visible_stores FROM ("
        "  SELECT ts_str, visible_stores, "
        "         ROW_NUMBER() OVER (PARTITION BY ts_str ORDER BY src_order DESC) AS rn "
        "  FROM _raw_availability"
        ") WHERE rn = 1 "
        "ORDER BY CAST(ts_str AS TIMESTAMPTZ)"
    )
    con.execute("DROP TABLE _raw_availability")

    final_count = con.execute("SELECT COUNT(*) FROM availability").fetchone()[0]
    logger.info(
        "Ingesta completa: %d filas crudas -> %d puntos tras dedupe (%d duplicados eliminados)",
        total_raw, final_count, total_raw - final_count,
    )
    return final_count
