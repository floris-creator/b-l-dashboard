"""Pydantic schemas for outreach draft records."""

from __future__ import annotations

from typing import Optional

from app.schemas.common import CreatedAtReadMixin, ORMModel


class OutreachDraftBase(ORMModel):
    """Shared outreach draft fields."""

    event_id: int
    contact_id: Optional[int] = None
    channel: str
    subject: Optional[str] = None
    message: str
    personalization_points: Optional[str] = None
    workflow_status: str = "Niet verstuurd"


class OutreachDraftCreate(OutreachDraftBase):
    """Schema used to create an outreach draft."""


class OutreachDraftRead(OutreachDraftBase, CreatedAtReadMixin):
    """Schema returned for outreach drafts."""

    id: int
