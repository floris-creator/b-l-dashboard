"""Agent die tracking klaarmaakt voor outbound opvolging."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.tracking.service import ReplyTrackingService


class ReplyTrackerAgent(BaseAgent):
    """Registreert dat een lead klaarstaat voor monitoring en feedback."""

    name = "reply_tracker"

    def __init__(self, service: ReplyTrackingService) -> None:
        super().__init__()
        self.service = service

    def run(self, state: PipelineState) -> AgentOutput:
        """Maak een tracking-entry voor de huidige lead."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_reply_tracker",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )
        event = None
        if lead.send_status == "sent" and lead.send_channel == "email":
            event = self.service.check_gmail_reply(lead.event_name, lead.send_recipient, lead.send_message_id)

        if event is None and lead.send_status in {"ready", "review", "sent"}:
            event = self.service.build_monitoring_event(lead.event_name, lead.send_recipient, lead.send_channel or "email")

        if event is not None:
            updated_state.reply_logs.append(
                {
                    "lead_name": event.lead_name,
                    "event_type": event.event_type,
                    "timestamp": event.timestamp.isoformat(),
                    "metadata": event.metadata,
                }
            )
            if event.event_type == "replied":
                lead.tracking_status = "reply_ontvangen"
                lead.latest_reply_excerpt = str(event.metadata.get("reply_excerpt", "")) or None
            else:
                lead.tracking_status = "monitoring_ready"
            lead.latest_tracking_event = event.event_type
        else:
            lead.tracking_status = "blocked"
            lead.latest_tracking_event = None
            lead.latest_reply_excerpt = None
        updated_state.leads[updated_state.current_lead_index] = lead.model_dump()
        updated_state.current_agent = self.name
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={"tracking_status": lead.tracking_status, "latest_tracking_event": lead.latest_tracking_event},
        )
