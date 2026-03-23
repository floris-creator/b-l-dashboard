"""End-to-end pipeline service for event outreach intelligence."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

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
from app.core.logging import get_logger
from app.schemas.lead import LeadCandidate, WeeklyLeadExport
from app.schemas.pipeline import PipelineRunRequest, PipelineRunResponse
from app.services.contacts.service import ContactIntelligenceService
from app.services.discovery.service import DiscoveryService
from app.services.exports.service import ExportService
from app.services.outreach.service import OutreachCopyService, OutreachStrategyService
from app.services.persistence import PipelinePersistenceService
from app.services.research.service import ResearchService
from app.services.scoring.service import ScoringService
from app.services.sending.service import SendingPreparationService
from app.services.tracking.service import ReplyTrackingService
from app.services.learning.service import LearningSignalService


@dataclass
class LeadPipelineService:
    """Builds and runs the initial day-1 lead pipeline."""

    discovery_service: DiscoveryService
    export_service: ExportService
    db: Optional[Session] = None

    def __post_init__(self) -> None:
        self.logger = get_logger(self.__class__.__name__)

    @classmethod
    def build(cls, db: Optional[Session] = None) -> "LeadPipelineService":
        """Construct a pipeline service with default dependencies."""
        return cls(discovery_service=DiscoveryService(), export_service=ExportService(), db=db)

    def run(self, request: PipelineRunRequest) -> PipelineRunResponse:
        """Run the full workflow and export the resulting lead list."""
        self.logger.info(
            "pipeline_run_started",
            extra={
                "batch_name": request.batch_name,
                "max_leads": request.max_leads,
                "use_demo_source": request.use_demo_source,
                "include_benelux": request.include_benelux,
                "discovery_prompt": request.discovery_prompt,
            },
        )
        supervisor = self._build_supervisor()
        workflow = build_lead_workflow(supervisor)
        initial_state = supervisor.initialize_state(
            {
                "include_benelux": request.include_benelux,
                "max_leads": request.max_leads,
                "use_demo_source": request.use_demo_source,
                "discovery_prompt": request.discovery_prompt,
            }
        )
        recursion_limit = max(200, request.max_leads * 40)
        result = workflow.invoke(initial_state, config={"recursion_limit": recursion_limit})
        processed_leads = [
            LeadCandidate.model_validate(lead) if isinstance(lead, dict) else lead
            for lead in result["leads"][: request.max_leads]
        ]
        payload, export_paths = self.export_service.export_weekly_leads(
            request.batch_name,
            processed_leads,
            workflow_trace=result.get("validation_reports", []),
        )
        persisted_events = []
        persisted_leads = []
        persisted_contacts = []
        persisted_outreach_drafts = []
        if self.db is not None:
            persistence = PipelinePersistenceService(self.db)
            (
                persisted_events,
                persisted_leads,
                persisted_contacts,
                persisted_outreach_drafts,
            ) = persistence.persist_batch(processed_leads)
        self.logger.info(
            "pipeline_run_completed",
            extra={
                "batch_name": request.batch_name,
                "lead_count": len(processed_leads),
                "persisted_events": len(persisted_events),
                "persisted_contacts": len(persisted_contacts),
            },
        )
        return PipelineRunResponse(
            batch_name=request.batch_name,
            export_path=export_paths["csv"].as_posix(),
            lead_count=len(processed_leads),
            persisted_events=persisted_events,
            persisted_leads=persisted_leads,
            persisted_contacts=persisted_contacts,
            persisted_outreach_drafts=persisted_outreach_drafts,
            payload=WeeklyLeadExport.model_validate(payload),
        )

    def _build_supervisor(self) -> SupervisorAgent:
        """Create the supervised agent pipeline."""
        return SupervisorAgent(
            discovery_agent=EventDiscoveryAgent(self.discovery_service),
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
