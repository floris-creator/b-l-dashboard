"""Agent die outbound verzending voorbereidt."""

from __future__ import annotations

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.sending.service import SendingPreparationService


class SendingAgent(BaseAgent):
    """Bereidt een lead voor op veilige outbound verzending."""

    name = "sending"

    def __init__(self, service: SendingPreparationService) -> None:
        super().__init__()
        self.service = service

    def run(self, state: PipelineState) -> AgentOutput:
        """Maak een verzendvoorbereiding voor de huidige lead."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_sending",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )
        prepared = self.service.prepare_send(lead)
        lead.send_status = prepared.status
        lead.send_channel = prepared.channel
        lead.send_recipient = prepared.recipient
        lead.send_notes = prepared.notes
        lead.send_provider = prepared.provider
        lead.send_message_id = prepared.message_id
        lead.sent_at = prepared.sent_at
        updated_state.leads[updated_state.current_lead_index] = lead.model_dump()
        updated_state.sending_logs.append(
            {
                "lead_name": prepared.lead_name,
                "channel": prepared.channel,
                "recipient": prepared.recipient,
                "status": prepared.status,
                "notes": prepared.notes,
                "provider": prepared.provider,
                "message_id": prepared.message_id,
                "sent_at": prepared.sent_at.isoformat() if prepared.sent_at else None,
                "prepared_at": prepared.prepared_at.isoformat(),
            }
        )
        updated_state.current_agent = self.name
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={
                "send_status": prepared.status,
                "send_channel": prepared.channel,
                "send_provider": prepared.provider,
            },
        )
