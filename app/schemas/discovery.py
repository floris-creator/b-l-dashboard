"""Schemas for event discovery sources and normalization."""

from __future__ import annotations

from datetime import date as dt_date
from typing import Optional

from pydantic import BaseModel


class DiscoveredEvent(BaseModel):
    """Normalized event payload produced by discovery adapters."""

    name: str
    lead_type: str = "event lead"
    date: Optional[dt_date] = None
    end_date: Optional[dt_date] = None
    location: Optional[str] = None
    organizer: Optional[str] = None
    source_url: Optional[str] = None
    description: Optional[str] = None
    attendance: Optional[int] = None
    event_type: str = "business event"
    organizer_website: Optional[str] = None
    country: Optional[str] = None
    city: Optional[str] = None
    detail_source_path: Optional[str] = None
    source_name: Optional[str] = None
    niche: Optional[str] = None


class DiscoverySourceReport(BaseModel):
    """Compact rapport per discovery-bron voor live operations."""

    source_name: str
    status: str
    priority_tier: str = "standaard"
    default_enabled: bool = True
    raw_count: int
    filtered_count: int
    valid_count: int
    fetch_error_count: int = 0
    official_site_count: int = 0
    named_contact_count: int = 0
    usable_mail_count: int = 0
    draft_count: int = 0
    usable_count: int = 0
    sample_event_names: list[str] = []
    notes: Optional[str] = None
