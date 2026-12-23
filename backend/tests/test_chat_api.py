"""Tests de respuestas de error públicas del endpoint de chat."""

from __future__ import annotations

import json

from fastapi import Request
from fastapi.responses import JSONResponse

from app.api import routes_chat
from app.core.config import Settings
from app.llm.provider import LLMQuotaExceeded
from app.models.schemas import ChatIn
from app.services.metrics import MetricsService
from app.services.state import state


def test_chat_quota_error_is_safe_and_sets_retry_after(monkeypatch):
    class _RateLimitedChatService:
        def __init__(self, provider, metrics) -> None:
            pass

        def answer(self, message):
            raise LLMQuotaExceeded(retry_after_seconds=31)

    monkeypatch.setattr(routes_chat, "get_settings", lambda: Settings(_env_file=None))
    monkeypatch.setattr(routes_chat, "_rate_limited", lambda *_args: False)
    monkeypatch.setattr(routes_chat, "ChatService", _RateLimitedChatService)
    monkeypatch.setattr(state, "metrics", MetricsService([]))
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/chat",
            "headers": [],
            "client": ("127.0.0.1", 5000),
        }
    )

    response = routes_chat.chat(ChatIn(message="resumen"), request)

    assert isinstance(response, JSONResponse)
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "31"
    body = json.loads(response.body)
    assert body["error"] == "gemini_quota_exceeded"
    assert body["retry_after"] == 31
    assert "más tarde" in body["detail"]
    assert "internal SDK" not in body["detail"]
