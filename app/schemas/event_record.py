"""Pydantic schemas for event database records."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Optional

from app.schemas.common import ORMModel, TimestampReadMixin


class EventBase(ORMModel):
    """Shared event fields."""

    name: str
    type: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    location: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    distance_km: Optional[float] = None
    proximity_label: Optional[str] = None
    organizer_name: Optional[str] = None
    organizer_website: Optional[str] = None
    source_url: Optional[str] = None
    estimated_attendance: Optional[int] = None
    description: Optional[str] = None
    ticket_price: Optional[Decimal] = None
    has_sponsors: bool = False
    has_previous_video: bool = False
    marketing_signal: Optional[str] = None
    estimated_budget_tier: Optional[str] = None
    workflow_status: str = "Nieuw"


class EventCreate(EventBase):
    """Schema used to create an event."""


class EventRead(EventBase, TimestampReadMixin):
    """Schema returned for event reads."""

    id: int
