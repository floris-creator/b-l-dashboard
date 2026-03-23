"""Schemas for research timing analysis."""

from __future__ import annotations

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field


class ResearchTimingRequest(BaseModel):
    """Input for event timing analysis."""

    event_name: str = "Untitled Event"
    event_type: str
    event_date: Optional[date] = None
    target_video_type: Optional[str] = None
    summary: Optional[str] = None


class ResearchTimingResponse(BaseModel):
    """Output of research timing analysis."""

    event_name: str
    event_type: str
    target_video_type: Optional[str] = None
    days_until_event: Optional[int] = None
    weeks_until_event: Optional[int] = None
    recommended_outreach_date: Optional[date] = None
    is_in_outreach_window: bool = False
    lead_temperature: str
    reasoning_summary: str


class VideoTypeWindow(BaseModel):
    """Booking window for a supported video type."""

    video_type: str
    min_weeks: int = Field(ge=0)
    max_weeks: int = Field(ge=0)
