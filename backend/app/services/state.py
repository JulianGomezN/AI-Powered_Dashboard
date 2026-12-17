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
        self.con: duckdb.DuckDBPyConnection | None = None
        self.metrics: MetricsService | None = None
        self.data_points: int = 0

    def initialize(self, settings: Settings) -> None:
        # Si DATA_DIR está vacío y hay DATA_URL, descarga los CSV primero.
        ensure_data(settings.data_path, settings.data_url or None)
        self.con = duckdb.connect(database=":memory:")
        self.data_points = load_into_duckdb(self.con, settings.data_path)
        self.metrics = MetricsService(self.con)
        logger.info("AppState inicializado con %d puntos de datos", self.data_points)

    def close(self) -> None:
        if self.con is not None:
            self.con.close()
            self.con = None


state = AppState()
