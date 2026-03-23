"""Normalize raw discovered events into consistent internal leads."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

from app.schemas.discovery import DiscoveredEvent
from app.schemas.lead import LeadCandidate
from app.core.config import get_settings


class EventNormalizer:
    """Normalizes event payloads for the pipeline."""

    PRIMARY_COUNTRIES = {"netherlands", "nederland", "nl"}
    OPTIONAL_COUNTRIES = {"belgium", "belgie", "belgië", "luxembourg", "luxemburg"}
    PRIMARY_CITIES = {
        "amsterdam",
        "utrecht",
        "rotterdam",
        "den haag",
        "the hague",
        "eindhoven",
        "groningen",
        "breda",
        "tilburg",
        "arnhem",
        "haarlem",
        "maastricht",
        "nijmegen",
        "zwolle",
        "leeuwarden",
        "den bosch",
        "'s-hertogenbosch",
        "almere",
        "amersfoort",
        "apeldoorn",
        "enschede",
        "delft",
        "leiden",
        "dordrecht",
        "venlo",
        "helmond",
        "schijndel",
        "zaandam",
        "alkmaar",
        "middelburg",
        "vlissingen",
        "hoorn",
        "deventer",
        "roermond",
        "oss",
        "wassenaar",
        "scheveningen",
    }
    OPTIONAL_CITIES = {
        "antwerpen",
        "brussel",
        "brussels",
        "gent",
        "ghent",
        "mechelen",
        "leuven",
        "brugge",
        "kortrijk",
        "hasselt",
        "luik",
        "liège",
        "luxemburg",
        "luxembourg",
    }
    EVENT_NICHE_MAP = {
        "festival": "festival & entertainment",
        "concert": "festival & entertainment",
        "congress": "zakelijke events",
        "summit": "zakelijke events",
        "trade show": "beurzen & exposities",
        "beurs": "beurzen & exposities",
        "corporate event": "corporate events",
        "product launch": "productlanceringen",
        "business event": "zakelijke events",
        "business content opportunity": "bedrijven met contentbehoefte",
        "beauty content opportunity": "beauty & wellness",
        "horeca content opportunity": "horeca & hospitality",
        "vastgoed content opportunity": "vastgoed & projectontwikkeling",
        "venue content opportunity": "eventlocaties & venues",
        "local business content opportunity": "lokale bedrijven & zichtbaarheid",
        "agency content opportunity": "event agencies & corporate events",
        "supplier content opportunity": "eventleveranciers & activaties",
    }

    def normalize(self, event: DiscoveredEvent) -> LeadCandidate:
        """Map a discovered event to a lead candidate."""
        location_parts = [part.strip() for part in (event.location or "").split(",") if part.strip()]
        city = event.city or (location_parts[0] if location_parts else None)
        country = event.country or (location_parts[-1] if len(location_parts) > 1 else None)
        event_type = event.event_type.strip().lower()
        return LeadCandidate(
            event_name=event.name.strip(),
            event_type=event_type,
            lead_type=event.lead_type,
            niche=event.niche or self.EVENT_NICHE_MAP.get(event_type, "events & merkactivaties"),
            discovery_reason=self._build_discovery_reason(event),
            organization_name=event.organizer or event.name.strip(),
            organization_website=event.organizer_website,
            city=city,
            country=country,
            event_date=event.date,
            source_url=event.source_url,
            source_name=event.source_name,
            detail_source_path=event.detail_source_path,
            summary=event.description,
            estimated_attendance=event.attendance,
        )

    def is_within_horizon(self, event: DiscoveredEvent, min_days: int = 0, lookahead_days: Optional[int] = None) -> bool:
        """Return whether an event falls within the configured discovery horizon."""
        if event.lead_type == "business lead":
            return True
        if event.date is None:
            return bool(event.source_url and (event.location or event.city or event.organizer or event.organizer_website))
        today = date.today()
        settings = get_settings()
        effective_lookahead = lookahead_days if lookahead_days is not None else settings.discovery_lookahead_days
        min_date = today + timedelta(days=min_days)
        max_date = today + timedelta(days=effective_lookahead)
        return min_date <= event.date <= max_date

    def is_target_geography(self, event: DiscoveredEvent, include_benelux: bool = True) -> bool:
        """Return whether the event fits the geographic focus."""
        country = (event.country or self._country_from_location(event.location) or "").strip().lower()
        if country in self.PRIMARY_COUNTRIES:
            return True
        if include_benelux and country in self.OPTIONAL_COUNTRIES:
            return True

        city = (event.city or self._city_from_location(event.location) or "").strip().lower()
        if city in self.PRIMARY_CITIES:
            return True
        return include_benelux and city in self.OPTIONAL_CITIES

    def _country_from_location(self, location: Optional[str]) -> Optional[str]:
        """Infer country from a location string."""
        if not location or "," not in location:
            return None
        return location.split(",")[-1].strip()

    def _city_from_location(self, location: Optional[str]) -> Optional[str]:
        """Infer city from a location string."""
        if not location:
            return None
        return location.split(",")[0].strip()

    def _build_discovery_reason(self, event: DiscoveredEvent) -> str:
        """Create a Dutch discovery reason for events and business leads."""
        if event.lead_type == "business lead":
            return (
                f"Bedrijf gevonden via {event.source_name or 'een publieke bron'} "
                "met zichtbare content- of brandingkansen voor B&L Productions."
            )
        return (
            f"Event gevonden via {event.source_name or 'een publieke bron'} "
            f"binnen de zoekhorizon voor B&L Productions."
        )
