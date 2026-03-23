"""BeautifulSoup-based discovery adapter for static listings."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup

from app.schemas.discovery import DiscoveredEvent
from app.services.discovery.sources.base import BaseEventSource


class DirectoryEventSource(BaseEventSource):
    """Parse static event directories from a local fixture or URL."""

    source_name = "directory_event_source"

    def __init__(self, source_path: str, detail_dir: Optional[Path] = None) -> None:
        self.source_path = source_path
        self.detail_dir = detail_dir or Path("./data/demo_sources")

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Load and parse listing cards from the source."""
        soup = BeautifulSoup(self._load_html(self.source_path), "html.parser")
        events: list[DiscoveredEvent] = []

        for card in soup.select("[data-event-card]"):
            start_date = card.get("data-start-date")
            detail_page = card.get("data-detail-page")
            events.append(
                DiscoveredEvent(
                    name=card.select_one(".event-name").get_text(strip=True),
                    event_type=card.select_one(".event-type").get_text(strip=True).lower(),
                    date=datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else None,
                    location=", ".join(
                        part for part in [card.get("data-city"), card.get("data-country")] if part
                    )
                    or None,
                    organizer=card.get("data-organization"),
                    organizer_website=card.get("data-website"),
                    source_url=self.source_path,
                    description=card.select_one(".event-summary").get_text(" ", strip=True),
                    attendance=self._parse_int(card.get("data-attendance")),
                    country=card.get("data-country"),
                    city=card.get("data-city"),
                    detail_source_path=(self.detail_dir / detail_page).as_posix() if detail_page else None,
                    source_name=self.source_name,
                )
            )
        return events

    def _load_html(self, source_path: str) -> str:
        """Load markup from a local file or remote URL."""
        local_path = Path(source_path)
        if local_path.exists():
            return local_path.read_text(encoding="utf-8")

        response = requests.get(source_path, timeout=20)
        response.raise_for_status()
        return response.text

    def _parse_int(self, value: Optional[str]) -> Optional[int]:
        """Parse an integer if available."""
        return int(value) if value and value.isdigit() else None
