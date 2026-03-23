"""Tests voor de feedbackservice."""

from pathlib import Path

from app.services.feedback.service import FeedbackService


def test_feedback_service_saves_and_reads_record(tmp_path: Path) -> None:
    """Feedback moet persistent worden opgeslagen en terugleesbaar zijn."""
    service = FeedbackService(path=tmp_path / "feedback_queue.json")

    saved = service.save_feedback(
        entity_type="email",
        record_id=14,
        event_name="Content Conference 2026",
        organization_name="Jaarbeurs",
        contact_name="Elsje Van Vuuren",
        email="elsje.van.vuuren@jaarbeurs.nl",
        label="mail herschrijven",
        notes="Te generiek begin.",
    )

    fetched = service.get_feedback_for_record(
        entity_type="email",
        record_id=14,
        event_name="Content Conference 2026",
        contact_name="Elsje Van Vuuren",
    )

    assert fetched is not None
    assert saved.feedback_key == fetched.feedback_key
    assert fetched.label == "mail herschrijven"
    assert fetched.notes == "Te generiek begin."


def test_feedback_service_groups_feedback_per_event(tmp_path: Path) -> None:
    """Feedback moet per event terug te halen zijn voor learning."""
    service = FeedbackService(path=tmp_path / "feedback_queue.json")
    service.save_feedback(
        entity_type="event",
        record_id=1,
        event_name="Content Conference 2026",
        organization_name="Jaarbeurs",
        label="goed",
    )
    service.save_feedback(
        entity_type="contact",
        record_id=2,
        event_name="Content Conference 2026",
        organization_name="Jaarbeurs",
        contact_name="Elsje Van Vuuren",
        label="goed contact",
    )

    records = service.get_feedback_for_event("Content Conference 2026")

    assert len(records) == 2
    assert {item.label for item in records} == {"goed", "goed contact"}
