"""Schemas for pipeline execution endpoints."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.contact_candidate import ContactCandidateRead
from app.schemas.event_record import EventRead
from app.schemas.lead import WeeklyLeadExport
from app.schemas.lead_record import LeadRead
from app.schemas.outreach_draft import OutreachDraftRead


class PipelineRunRequest(BaseModel):
    """Request payload for running the lead pipeline."""

    batch_name: str = "weekly-event-outreach"
    use_demo_source: bool = True
    include_benelux: bool = False
    max_leads: int = Field(default=25, ge=1, le=100)
    discovery_prompt: Optional[str] = None


class PipelineRunResponse(BaseModel):
    """Response payload for a pipeline execution."""

    batch_name: str
    export_path: str
    lead_count: int
    persisted_events: list[EventRead] = Field(default_factory=list)
    persisted_leads: list[LeadRead] = Field(default_factory=list)
    persisted_contacts: list[ContactCandidateRead] = Field(default_factory=list)
    persisted_outreach_drafts: list[OutreachDraftRead] = Field(default_factory=list)
    payload: WeeklyLeadExport
