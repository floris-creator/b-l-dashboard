"""Persistente review-queue voor live leads."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
from pydantic import BaseModel

from app.core.paths import REVIEW_QUEUE_PATH
from app.schemas.lead import LeadCandidate


class ReviewDecision(BaseModel):
    """Beslissing van een menselijke reviewer voor een lead."""

    lead_key: str
    event_name: str
    organization_name: Optional[str] = None
    event_date: Optional[str] = None
    decision: str = "pending"
    notes: str = ""
    updated_at: datetime


class ReviewQueueService:
    """Leest en schrijft reviewbeslissingen voor dashboard en verzendqueue."""

    def __init__(self, path: Path = REVIEW_QUEUE_PATH) -> None:
        self.path = path

    def build_key(
        self,
        event_name: str,
        organization_name: Optional[str] = None,
        event_date: Optional[str] = None,
    ) -> str:
        """Bouw een stabiele sleutel voor een lead."""
        safe_name = (event_name or "").strip().lower()
        safe_org = (organization_name or "").strip().lower()
        safe_date = (event_date or "").strip()
        return f"{safe_name}|{safe_org}|{safe_date}"

    def build_key_for_lead(self, lead: LeadCandidate) -> str:
        """Bouw een sleutel op basis van een leadmodel."""
        event_date = lead.event_date.isoformat() if lead.event_date else None
        return self.build_key(lead.event_name, lead.organization_name, event_date)

    def load_decisions(self) -> dict[str, ReviewDecision]:
        """Laad alle opgeslagen reviewbeslissingen."""
        if not self.path.exists():
            return {}
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return {item["lead_key"]: ReviewDecision.model_validate(item) for item in raw}

    def save_decision(
        self,
        event_name: str,
        organization_name: Optional[str],
        event_date: Optional[str],
        decision: str,
        notes: str = "",
    ) -> ReviewDecision:
        """Sla een beslissing op en overschrijf bestaande state voor dezelfde lead."""
        decisions = self.load_decisions()
        lead_key = self.build_key(event_name, organization_name, event_date)
        record = ReviewDecision(
            lead_key=lead_key,
            event_name=event_name,
            organization_name=organization_name,
            event_date=event_date,
            decision=decision,
            notes=notes.strip(),
            updated_at=datetime.now(timezone.utc),
        )
        decisions[lead_key] = record
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps([item.model_dump(mode="json") for item in decisions.values()], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return record

    def enrich_dataframe(self, dataframe: pd.DataFrame) -> pd.DataFrame:
        """Voeg reviewvelden toe aan een export dataframe."""
        decisions = self.load_decisions()
        enriched = dataframe.copy()
        review_status: list[str] = []
        review_notes: list[str] = []
        review_updated_at: list[str] = []
        send_ready: list[str] = []

        for _, row in enriched.iterrows():
            lead_key = self.build_key(
                str(row.get("Naam") or ""),
                str(row.get("Organisatie") or ""),
                str(row.get("Datum") or ""),
            )
            decision = decisions.get(lead_key)
            review_status.append(decision.decision if decision else "pending")
            review_notes.append(decision.notes if decision else "")
            review_updated_at.append(decision.updated_at.isoformat() if decision else "")
            send_ready.append(
                "ja"
                if decision
                and decision.decision == "approved"
                and str(row.get("QA status") or "").lower() == "passed"
                and str(row.get("Send status") or "").lower() in {"ready", "sent"}
                else "nee"
            )

        enriched["Review status"] = review_status
        enriched["Review notities"] = review_notes
        enriched["Review bijgewerkt op"] = review_updated_at
        enriched["Verzendklaar"] = send_ready
        return enriched
