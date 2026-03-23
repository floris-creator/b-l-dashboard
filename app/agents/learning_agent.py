"""Agent die eenvoudige leersignalen uit tracking samenvat."""

from __future__ import annotations

from datetime import datetime

from app.agents.base import AgentOutput, BaseAgent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.feedback.service import FeedbackService
from app.services.followup.service import FollowUpService
from app.services.learning.service import LearningSignalService
from app.services.tracking.service import ReplyTrackingEvent


class LearningAgent(BaseAgent):
    """Vat tracking-signalen samen voor optimalisatie van outreach."""

    name = "learning"

    def __init__(
        self,
        service: LearningSignalService,
        followup_service: FollowUpService | None = None,
        feedback_service: FeedbackService | None = None,
    ) -> None:
        super().__init__()
        self.service = service
        self.followup_service = followup_service or FollowUpService()
        self.feedback_service = feedback_service or FeedbackService()

    def run(self, state: PipelineState) -> AgentOutput:
        """Bouw learning-signalen op uit reply logs."""
        updated_state = state.model_copy(deep=True)
        lead = LeadCandidate.model_validate(updated_state.leads[updated_state.current_lead_index])
        self.logger.info(
            "running_learning",
            extra={"agent": self.name, "lead_index": updated_state.current_lead_index, "event": lead.event_name},
        )
        summary = self.service.summarize(
            [
                ReplyTrackingEvent(
                    lead_name=item["lead_name"],
                    event_type=item["event_type"],
                    timestamp=datetime.fromisoformat(item["timestamp"].replace("Z", "+00:00")),
                    metadata=item.get("metadata", {}),
                )
                for item in updated_state.reply_logs
                if item.get("lead_name") == lead.event_name and item.get("timestamp")
            ]
        )
        feedback = self.feedback_service.get_feedback_for_event(lead.event_name)
        summary = self.service.apply_feedback(summary, [item.label for item in feedback])
        lead.learning_summary = str(summary.get("next_step"))
        followup = self.followup_service.determine(lead)
        lead.follow_up_status = str(followup["follow_up_status"])
        lead.next_action = str(followup["next_action"])
        lead.follow_up_due_date = followup["follow_up_due_date"]
        updated_state.leads[updated_state.current_lead_index] = lead.model_dump()
        updated_state.learning_signals.append({"lead_name": lead.event_name, **summary})
        updated_state.current_agent = self.name
        return AgentOutput(
            agent_name=self.name,
            state=updated_state,
            metadata={
                "learning_summary": lead.learning_summary,
                "tracked_events": summary.get("total_events", 0),
                "follow_up_status": lead.follow_up_status,
                "feedback_labels": summary.get("feedback_labels", []),
            },
        )
