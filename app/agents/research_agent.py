"""Agent responsible for research enrichment."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.research.service import ResearchService


class ResearchAgent(BaseAgent):
    """Deepens event and organization context."""

    name = "research"

    def __init__(self, service: ResearchService) -> None:
        super().__init__()
        self.service = service

    def run(self, state: PipelineState) -> AgentOutput:
        """Enrich the current lead with timing and research context."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_research",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )
        researched = self.service.enrich_event_context(lead)
        updated_state.leads[updated_state.current_lead_index] = researched.model_dump()
        updated_state.researched_entities.append(researched.model_dump())
        updated_state.current_agent = self.name
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={"event_name": lead.event_name},
        )
