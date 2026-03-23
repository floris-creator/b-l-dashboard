"""Playwright-based discovery adapter for dynamic ticketing pages."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from playwright.sync_api import sync_playwright

from app.schemas.discovery import DiscoveredEvent
from app.services.discovery.sources.base import BaseEventSource


class DynamicTicketingSource(BaseEventSource):
    """Scrape a JS-rendered ticketing listing."""

    source_name = "dynamic_ticketing_source"

    def __init__(self, page_path: str) -> None:
        self.page_path = Path(page_path)

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Render the page and extract visible event cards."""
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page()
                page.goto(self.page_path.resolve().as_uri(), wait_until="networkidle")
                cards = page.locator("[data-ticket-event]").all()
                events = [self._extract_card(card) for card in cards]
                browser.close()
            return events
        except Exception:
            return []

    def _extract_card(self, card) -> DiscoveredEvent:
        """Extract a normalized event from a rendered locator."""
        start_date = card.get_attribute("data-start-date")
        city = card.get_attribute("data-city")
        country = card.get_attribute("data-country")
        location = ", ".join(part for part in [city, country] if part) or None
        return DiscoveredEvent(
            name=card.locator(".ticket-event-name").inner_text().strip(),
            event_type=card.locator(".ticket-event-type").inner_text().strip().lower(),
            date=datetime.strptime(start_date, "%Y-%m-%d").date() if start_date else None,
            location=location,
            organizer=card.get_attribute("data-organizer"),
            organizer_website=card.get_attribute("data-website"),
            source_url=self.page_path.resolve().as_uri(),
            description=card.locator(".ticket-event-summary").inner_text().strip(),
            attendance=self._parse_int(card.get_attribute("data-attendance")),
            city=city,
            country=country,
            source_name=self.source_name,
        )

    def _parse_int(self, value: Optional[str]) -> Optional[int]:
        """Parse an integer if available."""
        return int(value) if value and value.isdigit() else None
