"""Estado de la aplicación: conexión DuckDB en memoria + servicio de métricas.

Se inicializa una vez al arranque (lifespan de FastAPI).
"""

from __future__ import annotations

import logging

import duckdb

from app.core.config import Settings
from app.services.data_fetch import ensure_data
from app.services.data_loader import load_into_duckdb
from app.services.metrics import MetricsService

logger = logging.getLogger(__name__)


class AppState:
    def __init__(self) -> None:
        self.metrics: MetricsService | None = None
        self.data_points: int = 0

    def initialize(self, settings: Settings) -> None:
        # Si DATA_DIR está vacío y hay DATA_URL, descarga los CSV primero.
        ensure_data(settings.data_path, settings.data_url or None)

        # Usamos DuckDB SOLO para parsear/limpiar los CSV una vez (en memoria), extraemos
        # las filas a estructuras Python y cerramos la conexión. A partir de ahí, las
        # métricas se calculan en Python puro: nada de DuckDB en tiempo de petición, lo
        # que evita los fallos nativos (Bus error / Segmentation fault) bajo concurrencia.
        con = duckdb.connect(database=":memory:")
        try:
            load_into_duckdb(con, settings.data_path)
            rows = con.execute(
                "SELECT ts, visible_stores FROM availability ORDER BY ts"
            ).fetchall()
        finally:
            con.close()

        data = [(r[0], int(r[1])) for r in rows]
        self.data_points = len(data)
        self.metrics = MetricsService(data)
        logger.info("AppState inicializado con %d puntos de datos", self.data_points)

    def close(self) -> None:
        self.metrics = None


state = AppState()
