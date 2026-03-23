"""Discovery service for candidate event leads."""

from __future__ import annotations

import json
import re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, TimeoutError, as_completed
from datetime import date as dt_date
from typing import Optional

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.paths import DEMO_EVENTS_PATH, DEMO_SOURCES_DIR, DISCOVERY_REPORT_PATH, EXPORTS_DIR
from app.schemas.discovery import DiscoveredEvent, DiscoverySourceReport
from app.schemas.lead import LeadCandidate
from app.services.discovery.deduplication import EventDeduplicationService
from app.services.discovery.normalizer import EventNormalizer
from app.services.discovery.sources.base import BaseEventSource
from app.services.discovery.sources.business_sources import (
    DeOndernemerNewsSignalSource,
    EventplannerAgencyBusinessSource,
    EventplannerSupplierBusinessSource,
    EventplannerVenueBusinessSource,
    FundaMakelaarBusinessSource,
    GooglePlacesBusinessSource,
    HorecaNewsSignalSource,
    IndebuurtGuideBusinessSource,
    IndustryNewsSignalSource,
    LocatiesVenueBusinessSource,
    MarketingTribuneNewsSignalSource,
    MKBServicedeskNewsSignalSource,
    OfficialOrganizerBusinessSource,
    OfficialVenueBusinessSource,
    RetailNewsSignalSource,
    TelefoongidsMarketingBusinessSource,
    TheForkBusinessSource,
    TreatwellBusinessSource,
    VastgoedNewsSignalSource,
)
from app.services.discovery.sources.live_sources import (
    AhoySource,
    BrabanthallenSource,
    EvenementenNLOpenAgendaSource,
    FestivalInfoSource,
    JaarbeursSource,
    RAIAmsterdamSource,
)


class DiscoveryService:
    """Finds and normalizes candidate events."""

    ORGANIZER_OR_VENUE_SOURCES = {
        "jaarbeurs",
        "rai_amsterdam",
        "rotterdam_ahoy",
        "brabanthallen",
        "locaties_venues",
        "eventplanner_venues",
        "eventplanner_agencies",
        "eventplanner_suppliers",
        "google_places_local",
        "official_venues",
        "official_organizers",
    }
    AGGREGATOR_DISCOVERY_SOURCES = {
        "festivalinfo",
        "evenementen_nl",
    }
    CORE_STANDARD_SOURCE_NAMES = {
        "jaarbeurs",
        "rai_amsterdam",
        "rotterdam_ahoy",
        "brabanthallen",
        "official_venues",
        "official_organizers",
    }
    QUALITY_MANAGED_SOURCE_NAMES = {
        "locaties_venues",
        "evenementen_nl",
        "festivalinfo",
    }
    STRONG_COMMERCIAL_VENUE_SIGNALS = {
        "jaarbeurs",
        "rai",
        "ahoy",
        "brabanthallen",
        "de fabriek",
        "defabrique",
        "de rijtuigenloods",
        "werkspoorkathedraal",
        "nbc congrescentrum",
        "midden nederland hallen",
        "expo greater amsterdam",
        "taets",
        "van nelle fabriek",
        "martiniplaza",
        "tivolivredenburg",
        "ziggo dome",
        "afas live",
        "beatrix theater",
    }
    BUSINESS_EXPANSION_KEYWORDS = {
        "bedrijf",
        "bedrijven",
        "local business",
        "lokale bedrijven",
        "vastgoed",
        "makelaar",
        "retail",
        "winkel",
        "beauty",
        "wellness",
        "salon",
        "marketingbureau",
        "communicatiebureau",
        "business lead",
        "business leads",
    }

    COMMERCIAL_EVENT_SIGNALS = (
        "festival",
        "music festival",
        "dance festival",
        "congres",
        "conference",
        "summit",
        "expo",
        "beurs",
        "trade show",
        "vakbeurs",
        "network",
        "netwerk",
        "launch",
        "opening",
        "open dag",
        "awards",
        "gala",
        "showcase",
        "forum",
        "horeca",
        "horeca-event",
        "restaurant event",
        "restaurant",
        "corporate event",
        "zakelijk event",
        "bedrijfsfeest",
        "personeelsevent",
        "klantevent",
        "food festival",
        "investment",
        "corporate",
        "zakelijk",
        "bedrijfs",
        "product launch",
        "merkactivatie",
        "brand activation",
        "social content",
        "aftermovie",
    )
    CULTURAL_EXCLUSION_SIGNALS = (
        "theater",
        "theatre",
        "voorstelling",
        "museum",
        "bibliotheek",
        "library",
        "literatuurmuseum",
        "kinderboekenmuseum",
        "boekenweek",
        "tentoonstelling",
        "expositie",
        "exhibition",
        "opera",
        "ballet",
        "musical",
        "kids",
        "kindervoorstelling",
        "curated by",
        "movie",
        "movies",
        "permanent collection",
        "play and learning exhibition",
    )
    WEAK_LEISURE_SIGNALS = (
        "rondvaart",
        "boat trip",
        "tour",
        "walking tour",
        "walking tours",
        "beach clean",
        "cleanup",
        "cleanup walk",
        "clean-up",
        "free beach clean",
        "vrijwilliger",
        "volunteer",
        "charity",
        "benefiet",
        "farmers market",
        "boerenmarkt",
        "weekmarkt",
        "rommelmarkt",
        "braderie",
        "vrijmarkt",
        "excursie",
        "excursion",
        "museum",
        "theater",
        "theatre",
        "voorstelling",
        "exhibition",
        "tentoonstelling",
        "workshop",
        "masterclass",
        "salsa night",
        "social swing dance",
        "dining",
        "free event",
        "free workshop",
        "kids",
        "kinderen",
        "familie",
        "family",
        "curated by",
        "food and drink",
        "muziek-events",
        "music-events",
        "beach",
        "cleanup the coast",
        "clean the coast",
        "work-out",
        "workout",
        "run",
        "marathon",
        "wedstrijd",
        "sportdag",
        "kunstroute",
        "atelierroute",
        "open atelier",
        "protest",
        "demonstratie",
        "parade",
    )
    URL_EXCLUSION_SIGNALS = (
        "/activiteiten-",
        "food-and-drink",
        "muziek-events",
        "music-events",
        "/tours/",
        "/tour/",
        "rondvaart",
        "walking-tour",
        "/excursions/",
        "/walking-tours/",
        "beach-clean",
    )
    STRONG_COMMERCIAL_SIGNALS = (
        "festival",
        "congres",
        "conference",
        "summit",
        "expo",
        "beurs",
        "trade show",
        "vakbeurs",
        "zakelijk",
        "corporate",
        "bedrijfs",
        "product launch",
        "merkactivatie",
        "brand activation",
        "investment",
        "ticket",
        "tickets",
        "ticketing",
        "registratie",
        "sponsor",
        "sponsors",
        "partner",
        "partners",
        "line-up",
        "lineup",
        "exhibitor",
        "standhouder",
        "bezoekers",
    )
    PREFERRED_BNL_SIGNALS = (
        "festival",
        "horeca",
        "restaurant",
        "culinair",
        "food festival",
        "congres",
        "conference",
        "summit",
        "expo",
        "beurs",
        "trade show",
        "corporate",
        "zakelijk",
        "bedrijfs",
        "network",
        "netwerk",
        "investment",
        "product launch",
        "merkactivatie",
        "brand activation",
    )
    MIDDEN_NEDERLAND_SIGNALS = (
        "utrecht",
        "amersfoort",
        "hilversum",
        "nieuwegein",
        "houten",
        "zeist",
        "woerden",
        "bunnik",
        "leusden",
        "baarn",
    )
    MIN_BNL_OUTREACH_DAYS = 14
    BUSINESS_EVENT_INTENT_SIGNALS = (
        "corporate",
        "zakelijk",
        "business",
        "bedrijfs",
        "horeca",
        "restaurant",
        "food festival",
        "klantevent",
        "personeelsevent",
        "bedrijfsfeest",
        "product launch",
        "merkactivatie",
        "brand activation",
        "opening",
        "network",
        "netwerk",
        "conference",
        "congres",
        "summit",
        "expo",
        "beurs",
        "trade show",
        "vakbeurs",
    )
    BUYING_SIGNAL_TOKENS = (
        "ticket",
        "tickets",
        "ticketing",
        "registratie",
        "sponsor",
        "sponsors",
        "partner",
        "partners",
        "line-up",
        "lineup",
        "exhibitor",
        "standhouder",
        "bezoekers",
        "programma",
        "program",
        "livemuziek",
        "aftermovie",
        "social content",
        "marketing",
        "activation",
    )
    NON_COMMERCIAL_ORGANIZER_SIGNALS = (
        "bibliotheek",
        "library",
        "museum",
        "literatuurmuseum",
        "kinderboekenmuseum",
        "cultuurhuis",
        "kunsthal",
        "theater",
        "theatre",
        "wijkcentrum",
        "bezoekerscentrum",
        "natuurmonumenten",
        "ivn",
    )

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_dir = data_dir or DEMO_SOURCES_DIR
        self.logger = get_logger(self.__class__.__name__)
        self.settings = get_settings()
        self.normalizer = EventNormalizer()
        self.deduplicator = EventDeduplicationService()

    def normalize_candidate(self, lead: LeadCandidate) -> LeadCandidate:
        """Normalize missing fields for downstream agents."""
        return lead

    def discover_events(
        self,
        include_benelux: bool = False,
        discovery_prompt: Optional[str] = None,
    ) -> list[DiscoveredEvent]:
        """Collect, filter and deduplicate events from configured sources."""
        if self.settings.app_mode == "demo":
            return self.discover_demo_events(
                include_benelux=include_benelux,
                discovery_prompt=discovery_prompt,
            )

        return self.discover_live_events(
            include_benelux=include_benelux,
            discovery_prompt=discovery_prompt,
        )

    def discover_live_events(
        self,
        include_benelux: bool = False,
        discovery_prompt: Optional[str] = None,
    ) -> list[DiscoveredEvent]:
        """Collect events from live public sources."""
        sources = self._build_live_sources(discovery_prompt=discovery_prompt)
        discovered: list[DiscoveredEvent] = []
        source_counts: dict[str, int] = {}
        discovery_timeout_seconds = 45
        executor = ThreadPoolExecutor(max_workers=min(8, len(sources) or 1))
        try:
            future_map = {executor.submit(source.fetch_events): source for source in sources}
            completed_futures = set()
            try:
                for future in as_completed(future_map, timeout=discovery_timeout_seconds):
                    completed_futures.add(future)
                    source = future_map[future]
                    try:
                        source_events = future.result()
                    except Exception as exc:  # pragma: no cover - depends on external network sources
                        self.logger.warning(
                            "source_future_failed",
                            extra={"source": source.source_name, "error": str(exc)},
                        )
                        source_events = []
                    source_counts[source.source_name] = len(source_events)
                    discovered.extend(source_events)
            except TimeoutError:
                self.logger.warning(
                    "source_future_timeout",
                    extra={"timeout_seconds": discovery_timeout_seconds, "pending_sources": len(future_map) - len(completed_futures)},
                )
            for future, source in future_map.items():
                if future in completed_futures:
                    continue
                future.cancel()
                source_counts.setdefault(source.source_name, 0)
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
        self.logger.info("source_breakdown", extra={"mode": self.settings.app_mode, "sources": source_counts})
        return self._finalize_events(
            discovered,
            include_benelux=include_benelux,
            discovery_prompt=discovery_prompt,
        )

    def build_live_source_report(self, include_benelux: bool = False) -> list[DiscoverySourceReport]:
        """Bouw een compact rapport van live discovery-bronnen."""
        reports: list[DiscoverySourceReport] = []
        outcome_metrics = self._load_recent_source_outcome_metrics()
        sources = self._build_live_sources()
        raw_results: dict[str, tuple[object, list[DiscoveredEvent]]] = {}
        discovery_timeout_seconds = 45
        executor = ThreadPoolExecutor(max_workers=min(8, len(sources) or 1))
        try:
            future_map = {executor.submit(source.fetch_events): source for source in sources}
            completed_futures = set()
            try:
                for future in as_completed(future_map, timeout=discovery_timeout_seconds):
                    completed_futures.add(future)
                    source = future_map[future]
                    try:
                        raw_results[source.source_name] = (source, future.result())
                    except Exception as exc:  # pragma: no cover - depends on external network sources
                        self.logger.warning(
                            "source_report_future_failed",
                            extra={"source": source.source_name, "error": str(exc)},
                        )
                        source.last_fetch_errors.append({"error": str(exc), "url": ""})
                        raw_results[source.source_name] = (source, [])
            except TimeoutError:
                self.logger.warning(
                    "source_report_timeout",
                    extra={"timeout_seconds": discovery_timeout_seconds, "pending_sources": len(future_map) - len(completed_futures)},
                )
            for future, source in future_map.items():
                if future in completed_futures:
                    continue
                future.cancel()
                source.last_fetch_errors.append({"error": "timeout", "url": ""})
                raw_results.setdefault(source.source_name, (source, []))
        finally:
            executor.shutdown(wait=False, cancel_futures=True)
        for source in sources:
            _, raw_events = raw_results.get(source.source_name, (source, []))
            filtered_events = [
                event
                for event in raw_events
                if self.normalizer.is_within_horizon(event)
                and self.normalizer.is_target_geography(event, include_benelux=include_benelux)
            ]
            valid_events = [event for event in filtered_events if self._is_valid_candidate(event)]
            fetch_error_count = len(getattr(source, "last_fetch_errors", []))
            status = "actief"
            notes = None
            if valid_events:
                status = "actief"
                if fetch_error_count:
                    notes = f"Bron leverde resultaten, maar had ook {fetch_error_count} fetchfout(en)."
            elif raw_events and filtered_events:
                status = "onvolledig"
                notes = "Bron leverde ruwe resultaten, maar te weinig complete events na validatie."
            elif raw_events and not filtered_events:
                status = "buiten_scope"
                notes = "Bron leverde ruwe resultaten, maar niets binnen horizon of geografie."
            elif fetch_error_count:
                status = "fetch_fouten"
                notes = f"Bron leverde geen resultaten; {fetch_error_count} fetchfout(en) geregistreerd."
            else:
                status = "geen_resultaten"
                notes = "Bron levert momenteel geen resultaten."
            reports.append(
                DiscoverySourceReport(
                    source_name=source.source_name,
                    status=status,
                    priority_tier=self._source_priority_tier(source.source_name, outcome_metrics.get(source.source_name, {})),
                    default_enabled=self._should_enable_source_by_default(
                        source.source_name, outcome_metrics.get(source.source_name, {})
                    ),
                    raw_count=len(raw_events),
                    filtered_count=len(filtered_events),
                    valid_count=len(valid_events),
                    fetch_error_count=fetch_error_count,
                    official_site_count=outcome_metrics.get(source.source_name, {}).get("official_site_count", 0),
                    named_contact_count=outcome_metrics.get(source.source_name, {}).get("named_contact_count", 0),
                    usable_mail_count=outcome_metrics.get(source.source_name, {}).get("usable_mail_count", 0),
                    draft_count=outcome_metrics.get(source.source_name, {}).get("draft_count", 0),
                    usable_count=outcome_metrics.get(source.source_name, {}).get("usable_count", 0),
                    sample_event_names=[event.name for event in valid_events[:3]],
                    notes=notes,
                )
            )
        return reports

    def _load_recent_source_outcome_metrics(self) -> dict[str, dict[str, int]]:
        metrics: dict[str, dict[str, int]] = {}
        export_path = self._latest_structured_export_path()
        if export_path is not None and export_path.exists():
            try:
                payload = json.loads(export_path.read_text(encoding="utf-8"))
            except Exception:
                payload = {}

            for lead in payload.get("leads", []):
                source_name = (lead.get("source_name") or "unknown").strip() or "unknown"
                bucket = metrics.setdefault(
                    source_name,
                    {
                        "official_site_count": 0,
                        "named_contact_count": 0,
                        "usable_mail_count": 0,
                        "draft_count": 0,
                        "usable_count": 0,
                        "valid_count": 0,
                        "fetch_error_count": 0,
                    },
                )
                if lead.get("organization_website"):
                    bucket["official_site_count"] += 1
                primary = lead.get("primary_contact") or {}
                fallback = lead.get("fallback_contact") or {}
                chosen_contact = primary or fallback
                email = (chosen_contact.get("email") or "").strip().lower()
                full_name = (chosen_contact.get("full_name") or "").strip()
                if full_name and email and not self._is_generic_mailbox(email):
                    bucket["named_contact_count"] += 1
                if email and (full_name or not self._is_generic_mailbox(email)):
                    bucket["usable_mail_count"] += 1
                draft_email_body = (lead.get("draft_email_body") or lead.get("outreach_draft") or "").strip()
                if draft_email_body:
                    bucket["draft_count"] += 1
                if draft_email_body and email and (full_name or not self._is_generic_mailbox(email)):
                    bucket["usable_count"] += 1

        if DISCOVERY_REPORT_PATH.exists():
            try:
                report_payload = json.loads(DISCOVERY_REPORT_PATH.read_text(encoding="utf-8"))
            except Exception:
                report_payload = []
            for item in report_payload:
                source_name = (item.get("source_name") or "unknown").strip() or "unknown"
                bucket = metrics.setdefault(
                    source_name,
                    {
                        "official_site_count": 0,
                        "named_contact_count": 0,
                        "usable_mail_count": 0,
                        "draft_count": 0,
                        "usable_count": 0,
                        "valid_count": 0,
                        "fetch_error_count": 0,
                    },
                )
                bucket["valid_count"] = max(bucket.get("valid_count", 0), int(item.get("valid_count") or 0))
                bucket["fetch_error_count"] = max(
                    bucket.get("fetch_error_count", 0), int(item.get("fetch_error_count") or 0)
                )
        return metrics

    def _latest_structured_export_path(self) -> Optional[Path]:
        """Find the latest structured lead export for source quality reporting."""
        preferred_name = "weekly_leads_live_structured.json" if self.settings.app_mode == "live" else "weekly_leads_structured.json"
        preferred = EXPORTS_DIR / preferred_name
        if preferred.exists():
            return preferred
        candidates = sorted(EXPORTS_DIR.glob("*_structured.json"), key=lambda item: item.stat().st_mtime, reverse=True)
        return candidates[0] if candidates else None

    def _is_generic_mailbox(self, email: str) -> bool:
        """Detect common shared inboxes for source-quality reporting."""
        prefixes = (
            "info@",
            "contact@",
            "hello@",
            "sales@",
            "office@",
            "admin@",
            "support@",
            "booking@",
            "bookings@",
            "reservations@",
            "reserveringen@",
            "events@",
            "event@",
            "marketing@",
            "media@",
            "press@",
            "partners@",
        )
        return email.startswith(prefixes)

    def get_live_source_report(self, include_benelux: bool = False, prefer_cached: bool = True) -> list[DiscoverySourceReport]:
        """Haal een live bronrapport op, bij voorkeur uit cache voor stabiele UI/API calls."""
        if prefer_cached:
            cached = self.load_cached_source_report()
            if cached:
                return cached
        return self.refresh_live_source_report(include_benelux=include_benelux)

    def refresh_live_source_report(self, include_benelux: bool = False) -> list[DiscoverySourceReport]:
        """Bouw opnieuw een live bronrapport en schrijf het naar cache."""
        reports = self.build_live_source_report(include_benelux=include_benelux)
        self.save_source_report(reports)
        return reports

    def save_source_report(self, reports: list[DiscoverySourceReport]) -> Path:
        """Sla het laatste live bronrapport op voor dashboard en operations."""
        DISCOVERY_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        DISCOVERY_REPORT_PATH.write_text(
            json.dumps([report.model_dump(mode="json") for report in reports], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return DISCOVERY_REPORT_PATH

    def load_cached_source_report(self) -> list[DiscoverySourceReport]:
        """Laad een eerder opgeslagen live bronrapport."""
        if not DISCOVERY_REPORT_PATH.exists():
            return []
        payload = json.loads(DISCOVERY_REPORT_PATH.read_text(encoding="utf-8"))
        return [DiscoverySourceReport.model_validate(item) for item in payload]

    def discover_demo_events(
        self,
        include_benelux: bool = False,
        discovery_prompt: Optional[str] = None,
    ) -> list[DiscoveredEvent]:
        """Load demo-mode events from JSON and apply the same filtering rules."""
        payload = json.loads(DEMO_EVENTS_PATH.read_text(encoding="utf-8"))
        events = [DiscoveredEvent.model_validate(item) for item in payload]
        return self._finalize_events(
            events,
            include_benelux=include_benelux,
            discovery_prompt=discovery_prompt,
        )

    def discover_from_demo_source(self, include_benelux: bool = False) -> list[LeadCandidate]:
        """Discover normalized and deduplicated lead candidates."""
        return [self.normalizer.normalize(event) for event in self.discover_demo_events(include_benelux=include_benelux)]

    def seed_candidates(self) -> list[LeadCandidate]:
        """Return sample leads that demonstrate the platform flow."""
        demo_leads = self.discover_from_demo_source()
        if demo_leads:
            return demo_leads

        fallback = DiscoveredEvent(
            name="Future of Retail Summit 2026",
            event_type="congress",
            organizer="Retail Leaders Network",
            location="Amsterdam, Netherlands",
            source_url="https://example.com/future-retail-summit",
            description="A business event for retail leaders, partners and sponsors.",
            country="Netherlands",
            city="Amsterdam",
        )
        return [self.normalizer.normalize(fallback)]

    def _finalize_events(
        self,
        events: list[DiscoveredEvent],
        include_benelux: bool,
        discovery_prompt: Optional[str] = None,
    ) -> list[DiscoveredEvent]:
        """Filter, deduplicate and log discovery results."""
        filtered = [
            event
            for event in events
            if self.normalizer.is_within_horizon(event)
            and self.normalizer.is_target_geography(event, include_benelux=include_benelux)
        ]
        deduplicated = self.deduplicator.deduplicate(filtered)
        valid_events = [event for event in deduplicated if self._is_valid_candidate(event)]
        prompt_directives = self._parse_discovery_prompt(discovery_prompt)
        valid_events = self._apply_prompt_directives(valid_events, prompt_directives)
        valid_events = sorted(
            valid_events,
            key=lambda event: (
                -self._commercial_priority_score(event),
                event.date is None,
                event.date or dt_date.max,
                (event.name or "").lower(),
            ),
        )
        per_source_valid: dict[str, int] = {}
        for event in valid_events:
            source_name = event.source_name or "unknown"
            per_source_valid[source_name] = per_source_valid.get(source_name, 0) + 1
        self.logger.info(
            "events_found",
            extra={"count": len(events), "mode": self.settings.app_mode},
        )
        self.logger.info(
            "events_deduplicated",
            extra={"before": len(filtered), "after": len(deduplicated), "mode": self.settings.app_mode},
        )
        self.logger.info(
            "events_valid",
            extra={"count": len(valid_events), "mode": self.settings.app_mode, "per_source": per_source_valid},
        )
        return valid_events

    def _parse_discovery_prompt(self, discovery_prompt: Optional[str]) -> dict[str, object]:
        """Vertaal een vrije zoekprompt naar simpele discovery-richtlijnen."""
        prompt = (discovery_prompt or "").strip().lower()
        if not prompt:
            return {}

        week_match = re.search(r"\bweek\s+(\d{1,2})\b", prompt)
        target_week = int(week_match.group(1)) if week_match else None

        keyword_groups = {
            "festival": ("festival", "festivals", "paaspop", "party", "dance", "muziek"),
            "congres": ("congres", "conference", "summit", "forum", "expo", "beurs", "trade show"),
            "zakelijk": ("b2b", "zakelijk", "corporate", "bedrijfs", "network", "netwerk", "investment"),
            "horeca": ("horeca", "restaurant", "bar", "cafe", "food", "culinair"),
            "retail": ("retail", "winkel", "shopping", "store"),
            "vastgoed": ("vastgoed", "makelaar", "projectontwikkeling", "nieuwbouw"),
        }
        requested_keywords = {
            label
            for label, options in keyword_groups.items()
            if any(option in prompt for option in options)
        }

        return {
            "target_week": target_week,
            "requested_keywords": requested_keywords,
            "bnl_relevant": any(token in prompt for token in ("b&l", "bnl", "relevant", "van belang")),
        }

    def _apply_prompt_directives(
        self,
        events: list[DiscoveredEvent],
        directives: dict[str, object],
    ) -> list[DiscoveredEvent]:
        """Filter en prioriteer events op basis van de opgegeven zoekprompt."""
        if not directives:
            return events

        filtered = list(events)
        target_week = directives.get("target_week")
        requested_keywords = directives.get("requested_keywords") or set()
        bnl_relevant = bool(directives.get("bnl_relevant"))

        if isinstance(target_week, int):
            week_filtered = [event for event in filtered if event.date and event.date.isocalendar().week == target_week]
            if week_filtered:
                filtered = week_filtered

        if requested_keywords:
            keyword_filtered = [event for event in filtered if self._matches_requested_keywords(event, requested_keywords)]
            if keyword_filtered:
                filtered = keyword_filtered

        if bnl_relevant:
            relevant_filtered = [event for event in filtered if self._is_bnl_relevant_event(event)]
            if relevant_filtered:
                filtered = relevant_filtered

        return sorted(
            filtered,
            key=lambda event: (
                -self._prompt_relevance_score(event, requested_keywords=requested_keywords, bnl_relevant=bnl_relevant),
                event.date is None,
                event.date or dt_date.max,
                (event.name or "").lower(),
            ),
        )

    def _matches_requested_keywords(self, event: DiscoveredEvent, requested_keywords: set[str]) -> bool:
        """Controleer of een event inhoudelijk aansluit op de zoekprompt."""
        haystack = " ".join(
            part
            for part in [
                event.name,
                event.description,
                event.event_type,
                event.organizer,
                event.niche,
                event.location,
                event.source_name,
            ]
            if part
        ).lower()
        keyword_map = {
            "festival": ("festival", "party", "dance", "muziek", "food festival"),
            "congres": ("congres", "conference", "summit", "forum", "expo", "beurs", "trade show"),
            "zakelijk": ("b2b", "zakelijk", "corporate", "bedrijfs", "network", "netwerk", "investment"),
            "horeca": ("horeca", "restaurant", "bar", "cafe", "culinair", "food"),
            "retail": ("retail", "shopping", "winkel", "store"),
            "vastgoed": ("vastgoed", "makelaar", "nieuwbouw", "projectontwikkeling"),
        }
        return any(any(option in haystack for option in keyword_map[label]) for label in requested_keywords if label in keyword_map)

    def _is_bnl_relevant_event(self, event: DiscoveredEvent) -> bool:
        """Controleer of een event logisch aansluit op B&L-producties."""
        haystack = " ".join(
            part
            for part in [
                event.name,
                event.description,
                event.event_type,
                event.organizer,
                event.niche,
                event.location,
            ]
            if part
        ).lower()
        has_positive = any(signal in haystack for signal in self.PREFERRED_BNL_SIGNALS) or any(
            signal in haystack for signal in self.STRONG_COMMERCIAL_SIGNALS
        )
        has_negative = any(signal in haystack for signal in self.WEAK_LEISURE_SIGNALS) or any(
            signal in haystack for signal in self.CULTURAL_EXCLUSION_SIGNALS
        )
        return has_positive and not has_negative

    def _commercial_priority_score(self, event: DiscoveredEvent) -> int:
        """Geef sterke B&L-kansen een hogere standaardpositie."""
        haystack = " ".join(
            part
            for part in [
                event.name,
                event.description,
                event.event_type,
                event.organizer,
                event.location,
                event.city,
                event.niche,
            ]
            if part
        ).lower()
        score = 0
        if any(signal in haystack for signal in self.PREFERRED_BNL_SIGNALS):
            score += 6
        if any(signal in haystack for signal in ("festival", "food festival", "congres", "conference", "summit", "beurs", "trade show")):
            score += 4
        if any(signal in haystack for signal in self.MIDDEN_NEDERLAND_SIGNALS):
            score += 2
        if event.organizer_website:
            score += 2
        if event.description:
            score += 1
        if event.source_name in self.ORGANIZER_OR_VENUE_SOURCES:
            score += 4
        elif event.source_name in self.AGGREGATOR_DISCOVERY_SOURCES:
            score += 1
        score += self._source_quality_bonus(event.source_name)
        if event.date:
            days_until_event = (event.date - dt_date.today()).days
            if 21 <= days_until_event <= 84:
                score += 4
            elif 14 <= days_until_event < 21:
                score += 2
            elif days_until_event < self.MIN_BNL_OUTREACH_DAYS:
                score -= 4
        return score

    def _prompt_relevance_score(
        self,
        event: DiscoveredEvent,
        requested_keywords: set[str],
        bnl_relevant: bool,
    ) -> int:
        """Sorteer events met de beste promptmatch hoger."""
        score = 0
        if requested_keywords and self._matches_requested_keywords(event, requested_keywords):
            score += 5
        if bnl_relevant and self._is_bnl_relevant_event(event):
            score += 5
        if event.organizer_website:
            score += 1
        if event.description:
            score += 1
        if event.source_name in self.ORGANIZER_OR_VENUE_SOURCES:
            score += 2
        elif event.source_name in self.AGGREGATOR_DISCOVERY_SOURCES:
            score += 1
        score += min(self._source_quality_bonus(event.source_name), 3)
        return score

    def _source_quality_bonus(self, source_name: Optional[str]) -> int:
        """Reward sources that recently produced official sites, named contacts and usable drafts."""
        if not source_name:
            return 0
        metrics = self._load_recent_source_outcome_metrics().get(source_name, {})
        if not metrics:
            return 0
        bonus = 0
        if metrics.get("official_site_count", 0) >= 3:
            bonus += 1
        if metrics.get("named_contact_count", 0) >= 2:
            bonus += 2
        if metrics.get("usable_mail_count", 0) >= 2:
            bonus += 2
        if metrics.get("usable_count", 0) >= 2:
            bonus += 2
        if metrics.get("draft_count", 0) >= 3:
            bonus += 1
        valid_count = metrics.get("valid_count", 0)
        if (
            valid_count >= 10
            and metrics.get("official_site_count", 0) == 0
            and metrics.get("usable_mail_count", 0) == 0
        ):
            bonus -= 3
        if metrics.get("fetch_error_count", 0) >= 2 and valid_count == 0:
            bonus -= 2
        if (
            metrics.get("fetch_error_count", 0) >= 1
            and metrics.get("official_site_count", 0) == 0
            and metrics.get("usable_mail_count", 0) == 0
        ):
            bonus -= 2
        return bonus

    def _source_priority_score(self, source_name: str, metrics: Optional[dict[str, int]] = None) -> int:
        """Score sources on real live opbrengst and operational stability."""
        metrics = metrics or self._load_recent_source_outcome_metrics().get(source_name, {})
        base = 0
        if source_name in self.CORE_STANDARD_SOURCE_NAMES:
            base += 6
        elif source_name in self.QUALITY_MANAGED_SOURCE_NAMES:
            base += 3
        elif source_name in self.ORGANIZER_OR_VENUE_SOURCES:
            base += 2

        base += min(metrics.get("official_site_count", 0), 5) * 3
        base += min(metrics.get("named_contact_count", 0), 5) * 4
        base += min(metrics.get("usable_mail_count", 0), 5) * 4
        base += min(metrics.get("draft_count", 0), 5) * 2
        base += min(metrics.get("valid_count", 0), 10)

        if metrics.get("fetch_error_count", 0):
            base -= metrics.get("fetch_error_count", 0) * 4
        if metrics.get("valid_count", 0) >= 8 and metrics.get("official_site_count", 0) == 0:
            base -= 5
        if metrics.get("usable_mail_count", 0) == 0 and metrics.get("named_contact_count", 0) == 0:
            base -= 3
        return base

    def _source_priority_tier(self, source_name: str, metrics: Optional[dict[str, int]] = None) -> str:
        """Map source quality to a compact business tier."""
        score = self._source_priority_score(source_name, metrics)
        if score >= 18:
            return "kernbron"
        if score >= 8:
            return "standaard"
        if score >= 1:
            return "optioneel"
        return "zwak"

    def _should_enable_source_by_default(self, source_name: str, metrics: Optional[dict[str, int]] = None) -> bool:
        """Keep only the strongest sources in the default discovery flow."""
        if source_name in self.CORE_STANDARD_SOURCE_NAMES:
            return True
        metrics = metrics or self._load_recent_source_outcome_metrics().get(source_name, {})
        if not metrics:
            return source_name in self.QUALITY_MANAGED_SOURCE_NAMES
        if source_name not in self.QUALITY_MANAGED_SOURCE_NAMES:
            return self._source_priority_score(source_name, metrics) >= 1
        return self._source_priority_score(source_name, metrics) >= 8

    def _build_live_sources(self, discovery_prompt: Optional[str] = None) -> list[BaseEventSource]:
        """Maak de lijst met live bronnen op één plek aan.

        We kiezen hier bewust voor de stabielste event- en venuebronnen als
        standaardset. Een brede maar instabiele bronmix levert in de praktijk te
        weinig op als scans blijven hangen of met veel fetch failures eindigen.
        """
        source_pool = [
            JaarbeursSource(),
            RAIAmsterdamSource(),
            AhoySource(),
            BrabanthallenSource(),
            LocatiesVenueBusinessSource(),
            OfficialVenueBusinessSource(),
            OfficialOrganizerBusinessSource(),
            EvenementenNLOpenAgendaSource(),
            FestivalInfoSource(),
        ]
        recent_metrics = self._load_recent_source_outcome_metrics()
        broaden_scan = self._should_include_optional_event_sources(discovery_prompt)
        sources = [
            source
            for source in source_pool
            if self._should_enable_source_by_default(source.source_name, recent_metrics.get(source.source_name, {}))
            or broaden_scan
        ]
        sources.sort(
            key=lambda source: self._source_priority_score(
                source.source_name,
                recent_metrics.get(source.source_name, {}),
            ),
            reverse=True,
        )
        if self._should_include_business_expansion_sources(discovery_prompt):
            sources.extend(
                [
                    IndebuurtGuideBusinessSource(),
                    FundaMakelaarBusinessSource(),
                    TreatwellBusinessSource(),
                    TelefoongidsMarketingBusinessSource(),
                ]
            )
        if self.settings.google_maps_enabled and self.settings.google_maps_api_key:
            sources.append(GooglePlacesBusinessSource())
        return sources

    def _should_include_business_expansion_sources(self, discovery_prompt: Optional[str]) -> bool:
        """Gebruik bredere business directories alleen als de zoekopdracht daar expliciet om vraagt."""
        if not discovery_prompt:
            return False
        lowered = discovery_prompt.lower()
        return any(keyword in lowered for keyword in self.BUSINESS_EXPANSION_KEYWORDS)

    def _should_include_optional_event_sources(self, discovery_prompt: Optional[str]) -> bool:
        """Gebruik optionele agenda-bronnen alleen bij expliciet brede scanopdrachten."""
        if not discovery_prompt:
            return False
        lowered = discovery_prompt.lower()
        return any(
            token in lowered
            for token in (
                "breed",
                "volledig",
                "landelijk",
                "heel nederland",
                "zoveel mogelijk",
                "alle festivals",
                "alle evenementen",
                "volledige scan",
            )
        )

    def _is_valid_candidate(self, event: DiscoveredEvent) -> bool:
        """Validate either an event lead or a business/content lead."""
        if event.lead_type == "business lead":
            return bool(event.name and event.location and (event.organizer_website or event.source_url))
        has_standard_event_shape = bool(event.name and event.date and (event.location or event.city or event.country))
        has_live_partial_shape = bool(
            event.name
            and event.source_url
            and (event.location or event.city or event.country or event.organizer or event.organizer_website)
        )
        return (has_standard_event_shape or has_live_partial_shape) and self._is_commercially_relevant_candidate(event)

    def _is_commercially_relevant_candidate(self, event: DiscoveredEvent) -> bool:
        """Keep the discovery focused on commercially plausible B&L opportunities."""
        if event.lead_type == "business lead":
            return True
        haystack = " ".join(
            part
            for part in [
                event.name or "",
                event.event_type or "",
                event.organizer or "",
                event.description or "",
                event.location or "",
                event.source_url or "",
                event.organizer_website or "",
            ]
        ).lower()
        has_positive_signal = any(token in haystack for token in self.COMMERCIAL_EVENT_SIGNALS)
        has_cultural_signal = any(token in haystack for token in self.CULTURAL_EXCLUSION_SIGNALS)
        has_weak_leisure_signal = any(token in haystack for token in self.WEAK_LEISURE_SIGNALS)
        has_url_exclusion_signal = any(token in haystack for token in self.URL_EXCLUSION_SIGNALS)
        has_strong_commercial_signal = any(token in haystack for token in self.STRONG_COMMERCIAL_SIGNALS)
        has_preferred_bnl_signal = any(token in haystack for token in self.PREFERRED_BNL_SIGNALS)
        has_business_event_intent = any(token in haystack for token in self.BUSINESS_EVENT_INTENT_SIGNALS)
        has_buying_signal = any(token in haystack for token in self.BUYING_SIGNAL_TOKENS)
        has_non_commercial_organizer_signal = any(
            token in haystack for token in self.NON_COMMERCIAL_ORGANIZER_SIGNALS
        )
        is_official_or_venue_source = event.source_name in self.ORGANIZER_OR_VENUE_SOURCES
        is_aggregator_source = event.source_name in self.AGGREGATOR_DISCOVERY_SOURCES
        has_strong_commercial_venue_signal = any(token in haystack for token in self.STRONG_COMMERCIAL_VENUE_SIGNALS)
        if event.date:
            days_until_event = (event.date - dt_date.today()).days
            if days_until_event < self.MIN_BNL_OUTREACH_DAYS:
                return False
        if has_non_commercial_organizer_signal and not has_strong_commercial_signal:
            return False
        if has_cultural_signal and not has_positive_signal:
            return False
        if (has_weak_leisure_signal or has_url_exclusion_signal) and not has_strong_commercial_signal:
            return False
        if has_business_event_intent and not (
            has_strong_commercial_signal
            or has_buying_signal
            or is_official_or_venue_source
            or bool(event.organizer_website)
        ):
            return False
        if is_aggregator_source and not (
            bool(event.organizer_website)
            or has_strong_commercial_signal
            or has_buying_signal
            or has_strong_commercial_venue_signal
        ):
            return False
        if event.source_name == "festivalinfo" and not (
            bool(event.organizer_website)
            or has_buying_signal
            or has_strong_commercial_venue_signal
        ):
            return False
        if not has_positive_signal and not has_preferred_bnl_signal:
            return False
        return True
