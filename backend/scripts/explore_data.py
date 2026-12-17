"""Task 1 — Exploración y gráficas de prueba de los datos.

Parsea una muestra (o todos) los CSV, construye la serie larga deduplicada en DuckDB
y genera gráficas de prueba para validar visualmente la interpretación de los datos:

  1. Serie temporal completa (todas las muestras).
  2. Un día individual.
  3. Histograma de deltas entre muestras consecutivas (para ver caídas).

Uso:
    python scripts/explore_data.py                 # usa DATA_DIR (./csv)
    python scripts/explore_data.py ../csv 30       # dir + límite de archivos

Salida: PNGs en exploration_output/ y un resumen por consola.
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

# Permitir importar el paquete app al correr como script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.data_loader import discover_csv_files, iter_records  # noqa: E402


def main() -> None:
    data_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("./csv")
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    out_dir = Path("exploration_output")
    out_dir.mkdir(exist_ok=True)

    con = duckdb.connect(":memory:")
    con.execute("CREATE TABLE raw (ts TIMESTAMPTZ, v BIGINT, o BIGINT)")

    files = discover_csv_files(data_dir)
    if limit:
        files = files[:limit]
    print(f"Procesando {len(files)} archivos de {data_dir.resolve()}")

    order = 0
    total = 0
    batch = []
    for path in files:
        for ts, value in iter_records(path):
            batch.append((ts, value, order))
            order += 1
            total += 1
            if len(batch) >= 50_000:
                con.executemany("INSERT INTO raw VALUES (?, ?, ?)", batch)
                batch.clear()
    if batch:
        con.executemany("INSERT INTO raw VALUES (?, ?, ?)", batch)

    con.execute(
        "CREATE TABLE series AS SELECT ts, v FROM ("
        "  SELECT ts, v, ROW_NUMBER() OVER (PARTITION BY ts ORDER BY o DESC) rn FROM raw"
        ") WHERE rn = 1 ORDER BY ts"
    )

    rng = con.execute("SELECT MIN(ts), MAX(ts), COUNT(*) FROM series").fetchone()
    dupes = total - rng[2]
    print(f"Filas crudas: {total} | puntos tras dedupe: {rng[2]} | duplicados: {dupes}")
    print(f"Rango: {rng[0]}  ->  {rng[1]}")

    stats = con.execute("SELECT MIN(v), MAX(v), AVG(v) FROM series").fetchone()
    print(f"visible_stores  min={stats[0]}  max={stats[1]}  avg={stats[2]:.1f}")

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib no instalado; omito gráficas. (pip install matplotlib)")
        return

    # 1. Serie completa
    rows = con.execute("SELECT ts, v FROM series ORDER BY ts").fetchall()
    xs = [r[0] for r in rows]
    ys = [r[1] for r in rows]
    plt.figure(figsize=(12, 4))
    plt.plot(xs, ys, linewidth=0.6)
    plt.title("Tiendas visibles — serie completa")
    plt.xlabel("tiempo")
    plt.ylabel("visible_stores")
    plt.tight_layout()
    plt.savefig(out_dir / "01_serie_completa.png", dpi=110)
    plt.close()

    # 2. Un día individual (el primero disponible)
    first_day = con.execute("SELECT CAST(MIN(ts) AS DATE) FROM series").fetchone()[0]
    day_rows = con.execute(
        "SELECT ts, v FROM series WHERE CAST(ts AS DATE) = ? ORDER BY ts", [first_day]
    ).fetchall()
    plt.figure(figsize=(12, 4))
    plt.plot([r[0] for r in day_rows], [r[1] for r in day_rows], linewidth=0.8, color="tab:green")
    plt.title(f"Tiendas visibles — {first_day}")
    plt.xlabel("hora")
    plt.ylabel("visible_stores")
    plt.tight_layout()
    plt.savefig(out_dir / "02_un_dia.png", dpi=110)
    plt.close()

    # 3. Histograma de deltas entre muestras consecutivas
    deltas = con.execute(
        "SELECT v - LAG(v) OVER (ORDER BY ts) FROM series"
    ).fetchall()
    deltas = [d[0] for d in deltas if d[0] is not None]
    plt.figure(figsize=(8, 4))
    plt.hist(deltas, bins=80, color="tab:red", alpha=0.7)
    plt.title("Histograma de deltas entre muestras (negativos = caídas)")
    plt.xlabel("delta visible_stores")
    plt.ylabel("frecuencia")
    plt.yscale("log")
    plt.tight_layout()
    plt.savefig(out_dir / "03_hist_deltas.png", dpi=110)
    plt.close()

    print(f"Gráficas escritas en {out_dir.resolve()}")


if __name__ == "__main__":
    main()
