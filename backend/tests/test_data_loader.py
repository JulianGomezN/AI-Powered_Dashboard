"""Tests de parseo y limpieza: timestamps, multi-bloque, dedupe por solapamiento."""

from __future__ import annotations

from pathlib import Path

import duckdb

from app.services.data_loader import iter_records, load_into_duckdb, parse_timestamp

TS1 = "Sun Feb 01 2026 06:11:20 GMT-0500 (hora estándar de Colombia)"
TS2 = "Sun Feb 01 2026 06:11:30 GMT-0500 (hora estándar de Colombia)"
TS3 = "Sun Feb 01 2026 06:11:40 GMT-0500 (hora estándar de Colombia)"

HEADER = "Plot name,metric (sf_metric),Value Prefix,Value Suffix"


def _write(path: Path, blocks: list[tuple[list[str], list[str]]]) -> None:
    lines = []
    for timestamps, values in blocks:
        lines.append(HEADER + "," + ",".join(timestamps))
        lines.append("NOW,synthetic_monitoring_visible_stores,,," + ",".join(values))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_parse_timestamp_tz():
    dt = parse_timestamp(TS1)
    assert dt is not None
    assert dt.year == 2026 and dt.month == 2 and dt.day == 1
    assert dt.hour == 6 and dt.minute == 11 and dt.second == 20
    assert dt.utcoffset().total_seconds() == -5 * 3600


def test_parse_timestamp_invalid():
    assert parse_timestamp("no es fecha") is None
    assert parse_timestamp("") is None


def test_iter_records_single_block(tmp_path: Path):
    f = tmp_path / "a.csv"
    _write(f, [([TS1, TS2, TS3], ["100", "200", "300"])])
    recs = list(iter_records(f))
    assert len(recs) == 3
    assert recs[0][1] == 100 and recs[2][1] == 300


def test_iter_records_multi_block(tmp_path: Path):
    f = tmp_path / "multi.csv"
    _write(
        f,
        [
            ([TS1, TS2], ["10", "20"]),
            ([TS3], ["30"]),
        ],
    )
    recs = list(iter_records(f))
    assert len(recs) == 3
    assert {r[1] for r in recs} == {10, 20, 30}


def test_iter_records_skips_empty_values(tmp_path: Path):
    f = tmp_path / "gaps.csv"
    _write(f, [([TS1, TS2, TS3], ["10", "", "30"])])
    recs = list(iter_records(f))
    assert len(recs) == 2


def test_dedupe_overlap_last_wins(tmp_path: Path):
    # Dos archivos con TS2 solapado; el segundo (orden posterior) debe ganar.
    f1 = tmp_path / "1_first.csv"
    f2 = tmp_path / "2_second.csv"
    _write(f1, [([TS1, TS2], ["10", "20"])])
    _write(f2, [([TS2, TS3], ["999", "30"])])

    con = duckdb.connect(":memory:")
    count = load_into_duckdb(con, tmp_path)
    assert count == 3  # TS1, TS2, TS3 sin duplicados

    rows = con.execute("SELECT visible_stores FROM availability ORDER BY ts").fetchall()
    values = [r[0] for r in rows]
    assert values == [10, 999, 30]  # TS2 tomó el valor del segundo archivo


def test_sorted_ascending(tmp_path: Path):
    f = tmp_path / "x.csv"
    # Timestamps fuera de orden en el archivo; el loader debe ordenar ascendente.
    _write(f, [([TS3, TS1, TS2], ["3", "1", "2"])])
    con = duckdb.connect(":memory:")
    load_into_duckdb(con, tmp_path)
    rows = con.execute("SELECT ts FROM availability").fetchall()
    assert rows == sorted(rows)
