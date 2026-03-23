"""Pydantic schemas for lead database records."""

from __future__ import annotations

from datetime import date
from typing import Optional

from app.schemas.common import CreatedAtReadMixin, ORMModel


class LeadBase(ORMModel):
    """Shared lead fields."""

    event_id: int
    lead_score: float = 0.0
    priority: Optional[str] = None
    lead_temperature: Optional[str] = None
    days_until_event: Optional[int] = None
    weeks_until_event: Optional[int] = None
    recommended_outreach_date: Optional[date] = None
    is_in_outreach_window: bool = False
    reasoning_summary: Optional[str] = None


class LeadCreate(LeadBase):
    """Schema used to create a lead."""


class LeadRead(LeadBase, CreatedAtReadMixin):
    """Schema returned for lead reads."""

    id: int
