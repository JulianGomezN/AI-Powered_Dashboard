"""Tests de las tools del chatbot y del fallback determinista (sin LLM)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import duckdb
import pytest

from app.llm.provider import LLMProvider, LLMResult
from app.services.chat_service import ChatService
from app.services.metrics import MetricsService
from app.services.tools import execute_tool

TZ = timezone(timedelta(hours=-5))


@pytest.fixture
def metrics(tmp_path):
    db_path = str(tmp_path / "test.duckdb")
    c = duckdb.connect(db_path)
    c.execute("CREATE TABLE availability (ts TIMESTAMPTZ, visible_stores BIGINT)")
    base = datetime(2026, 2, 2, 8, 0, 0, tzinfo=TZ)
    data = [
        (base, 100),
        (base + timedelta(seconds=10), 150),
        (base + timedelta(seconds=20), 80),  # caída
        (base + timedelta(seconds=30), 300),
    ]
    c.executemany("INSERT INTO availability VALUES (?, ?)", data)
    c.close()
    return MetricsService(db_path)


class _NoLLM(LLMProvider):
    @property
    def available(self) -> bool:
        return False

    def propose_tool_calls(self, user_message, tool_definitions) -> LLMResult:
        return LLMResult()

    def finalize(self, user_message, tool_results) -> str:
        return ""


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


def test_fallback_drops_question_with_spanish_date(metrics):
    svc = ChatService(provider=_NoLLM(), metrics=metrics)
    out = svc.answer("¿hubo caídas el 2 de febrero?")
    assert out["tool_calls_usados"][0]["tool"] == "get_drops"
    assert "caída" in out["answer"].lower() or "caida" in out["answer"].lower()


def test_fallback_no_data(metrics):
    svc = ChatService(provider=_NoLLM(), metrics=metrics)
    out = svc.answer("dame el resumen del 1 de enero")
    assert "no" in out["answer"].lower()
