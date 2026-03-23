"""Base interface for event discovery sources."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.core.logging import get_logger
from app.schemas.discovery import DiscoveredEvent


class BaseEventSource(ABC):
    """Abstract discovery source."""

    source_name: str

    def __init__(self) -> None:
        self.logger = get_logger(self.__class__.__name__)
        self.last_fetch_errors: list[dict[str, str]] = []

    @abstractmethod
    def fetch_events(self) -> list[DiscoveredEvent]:
        """Return discovered events from the source."""
