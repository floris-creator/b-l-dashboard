"""API router definitions."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.repositories.contact_candidate import ContactCandidateRepository
from app.repositories.event import EventRepository
from app.repositories.lead import LeadRepository
from app.repositories.outreach_draft import OutreachDraftRepository
from app.schemas.contact_candidate import ContactCandidateCreate, ContactCandidateRead
from app.schemas.discovery import DiscoverySourceReport
from app.schemas.event_record import EventCreate, EventRead
from app.schemas.health import HealthResponse
from app.schemas.lead_record import LeadCreate, LeadRead
from app.schemas.outreach_draft import OutreachDraftCreate, OutreachDraftRead
from app.schemas.operations import (
    GmailStatusResponse,
    LiveReadinessResponse,
    OperationsReportResponse,
    LiveSetupChecklistResponse,
    QueueRunResponse,
    QueueSnapshotResponse,
    ReplySyncResponse,
    ReviewDecisionRequest,
    ReviewDecisionResponse,
)
from app.schemas.pipeline import PipelineRunRequest, PipelineRunResponse
from app.schemas.research import ResearchTimingRequest, ResearchTimingResponse, VideoTypeWindow
from app.schemas.lead import LeadCandidate
from app.services.operations.service import OperationsService
from app.services.pipeline import LeadPipelineService
from app.services.research.service import ResearchService
from app.services.review.service import ReviewQueueService
from app.services.sending.service import SendingPreparationService

api_router = APIRouter()
research_service = ResearchService()
review_service = ReviewQueueService()
operations_service = OperationsService(review_service=review_service)
sending_service = SendingPreparationService()


@api_router.get("/health", response_model=HealthResponse, tags=["health"])
def healthcheck() -> HealthResponse:
    """Return a simple health payload for uptime checks."""
    return HealthResponse(status="ok")


@api_router.post("/pipeline/run", response_model=PipelineRunResponse, tags=["pipeline"])
def run_pipeline(request: PipelineRunRequest, db: Session = Depends(get_db)) -> PipelineRunResponse:
    """Run the day-2 event outreach pipeline, export leads and persist records."""
    return LeadPipelineService.build(db=db).run(request)


@api_router.post("/events", response_model=EventRead, status_code=status.HTTP_201_CREATED, tags=["events"])
def create_event(payload: EventCreate, db: Session = Depends(get_db)) -> EventRead:
    """Create an event record."""
    record = EventRepository(db).create(payload)
    db.commit()
    db.refresh(record)
    return EventRead.model_validate(record)


@api_router.get("/events", response_model=list[EventRead], tags=["events"])
def list_events(db: Session = Depends(get_db)) -> list[EventRead]:
    """List event records."""
    return [EventRead.model_validate(record) for record in EventRepository(db).list()]


@api_router.get("/events/{event_id}", response_model=EventRead, tags=["events"])
def get_event(event_id: int, db: Session = Depends(get_db)) -> EventRead:
    """Return a single event record."""
    record = EventRepository(db).get(event_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return EventRead.model_validate(record)


@api_router.post("/leads", response_model=LeadRead, status_code=status.HTTP_201_CREATED, tags=["leads"])
def create_lead(payload: LeadCreate, db: Session = Depends(get_db)) -> LeadRead:
    """Create a lead record."""
    record = LeadRepository(db).create(payload)
    db.commit()
    db.refresh(record)
    return LeadRead.model_validate(record)


@api_router.get("/leads", response_model=list[LeadRead], tags=["leads"])
def list_leads(db: Session = Depends(get_db)) -> list[LeadRead]:
    """List lead records."""
    return [LeadRead.model_validate(record) for record in LeadRepository(db).list()]


@api_router.get("/leads/{lead_id}", response_model=LeadRead, tags=["leads"])
def get_lead(lead_id: int, db: Session = Depends(get_db)) -> LeadRead:
    """Return a single lead record."""
    record = LeadRepository(db).get(lead_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    return LeadRead.model_validate(record)


@api_router.post(
    "/contact-candidates",
    response_model=ContactCandidateRead,
    status_code=status.HTTP_201_CREATED,
    tags=["contacts"],
)
def create_contact_candidate(
    payload: ContactCandidateCreate,
    db: Session = Depends(get_db),
) -> ContactCandidateRead:
    """Create a contact candidate record."""
    record = ContactCandidateRepository(db).create(payload)
    db.commit()
    db.refresh(record)
    return ContactCandidateRead.model_validate(record)


@api_router.get("/contact-candidates", response_model=list[ContactCandidateRead], tags=["contacts"])
def list_contact_candidates(db: Session = Depends(get_db)) -> list[ContactCandidateRead]:
    """List contact candidate records."""
    return [ContactCandidateRead.model_validate(record) for record in ContactCandidateRepository(db).list()]


@api_router.get("/contact-candidates/{contact_id}", response_model=ContactCandidateRead, tags=["contacts"])
def get_contact_candidate(contact_id: int, db: Session = Depends(get_db)) -> ContactCandidateRead:
    """Return a single contact candidate record."""
    record = ContactCandidateRepository(db).get(contact_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact candidate not found")
    return ContactCandidateRead.model_validate(record)


@api_router.post(
    "/outreach-drafts",
    response_model=OutreachDraftRead,
    status_code=status.HTTP_201_CREATED,
    tags=["outreach"],
)
def create_outreach_draft(payload: OutreachDraftCreate, db: Session = Depends(get_db)) -> OutreachDraftRead:
    """Create an outreach draft."""
    record = OutreachDraftRepository(db).create(payload)
    db.commit()
    db.refresh(record)
    return OutreachDraftRead.model_validate(record)


@api_router.get("/outreach-drafts", response_model=list[OutreachDraftRead], tags=["outreach"])
def list_outreach_drafts(db: Session = Depends(get_db)) -> list[OutreachDraftRead]:
    """List outreach drafts."""
    return [OutreachDraftRead.model_validate(record) for record in OutreachDraftRepository(db).list()]


@api_router.get("/outreach-drafts/{draft_id}", response_model=OutreachDraftRead, tags=["outreach"])
def get_outreach_draft(draft_id: int, db: Session = Depends(get_db)) -> OutreachDraftRead:
    """Return a single outreach draft."""
    record = OutreachDraftRepository(db).get(draft_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outreach draft not found")
    return OutreachDraftRead.model_validate(record)


@api_router.post("/research/timing", response_model=ResearchTimingResponse, tags=["research"])
def analyze_research_timing(payload: ResearchTimingRequest) -> ResearchTimingResponse:
    """Analyze outreach timing for a single event opportunity."""
    lead = LeadCandidate(
        event_name=payload.event_name,
        event_type=payload.event_type,
        event_date=payload.event_date,
        target_video_type=payload.target_video_type,
        summary=payload.summary,
    )
    enriched = research_service.enrich_event_context(lead)
    return ResearchTimingResponse(
        event_name=enriched.event_name,
        event_type=enriched.event_type,
        target_video_type=enriched.target_video_type,
        days_until_event=enriched.days_until_event,
        weeks_until_event=enriched.weeks_until_event,
        recommended_outreach_date=enriched.recommended_outreach_date,
        is_in_outreach_window=enriched.is_in_outreach_window,
        lead_temperature=enriched.lead_temperature,
        reasoning_summary=enriched.reasoning_summary or "",
    )


@api_router.get("/research/video-types", response_model=list[VideoTypeWindow], tags=["research"])
def list_video_type_windows() -> list[VideoTypeWindow]:
    """List supported video production timing windows."""
    return [
        VideoTypeWindow(video_type=video_type, min_weeks=minimum, max_weeks=maximum)
        for video_type, (minimum, maximum) in research_service.VIDEO_TYPE_TIMING_WEEKS.items()
    ]


@api_router.get("/discovery/source-report", response_model=list[DiscoverySourceReport], tags=["discovery"])
def get_discovery_source_report() -> list[DiscoverySourceReport]:
    """Return a compact live source report for discovery health."""
    return LeadPipelineService.build().discovery_service.get_live_source_report(include_benelux=False, prefer_cached=True)


@api_router.get("/operations/gmail-status", response_model=GmailStatusResponse, tags=["operations"])
def get_gmail_status() -> GmailStatusResponse:
    """Return Gmail readiness for live sending and reply tracking."""
    preflight = sending_service.run_gmail_preflight()
    settings = get_settings()
    return GmailStatusResponse(
        enabled=preflight.enabled,
        address=settings.gmail_address,
        auto_send=settings.gmail_auto_send,
        track_replies=settings.gmail_track_replies,
        ready_for_send=preflight.ready_for_send,
        ready_for_reply_tracking=preflight.ready_for_reply_tracking,
        tested_connections=preflight.tested_connections,
        errors=preflight.errors,
        warnings=preflight.warnings,
    )


@api_router.get("/operations/live-readiness", response_model=LiveReadinessResponse, tags=["operations"])
def get_live_readiness() -> LiveReadinessResponse:
    """Return a compact readiness report for live operations."""
    return operations_service.build_live_readiness()


@api_router.get("/operations/live-setup-checklist", response_model=LiveSetupChecklistResponse, tags=["operations"])
def get_live_setup_checklist() -> LiveSetupChecklistResponse:
    """Return a practical checklist for completing live setup."""
    return operations_service.build_live_setup_checklist()


@api_router.get("/operations/report", response_model=OperationsReportResponse, tags=["operations"])
def get_operations_report() -> OperationsReportResponse:
    """Return one combined operational report for live usage."""
    return operations_service.build_operations_report()


@api_router.get("/operations/queue", response_model=QueueSnapshotResponse, tags=["operations"])
def get_operations_queue() -> QueueSnapshotResponse:
    """Return the latest operational queue snapshot from the live export."""
    return operations_service.build_queue_snapshot()


@api_router.get("/operations/review-queue", response_model=list[ReviewDecisionResponse], tags=["operations"])
def list_review_queue() -> list[ReviewDecisionResponse]:
    """List saved review decisions."""
    return [
        ReviewDecisionResponse.model_validate(decision.model_dump())
        for decision in sorted(
            review_service.load_decisions().values(),
            key=lambda item: item.updated_at,
            reverse=True,
        )
    ]


@api_router.post("/operations/review-queue", response_model=ReviewDecisionResponse, tags=["operations"])
def save_review_queue_decision(payload: ReviewDecisionRequest) -> ReviewDecisionResponse:
    """Save a review decision for a lead."""
    record = review_service.save_decision(
        event_name=payload.event_name,
        organization_name=payload.organization_name,
        event_date=payload.event_date,
        decision=payload.decision,
        notes=payload.notes,
    )
    return ReviewDecisionResponse.model_validate(record.model_dump())


@api_router.post("/operations/process-send-queue", response_model=QueueRunResponse, tags=["operations"])
def process_send_queue() -> QueueRunResponse:
    """Process the approved live send queue."""
    return operations_service.process_send_queue()


@api_router.post("/operations/sync-replies", response_model=ReplySyncResponse, tags=["operations"])
def sync_replies() -> ReplySyncResponse:
    """Sync replies from Gmail tracking back into the latest live export."""
    return operations_service.sync_replies()
