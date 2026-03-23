"""Repository for event records."""

from __future__ import annotations

from typing import Optional

from datetime import date

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.models.event import Event
from app.schemas.event_record import EventCreate


class EventRepository:
    """CRUD access for events."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, payload: EventCreate) -> Event:
        """Create and persist an event."""
        event = Event(**payload.model_dump())
        self.db.add(event)
        self.db.flush()
        self.db.refresh(event)
        return event

    def upsert(self, payload: EventCreate) -> Event:
        """Create a new event or update an existing matching record."""
        event = self.find_existing(
            name=payload.name,
            start_date=payload.start_date,
            organizer_name=payload.organizer_name,
            source_url=payload.source_url,
        )
        if event is None:
            return self.create(payload)

        for key, value in payload.model_dump().items():
            if value is None or value == "" or value == []:
                continue
            if key == "workflow_status":
                continue
            setattr(event, key, value)
        self.db.flush()
        self.db.refresh(event)
        return event

    def list(self) -> list[Event]:
        """Return all events ordered by most recent first."""
        return list(self.db.scalars(select(Event).order_by(Event.created_at.desc())))

    def get(self, event_id: int) -> Optional[Event]:
        """Return a single event by id."""
        return self.db.get(Event, event_id)

    def update_status(self, event_id: int, workflow_status: str) -> Optional[Event]:
        """Update only the workflow status of an event."""
        event = self.get(event_id)
        if event is None:
            return None
        event.workflow_status = workflow_status
        self.db.flush()
        self.db.refresh(event)
        return event

    def find_existing(
        self,
        *,
        name: str,
        start_date: Optional[date],
        organizer_name: Optional[str],
        source_url: Optional[str],
    ) -> Optional[Event]:
        """Find an existing event using source URL first, then natural identity."""
        if source_url:
            existing = self.db.scalar(select(Event).where(Event.source_url == source_url))
            if existing is not None:
                return existing

        conditions = [Event.name == name]
        if start_date is not None:
            conditions.append(Event.start_date == start_date)
        if organizer_name:
            conditions.append(Event.organizer_name == organizer_name)
        return self.db.scalar(select(Event).where(and_(*conditions)))
