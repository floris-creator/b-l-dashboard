"""Agent that researches outreach contacts."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.contacts.service import ContactIntelligenceService


class ContactIntelligenceAgent(BaseAgent):
    """Finds the most relevant marketing or event contacts."""

    name = "contact_intelligence"

    def __init__(self, service: ContactIntelligenceService) -> None:
        super().__init__()
        self.service = service

    def run(self, state: PipelineState) -> AgentOutput:
        """Attach ranked contact intelligence to the lead."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_contact_intelligence",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )
        enriched = self.service.find_contacts(lead)
        updated_state.leads[updated_state.current_lead_index] = enriched.model_dump()
        updated_state.contact_candidates.extend([contact.model_dump() for contact in enriched.contacts])
        updated_state.selected_contacts.extend(
            [
                contact.model_dump()
                for contact in [enriched.primary_contact, enriched.secondary_contact, enriched.fallback_contact]
                if contact is not None
            ]
        )
        updated_state.current_agent = self.name
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={
                "contact_count": len(enriched.contacts),
                "primary_contact": enriched.primary_contact.full_name if enriched.primary_contact else None,
            },
        )
