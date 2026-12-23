"""Tests de configuración y manejo de errores del proveedor Gemini."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from google import genai

from app.core.config import Settings
from app.llm.gemini import GeminiProvider
from app.llm.provider import LLMQuotaExceeded


class _FakeModels:
    def __init__(self, response=None, error=None) -> None:
        self.response = response
        self.error = error
        self.request = None
        self.calls = 0

    def generate_content(self, **request):
        self.calls += 1
        self.request = request
        if self.error:
            raise self.error
        return self.response


class _FakeAPIError(Exception):
    def __init__(self, details=None, headers=None, code=429) -> None:
        super().__init__("internal SDK error details must not reach users")
        self.code = code
        self.details = details or {}
        self.response = SimpleNamespace(headers=headers or {})


@pytest.mark.parametrize(
    ("model", "expected_model"),
    [(None, "gemini-3.8-flash"), ("custom-flash", "custom-flash")],
)
def test_provider_uses_default_or_configured_model(monkeypatch, model, expected_model):
    part = SimpleNamespace(function_call=SimpleNamespace(name="get_summary", args={}), text=None)
    response = SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))]
    )
    fake_models = _FakeModels(response=response)
    captured = {}

    def fake_client(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(models=fake_models)

    monkeypatch.setattr(genai, "Client", fake_client)
    provider = GeminiProvider("test-key") if model is None else GeminiProvider("test-key", model)

    result = provider.propose_tool_calls(
        "resumen",
        [
            {
                "name": "get_summary",
                "description": "Get summary metrics",
                "parameters": {"type": "OBJECT", "properties": {}},
            }
        ],
    )

    assert result.tool_calls[0].name == "get_summary"
    assert fake_models.request["model"] == expected_model
    assert captured["http_options"].retry_options.attempts == 1
    declaration = fake_models.request["config"].tools[0].function_declarations[0]
    assert declaration.name == "get_summary"
    assert fake_models.calls == 1


def test_gemini_model_is_default_and_environment_configurable(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert Settings(_env_file=None).gemini_model == "gemini-3.8-flash"

    monkeypatch.setenv("GEMINI_MODEL", "custom-flash")
    assert Settings(_env_file=None).gemini_model == "custom-flash"


@pytest.mark.parametrize(
    ("details", "headers", "expected"),
    [
        (
            {"error": {"details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo",
                                    "retryDelay": "52.2s"}]}},
            {},
            53,
        ),
        ({}, {"Retry-After": "37"}, 37),
    ],
)
def test_gemini_quota_error_preserves_retry_time(
    monkeypatch, details, headers, expected
):
    fake_models = _FakeModels(error=_FakeAPIError(details=details, headers=headers))

    monkeypatch.setattr(
        genai,
        "Client",
        lambda **kwargs: SimpleNamespace(models=fake_models),
    )
    provider = GeminiProvider("test-key")

    with pytest.raises(LLMQuotaExceeded) as error:
        provider.propose_tool_calls("resumen", [])

    assert error.value.retry_after_seconds == expected
    assert fake_models.calls == 1
    assert "internal SDK error" not in str(error.value)


def test_non_quota_errors_keep_the_existing_llm_fallback(monkeypatch, caplog):
    fake_models = _FakeModels(error=_FakeAPIError(code=500))
    monkeypatch.setattr(
        genai,
        "Client",
        lambda **kwargs: SimpleNamespace(models=fake_models),
    )
    provider = GeminiProvider("test-key")

    result = provider.propose_tool_calls("resumen", [])

    assert result.answer is None
    assert result.tool_calls == []
    assert "Fallo en propose_tool_calls de Gemini" in caplog.text
