"""Supervisor agent that coordinates the workflow."""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.base import AgentOutput
from app.agents.contact_intelligence_agent import ContactIntelligenceAgent
from app.agents.event_discovery_agent import EventDiscoveryAgent
from app.agents.event_qualification_agent import EventQualificationAgent
from app.agents.learning_agent import LearningAgent
from app.agents.outreach_copy_agent import OutreachCopyAgent
from app.agents.outreach_strategy_agent import OutreachStrategyAgent
from app.agents.qa_agent import QAAgent
from app.agents.reply_tracker_agent import ReplyTrackerAgent
from app.agents.research_agent import ResearchAgent
from app.agents.sending_agent import SendingAgent
from app.core.logging import get_logger
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState


@dataclass
class SupervisorAgent:
    """Coordinates agent order, retries and validation."""

    discovery_agent: EventDiscoveryAgent
    research_agent: ResearchAgent
    qualification_agent: EventQualificationAgent
    contact_agent: ContactIntelligenceAgent
    strategy_agent: OutreachStrategyAgent
    copy_agent: OutreachCopyAgent
    qa_agent: QAAgent
    sending_agent: SendingAgent
    reply_tracker_agent: ReplyTrackerAgent
    learning_agent: LearningAgent

    def __post_init__(self) -> None:
        self.logger = get_logger(self.__class__.__name__)

    def initialize_state(self, company_context: dict[str, object] | None = None) -> PipelineState:
        """Create the initial workflow state."""
        context = company_context or {}
        return PipelineState(
            company_context=context,
            niche_context={
                "bedrijf": "B&L Productions",
                "diensten": [
                    "event aftermovies",
                    "event videoproductie",
                    "social media content",
                    "corporate event video",
                    "bedrijfsfilms",
                    "fotografie",
                ],
                "kernvraag": (
                    "Is dit een lead waarvoor B&L Productions met video, eventcontent "
                    "of fotografie duidelijke commerciële waarde kan leveren?"
                ),
            },
            next_agent="event_discovery",
            workflow_status="running",
        )

    def agent_sequence(self) -> list[str]:
        """Return the ordered agent sequence."""
        return [
            "event_discovery",
            "research",
            "event_qualification",
            "contact_intelligence",
            "outreach_strategy",
            "outreach_copy",
            "qa",
            "sending",
            "reply_tracker",
            "learning",
        ]

    def get_agent(self, agent_name: str):
        """Map an agent name to an implementation."""
        mapping = {
            "event_discovery": self.discovery_agent,
            "research": self.research_agent,
            "event_qualification": self.qualification_agent,
            "contact_intelligence": self.contact_agent,
            "outreach_strategy": self.strategy_agent,
            "outreach_copy": self.copy_agent,
            "qa": self.qa_agent,
            "sending": self.sending_agent,
            "reply_tracker": self.reply_tracker_agent,
            "learning": self.learning_agent,
        }
        return mapping[agent_name]

    def record_output(self, output: AgentOutput) -> PipelineState:
        """Record agent output in validation reports."""
        state = output.state.model_copy(deep=True)
        state.validation_reports.append(
            {
                "agent": output.agent_name,
                "status": output.status,
                "metadata": output.metadata,
                "lead_index": state.current_lead_index,
            }
        )
        return state

    def determine_next_agent(self, state: PipelineState) -> str:
        """Determine which agent should run next."""
        current = state.current_agent
        if current == "event_discovery":
            return "research" if state.leads else "done"

        current_sequence = self.agent_sequence()[1:]
        current_pos = current_sequence.index(current)
        if current_pos < len(current_sequence) - 1:
            return current_sequence[current_pos + 1]

        if state.current_lead_index < len(state.leads) - 1:
            return "research"
        return "done"

    def validate_current_output(self, state: PipelineState) -> tuple[bool, str | None]:
        """Validate the current lead after each agent and optionally request a rerun."""
        if not state.leads:
            return True, None

        lead = LeadCandidate.model_validate(state.leads[state.current_lead_index])
        if state.current_agent == "research" and lead.reasoning_summary is None:
            return False, "research"
        if state.current_agent == "event_qualification" and (lead.priority is None or lead.fit_score <= 0):
            return False, "event_qualification"
        if state.current_agent == "contact_intelligence" and lead.primary_contact is None:
            return False, "contact_intelligence"
        if state.current_agent == "outreach_strategy" and lead.recommended_outreach_date is None:
            return False, "outreach_strategy"
        if state.current_agent == "outreach_copy" and (lead.draft_email_body is None or lead.draft_linkedin_message is None):
            return False, "outreach_copy"
        if state.current_agent == "qa" and lead.retry_recommendation:
            return False, self._qa_retry_target(lead)
        if state.current_agent == "sending" and lead.send_status == "pending":
            return False, "sending"
        if state.current_agent == "reply_tracker" and lead.tracking_status == "pending":
            return False, "reply_tracker"
        if state.current_agent == "learning" and not lead.learning_summary:
            return False, "learning"
        return True, None

    def _qa_retry_target(self, lead: LeadCandidate) -> str:
        """Send QA failures back to the most relevant specialist step."""
        warnings = [warning.lower() for warning in lead.validation_warnings]
        if any("outreach" in warning for warning in warnings):
            return "outreach_copy"
        if any(
            token in warning
            for warning in warnings
            for token in ("contact", "mailbox", "outreachkanaal", "bronmatig bevestigd")
        ):
            return "contact_intelligence"
        if any(token in warning for warning in warnings for token in ("reasoning", "leadscore", "prioriteit")):
            return "event_qualification"
        return "contact_intelligence"

    def handle_validation(self, state: PipelineState, failed_agent: str | None) -> PipelineState:
        """Either rerun an agent or advance to the next state."""
        updated_state = state.model_copy(deep=True)
        valid, failing_agent = self.validate_current_output(updated_state)
        if valid:
            if updated_state.current_agent == "learning":
                if updated_state.current_lead_index < len(updated_state.leads) - 1:
                    updated_state.current_lead_index += 1
                    updated_state.next_agent = "research"
                else:
                    updated_state.next_agent = "done"
            else:
                updated_state.next_agent = self.determine_next_agent(updated_state)
            if updated_state.next_agent == "done":
                updated_state.workflow_status = "completed"
            return updated_state

        agent_to_retry = failing_agent or failed_agent or updated_state.current_agent
        retry_count = updated_state.retry_counts.get(agent_to_retry, 0)
        if retry_count < updated_state.max_retries:
            updated_state.retry_counts[agent_to_retry] = retry_count + 1
            updated_state.next_agent = agent_to_retry
            self.logger.info("rerunning_agent", extra={"agent": agent_to_retry, "retry_count": retry_count + 1})
            return updated_state

        updated_state.validation_reports.append(
            {
                "agent": agent_to_retry,
                "status": "failed_validation",
                "lead_index": updated_state.current_lead_index,
            }
        )
        if updated_state.current_agent == "learning":
            if updated_state.current_lead_index < len(updated_state.leads) - 1:
                updated_state.current_lead_index += 1
                updated_state.next_agent = "research"
            else:
                updated_state.next_agent = "done"
        else:
            updated_state.next_agent = self.determine_next_agent(updated_state)
        if updated_state.next_agent == "done":
            updated_state.workflow_status = "completed"
        return updated_state
