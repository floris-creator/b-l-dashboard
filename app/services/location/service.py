"""Location intelligence using optional Google Maps geocoding."""

from __future__ import annotations

from math import atan2, cos, radians, sin, sqrt
from typing import Optional

import requests

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.lead import LeadCandidate


class LocationIntelligenceService:
    """Enrich leads with approximate distance and proximity labels."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.logger = get_logger(self.__class__.__name__)
        self._geocode_cache: dict[str, tuple[float, float] | None] = {}

    def enrich_lead(self, lead: LeadCandidate) -> LeadCandidate:
        """Add coordinates and distance labels when location intelligence is enabled."""
        base_coordinates = self._base_coordinates()
        if base_coordinates is None:
            lead.location_resolution_status = lead.location_resolution_status or "basislocatie_onbekend"
            return lead

        query = self._lead_location_query(lead)
        if not query:
            lead.location_resolution_status = "lead_locatie_onvolledig"
            return lead

        coordinates = self._geocode_address(query)
        if coordinates is None:
            lead.location_resolution_status = "locatie_niet_gevonden"
            return lead

        lead.location_latitude, lead.location_longitude = coordinates
        distance_km = self._distance_km(base_coordinates, coordinates)
        lead.distance_km = round(distance_km, 1)
        lead.proximity_label = self._proximity_label(distance_km)
        lead.location_resolution_status = "verrijkt"
        return lead

    def _lead_location_query(self, lead: LeadCandidate) -> Optional[str]:
        """Build a useful geocoding query from the lead location fields."""
        parts = [lead.city, lead.country]
        if lead.city and lead.country:
            return ", ".join(part for part in parts if part)
        if lead.city:
            return f"{lead.city}, Nederland"
        if lead.country and lead.country.lower() != "nederland":
            return lead.country
        if lead.organization_name and lead.city:
            return f"{lead.organization_name}, {lead.city}, Nederland"
        return None

    def _base_coordinates(self) -> Optional[tuple[float, float]]:
        """Resolve the configured B&L home base location."""
        if self.settings.bl_base_latitude is not None and self.settings.bl_base_longitude is not None:
            return (self.settings.bl_base_latitude, self.settings.bl_base_longitude)
        return self._geocode_address(self.settings.bl_base_location)

    def _geocode_address(self, query: str) -> Optional[tuple[float, float]]:
        """Geocode a query using Google Maps when enabled and configured."""
        normalized = query.strip()
        if not normalized:
            return None
        if normalized in self._geocode_cache:
            return self._geocode_cache[normalized]

        if not (self.settings.google_maps_enabled and self.settings.google_maps_api_key):
            self._geocode_cache[normalized] = None
            return None

        try:
            response = requests.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"address": normalized, "key": self.settings.google_maps_api_key},
                timeout=10,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # pragma: no cover - depends on external API/network
            self.logger.warning("maps_geocode_failed", extra={"query": normalized, "error": str(exc)})
            self._geocode_cache[normalized] = None
            return None

        if payload.get("status") != "OK" or not payload.get("results"):
            self.logger.info("maps_geocode_no_result", extra={"query": normalized, "status": payload.get("status")})
            self._geocode_cache[normalized] = None
            return None

        location = payload["results"][0]["geometry"]["location"]
        coordinates = (float(location["lat"]), float(location["lng"]))
        self._geocode_cache[normalized] = coordinates
        return coordinates

    def _distance_km(self, origin: tuple[float, float], destination: tuple[float, float]) -> float:
        """Compute haversine distance in kilometers."""
        lat1, lon1 = origin
        lat2, lon2 = destination
        radius_km = 6371.0
        d_lat = radians(lat2 - lat1)
        d_lon = radians(lon2 - lon1)
        a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
        c = 2 * atan2(sqrt(a), sqrt(1 - a))
        return radius_km * c

    def _proximity_label(self, distance_km: float) -> str:
        """Map distance to a simple Dutch proximity bucket."""
        if distance_km <= 30:
            return "dichtbij"
        if distance_km <= 90:
            return "regionaal"
        if distance_km <= 180:
            return "landelijk"
        return "verder weg"
