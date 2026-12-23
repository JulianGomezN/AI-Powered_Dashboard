"""Ruta del chatbot con validación de longitud y rate limit simple en memoria."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.llm.gemini import GeminiProvider
from app.llm.provider import LLMQuotaExceeded
from app.models.schemas import ChatIn, ChatOut, ErrorOut
from app.services.chat_service import ChatService
from app.services.state import state

router = APIRouter(prefix="/api", tags=["chat"])

# Rate limiting simple por IP (ventana deslizante de 60s). Suficiente para la prueba.
_requests: dict[str, deque[float]] = defaultdict(deque)


def _rate_limited(client_ip: str, limit_per_minute: int) -> bool:
    now = time.monotonic()
    window = _requests[client_ip]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= limit_per_minute:
        return True
    window.append(now)
    return False


def _get_provider() -> GeminiProvider:
    settings = get_settings()
    return GeminiProvider(api_key=settings.gemini_api_key, model=settings.gemini_model)


@router.post("/chat", response_model=ChatOut, responses={429: {"model": ErrorOut}})
def chat(payload: ChatIn, request: Request) -> ChatOut | JSONResponse:
    settings = get_settings()

    if len(payload.message) > settings.chat_max_message_chars:
        raise HTTPException(
            status_code=422,
            detail=f"El mensaje excede {settings.chat_max_message_chars} caracteres.",
        )

    client_ip = request.client.host if request.client else "unknown"
    if _rate_limited(client_ip, settings.chat_rate_limit_per_minute):
        raise HTTPException(status_code=429, detail="Demasiadas peticiones. Intenta en un momento.")

    if state.metrics is None:
        raise HTTPException(status_code=503, detail="Datos no inicializados")

    service = ChatService(provider=_get_provider(), metrics=state.metrics)
    try:
        result = service.answer(payload.message)
    except LLMQuotaExceeded as exc:
        retry_after = exc.retry_after_seconds
        content = ErrorOut(
            error="gemini_quota_exceeded",
            detail="Se agotó la cuota de solicitudes de Gemini. Intenta de nuevo más tarde.",
            retry_after=retry_after,
        )
        headers = {"Retry-After": str(retry_after)} if retry_after is not None else None
        return JSONResponse(
            status_code=429,
            content=content.model_dump(exclude_none=True),
            headers=headers,
        )
    return ChatOut(**result)
