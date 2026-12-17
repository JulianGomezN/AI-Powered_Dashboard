"""Descarga de los CSV al arrancar, si no están presentes localmente.

Pensado para despliegues (p. ej. Railway) donde los CSV no van en la imagen ni en
el repositorio (datos confidenciales). Si `DATA_DIR` está vacío y se ha configurado
`DATA_URL`, se descarga desde esa URL a `DATA_DIR`. Soporta:

- Un archivo .zip que contiene los CSV (se descomprime en DATA_DIR).
- Un único archivo .csv.

Usa solo la librería estándar (urllib, zipfile): sin dependencias nuevas.
La operación es idempotente: si ya hay archivos .csv en DATA_DIR, no hace nada.
"""

from __future__ import annotations

import logging
import tempfile
import urllib.request
import zipfile
from pathlib import Path

logger = logging.getLogger(__name__)

_USER_AGENT = "rappi-availability/0.1 (+https://railway.app)"


def _has_csv(data_dir: Path) -> bool:
    return data_dir.exists() and any(data_dir.glob("*.csv"))


def _is_google_drive(url: str) -> bool:
    return "drive.google.com" in url


def _google_drive_direct(url: str) -> str:
    """Convierte un enlace de Google Drive 'de ver' en uno de descarga directa."""
    # Formatos típicos:
    #   https://drive.google.com/file/d/<ID>/view?usp=sharing
    #   https://drive.google.com/open?id=<ID>
    file_id = None
    if "/file/d/" in url:
        file_id = url.split("/file/d/", 1)[1].split("/", 1)[0]
    elif "id=" in url:
        file_id = url.split("id=", 1)[1].split("&", 1)[0]
    if file_id:
        return f"https://drive.google.com/uc?export=download&id={file_id}"
    return url


def ensure_data(data_dir: Path, data_url: str | None) -> None:
    """Garantiza que DATA_DIR tenga CSV, descargándolos de DATA_URL si hace falta."""
    if _has_csv(data_dir):
        logger.info("Datos ya presentes en %s; no se descarga", data_dir)
        return
    if not data_url:
        logger.warning(
            "DATA_DIR vacío (%s) y sin DATA_URL configurada: la app arranca sin datos",
            data_dir,
        )
        return

    url = _google_drive_direct(data_url) if _is_google_drive(data_url) else data_url
    data_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Descargando datos desde %s", url)

    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:  # noqa: S310
        content = resp.read()

    # ¿Es un ZIP? (firma PK\x03\x04)
    if content[:2] == b"PK":
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            tmp.write(content)
            tmp_path = Path(tmp.name)
        try:
            with zipfile.ZipFile(tmp_path) as zf:
                for member in zf.namelist():
                    if member.endswith(".csv") and not member.endswith("/"):
                        target = data_dir / Path(member).name
                        with zf.open(member) as src, target.open("wb") as dst:
                            dst.write(src.read())
        finally:
            tmp_path.unlink(missing_ok=True)
        logger.info("ZIP descomprimido en %s", data_dir)
    else:
        # Asumimos un único CSV.
        (data_dir / "data.csv").write_bytes(content)
        logger.info("CSV único guardado en %s", data_dir)

    if not _has_csv(data_dir):
        logger.error("Tras la descarga no se encontraron CSV en %s", data_dir)
