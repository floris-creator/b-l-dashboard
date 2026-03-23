"""Schemas for commercial validation and sales-ready reporting."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class EventTypeValidationSummary(BaseModel):
    """Compact summary for one commercial event segment."""

    segment: str
    total_leads: int = 0
    official_site_count: int = 0
    named_contact_count: int = 0
    usable_mail_count: int = 0
    draft_count: int = 0
    review_or_better_count: int = 0
    strong_examples: list[str] = Field(default_factory=list)


class ShowcaseLead(BaseModel):
    """A single lead that is strong enough for a sales demo showcase."""

    event_name: str
    organization_name: Optional[str] = None
    segment: str
    city: Optional[str] = None
    event_date: Optional[str] = None
    source_name: Optional[str] = None
    website: Optional[str] = None
    contact_name: Optional[str] = None
    contact_role: Optional[str] = None
    contact_email: Optional[str] = None
    draft_subject: Optional[str] = None
    validation_status: str
    fit_score: float = 0.0


class CommercialValidationReport(BaseModel):
    """Sales-facing validation report derived from the latest live export."""

    generated_at: datetime
    export_name: str
    total_leads: int
    official_site_count: int
    named_contact_count: int
    usable_mail_count: int
    draft_count: int
    review_or_better_count: int
    strongest_segment: Optional[str] = None
    segment_summaries: list[EventTypeValidationSummary] = Field(default_factory=list)
    showcase_leads: list[ShowcaseLead] = Field(default_factory=list)
    validated_claims: list[str] = Field(default_factory=list)
    claim_cautions: list[str] = Field(default_factory=list)
