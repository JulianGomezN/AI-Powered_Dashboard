"""Tools parametrizadas que el chatbot puede invocar.

Cada tool valida sus argumentos y delega en la capa de métricas (única fuente de
cifras). El LLM NUNCA ejecuta SQL libre: solo elige una tool y sus parámetros.
Si no hay datos para responder, la tool lo deja claro en su resultado.
"""

from __future__ import annotations

from datetime import datetime

from app.services.metrics import MetricsService


def _parse_dt(value: str | None) -> datetime | None:
    if value is None or value == "":
        return None
    # Acepta "YYYY-MM-DD" o ISO completo.
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Fecha inválida: {value!r} (usa YYYY-MM-DD o ISO)") from exc


def tool_get_summary(
    metrics: MetricsService, frm: str | None = None, to: str | None = None
) -> dict:
    """Resumen de métricas (actual, max, min, avg, count) en un rango opcional."""
    result = metrics.summary(_parse_dt(frm), _parse_dt(to))
    if result["count"] == 0:
        return {"ok": False, "reason": "No hay datos en el rango solicitado.", "data": result}
    return {"ok": True, "data": result}


def tool_get_drops(
    metrics: MetricsService,
    frm: str | None = None,
    to: str | None = None,
    threshold: float = 0.05,
) -> dict:
    """Caídas (descensos bruscos) en un rango opcional, dado un umbral fraccional."""
    drops = metrics.drops(_parse_dt(frm), _parse_dt(to), threshold)
    return {
        "ok": True,
        "data": {"count": len(drops), "threshold": threshold, "drops": drops[:50]},
    }


# Definiciones expuestas al LLM (schema de function calling, estilo OpenAPI/JSON Schema).
TOOL_DEFINITIONS = [
    {
        "name": "get_summary",
        "description": (
            "Obtiene el resumen de disponibilidad (número de tiendas visibles): valor "
            "actual, máximo, mínimo, promedio y conteo de muestras, en un rango de fechas "
            "opcional. Úsala para preguntas sobre máximos, mínimos, promedios o estado actual."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "frm": {"type": "string", "description": "Inicio (YYYY-MM-DD o ISO). Opcional."},
                "to": {"type": "string", "description": "Fin (YYYY-MM-DD o ISO). Opcional."},
            },
        },
    },
    {
        "name": "get_drops",
        "description": (
            "Lista las caídas de disponibilidad (descensos bruscos entre muestras "
            "consecutivas) en un rango opcional. Úsala para preguntas sobre caídas, bajones "
            "o posibles incidentes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "frm": {"type": "string", "description": "Inicio (YYYY-MM-DD o ISO). Opcional."},
                "to": {"type": "string", "description": "Fin (YYYY-MM-DD o ISO). Opcional."},
                "threshold": {
                    "type": "number",
                    "description": "Umbral de caída como fracción (0.05 = 5%). Default 0.05.",
                },
            },
        },
    },
]

# Mapa nombre -> callable
TOOL_IMPLS = {
    "get_summary": tool_get_summary,
    "get_drops": tool_get_drops,
}


def execute_tool(metrics: MetricsService, name: str, arguments: dict) -> dict:
    impl = TOOL_IMPLS.get(name)
    if impl is None:
        return {"ok": False, "reason": f"Tool desconocida: {name}"}
    try:
        return impl(metrics, **arguments)
    except TypeError as exc:
        return {"ok": False, "reason": f"Argumentos inválidos para {name}: {exc}"}
    except ValueError as exc:
        return {"ok": False, "reason": str(exc)}
