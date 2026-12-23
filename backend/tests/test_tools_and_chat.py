"""Tests de las tools del chatbot y del fallback determinista (sin LLM)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.llm.provider import LLMProvider, LLMResult, ToolCall
from app.services.chat_service import ChatService
from app.services.metrics import MetricsService
from app.services.tools import execute_tool

TZ = timezone(timedelta(hours=-5))


@pytest.fixture
def metrics():
    base = datetime(2026, 2, 2, 8, 0, 0, tzinfo=TZ)
    data = [
        (base, 100),
        (base + timedelta(seconds=10), 150),
        (base + timedelta(seconds=20), 80),  # caída
        (base + timedelta(seconds=30), 300),
    ]
    return MetricsService(data)


class _NoLLM(LLMProvider):
    @property
    def available(self) -> bool:
        return False

    def propose_tool_calls(self, user_message, tool_definitions) -> LLMResult:
        return LLMResult()


class _ToolSelectingLLM(LLMProvider):
    def __init__(self) -> None:
        self.finalize_calls = 0

    @property
    def available(self) -> bool:
        return True

    def propose_tool_calls(self, user_message, tool_definitions) -> LLMResult:
        return LLMResult(tool_calls=[ToolCall(name="get_summary", arguments={})])

    def finalize(self, user_message, tool_results) -> str:
        self.finalize_calls += 1
        return "respuesta del LLM"


class _DirectAnswerLLM(LLMProvider):
    @property
    def available(self) -> bool:
        return True

    def propose_tool_calls(self, user_message, tool_definitions) -> LLMResult:
        return LLMResult(answer="respuesta directa")


def test_tool_get_summary_ok(metrics):
    res = execute_tool(metrics, "get_summary", {})
    assert res["ok"] is True
    assert res["data"]["max"] == 300


def test_tool_get_summary_empty(metrics):
    res = execute_tool(metrics, "get_summary", {"frm": "2030-01-01"})
    assert res["ok"] is False


def test_tool_get_drops(metrics):
    res = execute_tool(metrics, "get_drops", {"threshold": 0.05})
    assert res["ok"] is True
    assert res["data"]["count"] == 1


def test_unknown_tool(metrics):
    res = execute_tool(metrics, "does_not_exist", {})
    assert res["ok"] is False


def test_fallback_summary_question(metrics):
    svc = ChatService(provider=_NoLLM(), metrics=metrics)
    out = svc.answer("¿cuál es el máximo de tiendas visibles?")
    assert out["llm_used"] is False
    assert out["tool_calls_usados"][0]["tool"] == "get_summary"
    assert "300" in out["answer"]


def test_tool_results_are_formatted_without_a_second_llm_call(metrics):
    provider = _ToolSelectingLLM()
    svc = ChatService(provider=provider, metrics=metrics)

    out = svc.answer("¿cuál es el máximo de tiendas visibles?")

    assert out["llm_used"] is True
    assert out["tool_calls_usados"][0]["tool"] == "get_summary"
    assert "300" in out["answer"]
    assert provider.finalize_calls == 0


def test_direct_llm_answer_is_preserved(metrics):
    svc = ChatService(provider=_DirectAnswerLLM(), metrics=metrics)

    out = svc.answer("hola")

    assert out["answer"] == "respuesta directa"
    assert out["llm_used"] is True
    assert out["tool_calls_usados"] == []


def test_fallback_drops_question_with_spanish_date(metrics):
    svc = ChatService(provider=_NoLLM(), metrics=metrics)
    out = svc.answer("¿hubo caídas el 2 de febrero?")
    assert out["tool_calls_usados"][0]["tool"] == "get_drops"
    assert "caída" in out["answer"].lower() or "caida" in out["answer"].lower()


def test_fallback_no_data(metrics):
    svc = ChatService(provider=_NoLLM(), metrics=metrics)
    out = svc.answer("dame el resumen del 1 de enero")
    assert "no" in out["answer"].lower()
