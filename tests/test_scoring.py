"""Tests for event qualification and scoring."""

from datetime import date, timedelta

from app.schemas.lead import LeadCandidate
from app.services.scoring.service import ScoringService


def test_scoring_assigns_high_priority_to_strong_b2b_launch() -> None:
    """High-signal product launch events should score as high priority."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Launch Summit Europe",
        event_type="product launch",
        event_date=date.today() + timedelta(weeks=6),
        summary=(
            "Major sponsor-backed launch with media page, partner activations, strong social media buzz "
            "and previous aftermovie coverage."
        ),
        organization_website="https://launchsummit.example",
        source_url="https://launchsummit.example/media",
        estimated_attendance=4000,
        ticket_price=129.0,
        is_in_outreach_window=True,
        lead_temperature="hot",
    )

    scored = service.score_lead(lead)

    assert scored.event_classification == "B2B"
    assert scored.fit_score >= 75
    assert scored.priority == "HIGH"
    assert scored.budget_tier == "high"
    assert scored.has_sponsors is True
    assert scored.has_previous_video is True
    assert "sociale media activiteit" in scored.marketing_signals


def test_scoring_assigns_low_priority_to_small_weak_signal_event() -> None:
    """Low-signal events should remain low priority."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Community Sports Day",
        event_type="sportevent",
        event_date=date.today() + timedelta(weeks=16),
        summary="Local sports day for community teams.",
        estimated_attendance=150,
        is_in_outreach_window=False,
        lead_temperature="cold",
    )

    scored = service.score_lead(lead)

    assert scored.event_classification == "B2C"
    assert scored.fit_score < 50
    assert scored.priority == "LOW"
    assert scored.budget_tier == "low"


def test_scoring_detects_marketing_and_budget_signals() -> None:
    """Scoring should detect market-facing budget indicators."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Retail Expo",
        event_type="trade show",
        event_date=date.today() + timedelta(weeks=10),
        summary="Partner page, sponsor deck, press coverage and social activity with recap video.",
        organization_website="https://retailexpo.example",
        source_url="https://retailexpo.example/partners",
        estimated_attendance=1800,
        ticket_price=75.0,
        is_in_outreach_window=False,
        lead_temperature="warm",
    )

    scored = service.score_lead(lead)

    assert "partnerpagina" in scored.marketing_signals
    assert "mediapagina" in scored.marketing_signals
    assert "professionele website" in scored.marketing_signals
    assert scored.website_quality in {"medium", "high"}
    assert scored.budget_tier in {"medium", "high"}
    assert scored.reasoning_summary is not None


def test_scoring_detects_buying_intent_signals() -> None:
    """Actieve ticketing, registratie en openingen moeten als koopintentie meetellen."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Paaspop Kick-off 2026",
        event_type="festival",
        event_date=date.today() + timedelta(weeks=4),
        summary=(
            "Tickets nu live. Registratie geopend. Nieuwe editie met line-up, sponsors, teaser video "
            "en grand opening content."
        ),
        organization_website="https://paaspop.example",
        source_url="https://paaspop.example/tickets",
        estimated_attendance=2500,
        is_in_outreach_window=True,
        lead_temperature="hot",
    )

    scored = service.score_lead(lead)

    assert "ticketverkoop actief" in scored.marketing_signals
    assert "registratie actief" in scored.marketing_signals
    assert "lanceringsmoment" in scored.marketing_signals or "openingsmoment" in scored.marketing_signals
    assert scored.fit_score >= 75


def test_vastgoed_business_lead_krijgt_juiste_service_fit() -> None:
    """Vastgoedleads moeten de juiste B&L service-fit meekrijgen."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Keizer Makelaars Amsterdam",
        event_type="vastgoed content opportunity",
        lead_type="business lead",
        niche="vastgoed & projectontwikkeling",
        organization_name="Keizer Makelaars Amsterdam",
        organization_website="https://keizermakelaars.example",
        lead_temperature="warm",
    )

    scored = service.score_lead(lead)

    assert scored.service_fit == "projectcontent, branding video en bedrijfsfotografie"


def test_venue_business_lead_krijgt_juiste_service_fit() -> None:
    """Venueleads moeten een venue-specifieke service fit krijgen."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Fort bij Vechten",
        event_type="venue content opportunity",
        lead_type="business lead",
        niche="eventlocaties & venues",
        organization_name="Fort bij Vechten",
        organization_website="https://fortbijvechten.example",
        lead_temperature="warm",
    )

    scored = service.score_lead(lead)

    assert scored.service_fit == "venue content, promotievideo en eventfotografie"


def test_local_business_retail_krijgt_juiste_service_fit() -> None:
    """Lokale retailbedrijven moeten retailgerichte content-fit krijgen."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Studio Nine Boutique",
        event_type="local business content opportunity",
        lead_type="business lead",
        niche="retail & winkels",
        organization_name="Studio Nine Boutique",
        organization_website="https://studionine.example",
        lead_temperature="warm",
    )

    scored = service.score_lead(lead)

    assert scored.service_fit == "retail content, social clips en bedrijfsfotografie"


def test_agency_business_lead_krijgt_juiste_service_fit() -> None:
    """Agency leads moeten B&L's event-content service fit krijgen."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Brandwise Events",
        event_type="agency content opportunity",
        lead_type="business lead",
        niche="event agencies & corporate events",
        organization_name="Brandwise Events",
        organization_website="https://brandwise-events.example",
        lead_temperature="warm",
    )

    scored = service.score_lead(lead)

    assert scored.service_fit == "event content, social clips en bedrijfsvideo"


def test_supplier_business_lead_krijgt_juiste_service_fit() -> None:
    """Eventleveranciers moeten een supplier-specifieke service fit krijgen."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Stagecraft Productions",
        event_type="supplier content opportunity",
        lead_type="business lead",
        niche="eventleveranciers & activaties",
        organization_name="Stagecraft Productions",
        organization_website="https://stagecraft.example",
        lead_temperature="warm",
    )

    scored = service.score_lead(lead)

    assert scored.service_fit == "event content, behind-the-scenes en merkvideo"


def test_scoring_beloont_sterkere_bron_en_contacteerbaarheid() -> None:
    """Venue-first sources en named contacts mogen iets extra score krijgen."""
    service = ScoringService()
    lead = LeadCandidate(
        event_name="Venue Showcase",
        event_type="venue content opportunity",
        lead_type="business lead",
        niche="eventlocaties & venues",
        source_name="google_places_local",
        organization_name="Venue Showcase",
        organization_website="https://venueshowcase.example",
        primary_contact=None,
    )

    scored = service.score_lead(lead)

    assert scored.fit_score >= 20
