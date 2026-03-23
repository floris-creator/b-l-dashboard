"""Agent that drafts personalized outreach copy."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.outreach.service import OutreachCopyService


class OutreachCopyAgent(BaseAgent):
    """Creates email-ready outreach copy."""

    name = "outreach_copy"

    def __init__(self, service: OutreachCopyService) -> None:
        super().__init__()
        self.service = service

    def run(self, state: PipelineState) -> AgentOutput:
        """Generate personalized outreach drafts."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_outreach_copy",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )
        copied = self.service.generate_copy(lead)
        updated_state.leads[updated_state.current_lead_index] = copied.model_dump()
        updated_state.outreach_drafts.append(
            {
                "email_subject": copied.draft_email_subject,
                "email_body": copied.draft_email_body,
                "linkedin_message": copied.draft_linkedin_message,
                "personalization_points": copied.personalization_points,
            }
        )
        updated_state.current_agent = self.name
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={"draft_email_subject": copied.draft_email_subject},
        )
