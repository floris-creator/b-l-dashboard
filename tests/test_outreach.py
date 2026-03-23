"""Tests for outreach strategy and copy generation."""

from datetime import date, timedelta

from app.core.config import get_settings
from app.schemas.lead import ContactInsight, LeadCandidate
from app.services.outreach.service import OutreachCopyService, OutreachStrategyService


def test_outreach_strategy_calculates_timing_fields() -> None:
    """Strategy should calculate timing, temperature and priority."""
    service = OutreachStrategyService()
    lead = LeadCandidate(
        event_name="Retail Vision Summit",
        event_type="congress",
        event_date=date.today() + timedelta(weeks=6),
        fit_score=82,
        marketing_signals=["sociale media activiteit"],
    )

    result = service.build_strategy(lead)

    assert result.days_until_event is not None
    assert result.weeks_until_event is not None
    assert result.recommended_outreach_date == lead.event_date - timedelta(weeks=6)
    assert result.is_in_outreach_window is True
    assert result.lead_temperature == "hot"
    assert result.priority == "HIGH"


def test_outreach_copy_generates_personalized_assets() -> None:
    """Copy service should create short personalized email and LinkedIn drafts."""
    import os

    os.environ["APP_MODE"] = "demo"
    os.environ["ENABLE_LIVE_LLM"] = "false"
    get_settings.cache_clear()
    service = OutreachCopyService()
    lead = LeadCandidate(
        event_name="LaunchPad Mobility Expo",
        event_type="product launch",
        event_date=date.today() + timedelta(weeks=5),
        city="Rotterdam",
        country="Netherlands",
        organization_name="LaunchPad Mobility",
        marketing_signals=["sociale media activiteit", "mediapagina"],
        has_sponsors=True,
        primary_contact=ContactInsight(full_name="Eva Vos", role="Marketing Manager"),
    )

    result = service.generate_copy(lead)

    assert result.draft_email_subject is not None
    assert "LaunchPad Mobility Expo" in result.draft_email_subject
    assert result.draft_email_body is not None
    assert "Hey Eva Vos" in result.draft_email_body
    assert "Mijn naam is Lodewijk van B&L Productions" in result.draft_email_body
    assert "https://bnlproductions.nl/" in result.draft_email_body
    assert "https://www.instagram.com/bnl_productions/" in result.draft_email_body
    assert "Wanneer zou het jullie uitkomen" in result.draft_email_body
    assert result.draft_linkedin_message is not None
    assert "LaunchPad Mobility" in result.draft_linkedin_message
    assert "aftermovies" in result.draft_linkedin_message
    assert len(result.personalization_points) > 0
