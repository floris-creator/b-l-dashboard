"""Basic tests for FastAPI health endpoint."""

import json
import os
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.main import app
from app.db.base import Base
from app.db.base_model import ContactCandidate, Event, Lead, OutreachDraft  # noqa: F401
from app.core.config import get_settings
from app.db.session import get_db


def test_health_endpoint_returns_ok() -> None:
    """Health endpoint should return an operational status."""
    client = _build_test_client()
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_pipeline_run_returns_export_payload() -> None:
    """Pipeline endpoint should return exported demo leads."""
    client = _build_test_client()
    response = client.post("/pipeline/run", json={"batch_name": "test-batch", "max_leads": 2})

    assert response.status_code == 200
    payload = response.json()
    assert payload["batch_name"] == "test-batch"
    assert payload["lead_count"] == 2
    assert len(payload["payload"]["leads"]) == 2
    assert len(payload["persisted_events"]) == 2
    assert len(payload["persisted_leads"]) == 2
    assert len(payload["persisted_contacts"]) >= 2
    assert len(payload["persisted_outreach_drafts"]) == 2
    assert payload["payload"]["leads"][0]["lead_type"] in {"event lead", "business lead"}


def test_event_and_related_crud_endpoints() -> None:
    """Core CRUD endpoints should create and return persisted records."""
    client = _build_test_client()

    event_response = client.post(
        "/events",
        json={
            "name": "AI Expo Europe",
            "type": "trade show",
            "start_date": "2026-09-10",
            "end_date": "2026-09-12",
            "location": "Amsterdam, Netherlands",
            "organizer_name": "Expo Org",
            "organizer_website": "https://expo.example",
            "source_url": "https://source.example/ai-expo",
            "estimated_attendance": 1200,
            "description": "Large expo for AI vendors and buyers.",
            "ticket_price": "249.00",
            "has_sponsors": True,
            "has_previous_video": False,
            "marketing_signal": "Strong exhibitor promo activity",
            "estimated_budget_tier": "high",
        },
    )
    assert event_response.status_code == 201
    event_id = event_response.json()["id"]

    lead_response = client.post(
        "/leads",
        json={
            "event_id": event_id,
            "lead_score": 82,
            "priority": "high",
            "lead_temperature": "hot",
            "days_until_event": 120,
            "weeks_until_event": 17,
            "recommended_outreach_date": "2026-07-30",
            "is_in_outreach_window": True,
            "reasoning_summary": "Strong fit for event video and sponsor coverage.",
        },
    )
    assert lead_response.status_code == 201

    contact_response = client.post(
        "/contact-candidates",
        json={
            "event_id": event_id,
            "full_name": "Alex Janssen",
            "role": "Head of Marketing",
            "company": "Expo Org",
            "email": "alex@expo.example",
            "phone": "+310612345678",
            "linkedin_url": "https://linkedin.com/in/alex-janssen",
            "source_url": "https://expo.example/team",
            "source_type": "website",
            "confidence_score": 0.91,
            "relevance_score": 0.97,
            "verification_notes": "Listed on the official team page.",
            "is_primary": True,
        },
    )
    assert contact_response.status_code == 201
    contact_id = contact_response.json()["id"]

    draft_response = client.post(
        "/outreach-drafts",
        json={
            "event_id": event_id,
            "contact_id": contact_id,
            "channel": "email",
            "subject": "Video plan for AI Expo Europe",
            "message": "We can help capture exhibitor energy and sponsor moments.",
            "personalization_points": "Sponsor activations, demos, recap edit",
        },
    )
    assert draft_response.status_code == 201

    assert len(client.get("/events").json()) >= 1
    assert client.get(f"/events/{event_id}").status_code == 200
    assert len(client.get("/leads").json()) >= 1
    assert len(client.get("/contact-candidates").json()) >= 1
    assert len(client.get("/outreach-drafts").json()) >= 1


def test_operations_gmail_status_endpoint_returns_preflight() -> None:
    """Operations API should expose Gmail preflight status."""
    client = _build_test_client()

    response = client.get("/operations/gmail-status")

    assert response.status_code == 200
    payload = response.json()
    assert "enabled" in payload
    assert "ready_for_send" in payload
    assert "errors" in payload


def test_operations_live_readiness_endpoint_returns_snapshot() -> None:
    """Live readiness endpoint should summarize export and Gmail readiness."""
    client = _build_test_client()
    export_path = Path("data/exports/test_live_readiness_structured.json")
    export_path.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-16T12:00:00Z",
                "lead_batch_name": "weekly_leads_live",
                "leads": [
                    {
                        "event_name": "Content Conference 2026",
                        "event_type": "congress",
                        "event_date": "2026-06-18",
                        "organization_name": "Jaarbeurs",
                        "validation_status": "passed",
                        "send_status": "ready",
                        "tracking_status": "pending",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    response = client.get("/operations/live-readiness")

    assert response.status_code == 200
    payload = response.json()
    assert "ready_for_live_operations" in payload
    assert payload["total_leads"] >= 1


def test_operations_live_setup_checklist_endpoint_returns_items() -> None:
    """Live setup checklist endpoint should return actionable steps."""
    client = _build_test_client()

    response = client.get("/operations/live-setup-checklist")

    assert response.status_code == 200
    payload = response.json()
    assert "items" in payload
    assert len(payload["items"]) >= 1
    assert payload["items"][0]["status"] in {"done", "todo"}


def test_operations_report_endpoint_returns_combined_payload() -> None:
    """Operations report endpoint should combine readiness, checklist and queue."""
    client = _build_test_client()

    response = client.get("/operations/report")

    assert response.status_code == 200
    payload = response.json()
    assert "readiness" in payload
    assert "checklist" in payload
    assert "queue" in payload


def test_operations_review_queue_can_save_and_list_decisions() -> None:
    """Review decisions should be writable and readable via the operations API."""
    client = _build_test_client()
    review_file = Path("data/review_queue.json")
    if review_file.exists():
        review_file.unlink()

    create_response = client.post(
        "/operations/review-queue",
        json={
            "event_name": "Content Conference 2026",
            "organization_name": "Jaarbeurs",
            "event_date": "2026-06-18",
            "decision": "approved",
            "notes": "Sterke lead voor directe opvolging.",
        },
    )
    assert create_response.status_code == 200

    list_response = client.get("/operations/review-queue")
    assert list_response.status_code == 200
    payload = list_response.json()
    assert len(payload) >= 1
    assert payload[0]["decision"] == "approved"


def test_operations_queue_returns_snapshot_from_live_export() -> None:
    """Queue endpoint should return a compact operational snapshot from the latest live export."""
    client = _build_test_client()
    export_path = Path("data/exports/test_live_queue_structured.json")
    export_path.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-16T12:00:00Z",
                "lead_batch_name": "weekly_leads_live",
                "leads": [
                    {
                        "event_name": "Content Conference 2026",
                        "event_type": "congress",
                        "event_date": "2026-06-18",
                        "organization_name": "Jaarbeurs",
                        "validation_status": "passed",
                        "send_status": "ready",
                        "tracking_status": "monitoring_ready",
                        "follow_up_status": "klaar_voor_verzending",
                        "next_action": "Lead is goedgekeurd en kan nu via de verzendqueue worden verstuurd.",
                        "follow_up_due_date": "2026-03-16",
                        "primary_contact": {
                            "full_name": "Elsje Van Vuuren",
                            "role": "Event Manager",
                            "email": "elsje.van.vuuren@jaarbeurs.nl",
                        },
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    response = client.get("/operations/queue")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_leads"] >= 1
    assert payload["leads"][0]["event_name"] == "Content Conference 2026"


def test_operations_process_send_queue_endpoint_returns_results() -> None:
    """Send queue endpoint should process approved ready leads from the latest live export."""
    client = _build_test_client()
    review_file = Path("data/review_queue.json")
    review_file.write_text(
        json.dumps(
            [
                {
                    "lead_key": "content conference 2026|jaarbeurs|2026-06-18",
                    "event_name": "Content Conference 2026",
                    "organization_name": "Jaarbeurs",
                    "event_date": "2026-06-18",
                    "decision": "approved",
                    "notes": "Klaar voor verzending.",
                    "updated_at": "2026-03-16T12:00:00Z",
                }
            ]
        ),
        encoding="utf-8",
    )
    export_path = Path("data/exports/test_live_queue_structured.json")
    export_path.write_text(
        json.dumps(
            {
                "generated_at": "2026-03-16T12:00:00Z",
                "lead_batch_name": "weekly_leads_live",
                "leads": [
                    {
                        "event_name": "Content Conference 2026",
                        "event_type": "congress",
                        "event_date": "2026-06-18",
                        "organization_name": "Jaarbeurs",
                        "validation_status": "passed",
                        "send_status": "ready",
                        "tracking_status": "pending",
                        "follow_up_status": "klaar_voor_verzending",
                        "next_action": "Lead is goedgekeurd en kan nu via de verzendqueue worden verstuurd.",
                        "follow_up_due_date": "2026-03-16",
                        "primary_contact": {
                            "full_name": "Elsje Van Vuuren",
                            "role": "Event Manager",
                            "email": "elsje.van.vuuren@jaarbeurs.nl",
                        },
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    response = client.post("/operations/process-send-queue")

    assert response.status_code == 200
    payload = response.json()
    assert payload["processed_count"] >= 1
    assert payload["results"][0]["event_name"] == "Content Conference 2026"


def _build_test_client() -> TestClient:
    """Build a test client with a temporary SQLite database override."""
    os.environ["APP_MODE"] = "demo"
    os.environ["ENABLE_LIVE_LLM"] = "false"
    os.environ["GMAIL_ENABLED"] = "false"
    os.environ["GMAIL_AUTO_SEND"] = "false"
    os.environ["GMAIL_TRACK_REPLIES"] = "false"
    os.environ["GMAIL_TEST_CONNECTIONS"] = "false"
    get_settings.cache_clear()

    test_db_path = Path("data") / f"test_app_{uuid.uuid4().hex}.db"
    if test_db_path.exists():
        test_db_path.unlink()

    engine = create_engine(f"sqlite:///{test_db_path}", connect_args={"check_same_thread": False}, future=True)
    testing_session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)
