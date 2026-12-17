"""Orquestación del chatbot: tool calling + fallback determinista.

Flujo:
1. El LLMProvider propone tool calls (o responde directo).
2. Se ejecutan las tools contra la capa de métricas (cifras reales).
3. El LLM redacta la respuesta final con esas cifras.

Fallback (sin API key o si el LLM falla): heurística ligera que elige una tool por
palabras clave y responde con las cifras de forma determinista. Garantiza que la demo
funcione y que NUNCA se inventen cifras.
"""

from __future__ import annotations

import logging
import re

from app.llm.provider import LLMProvider
from app.services.metrics import MetricsService
from app.services.tools import TOOL_DEFINITIONS, execute_tool

logger = logging.getLogger(__name__)

_DAY_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
# "2 de febrero", "9 de feb"
# Claves de 3 letras (prefijo del mes) -> número de mes.
_ES_MONTHS = {"ene": 1, "feb": 2}
_ES_DAY_RE = re.compile(r"(\d{1,2})\s+de\s+(ene\w*|feb\w*)", re.IGNORECASE)


def _extract_day(message: str) -> str | None:
    m = _DAY_RE.search(message)
    if m:
        return m.group(1)
    m = _ES_DAY_RE.search(message)
    if m:
        day = int(m.group(1))
        month_key = m.group(2)[:3].lower()
        month = _ES_MONTHS.get(month_key)
        if month:
            return f"2026-{month:02d}-{day:02d}"
    return None


def _day_bounds(day: str) -> tuple[str, str]:
    return f"{day}T00:00:00", f"{day}T23:59:59"


class ChatService:
    def __init__(self, provider: LLMProvider, metrics: MetricsService) -> None:
        self._provider = provider
        self._metrics = metrics

    def answer(self, message: str) -> dict:
        tool_calls_info: list[dict] = []

        if self._provider.available:
            proposal = self._provider.propose_tool_calls(message, TOOL_DEFINITIONS)
            if proposal.tool_calls:
                results = []
                for call in proposal.tool_calls:
                    res = execute_tool(self._metrics, call.name, call.arguments)
                    tool_calls_info.append({"tool": call.name, "arguments": call.arguments})
                    results.append({"tool": call.name, "result": res})
                final = self._provider.finalize(message, results)
                if final.strip():
                    return {"answer": final, "tool_calls_usados": tool_calls_info, "llm_used": True}
                # Si el LLM no redactó, caer al formateo determinista.
                return {
                    "answer": self._format_results(results),
                    "tool_calls_usados": tool_calls_info,
                    "llm_used": True,
                }
            if proposal.answer:
                return {"answer": proposal.answer, "tool_calls_usados": [], "llm_used": True}

        # Fallback determinista.
        return self._fallback(message)

    def _fallback(self, message: str) -> dict:
        lower = message.lower()
        day = _extract_day(message)
        frm = to = None
        if day:
            frm, to = _day_bounds(day)

        drop_words = ("caída", "caida", "bajón", "bajon", "incidente", "drop")
        wants_drops = any(w in lower for w in drop_words)
        tool = "get_drops" if wants_drops else "get_summary"
        args = {"frm": frm, "to": to} if (frm or to) else {}
        res = execute_tool(self._metrics, tool, args)
        info = [{"tool": tool, "arguments": args}]
        return {
            "answer": self._format_results([{"tool": tool, "result": res}]),
            "tool_calls_usados": info,
            "llm_used": False,
        }

    def _format_results(self, results: list[dict]) -> str:
        parts: list[str] = []
        for item in results:
            tool = item["tool"]
            res = item["result"]
            if not res.get("ok"):
                parts.append(res.get("reason", "No puedo responder eso con los datos disponibles."))
                continue
            data = res["data"]
            if tool == "get_summary":
                parts.append(
                    f"Tiendas visibles — actual: {data['current']}, máximo: {data['max']}, "
                    f"mínimo: {data['min']}, promedio: {data['avg']} "
                    f"(sobre {data['count']} muestras)."
                )
            elif tool == "get_drops":
                count = data["count"]
                if count == 0:
                    parts.append("No se detectaron caídas en ese rango con el umbral indicado.")
                else:
                    top = data["drops"][0]
                    parts.append(
                        f"Se detectaron {count} caídas (umbral {int(data['threshold'] * 100)}%). "
                        f"La primera: de {top['prev_value']} a {top['value']} "
                        f"(-{top['drop_pct']}%) alrededor de {top['to_ts']}."
                    )
        return " ".join(parts) if parts else "No puedo responder eso con los datos disponibles."
