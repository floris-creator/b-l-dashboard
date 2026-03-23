"""Agent that scores whether an event fits the business."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.scoring.service import ScoringService


class EventQualificationAgent(BaseAgent):
    """Determines whether a lead is a good fit for event video work."""

    name = "event_qualification"

    def __init__(self, service: ScoringService) -> None:
        super().__init__()
        self.service = service

    def run(self, state: PipelineState) -> AgentOutput:
        """Attach commercial qualification and scoring."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_qualification",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )
        scored = self.service.score_lead(lead)
        updated_state.leads[updated_state.current_lead_index] = scored.model_dump()
        updated_state.qualified_events.append(scored.model_dump())
        updated_state.current_agent = self.name
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={"fit_score": scored.fit_score, "priority": scored.priority},
        )
