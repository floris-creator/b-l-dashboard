"""Tests for the LangGraph multi-agent workflow."""

from app.schemas.lead import LeadCandidate
from app.schemas.pipeline_state import PipelineState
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
from app.agents.supervisor_agent import SupervisorAgent
from app.agents.workflow import build_lead_workflow
from app.services.contacts.service import ContactIntelligenceService
from app.services.discovery.service import DiscoveryService
from app.services.learning.service import LearningSignalService
from app.services.outreach.service import OutreachCopyService, OutreachStrategyService
from app.services.research.service import ResearchService
from app.services.scoring.service import ScoringService
from app.services.sending.service import SendingPreparationService
from app.services.tracking.service import ReplyTrackingService


def test_langgraph_workflow_runs_end_to_end() -> None:
    """Workflow should process discovered leads through all specialist agents."""
    supervisor = SupervisorAgent(
        discovery_agent=EventDiscoveryAgent(DiscoveryService()),
        research_agent=ResearchAgent(ResearchService()),
        qualification_agent=EventQualificationAgent(ScoringService()),
        contact_agent=ContactIntelligenceAgent(ContactIntelligenceService()),
        strategy_agent=OutreachStrategyAgent(OutreachStrategyService()),
        copy_agent=OutreachCopyAgent(OutreachCopyService()),
        qa_agent=QAAgent(),
        sending_agent=SendingAgent(SendingPreparationService()),
        reply_tracker_agent=ReplyTrackerAgent(ReplyTrackingService()),
        learning_agent=LearningAgent(LearningSignalService()),
    )
    workflow = build_lead_workflow(supervisor)
    initial_state = supervisor.initialize_state({"include_benelux": True, "max_leads": 2})

    result = workflow.invoke(initial_state, config={"recursion_limit": 200})

    assert result["workflow_status"] == "completed"
    assert len(result["leads"]) >= 1
    first_lead = result["leads"][0]
    assert first_lead["reasoning_summary"]
    assert first_lead["priority"] is not None
    assert first_lead["draft_email_body"]
    assert first_lead["send_status"] in {"ready", "review", "blocked"}
    assert first_lead["tracking_status"] in {"monitoring_ready", "blocked", "pending"}
    assert len(result["validation_reports"]) >= 9


def test_supervisor_routes_generic_outreach_back_to_copy() -> None:
    """QA warnings about generic outreach should reroute to the copy agent."""
    supervisor = SupervisorAgent(
        discovery_agent=EventDiscoveryAgent(DiscoveryService()),
        research_agent=ResearchAgent(ResearchService()),
        qualification_agent=EventQualificationAgent(ScoringService()),
        contact_agent=ContactIntelligenceAgent(ContactIntelligenceService()),
        strategy_agent=OutreachStrategyAgent(OutreachStrategyService()),
        copy_agent=OutreachCopyAgent(OutreachCopyService()),
        qa_agent=QAAgent(),
        sending_agent=SendingAgent(SendingPreparationService()),
        reply_tracker_agent=ReplyTrackerAgent(ReplyTrackingService()),
        learning_agent=LearningAgent(LearningSignalService()),
    )
    lead = LeadCandidate(
        event_name="Retail Future Live",
        event_type="congress",
        validation_warnings=["Outreach is nog te generiek en moet inhoudelijk scherper worden gemaakt."],
        retry_recommendation=True,
    )
    state = PipelineState(
        leads=[lead.model_dump()],
        current_lead_index=0,
        current_agent="qa",
        next_agent="qa",
        workflow_status="running",
    )

    updated = supervisor.handle_validation(state, failed_agent="qa")

    assert updated.next_agent == "outreach_copy"
