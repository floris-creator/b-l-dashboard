"""Schemas voor operationele sales- en Gmail-status."""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel


class GmailStatusResponse(BaseModel):
    """Publieke status van Gmail-config en preflight."""

    enabled: bool
    address: Optional[str] = None
    auto_send: bool
    track_replies: bool
    ready_for_send: bool
    ready_for_reply_tracking: bool
    tested_connections: bool
    errors: list[str]
    warnings: list[str]


class LiveReadinessResponse(BaseModel):
    """Samenvattende readiness-check voor live salesgebruik."""

    app_mode: str
    export_name: Optional[str] = None
    live_export_available: bool
    total_leads: int
    approved_send_ready_count: int
    sent_count: int
    reply_count: int
    review_count: int
    gmail_address: Optional[str] = None
    gmail_ready_for_send: bool
    gmail_ready_for_reply_tracking: bool
    ready_for_live_operations: bool
    blockers: list[str]
    warnings: list[str]


class SetupChecklistItem(BaseModel):
    """Een concrete stap om live operations af te ronden."""

    key: str
    title: str
    status: str
    detail: str
    action: Optional[str] = None


class LiveSetupChecklistResponse(BaseModel):
    """Checklist om live modus en Gmail operationeel af te maken."""

    app_mode: str
    items: list[SetupChecklistItem]
    completed_count: int
    remaining_count: int


class OperationsReportResponse(BaseModel):
    """Gecombineerd operationeel overzicht voor live salesgebruik."""

    generated_at: datetime
    readiness: LiveReadinessResponse
    checklist: LiveSetupChecklistResponse
    queue: QueueSnapshotResponse


class ReviewDecisionRequest(BaseModel):
    """Input voor het opslaan van een reviewbeslissing."""

    event_name: str
    organization_name: Optional[str] = None
    event_date: Optional[str] = None
    decision: str
    notes: str = ""


class ReviewDecisionResponse(BaseModel):
    """Opgeslagen reviewbeslissing."""

    lead_key: str
    event_name: str
    organization_name: Optional[str] = None
    event_date: Optional[str] = None
    decision: str
    notes: str = ""
    updated_at: datetime


class QueueLeadRead(BaseModel):
    """Compacte operationele queueweergave voor een lead."""

    event_name: str
    organization_name: Optional[str] = None
    priority: Optional[str] = None
    review_status: str
    qa_status: str
    send_status: str
    tracking_status: str
    send_ready: bool
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    follow_up_status: Optional[str] = None
    next_action: Optional[str] = None
    follow_up_due_date: Optional[date] = None
    latest_reply_excerpt: Optional[str] = None


class QueueSnapshotResponse(BaseModel):
    """Operationele momentopname van de live queue."""

    export_name: Optional[str] = None
    total_leads: int
    send_ready_count: int
    sent_count: int
    reply_count: int
    review_count: int
    leads: list[QueueLeadRead]


class QueueRunResult(BaseModel):
    """Resultaat van een verwerkte queuelead."""

    event_name: str
    organization_name: Optional[str] = None
    review_status: Optional[str] = None
    send_status: str
    send_recipient: Optional[str] = None
    send_provider: Optional[str] = None
    sent_at: Optional[datetime] = None
    tracking_status: Optional[str] = None
    latest_tracking_event: Optional[str] = None
    latest_reply_excerpt: Optional[str] = None


class QueueRunResponse(BaseModel):
    """Samenvatting van een verzendqueue-run."""

    export_name: Optional[str] = None
    processed_count: int
    results: list[QueueRunResult]


class ReplySyncResponse(BaseModel):
    """Samenvatting van een reply-sync run."""

    export_name: Optional[str] = None
    synced_count: int
    results: list[QueueRunResult]
