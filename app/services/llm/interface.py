"""LLM interface with safe demo fallback and optional live OpenAI calls."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
import time

import httpx

from app.core.config import get_settings
from app.core.paths import LLM_FALLBACK_LOG_PATH

logger = logging.getLogger(__name__)


@dataclass
class LLMMessage:
    """A simple chat message payload for future live-mode integrations."""

    role: str
    content: str


class LLMGateway:
    """Provide deterministic demo fallbacks and optional live OpenAI responses."""

    RESPONSE_API_URL = "https://api.openai.com/v1/responses"
    REQUEST_TIMEOUT = 20.0
    MAX_ATTEMPTS = 2

    def __init__(self) -> None:
        self.settings = get_settings()

    def generate_text(self, messages: list[LLMMessage], fallback: str) -> str:
        """Return deterministic text in demo mode and safe live text in live mode."""
        if self.settings.app_mode == "demo" or not self.settings.enable_live_llm:
            return fallback

        if not self.settings.openai_api_key:
            raise RuntimeError("Live mode requires OPENAI_API_KEY when ENABLE_LIVE_LLM=true.")

        last_error: Exception | None = None
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            try:
                response = httpx.post(
                    self.RESPONSE_API_URL,
                    headers={
                        "Authorization": f"Bearer {self.settings.openai_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": self.settings.openai_model,
                        "input": [
                            {
                                "role": message.role,
                                "content": [{"type": "input_text", "text": message.content}],
                            }
                            for message in messages
                        ],
                    },
                    timeout=self.REQUEST_TIMEOUT,
                )
                response.raise_for_status()
                payload = response.json()
                text = self._extract_text(payload)
                if text:
                    return text
                last_error = RuntimeError("Responses API gaf geen tekst terug.")
            except Exception as exc:  # pragma: no cover - network failure fallback is runtime-specific
                last_error = exc
            if attempt < self.MAX_ATTEMPTS:
                time.sleep(0.5)

        logger.warning(
            "live_llm_fallback",
            extra={
                "reason": str(last_error) if last_error else "unknown",
                "model": self.settings.openai_model,
                "attempts": self.MAX_ATTEMPTS,
            },
        )
        self._persist_fallback_event(messages=messages, fallback=fallback, reason=last_error)
        return fallback

    def _extract_text(self, payload: dict) -> str:
        """Extract output text from an OpenAI Responses API payload."""
        output = payload.get("output", [])
        fragments: list[str] = []
        for item in output:
            for content in item.get("content", []):
                text = content.get("text")
                if text:
                    fragments.append(text.strip())
        return "\n".join(fragment for fragment in fragments if fragment).strip()

    def _persist_fallback_event(
        self,
        *,
        messages: list[LLMMessage],
        fallback: str,
        reason: Exception | None,
    ) -> None:
        """Write structured fallback telemetry so live runs can be audited afterwards."""
        try:
            LLM_FALLBACK_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            preview = ""
            for message in reversed(messages):
                if message.role == "user" and message.content.strip():
                    preview = message.content.strip()[:220]
                    break
            payload = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "model": self.settings.openai_model,
                "attempts": self.MAX_ATTEMPTS,
                "reason": str(reason) if reason else "unknown",
                "message_count": len(messages),
                "user_preview": preview,
                "fallback_length": len(fallback or ""),
            }
            with LLM_FALLBACK_LOG_PATH.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=False) + "\n")
        except Exception:  # pragma: no cover - telemetry must never break runtime
            logger.debug("Kon live_llm_fallback niet naar logbestand schrijven.", exc_info=True)
