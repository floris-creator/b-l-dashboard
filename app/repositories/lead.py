"""Repository for lead records."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.lead import Lead
from app.schemas.lead_record import LeadCreate


class LeadRepository:
    """CRUD access for leads."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, payload: LeadCreate) -> Lead:
        """Create and persist a lead."""
        lead = Lead(**payload.model_dump())
        self.db.add(lead)
        self.db.flush()
        self.db.refresh(lead)
        return lead

    def upsert(self, payload: LeadCreate) -> Lead:
        """Create or update a lead for the given event."""
        lead = self.db.scalar(select(Lead).where(Lead.event_id == payload.event_id))
        if lead is None:
            return self.create(payload)

        for key, value in payload.model_dump().items():
            if value is None or value == "" or value == []:
                continue
            setattr(lead, key, value)
        self.db.flush()
        self.db.refresh(lead)
        return lead

    def list(self) -> list[Lead]:
        """Return all leads ordered by score descending."""
        return list(self.db.scalars(select(Lead).order_by(Lead.lead_score.desc(), Lead.created_at.desc())))

    def get(self, lead_id: int) -> Optional[Lead]:
        """Return a single lead by id."""
        return self.db.get(Lead, lead_id)
