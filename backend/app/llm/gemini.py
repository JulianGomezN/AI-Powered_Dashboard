"""Implementación del LLMProvider con Google Gemini (function calling).

Si no hay API key configurada, `available` es False y el chatbot usa el fallback
determinista (ver chat_service). Así la demo funciona aunque no haya key.
"""

from __future__ import annotations

import json
import logging

from app.llm.provider import SYSTEM_PROMPT, LLMProvider, LLMResult, ToolCall

logger = logging.getLogger(__name__)


class GeminiProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gemini-1.5-flash") -> None:
        self._api_key = api_key
        self._model_name = model
        self._model = None
        if api_key:
            try:
                import google.generativeai as genai

                genai.configure(api_key=api_key)
                self._genai = genai
            except Exception as exc:  # noqa: BLE001
                logger.warning("No se pudo inicializar Gemini: %s", exc)
                self._genai = None
        else:
            self._genai = None

    @property
    def available(self) -> bool:
        return self._genai is not None

    def _build_model(self, tool_definitions: list[dict]):
        function_declarations = [
            {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters"],
            }
            for t in tool_definitions
        ]
        return self._genai.GenerativeModel(
            model_name=self._model_name,
            system_instruction=SYSTEM_PROMPT,
            tools=[{"function_declarations": function_declarations}],
        )

    def propose_tool_calls(self, user_message: str, tool_definitions: list[dict]) -> LLMResult:
        if not self.available:
            return LLMResult(answer=None, tool_calls=[])
        try:
            model = self._build_model(tool_definitions)
            resp = model.generate_content(user_message)
            tool_calls: list[ToolCall] = []
            text_parts: list[str] = []
            for part in resp.candidates[0].content.parts:
                fn = getattr(part, "function_call", None)
                if fn and fn.name:
                    args = dict(fn.args) if fn.args else {}
                    tool_calls.append(ToolCall(name=fn.name, arguments=args))
                elif getattr(part, "text", None):
                    text_parts.append(part.text)
            if tool_calls:
                return LLMResult(tool_calls=tool_calls)
            return LLMResult(answer="".join(text_parts) or None)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Fallo en propose_tool_calls de Gemini: %s", exc)
            return LLMResult(answer=None, tool_calls=[])

    def finalize(self, user_message: str, tool_results: list[dict]) -> str:
        if not self.available:
            return ""
        try:
            model = self._genai.GenerativeModel(
                model_name=self._model_name,
                system_instruction=SYSTEM_PROMPT,
            )
            prompt = (
                f"Pregunta del usuario: {user_message}\n\n"
                f"Resultados de las herramientas (JSON):\n"
                f"{json.dumps(tool_results, default=str, ensure_ascii=False)}\n\n"
                "Redacta una respuesta breve en español usando SOLO estas cifras. "
                "Si los resultados indican que no hay datos, dilo claramente."
            )
            resp = model.generate_content(prompt)
            return resp.text or ""
        except Exception as exc:  # noqa: BLE001
            logger.warning("Fallo en finalize de Gemini: %s", exc)
            return ""
