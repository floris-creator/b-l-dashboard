"""Tests for the live/demo LLM gateway."""

from __future__ import annotations

from app.core.config import get_settings
from app.services.llm.interface import LLMGateway, LLMMessage


def test_generate_text_returns_fallback_in_demo(monkeypatch) -> None:
    """Demo mode should never require a live API call."""
    monkeypatch.setenv("APP_MODE", "demo")
    monkeypatch.setenv("ENABLE_LIVE_LLM", "false")
    get_settings.cache_clear()

    gateway = LLMGateway()

    result = gateway.generate_text([LLMMessage(role="user", content="Hallo")], fallback="fallback")

    assert result == "fallback"


def test_generate_text_uses_live_response_payload(monkeypatch) -> None:
    """Live mode should extract text from the Responses API payload."""
    monkeypatch.setenv("APP_MODE", "live")
    monkeypatch.setenv("ENABLE_LIVE_LLM", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5-mini")
    get_settings.cache_clear()

    class DummyResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {
                "output": [
                    {
                        "content": [
                            {
                                "text": "Aangescherpte live tekst",
                            }
                        ]
                    }
                ]
            }

    def fake_post(*args, **kwargs):
        return DummyResponse()

    monkeypatch.setattr("app.services.llm.interface.httpx.post", fake_post)

    gateway = LLMGateway()
    result = gateway.generate_text([LLMMessage(role="user", content="Hallo")], fallback="fallback")

    assert result == "Aangescherpte live tekst"
