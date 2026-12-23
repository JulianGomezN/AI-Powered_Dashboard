"""Interfaz intercambiable de proveedor de LLM para el chatbot.

El chatbot orquesta un ciclo de tool calling. Un proveedor debe:
1. Recibir el mensaje del usuario + las definiciones de tools.
2. Decidir si llama una tool (devolviendo nombre + argumentos) o responde texto.

Mantener esta interfaz permite cambiar Gemini por OpenAI/Anthropic sin tocar la ruta.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    name: str
    arguments: dict


@dataclass
class LLMResult:
    """Resultado de un turno del LLM: o pide tools, o da respuesta final."""

    answer: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLMQuotaExceeded(Exception):
    """Cuota del proveedor agotada, con el tiempo de espera si está disponible."""

    def __init__(self, retry_after_seconds: int | None = None) -> None:
        super().__init__("Se agotó la cuota del proveedor de LLM.")
        self.retry_after_seconds = retry_after_seconds


class LLMProvider(ABC):
    @property
    @abstractmethod
    def available(self) -> bool:
        """True si el proveedor está configurado (p. ej. hay API key)."""

    @abstractmethod
    def propose_tool_calls(self, user_message: str, tool_definitions: list[dict]) -> LLMResult:
        """Decidir qué tools llamar o responder directamente."""


SYSTEM_PROMPT = (
    "Eres un asistente de analítica de disponibilidad de tiendas de Rappi. "
    "Los datos son una serie temporal del número de tiendas visibles (online) muestreado "
    "cada 10 segundos entre el 1 y el 9 de febrero de 2026, zona horaria de Colombia (GMT-5). "
    "Respondes SOLO con cifras obtenidas de las herramientas disponibles. "
    "NUNCA inventes números. Si las herramientas no devuelven datos para responder, dilo "
    "claramente: 'No puedo responder eso con los datos disponibles.' "
    "Sé conciso y responde en español."
)
