"""Agent that validates lead quality before export."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState


class QAAgent(BaseAgent):
    """Validates lead completeness, contact quality and reasoning consistency."""

    name = "qa"
    ALLOWED_PRIMARY_ROLES = {
        "Head of Marketing",
        "Marketing Lead",
        "Marketing Manager",
        "Head of Events",
        "Event Manager",
        "Partnerships Manager",
        "Brand Manager",
        "Communications Manager",
        "Head of Communications",
        "Commercial Manager",
        "Content Manager",
        "Creative Director",
        "Producer",
        "Founder",
        "Owner",
        "Managing Director",
    }

    def run(self, state: PipelineState) -> AgentOutput:
        """Validate the current lead and emit QA metadata."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_qa",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )

        warnings: list[str] = []
        if not lead.event_name or not lead.event_type or not lead.event_date:
            warnings.append("Essentiële eventvelden ontbreken.")
        if lead.fit_score < 35:
            warnings.append("Event lijkt commercieel onvoldoende relevant voor videoproductie.")
        if lead.primary_contact is None:
            warnings.append("Geen verifieerbaar primair contact geselecteerd.")
        if lead.primary_contact and lead.primary_contact.is_generic_inbox:
            warnings.append("Primair contact is een generieke mailbox en mag niet direct worden gebruikt.")
        if lead.primary_contact and lead.primary_contact.email:
            local_part = lead.primary_contact.email.split("@", 1)[0].lower()
            weak_tokens = (
                "info",
                "contact",
                "hello",
                "service",
                "support",
                "booking",
                "reservations",
                "vrienden",
                "apply",
                "jobs",
                "careers",
                "hr",
                "facturen",
                "billing",
                "finance",
                "privacy",
                "legal",
            )
            if any(token in local_part for token in weak_tokens):
                warnings.append("Primair contact lijkt nog een zwakke of operationele mailbox.")
        if lead.primary_contact and not (
            lead.primary_contact.email or lead.primary_contact.linkedin_url or lead.primary_contact.phone
        ):
            warnings.append("Primair contact mist een bruikbaar outreachkanaal.")
        if lead.primary_contact and lead.primary_contact.role not in self.ALLOWED_PRIMARY_ROLES:
            warnings.append("Primaire contactrol lijkt zwak voor outreach.")
        if lead.primary_contact and lead.primary_contact.source_confirmations < 2:
            warnings.append("Primair contact is nog maar beperkt bronmatig bevestigd.")
        if lead.priority == "HIGH" and lead.fit_score < 75:
            warnings.append("Prioriteit is niet consistent met de leadscore.")
        if lead.priority == "LOW" and lead.fit_score >= 50:
            warnings.append("Prioriteit is lager dan de score suggereert.")
        if lead.reasoning_summary and lead.priority and lead.priority not in lead.reasoning_summary:
            warnings.append("Reasoning summary noemt de commerciële prioriteit niet expliciet.")
        if lead.fallback_contact and lead.fallback_contact.is_generic_inbox and not lead.fallback_contact.notes:
            warnings.append("Fallback-mailbox is aanwezig zonder motivatie.")
        if lead.primary_contact and lead.primary_contact.confidence_score < 0.6:
            warnings.append("Primair contact heeft lage confidence en moet handmatig worden gecontroleerd.")
        if (
            lead.primary_contact
            and lead.primary_contact.email
            and not lead.primary_contact.full_name
            and lead.primary_contact.is_generic_inbox
        ):
            warnings.append("Primair contact is alleen een fallback-mailbox zonder naam en vraagt handmatige review.")
        if (
            lead.primary_contact
            and not lead.primary_contact.email
            and lead.primary_contact.linkedin_url
            and lead.primary_contact.confidence_score < 0.75
        ):
            warnings.append("LinkedIn-only primair contact is nog te zwak bevestigd voor directe outreach.")
        if self._is_generic_outreach(lead):
            warnings.append("Outreach is nog te generiek en moet inhoudelijk scherper worden gemaakt.")

        lead.validation_warnings = warnings
        lead.validation_status = "passed" if not warnings else ("review" if len(warnings) <= 2 else "failed")
        lead.retry_recommendation = any(
            warning
            in warnings
            for warning in (
                "Geen verifieerbaar primair contact geselecteerd.",
                "Primair contact is een generieke mailbox en mag niet direct worden gebruikt.",
                "Essentiële eventvelden ontbreken.",
                "Primair contact mist een bruikbaar outreachkanaal.",
                "Primair contact is nog maar beperkt bronmatig bevestigd.",
                "Outreach is nog te generiek en moet inhoudelijk scherper worden gemaakt.",
            )
        )
        lead.qa_summary = (
            "Lead is door de QA-controle gekomen."
            if not warnings
            else f"QA markeerde {len(warnings)} aandachtspunt(en): {' '.join(warnings)}"
        )

        updated_state.leads[updated_state.current_lead_index] = lead.model_dump()
        updated_state.current_agent = self.name
        updated_state.validation_reports.append(
            {
                "agent": self.name,
                "lead_index": updated_state.current_lead_index,
                "validation_status": lead.validation_status,
                "validation_warnings": warnings,
                "retry_recommendation": lead.retry_recommendation,
            }
        )
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={
                "validation_status": lead.validation_status,
                "warning_count": len(warnings),
                "retry_recommendation": lead.retry_recommendation,
            },
        )

    def _is_generic_outreach(self, lead: LeadCandidate) -> bool:
        """Detect outreach drafts that still read too generic for live sales use."""
        body = (lead.draft_email_body or "").strip()
        if not body:
            return True
        lowered = body.lower()
        generic_phrases = (
            "wij maken video's",
            "wij helpen bedrijven met video",
            "laat maar weten",
            "ik stuur graag meer informatie",
        )
        has_cta = any(token in lowered for token in ("zullen we", "zal ik", "kan ik", "stuur ik je graag", "kort bellen"))
        mentions_event = lead.event_name.lower() in lowered if lead.event_name else False
        mentions_org = (lead.organization_name or "").lower() in lowered if lead.organization_name else False
        has_personalization = bool(lead.personalization_points)
        if len(body.split()) < 45:
            return True
        if not has_cta:
            return True
        if not (mentions_event or mentions_org or has_personalization):
            return True
        return any(phrase in lowered for phrase in generic_phrases)
