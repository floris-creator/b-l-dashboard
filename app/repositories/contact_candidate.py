"""Repository for contact candidate records."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models.contact_candidate import ContactCandidate
from app.schemas.contact_candidate import ContactCandidateCreate


class ContactCandidateRepository:
    """CRUD access for contact candidates."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, payload: ContactCandidateCreate) -> ContactCandidate:
        """Create and persist a contact candidate."""
        record = ContactCandidate(**payload.model_dump())
        self.db.add(record)
        self.db.flush()
        self.db.refresh(record)
        return record

    def upsert(self, payload: ContactCandidateCreate) -> ContactCandidate:
        """Create or update a contact candidate without duplicating the same person."""
        record = self.find_existing(payload)
        if record is None:
            return self.create(payload)

        for key, value in payload.model_dump().items():
            if value is None or value == "" or value == []:
                continue
            if key == "workflow_status":
                continue
            setattr(record, key, value)
        self.db.flush()
        self.db.refresh(record)
        return record

    def list(self) -> list[ContactCandidate]:
        """Return all contacts ordered by highest relevance first."""
        return list(
            self.db.scalars(
                select(ContactCandidate).order_by(
                    ContactCandidate.is_primary.desc(),
                    ContactCandidate.relevance_score.desc(),
                    ContactCandidate.id.desc(),
                )
            )
        )

    def get(self, contact_id: int) -> Optional[ContactCandidate]:
        """Return a single contact candidate by id."""
        return self.db.get(ContactCandidate, contact_id)

    def update_status(self, contact_id: int, workflow_status: str) -> Optional[ContactCandidate]:
        """Update only the workflow status of a contact."""
        record = self.get(contact_id)
        if record is None:
            return None
        record.workflow_status = workflow_status
        self.db.flush()
        self.db.refresh(record)
        return record

    def find_existing(self, payload: ContactCandidateCreate) -> Optional[ContactCandidate]:
        """Find an existing contact candidate for the same event."""
        conditions = [ContactCandidate.event_id == payload.event_id]
        identity = []
        if payload.email:
            identity.append(ContactCandidate.email == payload.email)
        if payload.linkedin_url:
            identity.append(ContactCandidate.linkedin_url == payload.linkedin_url)
        if payload.full_name and payload.role:
            identity.append(
                and_(ContactCandidate.full_name == payload.full_name, ContactCandidate.role == payload.role)
            )
        if not identity:
            return None
        return self.db.scalar(select(ContactCandidate).where(and_(*conditions, or_(*identity))))
