"""LLM service abstractions for future live-mode use."""

from app.services.llm.interface import LLMGateway, LLMMessage

__all__ = ["LLMGateway", "LLMMessage"]
