"""Schemas used by the multi-agent workflow."""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field


class ContactInsight(BaseModel):
    """A researched contact relevant to outreach."""

    full_name: Optional[str] = None
    role: Optional[str] = None
    company: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None
    source: Optional[str] = None
    source_type: Optional[str] = None
    confidence_label: str = "low"
    confidence_score: float = 0.0
    relevance_score: float = 0.0
    verification_notes: Optional[str] = None
    notes: Optional[str] = None
    source_confirmations: int = 1
    is_generic_inbox: bool = False


class LeadCandidate(BaseModel):
    """A qualified event enriched for outreach."""

    event_name: str
    event_type: str
    lead_type: str = "event lead"
    niche: Optional[str] = None
    discovery_reason: Optional[str] = None
    organization_name: Optional[str] = None
    organization_website: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    event_date: Optional[date] = None
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    detail_source_path: Optional[str] = None
    location_latitude: Optional[float] = None
    location_longitude: Optional[float] = None
    distance_km: Optional[float] = None
    proximity_label: Optional[str] = None
    location_resolution_status: Optional[str] = None
    summary: Optional[str] = None
    research_summary: Optional[str] = None
    content_signals: list[str] = Field(default_factory=list)
    visual_quality_assessment: Optional[str] = None
    opportunity_summary: Optional[str] = None
    service_fit_hypothesis: Optional[str] = None
    service_fit: Optional[str] = None
    target_video_type: Optional[str] = None
    event_classification: Optional[str] = None
    estimated_attendance: Optional[int] = None
    ticket_price: Optional[float] = None
    has_sponsors: bool = False
    has_previous_video: bool = False
    marketing_signals: list[str] = Field(default_factory=list)
    website_quality: str = "unknown"
    budget_tier: Optional[str] = None
    priority: Optional[str] = None
    initial_score: float = 0.0
    fit_score: float = 0.0
    timing_score: float = 0.0
    timing_status: str = "review"
    days_until_event: Optional[int] = None
    weeks_until_event: Optional[int] = None
    recommended_outreach_date: Optional[date] = None
    is_in_outreach_window: bool = False
    lead_temperature: str = "cold"
    qualification_notes: Optional[str] = None
    qualification_reasoning: Optional[str] = None
    reasoning_summary: Optional[str] = None
    outreach_angle: Optional[str] = None
    outreach_subject: Optional[str] = None
    outreach_draft: Optional[str] = None
    draft_email_subject: Optional[str] = None
    draft_email_body: Optional[str] = None
    draft_linkedin_message: Optional[str] = None
    personalization_points: list[str] = Field(default_factory=list)
    contacts: list[ContactInsight] = Field(default_factory=list)
    primary_contact: Optional[ContactInsight] = None
    secondary_contact: Optional[ContactInsight] = None
    fallback_contact: Optional[ContactInsight] = None
    contact_research_summary: Optional[str] = None
    validation_status: str = "pending"
    validation_warnings: list[str] = Field(default_factory=list)
    qa_summary: Optional[str] = None
    retry_recommendation: bool = False
    send_status: str = "pending"
    send_channel: Optional[str] = None
    send_recipient: Optional[str] = None
    send_notes: Optional[str] = None
    send_provider: Optional[str] = None
    send_message_id: Optional[str] = None
    sent_at: Optional[datetime] = None
    tracking_status: str = "pending"
    latest_tracking_event: Optional[str] = None
    latest_reply_excerpt: Optional[str] = None
    learning_summary: Optional[str] = None
    follow_up_status: str = "pending"
    next_action: Optional[str] = None
    follow_up_due_date: Optional[date] = None


class WeeklyLeadExport(BaseModel):
    """Serializable weekly export payload."""

    generated_at: datetime
    lead_batch_name: str
    leads: list[LeadCandidate]
    workflow_trace: list[dict[str, object]] = Field(default_factory=list)
