"""Estado de la aplicación: conexión DuckDB en memoria + servicio de métricas.

Se inicializa una vez al arranque (lifespan de FastAPI).
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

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
        self._db_path: str | None = None

    def initialize(self, settings: Settings) -> None:
        # Si DATA_DIR está vacío y hay DATA_URL, descarga los CSV primero.
        ensure_data(settings.data_path, settings.data_url or None)

        # Construimos la base en un fichero DuckDB en disco (no en memoria). Así cada
        # consulta puede abrir su propia conexión de solo lectura desde cualquier hilo
        # sin compartir estado nativo (evita Bus error / Segmentation fault).
        db_path = str(Path(tempfile.gettempdir()) / "availability.duckdb")
        Path(db_path).unlink(missing_ok=True)

        con = duckdb.connect(db_path)
        try:
            self.data_points = load_into_duckdb(con, settings.data_path)
        finally:
            con.close()  # cerramos el escritor; las lecturas abren conexiones nuevas

        self._db_path = db_path
        self.metrics = MetricsService(db_path)
        logger.info("AppState inicializado con %d puntos de datos", self.data_points)

    def close(self) -> None:
        self.metrics = None
        if self._db_path:
            Path(self._db_path).unlink(missing_ok=True)
            self._db_path = None


state = AppState()
