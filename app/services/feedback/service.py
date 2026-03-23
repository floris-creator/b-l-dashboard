"""Persistente feedbacklaag voor leads, contacten en e-mails."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from app.core.paths import FEEDBACK_QUEUE_PATH


class FeedbackRecord(BaseModel):
    """Menselijke feedback op een event, contact of outreach-mail."""

    feedback_key: str
    entity_type: str
    record_id: Optional[int] = None
    event_name: str
    organization_name: Optional[str] = None
    contact_name: Optional[str] = None
    email: Optional[str] = None
    label: str
    notes: str = ""
    updated_at: datetime


class FeedbackService:
    """Leest en schrijft compacte feedbackrecords voor learning en review."""

    def __init__(self, path: Path = FEEDBACK_QUEUE_PATH) -> None:
        self.path = path

    def build_key(
        self,
        *,
        entity_type: str,
        record_id: Optional[int],
        event_name: str,
        contact_name: Optional[str] = None,
    ) -> str:
        """Bouw een stabiele sleutel per feedbackdoel."""
        safe_event = (event_name or "").strip().lower()
        safe_contact = (contact_name or "").strip().lower()
        safe_id = str(record_id or "")
        return f"{entity_type}|{safe_id}|{safe_event}|{safe_contact}"

    def load_feedback(self) -> dict[str, FeedbackRecord]:
        """Laad alle opgeslagen feedbackrecords."""
        if not self.path.exists():
            return {}
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return {item["feedback_key"]: FeedbackRecord.model_validate(item) for item in raw}

    def save_feedback(
        self,
        *,
        entity_type: str,
        record_id: Optional[int],
        event_name: str,
        organization_name: Optional[str],
        label: str,
        notes: str = "",
        contact_name: Optional[str] = None,
        email: Optional[str] = None,
    ) -> FeedbackRecord:
        """Sla feedback op en overschrijf bestaande feedback voor hetzelfde doel."""
        records = self.load_feedback()
        feedback_key = self.build_key(
            entity_type=entity_type,
            record_id=record_id,
            event_name=event_name,
            contact_name=contact_name,
        )
        record = FeedbackRecord(
            feedback_key=feedback_key,
            entity_type=entity_type,
            record_id=record_id,
            event_name=event_name,
            organization_name=organization_name,
            contact_name=contact_name,
            email=email,
            label=label,
            notes=notes.strip(),
            updated_at=datetime.now(timezone.utc),
        )
        records[feedback_key] = record
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps([item.model_dump(mode="json") for item in records.values()], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return record

    def get_feedback_for_record(
        self,
        *,
        entity_type: str,
        record_id: Optional[int],
        event_name: str,
        contact_name: Optional[str] = None,
    ) -> Optional[FeedbackRecord]:
        """Haal feedback op voor één specifiek record."""
        key = self.build_key(
            entity_type=entity_type,
            record_id=record_id,
            event_name=event_name,
            contact_name=contact_name,
        )
        return self.load_feedback().get(key)

    def get_feedback_for_event(self, event_name: str) -> list[FeedbackRecord]:
        """Haal alle feedback op die hoort bij één event."""
        event_key = (event_name or "").strip().lower()
        return [record for record in self.load_feedback().values() if record.event_name.strip().lower() == event_key]
