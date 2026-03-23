"""Pydantic schemas for contact candidate records."""

from __future__ import annotations

from typing import Optional

from app.schemas.common import ORMModel


class ContactCandidateBase(ORMModel):
    """Shared contact candidate fields."""

    event_id: int
    full_name: Optional[str] = None
    role: Optional[str] = None
    company: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    linkedin_url: Optional[str] = None
    source_url: Optional[str] = None
    source_type: Optional[str] = None
    confidence_score: float = 0.0
    relevance_score: float = 0.0
    verification_notes: Optional[str] = None
    is_primary: bool = False
    workflow_status: str = "Nieuw"


class ContactCandidateCreate(ContactCandidateBase):
    """Schema used to create a contact candidate."""


class ContactCandidateRead(ContactCandidateBase):
    """Schema returned for a contact candidate."""

    id: int
