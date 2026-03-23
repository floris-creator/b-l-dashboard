"""Tests voor de review-queue service."""

from pathlib import Path

import pandas as pd

from app.services.review.service import ReviewQueueService


def test_review_queue_saves_and_loads_decision(tmp_path: Path) -> None:
    """Een reviewbeslissing moet persistent worden opgeslagen en teruggelezen."""
    service = ReviewQueueService(path=tmp_path / "review_queue.json")

    saved = service.save_decision(
        event_name="Content Conference 2026",
        organization_name="Jaarbeurs",
        event_date="2026-06-18",
        decision="approved",
        notes="Sterke lead voor directe opvolging.",
    )
    loaded = service.load_decisions()

    assert saved.decision == "approved"
    assert saved.lead_key in loaded
    assert loaded[saved.lead_key].notes == "Sterke lead voor directe opvolging."


def test_review_queue_enriches_export_frame(tmp_path: Path) -> None:
    """Exportdata moet reviewstatus en verzendklaar-indicatie krijgen."""
    service = ReviewQueueService(path=tmp_path / "review_queue.json")
    service.save_decision(
        event_name="Content Conference 2026",
        organization_name="Jaarbeurs",
        event_date="2026-06-18",
        decision="approved",
        notes="Klaar voor verzending.",
    )

    frame = pd.DataFrame(
        [
            {
                "Naam": "Content Conference 2026",
                "Organisatie": "Jaarbeurs",
                "Datum": "2026-06-18",
                "QA status": "passed",
                "Send status": "ready",
            },
            {
                "Naam": "Realize LIVE",
                "Organisatie": "Siemens Digital Industries Software",
                "Datum": "2026-06-29",
                "QA status": "review",
                "Send status": "blocked",
            },
        ]
    )

    enriched = service.enrich_dataframe(frame)

    assert list(enriched["Review status"]) == ["approved", "pending"]
    assert list(enriched["Verzendklaar"]) == ["ja", "nee"]
