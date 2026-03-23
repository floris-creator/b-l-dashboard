"""Agent that discovers new events."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.pipeline_state import PipelineState
from app.services.discovery.service import DiscoveryService


class EventDiscoveryAgent(BaseAgent):
    """Collects candidate events from configured sources."""

    name = "event_discovery"

    def __init__(self, service: DiscoveryService) -> None:
        super().__init__()
        self.service = service

    def run(self, state: PipelineState) -> AgentOutput:
        """Discover raw events and normalize them into leads."""
        self.logger.info("running_event_discovery", extra={"agent": self.name})
        include_benelux = state.company_context.get("include_benelux", False)
        use_demo_source = state.company_context.get("use_demo_source", True)
        max_leads = int(state.company_context.get("max_leads", 25) or 25)
        discovery_prompt = state.company_context.get("discovery_prompt")
        discovered_events = (
            self.service.discover_demo_events(
                include_benelux=include_benelux,
                discovery_prompt=str(discovery_prompt) if discovery_prompt else None,
            )
            if use_demo_source
            else self.service.discover_events(
                include_benelux=include_benelux,
                discovery_prompt=str(discovery_prompt) if discovery_prompt else None,
            )
        )
        discovered_events = sorted(
            discovered_events,
            key=lambda event: (
                event.date is None,
                event.date,
                (event.name or "").lower(),
            ),
        )[:max_leads]
        leads = [self.service.normalizer.normalize(event) for event in discovered_events]

        updated_state = state.model_copy(deep=True)
        updated_state.raw_events = [event.model_dump() for event in discovered_events]
        updated_state.raw_leads = [lead.model_dump() for lead in leads]
        updated_state.discovered_entities = [event.model_dump() for event in discovered_events]
        updated_state.normalized_events = [lead.model_dump() for lead in leads]
        updated_state.leads = leads
        updated_state.current_agent = self.name
        updated_state.workflow_status = "running"

        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={
                "discovered_count": len(discovered_events),
                "use_demo_source": use_demo_source,
                "max_leads": max_leads,
                "discovery_prompt": discovery_prompt,
            },
        )
