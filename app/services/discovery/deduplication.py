"""Deduplicate discovered events based on timing and identity signals."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Optional
from urllib.parse import urlparse

from app.schemas.discovery import DiscoveredEvent


class EventDeduplicationService:
    """Remove duplicate events across multiple sources."""

    PREFERRED_SOURCES = {
        "google_places_local": 5,
        "jaarbeurs": 4,
        "rai_amsterdam": 4,
        "rotterdam_ahoy": 4,
        "brabanthallen": 4,
        "eventplanner_venues": 4,
        "eventplanner_agencies": 3,
        "eventbrite": 3,
        "meetup": 3,
        "events_nl": 3,
        "festivalinfo": 3,
    }

    def deduplicate(self, events: list[DiscoveredEvent]) -> list[DiscoveredEvent]:
        """Return a de-duplicated list while preserving best data."""
        deduped: list[DiscoveredEvent] = []
        for event in events:
            match_index = self._find_match_index(deduped, event)
            if match_index is None:
                deduped.append(event)
            else:
                deduped[match_index] = self._merge_events(deduped[match_index], event)
        return deduped

    def _find_match_index(self, deduped: list[DiscoveredEvent], candidate: DiscoveredEvent) -> Optional[int]:
        """Find the index of a matching event if it exists."""
        for index, event in enumerate(deduped):
            if self._is_duplicate(event, candidate):
                return index
        return None

    def _is_duplicate(self, left: DiscoveredEvent, right: DiscoveredEvent) -> bool:
        """Compare event name, date overlap and location."""
        names_match = self._normalize_text(left.name) == self._normalize_text(right.name)
        dates_overlap = self._dates_overlap(left, right)
        location_match = self._compatible_match(left.location, right.location)
        if names_match and dates_overlap and location_match:
            return True

        domain_match = self._same_domain(left.organizer_website, right.organizer_website) or self._same_domain(
            left.source_url,
            right.source_url,
        )
        organizer_match = self._compatible_match(left.organizer, right.organizer)
        city_match = self._compatible_match(left.city, right.city)
        return domain_match and (names_match or organizer_match) and (dates_overlap or city_match)

    def _dates_overlap(self, left: DiscoveredEvent, right: DiscoveredEvent) -> bool:
        """Check whether event dates overlap or are close enough to be the same listing."""
        if left.date is None or right.date is None:
            return False
        left_end = left.end_date or left.date
        right_end = right.end_date or right.date
        tolerance = timedelta(days=1)
        return not (left_end + tolerance < right.date or right_end + tolerance < left.date)

    def _merge_events(self, primary: DiscoveredEvent, secondary: DiscoveredEvent) -> DiscoveredEvent:
        """Keep the most complete version of a duplicated event."""
        primary_score = self._completeness_score(primary) + self._source_preference(primary)
        secondary_score = self._completeness_score(secondary) + self._source_preference(secondary)
        winner = secondary if secondary_score > primary_score else primary
        loser = primary if winner is secondary else secondary
        payload = winner.model_dump()
        for field, value in loser.model_dump().items():
            if payload.get(field) in (None, "", 0) and value not in (None, "", 0):
                payload[field] = value
        return DiscoveredEvent(**payload)

    def _completeness_score(self, event: DiscoveredEvent) -> int:
        """Score how information-rich an event is."""
        return sum(
            1
            for value in [
                event.description,
                event.attendance,
                event.organizer,
                event.location,
                event.organizer_website,
                event.detail_source_path,
            ]
            if value not in (None, "", 0)
        )

    def _normalize_text(self, value: Optional[str]) -> str:
        """Normalize text for duplicate comparison."""
        return " ".join((value or "").lower().split())

    def _compatible_match(self, left: Optional[str], right: Optional[str]) -> bool:
        """Require equality when both values exist; otherwise treat as compatible."""
        if left and right:
            normalized_left = self._normalize_text(left)
            normalized_right = self._normalize_text(right)
            return normalized_left == normalized_right or normalized_left in normalized_right or normalized_right in normalized_left
        return True

    def _same_domain(self, left: Optional[str], right: Optional[str]) -> bool:
        """Compare domains as a stronger identity hint across sources."""
        left_domain = self._domain(left)
        right_domain = self._domain(right)
        return bool(left_domain and right_domain and left_domain == right_domain)

    def _domain(self, value: Optional[str]) -> Optional[str]:
        """Extract a normalized domain from a URL-like value."""
        if not value:
            return None
        parsed = urlparse(value if "://" in value else f"https://{value}")
        host = (parsed.netloc or parsed.path).lower().replace("www.", "").strip()
        return host or None

    def _source_preference(self, event: DiscoveredEvent) -> int:
        """Prefer richer first-party or venue-like sources during merges."""
        return self.PREFERRED_SOURCES.get((event.source_name or "").lower(), 0)
