"""Research services for event and organization enrichment."""

from __future__ import annotations

from datetime import date, timedelta
from math import ceil
from typing import Optional

from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.schemas.lead import LeadCandidate
from app.services.llm import LLMGateway, LLMMessage
from app.services.location.service import LocationIntelligenceService


class ResearchService:
    """Provides timing research and contextual enrichment for discovered leads."""

    VIDEO_TYPE_TIMING_WEEKS: dict[str, tuple[int, int]] = {
        "social media video": (3, 6),
        "event aftermovie": (2, 6),
        "product launch video": (6, 12),
        "brand film": (8, 16),
        "testimonial": (4, 8),
        "trainingsvideo": (4, 8),
        "explainer animatie": (10, 16),
    }

    EVENT_VIDEO_TYPE_MAP: dict[str, str] = {
        "festival": "event aftermovie",
        "congress": "event aftermovie",
        "business event": "social media video",
        "product launch": "product launch video",
        "corporate event": "brand film",
        "trade show": "social media video",
        "beurs": "social media video",
    }
    EVENT_SERVICE_FIT_MAP: dict[str, str] = {
        "festival": "event aftermovie en social content",
        "congress": "eventregistratie en recapvideo",
        "business event": "social content en eventfotografie",
        "product launch": "product launch video en fotografie",
        "corporate event": "corporate event video en fotografie",
        "trade show": "beurscontent, interviews en fotografie",
        "beurs": "beurscontent, interviews en fotografie",
        "beauty content opportunity": "branding fotografie en social content",
        "horeca content opportunity": "horeca content en sfeerfotografie",
        "business content opportunity": "branding content en bedrijfsfotografie",
    }

    def __init__(self, llm_gateway: LLMGateway | None = None) -> None:
        self.llm_gateway = llm_gateway or LLMGateway()
        self.location_service = LocationIntelligenceService()

    def calculate_days_until_event(
        self,
        event_date: Optional[date],
        reference_date: Optional[date] = None,
    ) -> Optional[int]:
        """Return the number of days until an event date."""
        if event_date is None:
            return None
        current_date = reference_date or date.today()
        return (event_date - current_date).days

    def calculate_weeks_until_event(
        self,
        event_date: Optional[date],
        reference_date: Optional[date] = None,
    ) -> Optional[int]:
        """Return the number of weeks until an event date."""
        days_until_event = self.calculate_days_until_event(event_date, reference_date)
        if days_until_event is None:
            return None
        return ceil(days_until_event / 7)

    def calculate_recommended_outreach_date(
        self,
        event_date: Optional[date],
        video_type: Optional[str] = None,
    ) -> Optional[date]:
        """Return the recommended outreach date based on research defaults."""
        if event_date is None:
            return None

        settings = get_settings()
        lead_weeks = settings.outreach_lead_weeks
        if video_type:
            lead_weeks = self.VIDEO_TYPE_TIMING_WEEKS.get(video_type.lower(), (lead_weeks, lead_weeks))[0]
        return event_date - timedelta(weeks=lead_weeks)

    def is_in_outreach_window(self, event_date: Optional[date], reference_date: Optional[date] = None) -> bool:
        """Return whether the event is inside the standard outreach window."""
        weeks_until_event = self.calculate_weeks_until_event(event_date, reference_date)
        if weeks_until_event is None:
            return False

        settings = get_settings()
        return settings.outreach_window_min <= weeks_until_event <= settings.outreach_window_max

    def determine_lead_temperature(self, event_date: Optional[date], reference_date: Optional[date] = None) -> str:
        """Return lead temperature based on proximity to event date."""
        weeks_until_event = self.calculate_weeks_until_event(event_date, reference_date)
        if weeks_until_event is None:
            return "cold"
        if settings := get_settings():
            if settings.outreach_window_min <= weeks_until_event <= settings.outreach_window_max:
                return "hot"
        if 8 < weeks_until_event <= 12:
            return "warm"
        return "cold"

    def enrich_event_context(self, lead: LeadCandidate) -> LeadCandidate:
        """Add timing research, summary reasoning and contextual notes."""
        if lead.summary:
            BeautifulSoup(lead.summary, "html.parser")

        lead.target_video_type = lead.target_video_type or self._determine_video_type(lead.event_type)
        lead.service_fit_hypothesis = lead.service_fit_hypothesis or self._determine_service_fit(lead)
        lead.service_fit = lead.service_fit or lead.service_fit_hypothesis
        lead.days_until_event = self.calculate_days_until_event(lead.event_date)
        lead.weeks_until_event = self.calculate_weeks_until_event(lead.event_date)
        lead.recommended_outreach_date = self.calculate_recommended_outreach_date(
            lead.event_date,
            lead.target_video_type,
        )
        lead.is_in_outreach_window = self.is_in_outreach_window(lead.event_date)
        lead.lead_temperature = self.determine_lead_temperature(lead.event_date)
        lead = self.location_service.enrich_lead(lead)
        lead.content_signals = self._extract_content_signals(lead)
        lead.visual_quality_assessment = self._assess_visual_quality(lead)
        lead.opportunity_summary = self._build_opportunity_summary(lead)
        lead.research_summary = self._build_research_summary(lead)
        lead.reasoning_summary = self._build_reasoning_summary(lead)
        lead.research_summary = self._enhance_research_summary(lead, lead.research_summary)
        lead.opportunity_summary = self._enhance_opportunity_summary(lead, lead.opportunity_summary)

        if not lead.qualification_notes:
            lead.qualification_notes = (
                "Waarschijnlijk goede fit voor snelle eventcontent wanneer zichtbaarheid, sponsorwaarde of recap-assets belangrijk zijn."
            )
        return lead

    def _determine_video_type(self, event_type: str) -> str:
        """Map event types to the most likely video production need."""
        return self.EVENT_VIDEO_TYPE_MAP.get(event_type.lower(), "event aftermovie")

    def _determine_service_fit(self, lead: LeadCandidate) -> str:
        """Map the lead to the most relevant B&L service proposition."""
        if lead.lead_type == "business lead":
            niche = (lead.niche or "").lower()
            if "beauty" in niche or "wellness" in niche:
                return "branding fotografie en social content"
            if "horeca" in niche or "hospitality" in niche:
                return "horeca content en sfeerfotografie"
            return "branding content en bedrijfsfotografie"
        return self.EVENT_SERVICE_FIT_MAP.get(lead.event_type.lower(), "eventcontent en fotografie")

    def _extract_content_signals(self, lead: LeadCandidate) -> list[str]:
        """Extract content and visibility signals from the lead summary."""
        text = (lead.summary or "").lower()
        signals: list[str] = []
        keyword_map = {
            "sponsor": "sponsorzichtbaarheid",
            "partner": "partneractivatie",
            "network": "netwerkmomenten",
            "media": "publieke zichtbaarheid",
            "social": "social content kans",
            "launch": "campagnemoment",
            "demo": "demo- of productmoment",
            "photo": "fotografiepotentieel",
            "video": "videopotentieel",
        }
        for keyword, signal in keyword_map.items():
            if keyword in text and signal not in signals:
                signals.append(signal)
        return signals

    def _assess_visual_quality(self, lead: LeadCandidate) -> str:
        """Estimate current visual maturity from public signals."""
        signal_count = len(lead.content_signals)
        if "videopotentieel" in lead.content_signals or "fotografiepotentieel" in lead.content_signals:
            return "gemiddeld: er zijn al zichtbare contentsignalen, maar verdere professionalisering lijkt kansrijk"
        if signal_count >= 3:
            return "goed: er is al zichtbare marketingactiviteit met ruimte voor sterkere contentexecutie"
        return "onduidelijk: beperkte publieke signalen, handmatige visuele check aanbevolen"

    def _build_opportunity_summary(self, lead: LeadCandidate) -> str:
        """Summarise where B&L Productions can add value."""
        service_fit = lead.service_fit_hypothesis or "contentproductie"
        if lead.content_signals:
            return (
                f"Voor {lead.event_name} lijkt {service_fit} relevant door signalen zoals "
                f"{', '.join(lead.content_signals[:3])}. Dit wijst op kansen voor zichtbaarheid, recapcontent en merkversterking."
            )
        return (
            f"Voor {lead.event_name} lijkt {service_fit} kansrijk, maar de publieke signalen zijn nog beperkt. "
            "Handmatige verificatie kan bepalen of B&L Productions hier direct waarde toevoegt."
        )

    def _build_research_summary(self, lead: LeadCandidate) -> str:
        """Build a concise Dutch research summary for the sales view."""
        return (
            f"Leadtype: {lead.lead_type}. Niche: {lead.niche or 'onbekend'}. "
            f"Visuele beoordeling: {lead.visual_quality_assessment}. "
            f"Afstand: {self._distance_summary(lead)}. "
            f"Kansinschatting: {lead.opportunity_summary}"
        )

    def _build_reasoning_summary(self, lead: LeadCandidate) -> str:
        """Genereer een compacte reasoning summary voor outreachtiming."""
        video_type = lead.target_video_type or "videoproductie"
        if lead.weeks_until_event is None or lead.recommended_outreach_date is None:
            return (
                f"De timing voor {video_type} kan nog niet goed worden bepaald omdat de eventdatum onvolledig is. "
                "Handmatige controle is aanbevolen."
            )

        if lead.is_in_outreach_window:
            timing_phrase = "Dit event zit op dit moment in het ideale outreachvenster."
        elif lead.weeks_until_event > get_settings().outreach_window_max:
            timing_phrase = "Dit event ligt nog vroeg genoeg voor proactieve outreach en relatieopbouw."
        else:
            timing_phrase = "Dit event komt snel dichterbij, dus outreach moet als late-window actie worden benaderd."

        return (
            f"{lead.event_name} ligt ongeveer {lead.weeks_until_event} weken in de toekomst. "
            f"{video_type.title()} wordt meestal geboekt in een planningsvenster van {self._format_video_window(video_type)} weken, "
            f"met een aanbevolen outreachdatum rond {lead.recommended_outreach_date.isoformat()}. "
            f"{timing_phrase}"
        )

    def _distance_summary(self, lead: LeadCandidate) -> str:
        """Summarise distance and proximity in Dutch."""
        if lead.distance_km is None or not lead.proximity_label:
            return "nog niet verrijkt"
        return f"{lead.distance_km:.1f} km ({lead.proximity_label})"

    def _format_video_window(self, video_type: str) -> str:
        """Return a human-readable booking window for a video type."""
        minimum, maximum = self.VIDEO_TYPE_TIMING_WEEKS.get(video_type.lower(), (2, 6))
        return f"{minimum}-{maximum}"

    def _enhance_research_summary(self, lead: LeadCandidate, fallback: str) -> str:
        """Use the live LLM to sharpen the research summary when enabled."""
        prompt = (
            "Herschrijf deze researchsamenvatting voor een salesdashboard van B&L Productions. "
            "Schrijf volledig in het Nederlands, concreet, zakelijk en in maximaal 3 korte zinnen. "
            "Noem alleen observaties die al in de input staan.\n\n"
            f"Lead: {lead.event_name}\n"
            f"Leadtype: {lead.lead_type}\n"
            f"Niche: {lead.niche or 'onbekend'}\n"
            f"Eventtype: {lead.event_type}\n"
            f"Locatie: {lead.city or 'onbekend'}\n"
            f"Signals: {', '.join(lead.content_signals or lead.marketing_signals) or 'geen'}\n"
            f"Visuele beoordeling: {lead.visual_quality_assessment or 'onbekend'}\n"
            f"Basisversie: {fallback}"
        )
        return self.llm_gateway.generate_text(
            [
                LLMMessage(
                    role="system",
                    content="Je bent een senior sales researcher voor B&L Productions en schrijft heldere Nederlandse summaries.",
                ),
                LLMMessage(role="user", content=prompt),
            ],
            fallback=fallback,
        )

    def _enhance_opportunity_summary(self, lead: LeadCandidate, fallback: str) -> str:
        """Use the live LLM to sharpen the opportunity statement when enabled."""
        prompt = (
            "Herschrijf deze opportunity summary voor een salesreview. "
            "Schrijf volledig in het Nederlands, concreet, geloofwaardig en in maximaal 2 zinnen. "
            "Verbind de kans direct aan video, eventcontent of fotografie van B&L Productions. "
            "Verzin geen nieuwe feiten.\n\n"
            f"Lead: {lead.event_name}\n"
            f"Organisatie: {lead.organization_name or 'onbekend'}\n"
            f"Service fit: {lead.service_fit or lead.service_fit_hypothesis or 'contentproductie'}\n"
            f"Signals: {', '.join(lead.content_signals or lead.marketing_signals) or 'geen'}\n"
            f"Basisversie: {fallback}"
        )
        return self.llm_gateway.generate_text(
            [
                LLMMessage(
                    role="system",
                    content="Je bent een senior outbound strateeg voor B&L Productions en schrijft korte Nederlandse salesinzichten.",
                ),
                LLMMessage(role="user", content=prompt),
            ],
            fallback=fallback,
        )
