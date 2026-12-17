"""Configuración de la app leída desde variables de entorno."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings cargadas desde el entorno / archivo .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    data_dir: str = "./csv"
    # URL opcional para descargar los CSV al arrancar si DATA_DIR está vacío
    # (zip con los CSV, o un único CSV). Soporta enlaces de Google Drive.
    data_url: str = ""
    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-flash"
    chat_max_message_chars: int = 500
    chat_rate_limit_per_minute: int = 20
    drop_threshold_default: float = 0.05
    port: int = 8000

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).expanduser().resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
    )
