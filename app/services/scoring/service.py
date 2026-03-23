"""Rule-based event qualification and scoring logic."""

from __future__ import annotations

from app.schemas.lead import LeadCandidate


class ScoringService:
    """Scores event attractiveness and commercial relevance for videoproduction."""

    B2C_TYPES = {"festival", "concert", "sportevent", "sports event"}
    B2B_TYPES = {"congress", "summit", "trade show", "beurs", "corporate event", "product launch"}

    TYPE_RELEVANCE = {
        "festival": 18,
        "concert": 14,
        "sportevent": 14,
        "sports event": 14,
        "congress": 17,
        "summit": 18,
        "trade show": 16,
        "beurs": 16,
        "corporate event": 17,
        "product launch": 20,
        "business event": 15,
        "beauty content opportunity": 16,
        "horeca content opportunity": 16,
        "business content opportunity": 15,
        "vastgoed content opportunity": 17,
        "venue content opportunity": 17,
        "local business content opportunity": 15,
        "agency content opportunity": 17,
        "supplier content opportunity": 16,
    }

    WEBSITE_QUALITY_SCORE = {
        "high": 12,
        "medium": 8,
        "low": 4,
        "unknown": 3,
    }
    SOURCE_RELIABILITY_SCORE = {
        "google_places_local": 6,
        "official_venues": 6,
        "official_organizers": 6,
        "jaarbeurs": 6,
        "rai_amsterdam": 6,
        "rotterdam_ahoy": 6,
        "brabanthallen": 6,
        "locaties_venues": 5,
        "eventplanner_venues": 5,
        "eventplanner_agencies": 5,
        "eventplanner_suppliers": 4,
        "evenementen_nl": 2,
        "events_nl": 2,
        "eventbrite": 2,
        "meetup": 2,
        "festivalinfo": 2,
        "indebuurt_agenda": 1,
        "indebuurt_gids": 2,
        "industry_news_signals": 2,
        "marketingtribune_news_signals": 2,
        "deondernemer_news_signals": 2,
        "mkbservicedesk_news_signals": 2,
    }

    def score_lead(self, lead: LeadCandidate) -> LeadCandidate:
        """Assign qualification metadata, budget indicators and a 0-100 score."""
        lead.event_classification = self.classify_event(lead.event_type)
        lead.marketing_signals = self.detect_marketing_signals(lead)
        lead.has_previous_video = self.detect_previous_video(lead)
        lead.has_sponsors = self.detect_sponsors(lead)
        lead.website_quality = self.assess_website_quality(lead)
        lead.budget_tier = self.determine_budget_tier(lead)
        lead.service_fit = lead.service_fit or self._determine_service_fit(lead)

        event_size_score = self._score_event_size(lead.estimated_attendance)
        type_score = self._score_event_type_relevance(lead.event_type)
        budget_score = self._score_budget_signals(lead)
        sponsor_score = 8 if lead.has_sponsors else 2
        marketing_score = self._score_marketing_activity(lead.marketing_signals)
        website_score = self.WEBSITE_QUALITY_SCORE.get(lead.website_quality, 3)
        timing_score = self._score_timing_fit(lead)
        proximity_score = self._score_proximity_fit(lead)
        source_score = self._score_source_reliability(lead)
        contactability_score = self._score_contactability(lead)

        total_score = float(
            min(
                event_size_score
                + type_score
                + budget_score
                + sponsor_score
                + marketing_score
                + website_score
                + timing_score
                + proximity_score
                + source_score
                + contactability_score,
                100,
            )
        )
        lead.initial_score = total_score
        lead.fit_score = total_score
        lead.timing_score = float(timing_score)
        lead.timing_status = self._timing_status(lead)
        lead.priority = self._priority(lead.fit_score)
        lead.qualification_notes = self._build_qualification_notes(lead)
        lead.qualification_reasoning = self._build_reasoning_summary(
            lead,
            event_size_score=event_size_score,
            type_score=type_score,
            budget_score=budget_score,
            sponsor_score=sponsor_score,
            marketing_score=marketing_score,
            website_score=website_score,
            timing_score=timing_score,
            proximity_score=proximity_score,
            source_score=source_score,
            contactability_score=contactability_score,
        )
        lead.reasoning_summary = lead.qualification_reasoning
        return lead

    def classify_event(self, event_type: str) -> str:
        """Classify event as B2B or B2C."""
        normalized = event_type.lower()
        if normalized in {"beauty content opportunity", "horeca content opportunity", "business content opportunity"}:
            return "B2B"
        if normalized in self.B2C_TYPES:
            return "B2C"
        if normalized in self.B2B_TYPES:
            return "B2B"
        return "B2B"

    def detect_marketing_signals(self, lead: LeadCandidate) -> list[str]:
        """Detect rule-based marketing signals from text and metadata."""
        text = " ".join(
            part
            for part in [
                lead.summary or "",
                lead.research_summary or "",
                lead.source_url or "",
                lead.organization_website or "",
            ]
            if part
        ).lower()

        signals: list[str] = []
        keyword_map = {
            "social": "sociale media activiteit",
            "instagram": "sociale media activiteit",
            "linkedin": "sociale media activiteit",
            "media": "mediapagina",
            "press": "mediapagina",
            "partner": "partnerpagina",
            "sponsor": "sponsors",
            "video": "eerdere video content",
            "ticket": "ticketverkoop actief",
            "tickets": "ticketverkoop actief",
            "registratie": "registratie actief",
            "register": "registratie actief",
            "line-up": "programma en line-up gecommuniceerd",
            "sprekers": "programma en line-up gecommuniceerd",
            "programma": "programma en line-up gecommuniceerd",
            "launch": "lanceringsmoment",
            "opening": "openingsmoment",
            "grand opening": "openingsmoment",
            "jubileum": "jubileummoment",
            "nieuwe editie": "terugkerend event",
            "editie": "terugkerend event",
        }
        for keyword, signal in keyword_map.items():
            if keyword in text and signal not in signals:
                signals.append(signal)

        if lead.organization_website:
            signals.append("professionele website")
        return signals

    def determine_budget_tier(self, lead: LeadCandidate) -> str:
        """Estimate budget tier from attendance and signals."""
        signal_count = len(lead.marketing_signals)
        attendance = lead.estimated_attendance or 0
        if attendance >= 3000 or (lead.has_sponsors and signal_count >= 4):
            return "high"
        if attendance >= 750 or signal_count >= 3 or (lead.ticket_price or 0) >= 50:
            return "medium"
        return "low"

    def detect_previous_video(self, lead: LeadCandidate) -> bool:
        """Detect whether the event likely has previous video content."""
        text = (lead.summary or "").lower()
        return any(
            keyword in text
            for keyword in ("aftermovie", "recap video", "video", "highlight reel", "promo video", "teaser", "aftermovie")
        )

    def detect_sponsors(self, lead: LeadCandidate) -> bool:
        """Detect sponsor mentions."""
        text = (lead.summary or "").lower()
        return any(keyword in text for keyword in ("sponsor", "partner", "powered by", "hoofdsponsor", "main partner"))

    def assess_website_quality(self, lead: LeadCandidate) -> str:
        """Estimate website quality from source and organizer signals."""
        score = 0
        if lead.organization_website:
            score += 1
        if lead.source_url and lead.source_url.startswith(("https://", "file://")):
            score += 1
        if any(signal in lead.marketing_signals for signal in ("mediapagina", "partnerpagina", "professionele website")):
            score += 1
        if score >= 3:
            return "high"
        if score == 2:
            return "medium"
        if score == 1:
            return "low"
        return "unknown"

    def _score_event_size(self, attendance: int | None) -> int:
        """Score the commercial value of the event based on size."""
        if attendance is None:
            return 8
        if attendance >= 5000:
            return 18
        if attendance >= 1500:
            return 14
        if attendance >= 500:
            return 10
        return 6

    def _score_event_type_relevance(self, event_type: str) -> int:
        """Score event type relevance for videoproduction."""
        return self.TYPE_RELEVANCE.get(event_type.lower(), 10)

    def _score_budget_signals(self, lead: LeadCandidate) -> int:
        """Score explicit and implicit budget indicators."""
        score = 0
        if lead.ticket_price and lead.ticket_price >= 100:
            score += 8
        elif lead.ticket_price and lead.ticket_price > 0:
            score += 4

        if lead.has_previous_video:
            score += 8
        if "professionele website" in lead.marketing_signals:
            score += 5
        if "partnerpagina" in lead.marketing_signals or "mediapagina" in lead.marketing_signals:
            score += 5
        if "ticketverkoop actief" in lead.marketing_signals or "registratie actief" in lead.marketing_signals:
            score += 4
        if "lanceringsmoment" in lead.marketing_signals or "openingsmoment" in lead.marketing_signals:
            score += 4
        return min(score, 20)

    def _score_marketing_activity(self, signals: list[str]) -> int:
        """Score marketing activity and public-facing signals."""
        unique_signals = set(signals)
        return min(len(unique_signals) * 3, 12)

    def _score_timing_fit(self, lead: LeadCandidate) -> int:
        """Score outreach timing fit."""
        if lead.is_in_outreach_window:
            return 12
        if lead.lead_temperature == "warm":
            return 8
        if lead.lead_temperature == "cold":
            return 4
        return 6

    def _timing_status(self, lead: LeadCandidate) -> str:
        """Translate timing into a sales status."""
        if lead.is_in_outreach_window:
            return "contact_now"
        if lead.lead_temperature == "warm":
            return "nurture_early"
        if lead.days_until_event is not None and lead.days_until_event < 28:
            return "urgent_last_window"
        return "manual_review"

    def _score_proximity_fit(self, lead: LeadCandidate) -> int:
        """Reward leads that are geographically practical for B&L Productions."""
        if lead.proximity_label == "dichtbij":
            return 6
        if lead.proximity_label == "regionaal":
            return 4
        if lead.proximity_label == "landelijk":
            return 2
        if lead.proximity_label == "verder weg":
            return 0
        return 1

    def _score_source_reliability(self, lead: LeadCandidate) -> int:
        """Reward leads found through stronger venue, organizer or maps sources."""
        score = self.SOURCE_RELIABILITY_SCORE.get((lead.source_name or "").lower(), 1)
        if lead.organization_website:
            score += 1
        return min(score, 7)

    def _score_contactability(self, lead: LeadCandidate) -> int:
        """Reward leads that already have a clearly reachable named contact."""
        primary = lead.primary_contact
        if primary and primary.email and not primary.is_generic_inbox:
            return 4
        if primary and (primary.linkedin_url or primary.phone):
            return 2
        if lead.fallback_contact and lead.fallback_contact.email:
            return 1
        return 0

    def _priority(self, score: float) -> str:
        """Map score to commercial priority."""
        if score >= 75:
            return "HIGH"
        if score >= 50:
            return "MEDIUM"
        return "LOW"

    def _build_qualification_notes(self, lead: LeadCandidate) -> str:
        """Genereer een korte qualification note."""
        return (
            f"{lead.event_classification}-event met {lead.budget_tier} budgetsignalen, "
            f"{len(lead.marketing_signals)} marketingsignalen, service-fit '{lead.service_fit}' en timingstatus '{lead.timing_status}'."
        )

    def _build_reasoning_summary(
        self,
        lead: LeadCandidate,
        *,
        event_size_score: int,
        type_score: int,
        budget_score: int,
        sponsor_score: int,
        marketing_score: int,
        website_score: int,
        timing_score: int,
        proximity_score: int,
        source_score: int,
        contactability_score: int,
    ) -> str:
        """Genereer een commerciële reasoning summary."""
        return (
            f"{lead.event_name} is geclassificeerd als {lead.event_classification}. "
            f"Score-opbouw: grootte {event_size_score}, type-relevantie {type_score}, budget {budget_score}, "
            f"sponsors {sponsor_score}, marketing {marketing_score}, website {website_score}, timing {timing_score}, locatie {proximity_score}, bron {source_score}, contacteerbaarheid {contactability_score}. "
            f"Gedetecteerde signalen: {', '.join(lead.marketing_signals) if lead.marketing_signals else 'beperkte publieke signalen'}. "
            f"Ingeschat budgetniveau is {lead.budget_tier}, service-fit is {lead.service_fit} en prioriteit is {lead.priority}."
        )

    def _determine_service_fit(self, lead: LeadCandidate) -> str:
        """Map a lead to the most relevant B&L service fit."""
        if lead.lead_type == "business lead":
            niche = (lead.niche or "").lower()
            if "beauty" in niche or "wellness" in niche:
                return "branding fotografie en social content"
            if "horeca" in niche or "hospitality" in niche:
                return "horeca content en sfeerfotografie"
            if "vastgoed" in niche or "projectontwikkeling" in niche:
                return "projectcontent, branding video en bedrijfsfotografie"
            if "venue" in niche or "locatie" in niche:
                return "venue content, promotievideo en eventfotografie"
            if "retail" in niche or "winkel" in niche:
                return "retail content, social clips en bedrijfsfotografie"
            if "agenc" in niche or "corporate events" in niche:
                return "event content, social clips en bedrijfsvideo"
            if "leverancier" in niche or "activaties" in niche:
                return "event content, behind-the-scenes en merkvideo"
            return "branding content en bedrijfsfotografie"
        mapping = {
            "festival": "event aftermovie en fotografie",
            "congress": "eventregistratie en social clips",
            "summit": "eventregistratie en interviews",
            "trade show": "beurscontent en fotografie",
            "beurs": "beurscontent en fotografie",
            "corporate event": "corporate event video en fotografie",
            "product launch": "product launch content en fotografie",
            "business event": "eventcontent en merkzichtbaarheid",
        }
        return mapping.get(lead.event_type.lower(), "contentproductie en fotografie")
