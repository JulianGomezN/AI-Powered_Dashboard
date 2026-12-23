"""Implementación del LLMProvider con Google Gemini (function calling).

Si no hay API key configurada, `available` es False y el chatbot usa el fallback
determinista (ver chat_service). Así la demo funciona aunque no haya key.
"""

from __future__ import annotations

import logging
import math
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

from app.llm.provider import SYSTEM_PROMPT, LLMProvider, LLMQuotaExceeded, LLMResult, ToolCall

logger = logging.getLogger(__name__)

_DURATION_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)s\s*$")


def _seconds(value: Any) -> int | None:
    if isinstance(value, str):
        match = _DURATION_RE.fullmatch(value)
        if match:
            value = float(match.group(1))
        else:
            try:
                value = float(value)
            except ValueError:
                return None
    elif isinstance(value, dict):
        seconds = value.get("seconds")
        nanos = value.get("nanos", 0)
        if isinstance(seconds, int | float) and isinstance(nanos, int | float):
            value = seconds + nanos / 1_000_000_000
        else:
            return None
    if isinstance(value, int | float) and math.isfinite(value) and value >= 0:
        return math.ceil(value)
    return None


def _find_retry_delay(details: Any) -> int | None:
    if isinstance(details, dict):
        for key in ("retryDelay", "retry_delay"):
            if key in details:
                delay = _seconds(details[key])
                if delay is not None:
                    return delay
        for value in details.values():
            delay = _find_retry_delay(value)
            if delay is not None:
                return delay
    elif isinstance(details, list):
        for value in details:
            delay = _find_retry_delay(value)
            if delay is not None:
                return delay
    return None


def _retry_after_seconds(exc: Exception) -> int | None:
    delay = _find_retry_delay(getattr(exc, "details", None))
    if delay is not None:
        return delay

    delay = _seconds(getattr(exc, "retry_after", None))
    if delay is not None:
        return delay

    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    retry_after = headers.get("Retry-After") if headers else None
    if retry_after is None:
        return None

    delay = _seconds(retry_after)
    if delay is not None:
        return delay
    try:
        retry_at = parsedate_to_datetime(retry_after)
    except (TypeError, ValueError, OverflowError):
        return None
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=UTC)
    remaining = (retry_at - datetime.now(UTC)).total_seconds()
    return math.ceil(remaining) if remaining > 0 else None


def _is_quota_error(exc: Exception) -> bool:
    response = getattr(exc, "response", None)
    status = (
        getattr(exc, "code", None)
        or getattr(exc, "status_code", None)
        or getattr(response, "status_code", None)
    )
    if status == 429 or str(status) == "429":
        return True
    return str(getattr(exc, "status", "")).upper() == "RESOURCE_EXHAUSTED"


class GeminiProvider(LLMProvider):
    def __init__(self, api_key: str, model: str = "gemini-3.8-flash") -> None:
        self._api_key = api_key
        self._model_name = model
        self._client = None
        self._types = None
        if api_key:
            try:
                from google import genai
                from google.genai import types

                self._client = genai.Client(
                    api_key=api_key,
                    http_options=types.HttpOptions(
                        retry_options=types.HttpRetryOptions(attempts=1)
                    ),
                )
                self._types = types
            except Exception as exc:  # noqa: BLE001
                logger.warning("No se pudo inicializar Gemini: %s", exc)

    @property
    def available(self) -> bool:
        return self._client is not None

    def _build_tools(self, tool_definitions: list[dict]):
        function_declarations = [
            {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters"],
            }
            for t in tool_definitions
        ]
        return [self._types.Tool(function_declarations=function_declarations)]

    def propose_tool_calls(self, user_message: str, tool_definitions: list[dict]) -> LLMResult:
        if not self.available:
            return LLMResult(answer=None, tool_calls=[])
        try:
            resp = self._client.models.generate_content(
                model=self._model_name,
                contents=user_message,
                config=self._types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    tools=self._build_tools(tool_definitions),
                ),
            )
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
            if _is_quota_error(exc):
                logger.warning("Gemini agotó la cuota de solicitudes.")
                raise LLMQuotaExceeded(_retry_after_seconds(exc)) from exc
            logger.warning("Fallo en propose_tool_calls de Gemini: %s", exc)
            return LLMResult(answer=None, tool_calls=[])
