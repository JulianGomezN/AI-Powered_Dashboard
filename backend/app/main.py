"""Punto de entrada de FastAPI.

- Inicializa los datos al arranque (lifespan).
- Expone /health y las rutas de métricas y chat.
- Sirve el build estático de React (SPA) si existe app/static.
- Manejo de errores consistente.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes_chat import router as chat_router
from app.api.routes_metrics import router as metrics_router
from app.core.config import configure_logging, get_settings
from app.models.schemas import HealthOut
from app.services.state import state

logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    logger.info("Inicializando datos desde %s", settings.data_path)
    try:
        state.initialize(settings)
    except Exception:  # noqa: BLE001
        # No tumbar el arranque: el servidor debe abrir el puerto igualmente para
        # que /health responda y el plataforma no marque 502. Si la carga de datos
        # falla (p. ej. descarga), la app arranca con 0 puntos y se registra el error.
        logger.exception("Fallo al inicializar los datos; la app arranca sin datos")
    yield
    state.close()


app = FastAPI(title="Rappi Availability API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": "http_error", "detail": str(exc.detail)},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"error": "validation_error", "detail": exc.errors()},
    )


@app.get("/health", response_model=HealthOut, tags=["health"])
def health() -> HealthOut:
    rng = state.metrics.data_range() if state.metrics else {"from": None, "to": None, "count": 0}
    return HealthOut(
        status="ok",
        data_points=state.data_points,
        data_from=rng["from"],
        data_to=rng["to"],
    )


app.include_router(metrics_router)
app.include_router(chat_router)


# --- Servir el frontend estático (si existe el build) ---
if _STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=_STATIC_DIR / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    async def spa_root() -> FileResponse:
        return FileResponse(_STATIC_DIR / "index.html")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_catch_all(full_path: str) -> FileResponse:
        # Deja pasar la API; cualquier otra ruta sirve el index (SPA).
        candidate = _STATIC_DIR / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_STATIC_DIR / "index.html")
