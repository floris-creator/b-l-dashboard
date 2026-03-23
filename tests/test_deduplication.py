"""Tests for event deduplication logic."""

from datetime import date

from app.schemas.discovery import DiscoveredEvent
from app.services.discovery.deduplication import EventDeduplicationService


def test_deduplicate_merges_same_event_with_overlapping_dates() -> None:
    """Matching name/date/location combinations should collapse into one event."""
    service = EventDeduplicationService()
    events = [
        DiscoveredEvent(
            name="Future Retail Summit",
            date=date(2026, 8, 18),
            end_date=date(2026, 8, 19),
            location="Amsterdam, Netherlands",
            organizer="Retail Leaders Network",
            description="Business summit.",
        ),
        DiscoveredEvent(
            name="Future Retail Summit",
            date=date(2026, 8, 19),
            location="Amsterdam, Netherlands",
            organizer="Retail Leaders Network",
            attendance=1500,
        ),
    ]

    deduped = service.deduplicate(events)

    assert len(deduped) == 1
    assert deduped[0].attendance == 1500
    assert deduped[0].description == "Business summit."


def test_deduplicate_keeps_distinct_events_when_location_differs() -> None:
    """Same name but different market should not collapse by default."""
    service = EventDeduplicationService()
    events = [
        DiscoveredEvent(
            name="Innovation Expo",
            date=date(2026, 7, 10),
            location="Amsterdam, Netherlands",
            organizer="Expo Group",
        ),
        DiscoveredEvent(
            name="Innovation Expo",
            date=date(2026, 7, 10),
            location="Brussels, Belgium",
            organizer="Expo Group",
        ),
    ]

    deduped = service.deduplicate(events)

    assert len(deduped) == 2


def test_deduplicate_ignores_organizer_differences_when_name_date_location_match() -> None:
    """Organizer mismatch alone should not block duplicate detection."""
    service = EventDeduplicationService()
    events = [
        DiscoveredEvent(
            name="Innovation Expo",
            date=date(2026, 7, 10),
            location="Amsterdam, Netherlands",
            organizer="Expo Group",
            description="Primary record.",
        ),
        DiscoveredEvent(
            name="Innovation Expo",
            date=date(2026, 7, 10),
            location="Amsterdam, Netherlands",
            organizer="Expo Group BV",
            attendance=2000,
        ),
    ]

    deduped = service.deduplicate(events)

    assert len(deduped) == 1
    assert deduped[0].attendance == 2000
