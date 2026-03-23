"""Tests for optional Maps-based location enrichment."""

from app.schemas.lead import LeadCandidate
from app.services.location.service import LocationIntelligenceService


def test_location_service_geeft_distance_en_label(monkeypatch) -> None:
    """Location enrichment should calculate a distance bucket when coordinates resolve."""
    service = LocationIntelligenceService()
    monkeypatch.setattr(service, "_base_coordinates", lambda: (52.1561, 5.3878))
    monkeypatch.setattr(service, "_geocode_address", lambda _query: (52.0907, 5.1214))

    lead = LeadCandidate(
        event_name="Utrecht Marketing Summit",
        event_type="congress",
        city="Utrecht",
        country="Nederland",
    )

    enriched = service.enrich_lead(lead)

    assert enriched.distance_km is not None
    assert enriched.proximity_label in {"dichtbij", "regionaal"}
    assert enriched.location_resolution_status == "verrijkt"


def test_location_service_slaat_nette_status_op_zonder_maps() -> None:
    """Without Maps config the service should fail softly and keep the pipeline usable."""
    service = LocationIntelligenceService()
    lead = LeadCandidate(
        event_name="Unknown Location Event",
        event_type="festival",
        city="Utrecht",
        country="Nederland",
    )

    service._base_coordinates = lambda: None  # type: ignore[method-assign]
    enriched = service.enrich_lead(lead)

    assert enriched.distance_km is None
    assert enriched.location_resolution_status == "basislocatie_onbekend"
