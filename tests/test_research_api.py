"""API tests for the research module."""

from fastapi.testclient import TestClient

from app.main import app


def test_research_timing_endpoint_returns_reasoning() -> None:
    """Research endpoint should return timing analysis and reasoning."""
    client = TestClient(app)
    response = client.post(
        "/research/timing",
        json={
            "event_name": "Launch Summit",
            "event_type": "product launch",
            "event_date": "2026-06-15",
            "summary": "Large launch moment with media and sponsor exposure.",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["target_video_type"] == "product launch video"
    assert payload["lead_temperature"] in {"hot", "warm", "cold"}
    assert payload["reasoning_summary"]


def test_research_video_types_endpoint_returns_windows() -> None:
    """Research video types endpoint should expose supported timing windows."""
    client = TestClient(app)
    response = client.get("/research/video-types")

    assert response.status_code == 200
    payload = response.json()
    assert any(item["video_type"] == "event aftermovie" for item in payload)
    assert any(item["video_type"] == "explainer animatie" for item in payload)
