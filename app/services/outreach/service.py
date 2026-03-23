"""Services for outreach strategy and copy generation."""

from __future__ import annotations

from datetime import date, timedelta

from app.core.config import get_settings
from app.schemas.lead import LeadCandidate
from app.services.llm import LLMGateway, LLMMessage


class OutreachStrategyService:
    """Determines timing, urgency and positioning for outreach."""

    def build_strategy(self, lead: LeadCandidate) -> LeadCandidate:
        """Calculate timing fields and a strategy angle."""
        lead.days_until_event = self.calculate_days_until_event(lead.event_date)
        lead.weeks_until_event = self.calculate_weeks_until_event(lead.event_date)
        lead.recommended_outreach_date = self.calculate_recommended_outreach_date(lead.event_date)
        lead.is_in_outreach_window = self.is_in_outreach_window(lead.event_date)
        lead.lead_temperature = self.determine_lead_temperature(lead)
        lead.priority = lead.priority or self._priority_from_score(lead.fit_score)

        angle = (
            "Positioneer een compact videoplan met teasercontent vooraf, sterke eventregistratie tijdens het event "
            "en snelle recapcontent direct daarna."
        )
        if lead.lead_type == "business lead":
            angle = (
                "Positioneer een concreet voorstel rond zichtbaarheid, consistente merkuitstraling en content die direct "
                "bruikbaar is voor social media, website en campagnes."
            )
        elif lead.lead_temperature == "hot":
            angle = (
                f"Dit is het ideale moment om {lead.event_name} proactief te benaderen. Focus op een laagdrempelig voorstel "
                "dat sponsorzichtbaarheid, publieksmomentum en promotie voor een volgende editie ondersteunt."
            )
        elif lead.lead_temperature == "warm":
            angle = (
                "Leg de nadruk op planningswaarde: vroege afstemming over teasercontent, sponsormomenten en recapworkflow "
                "helpt het eventteam sneller schakelen zodra de campagne intensiveert."
            )
        elif lead.event_type.lower() in {"festival", "concert", "sportevent", "sports event"}:
            angle = (
                "Benadruk publieksenergie, sponsorzichtbaarheid en snelle social clips die het bereik van het event verlengen."
            )

        lead.outreach_angle = angle
        return lead

    def calculate_days_until_event(self, event_date: date | None) -> int | None:
        """Return days until the event."""
        if event_date is None:
            return None
        return (event_date - date.today()).days

    def calculate_weeks_until_event(self, event_date: date | None) -> int | None:
        """Return whole weeks until the event."""
        days_until_event = self.calculate_days_until_event(event_date)
        if days_until_event is None:
            return None
        return max(days_until_event // 7, 0)

    def calculate_recommended_outreach_date(self, event_date: date | None) -> date | None:
        """Return the recommended outreach date using the default 6-week lead time."""
        if event_date is None:
            return None
        return event_date - timedelta(weeks=get_settings().outreach_lead_weeks)

    def is_in_outreach_window(self, event_date: date | None) -> bool:
        """Return whether the event is 4-8 weeks away."""
        weeks_until_event = self.calculate_weeks_until_event(event_date)
        if weeks_until_event is None:
            return False
        settings = get_settings()
        return settings.outreach_window_min <= weeks_until_event <= settings.outreach_window_max

    def determine_lead_temperature(self, lead_or_event: LeadCandidate | date | None) -> str:
        """Return hot/warm/cold from event timing and signal strength."""
        if isinstance(lead_or_event, LeadCandidate):
            event_date = lead_or_event.event_date
            has_marketing_signals = bool(lead_or_event.marketing_signals)
        else:
            event_date = lead_or_event
            has_marketing_signals = False

        weeks_until_event = self.calculate_weeks_until_event(event_date)
        if weeks_until_event is None:
            return "cold"
        settings = get_settings()
        if settings.outreach_window_min <= weeks_until_event <= settings.outreach_window_max and has_marketing_signals:
            return "hot"
        if settings.outreach_window_min <= weeks_until_event <= settings.outreach_window_max:
            return "warm"
        if 8 < weeks_until_event <= 12:
            return "warm"
        return "cold"

    def _priority_from_score(self, score: float) -> str:
        """Map score to outreach priority."""
        if score >= 75:
            return "HIGH"
        if score >= 50:
            return "MEDIUM"
        return "LOW"


class OutreachCopyService:
    """Genereert korte, professionele en persoonlijke outreachteksten."""

    WEBSITE_URL = "https://bnlproductions.nl/"
    INSTAGRAM_URL = "https://www.instagram.com/bnl_productions/"
    SIGNATURE = "Met vriendelijke groet,\nLodewijk Spijker\nB&L Productions\n0657411860"
    DIFFERENTIATORS = [
        "High-end kwaliteit met professionele cinema gear, inclusief CINE- en FPV-drones",
        "Een flexibele en zelfstandige werkwijze, waardoor we moeiteloos aansluiten op jullie team",
        "Alles in eigen huis (crew, apparatuur en postproductie), dus snel schakelen zonder ruis",
        "Een sterke prijs-kwaliteitverhouding, zonder concessies op het eindresultaat",
    ]
    COUNTRY_LABELS = {
        "Netherlands": "Nederland",
        "Belgium": "Belgie",
        "Luxembourg": "Luxemburg",
    }
    EVENT_TYPE_LABELS = {
        "corporate event": "corporate events",
        "product launch": "product launches",
        "congress": "congressen",
        "summit": "summits",
        "festival": "festivals",
        "trade show": "beurzen",
        "beurs": "beurzen",
        "beauty content opportunity": "beautybedrijven",
        "horeca content opportunity": "horecabedrijven",
        "business content opportunity": "bedrijven",
    }

    def __init__(self, llm_gateway: LLMGateway | None = None) -> None:
        self.llm_gateway = llm_gateway or LLMGateway()

    def generate_copy(self, lead: LeadCandidate) -> LeadCandidate:
        """Maak onderwerp, e-mailtekst, LinkedIn-bericht en personalisatiepunten."""
        contact = lead.primary_contact or lead.secondary_contact or lead.fallback_contact
        contact_name = contact.full_name if contact and contact.full_name else "daar"
        organizer = lead.organization_name or "jullie team"
        location = self._format_location(lead)
        service_fit = lead.service_fit or "contentproductie"

        lead.personalization_points = self._build_personalization_points(lead, contact)
        fallback_subject = self._build_email_subject(lead)
        fallback_body = self._build_email_body(
            lead=lead,
            contact_name=contact_name,
            organizer=organizer,
            location=location,
            service_fit=service_fit,
        )
        fallback_linkedin = self._build_linkedin_message(
            lead=lead,
            contact_name=contact_name,
            organizer=organizer,
        )
        lead.draft_email_subject = self._enhance_email_subject(lead, fallback_subject)
        lead.draft_email_body = self._clean_email_body(
            self._enhance_email_body(
                lead=lead,
                contact_name=contact_name,
                organizer=organizer,
                location=location,
                service_fit=service_fit,
                fallback=fallback_body,
            )
        )
        lead.draft_linkedin_message = self._enhance_linkedin_message(
            lead=lead,
            contact_name=contact_name,
            organizer=organizer,
            fallback=fallback_linkedin,
        )

        lead.outreach_subject = lead.draft_email_subject
        lead.outreach_draft = lead.draft_email_body
        return lead

    def _build_email_subject(self, lead: LeadCandidate) -> str:
        """Bouw een korte onderwerpregel."""
        if lead.lead_type == "business lead":
            if lead.niche and "horeca" in lead.niche.lower():
                return f"Contentidee voor {lead.organization_name or lead.event_name}"
            if lead.niche and "vastgoed" in lead.niche.lower():
                return f"Video- en fotokans voor {lead.organization_name or lead.event_name}"
            if lead.niche and any(token in lead.niche.lower() for token in ("retail", "beauty", "wellness")):
                return f"Social content voor {lead.organization_name or lead.event_name}"
        if lead.city:
            return f"Video-idee voor {lead.event_name} in {lead.city}"
        return f"Video-idee voor {lead.event_name}"

    def _build_email_body(
        self,
        *,
        lead: LeadCandidate,
        contact_name: str,
        organizer: str,
        location: str,
        service_fit: str,
    ) -> str:
        """Bouw een B&L-mail die dicht bij de praktijkstijl van het team blijft."""
        intro = f"Hey {contact_name},\n\n"
        intro += (
            "Mijn naam is Lodewijk van B&L Productions. Samen met mijn collega Bas help ik organisaties en events "
            "met videoproducties die inzetbaar zijn voor zichtbaarheid, promotie en terugblik.\n\n"
        )
        intro += self._service_positioning(lead, organizer, location)

        signal_block = ""
        if lead.personalization_points:
            signal_block = f"Wat mij opviel aan {organizer}: {', '.join(lead.personalization_points[:3])}.\n\n"

        differentiator_block = "Wat ons onderscheidt: " + " ".join(
            f"{point}." for point in self.DIFFERENTIATORS
        )
        portfolio_block = (
            f"\n\nVoorbeelden van ons werk zijn te vinden op onze website en Instagram:\n"
            f"{self.WEBSITE_URL}\n{self.INSTAGRAM_URL}"
        )
        cta = (
            f"\n\nAls dit relevant is, plan ik graag kort een belmoment in om te bespreken hoe we "
            f"{lead.event_name} passend kunnen vastleggen.\n\n"
            "Wanneer zou het jullie uitkomen om hier even over te sparren?\n\n"
            f"{self.SIGNATURE}"
        )
        return self._clean_email_body(intro + signal_block + differentiator_block + portfolio_block + cta)

    def _build_linkedin_message(
        self,
        *,
        lead: LeadCandidate,
        contact_name: str,
        organizer: str,
    ) -> str:
        """Bouw een kort LinkedIn-bericht."""
        signal = lead.personalization_points[0] if lead.personalization_points else f"{lead.event_type} momentum"
        return (
            f"Hey {contact_name}, ik kwam {lead.event_name} tegen en zag bij {organizer} een mooie kans rond {signal}. "
            "Wij maken hoogwaardige aftermovies, promotievideo's en social clips voor events en merken. "
            f"Als het relevant is, denk ik graag kort mee over hoe we {lead.event_name} sterk kunnen vastleggen."
        )

    def _build_personalization_points(
        self,
        lead: LeadCandidate,
        contact,
    ) -> list[str]:
        """Stel personalisatiehaken samen vanuit de leadcontext."""
        points: list[str] = []
        if lead.event_date:
            points.append(f"eventdatum op {lead.event_date.isoformat()}")
        if lead.city:
            points.append(f"locatie in {lead.city}")
        if lead.proximity_label:
            points.append(f"{lead.proximity_label} ten opzichte van B&L")
        if lead.marketing_signals:
            points.extend(lead.marketing_signals[:2])
        if contact and contact.role:
            points.append(f"rolverantwoordelijkheid bij {contact.role}")
        if lead.has_sponsors:
            points.append("kans op sponsorzichtbaarheid")
        return points[:4]

    def _niche_specific_context(self, lead: LeadCandidate, service_fit: str) -> str:
        """Write a more specific context block per niche or event family."""
        niche = (lead.niche or "").lower()
        event_type = (lead.event_type or "").lower()
        if lead.lead_type == "business lead":
            if "horeca" in niche:
                return (
                    "Voor horeca werkt sterke content meestal het best wanneer sfeer, locatiebeleving en social clips direct bruikbaar zijn voor campagnes en reserveringen.\n\n"
                )
            if "vastgoed" in niche:
                return (
                    "Voor vastgoed en projectontwikkeling helpt sterke video- en fotografiecontent vooral bij projectlanceringen, merkvertrouwen en zichtbaarheid rond nieuwe proposities.\n\n"
                )
            if any(token in niche for token in ("retail", "beauty", "wellness")):
                return (
                    "Voor zichtbare consumentenmerken werkt consistente content het best wanneer die direct bruikbaar is voor social media, website en lokale promotie.\n\n"
                )
            if "agency" in niche or "corporate events" in niche:
                return (
                    "Voor agencies en eventteams helpt sterke content vooral wanneer die inzetbaar is voor pitch, promotie, live zichtbaarheid en recap.\n\n"
                )
        if event_type in {"festival", "concert"}:
            return (
                f"Voor {self._format_event_type(lead.event_type)} helpt sterke {service_fit} vooral bij promotie vooraf, social clips tijdens het event en snelle recapcontent na afloop.\n\n"
            )
        if event_type in {"congress", "summit", "trade show", "beurs"}:
            return (
                f"Voor {self._format_event_type(lead.event_type)} werkt {service_fit} meestal het best rond sprekercontent, beurszichtbaarheid, interviews en recap-assets voor een volgende editie.\n\n"
            )
        return (
            f"Voor {self._format_event_type(lead.event_type)} helpt sterke {service_fit} meestal op twee momenten: in de promotie vooraf "
            f"en in de recap-content achteraf om bezoekers, partners en sponsors betrokken te houden.\n\n"
        )

    def _service_positioning(self, lead: LeadCandidate, organizer: str, location: str) -> str:
        """Return a positioning paragraph in the preferred B&L outreach style."""
        if lead.lead_type == "business lead":
            return (
                f"Ik kwam {organizer} tegen en zag een kans om de zichtbaarheid rond jullie activiteiten in {location} "
                "te versterken met video en social content.\n\n"
                "Wij maken bedrijfsfilms, promotievideo's en social media clips die direct bruikbaar zijn voor marketing, "
                "website en campagne-inzet.\n\n"
            )
        if (lead.event_type or "").lower() in {"festival", "concert"}:
            return (
                f"Ik kwam {lead.event_name} tegen en zag dat dit een goede basis kan zijn voor aftermovie-content, "
                "social clips en promotionele video voor een volgende editie.\n\n"
                "Daarmee leg je niet alleen het event vast, maar houd je ook bruikbare content over voor promotie en partnercommunicatie.\n\n"
            )
        return (
            f"Ik kwam {lead.event_name} tegen en zag dat {organizer} werkt aan zichtbaarheid rond dit event in {location}.\n\n"
            "Wij maken eventvideo's, aftermovies en social clips waarmee je niet alleen het event zelf goed neerzet, "
            "maar ook content overhoudt voor promotie, partners en een volgende editie.\n\n"
        )

    def _format_location(self, lead: LeadCandidate) -> str:
        """Return a Dutch-friendly location string."""
        country = self.COUNTRY_LABELS.get(lead.country or "", lead.country or "")
        return ", ".join(part for part in [lead.city, country] if part) or "jullie markt"

    def _format_event_type(self, event_type: str) -> str:
        """Return a Dutch-friendly event type description."""
        return self.EVENT_TYPE_LABELS.get(event_type.lower(), f"{event_type}-events")

    def _enhance_email_subject(self, lead: LeadCandidate, fallback: str) -> str:
        """Use the live LLM to tighten the subject line without changing the factual basis."""
        prompt = (
            "Herschrijf deze onderwerpregel voor een Nederlandse cold email van B&L Productions. "
            "Maak hem kort, professioneel en concreet. Maximaal 8 woorden. Geen clickbait.\n\n"
            f"Lead: {lead.event_name}\n"
            f"Stad: {lead.city or 'onbekend'}\n"
            f"Service fit: {lead.service_fit or 'contentproductie'}\n"
            f"Basisversie: {fallback}"
        )
        return self.llm_gateway.generate_text(
            [
                LLMMessage(
                    role="system",
                    content="Je schrijft sterke Nederlandse onderwerpregels voor B2B outreach van B&L Productions.",
                ),
                LLMMessage(role="user", content=prompt),
            ],
            fallback=fallback,
        ).replace("\n", " ").strip()

    def _enhance_email_body(
        self,
        *,
        lead: LeadCandidate,
        contact_name: str,
        organizer: str,
        location: str,
        service_fit: str,
        fallback: str,
    ) -> str:
        """Use the live LLM to sharpen the email while preserving the deterministic fallback."""
        prompt = (
            "Herschrijf deze Nederlandse cold email voor B&L Productions in de stijl van een warme, directe persoonlijke mail van Lodewijk. "
            "Gebruik een opener met 'Hey [naam]', schrijf menselijk en professioneel, en laat de mail klinken alsof hij echt verstuurd kan worden. "
            "Behoud de opbouw van: korte introductie, positionering, korte onderscheidende punten, portfolioverwijzing en lichte bel/koffie-CTA. "
            "Gebruik alleen feiten uit de input plus de vaste B&L-bedrijfscontext hieronder. Maximaal 220 woorden.\n\n"
            f"Lead: {lead.event_name}\n"
            f"Type: {lead.event_type}\n"
            f"Organisatie: {organizer}\n"
            f"Locatie: {location}\n"
            f"Contact: {contact_name}\n"
            f"Service fit: {service_fit}\n"
            f"Signalen: {', '.join(lead.personalization_points) or 'geen'}\n"
            f"Outreach angle: {lead.outreach_angle or 'algemene eventpositionering'}\n"
            f"Website: {self.WEBSITE_URL}\n"
            f"Instagram: {self.INSTAGRAM_URL}\n"
            f"Onderschijdende punten: {' | '.join(self.DIFFERENTIATORS)}\n"
            f"Signature: {self.SIGNATURE}\n"
            f"Basisversie:\n{fallback}"
        )
        return self.llm_gateway.generate_text(
            [
                LLMMessage(
                    role="system",
                    content=(
                        "Je bent een senior outbound copywriter voor B&L Productions. "
                        "Je schrijft Nederlandse mails die warm, persoonlijk, compact en commercieel slim zijn, "
                        "zonder generieke bureau-taal."
                    ),
                ),
                LLMMessage(role="user", content=prompt),
            ],
            fallback=fallback,
        )

    def _clean_email_body(self, value: str) -> str:
        """Haal bullets en streepjes uit mailtekst voor een rustigere, natuurlijke leesvorm."""
        cleaned_lines: list[str] = []
        for raw_line in (value or "").splitlines():
            line = raw_line.strip()
            if not line:
                cleaned_lines.append("")
                continue
            while line.startswith(("•", "-", "*")):
                line = line[1:].strip()
            cleaned_lines.append(line)
        text = "\n".join(cleaned_lines)
        while "\n\n\n" in text:
            text = text.replace("\n\n\n", "\n\n")
        return text.strip()

    def _enhance_linkedin_message(
        self,
        *,
        lead: LeadCandidate,
        contact_name: str,
        organizer: str,
        fallback: str,
    ) -> str:
        """Use the live LLM to sharpen the LinkedIn message while preserving brevity."""
        prompt = (
            "Herschrijf dit LinkedIn-bericht voor B&L Productions. "
            "Schrijf volledig in het Nederlands, korter dan 90 woorden, vriendelijk, direct en in dezelfde stijl als een korte persoonlijke mail van Lodewijk. "
            "Verzin geen nieuwe feiten.\n\n"
            f"Lead: {lead.event_name}\n"
            f"Contact: {contact_name}\n"
            f"Organisatie: {organizer}\n"
            f"Service fit: {lead.service_fit or 'contentproductie'}\n"
            f"Basisversie:\n{fallback}"
        )
        return self.llm_gateway.generate_text(
            [
                LLMMessage(
                    role="system",
                    content="Je schrijft korte Nederlandse LinkedIn outreach voor B&L Productions.",
                ),
                LLMMessage(role="user", content=prompt),
            ],
            fallback=fallback,
        )
