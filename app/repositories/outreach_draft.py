"""Repository for outreach draft records."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.outreach_draft import OutreachDraft
from app.schemas.outreach_draft import OutreachDraftCreate


class OutreachDraftRepository:
    """CRUD access for outreach drafts."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, payload: OutreachDraftCreate) -> OutreachDraft:
        """Create and persist an outreach draft."""
        draft = OutreachDraft(**payload.model_dump())
        self.db.add(draft)
        self.db.flush()
        self.db.refresh(draft)
        return draft

    def upsert(self, payload: OutreachDraftCreate) -> OutreachDraft:
        """Create or update a draft for the same event/contact/channel."""
        draft = self.db.scalar(
            select(OutreachDraft).where(
                OutreachDraft.event_id == payload.event_id,
                OutreachDraft.contact_id == payload.contact_id,
                OutreachDraft.channel == payload.channel,
            )
        )
        if draft is None:
            return self.create(payload)

        for key, value in payload.model_dump().items():
            if value is None or value == "" or value == []:
                continue
            if key == "workflow_status":
                continue
            setattr(draft, key, value)
        self.db.flush()
        self.db.refresh(draft)
        return draft

    def list(self) -> list[OutreachDraft]:
        """Return outreach drafts ordered by newest first."""
        return list(self.db.scalars(select(OutreachDraft).order_by(OutreachDraft.created_at.desc())))

    def get(self, draft_id: int) -> Optional[OutreachDraft]:
        """Return a single outreach draft by id."""
        return self.db.get(OutreachDraft, draft_id)

    def update_status(self, draft_id: int, workflow_status: str) -> Optional[OutreachDraft]:
        """Update only the workflow status of an outreach draft."""
        draft = self.get(draft_id)
        if draft is None:
            return None
        draft.workflow_status = workflow_status
        self.db.flush()
        self.db.refresh(draft)
        return draft
