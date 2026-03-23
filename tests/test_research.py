"""Tests for research timing logic."""

from datetime import date, timedelta

from app.core.config import get_settings
from app.services.research.service import ResearchService


def test_calculate_days_until_event() -> None:
    """Days until event should be calculated relative to a reference date."""
    service = ResearchService()
    assert service.calculate_days_until_event(date(2026, 5, 1), date(2026, 4, 1)) == 30


def test_calculate_weeks_until_event_rounds_up() -> None:
    """Weeks until event should round up partial weeks."""
    service = ResearchService()
    assert service.calculate_weeks_until_event(date(2026, 4, 30), date(2026, 4, 1)) == 5


def test_calculate_recommended_outreach_date_uses_video_type_guidance() -> None:
    """Recommended outreach date should use the minimum lead time for the chosen video type."""
    service = ResearchService()
    assert service.calculate_recommended_outreach_date(date(2026, 6, 15), "product launch video") == date(2026, 5, 4)


def test_is_in_outreach_window_true_between_four_and_eight_weeks() -> None:
    """Events 4-8 weeks away should be in the outreach window."""
    service = ResearchService()
    assert service.is_in_outreach_window(date(2026, 5, 13), date(2026, 4, 1)) is True


def test_determine_lead_temperature_boundaries() -> None:
    """Lead temperature should follow hot, warm, cold rules."""
    service = ResearchService()
    assert service.determine_lead_temperature(date(2026, 5, 13), date(2026, 4, 1)) == "hot"
    assert service.determine_lead_temperature(date(2026, 6, 10), date(2026, 4, 1)) == "warm"
    assert service.determine_lead_temperature(date(2026, 7, 15), date(2026, 4, 1)) == "cold"


def test_enrich_event_context_generates_reasoning_summary() -> None:
    """Enrichment should attach timing fields and a reasoning summary."""
    import os

    from app.schemas.lead import LeadCandidate

    os.environ["APP_MODE"] = "demo"
    os.environ["ENABLE_LIVE_LLM"] = "false"
    get_settings.cache_clear()

    service = ResearchService()
    lead = LeadCandidate(
        event_name="Retail Leaders Live",
        event_type="congress",
        event_date=date.today() + timedelta(weeks=6),
        summary="Sponsor-focused event with strong social amplification.",
    )

    enriched = service.enrich_event_context(lead)

    assert enriched.target_video_type == "event aftermovie"
    assert enriched.is_in_outreach_window is True
    assert enriched.lead_temperature == "hot"
    assert enriched.reasoning_summary is not None
    assert "ideale outreachvenster" in enriched.reasoning_summary.lower()
