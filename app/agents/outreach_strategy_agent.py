"""Agent that decides outreach strategy and timing."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.outreach.service import OutreachStrategyService


class OutreachStrategyAgent(BaseAgent):
    """Builds a strategy before copy generation."""

    name = "outreach_strategy"

    def __init__(self, service: OutreachStrategyService) -> None:
        super().__init__()
        self.service = service

    def run(self, state: PipelineState) -> AgentOutput:
        """Generate outreach timing and strategy context."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_outreach_strategy",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )
        strategized = self.service.build_strategy(lead)
        updated_state.leads[updated_state.current_lead_index] = strategized.model_dump()
        updated_state.timing_strategy = {
            "days_until_event": strategized.days_until_event,
            "weeks_until_event": strategized.weeks_until_event,
            "recommended_outreach_date": (
                strategized.recommended_outreach_date.isoformat() if strategized.recommended_outreach_date else None
            ),
            "is_in_outreach_window": strategized.is_in_outreach_window,
            "priority": strategized.priority,
            "lead_temperature": strategized.lead_temperature,
        }
        updated_state.current_agent = self.name
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata=updated_state.timing_strategy,
        )
