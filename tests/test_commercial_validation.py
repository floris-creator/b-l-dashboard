"""Tests for sales-facing commercial validation reporting."""

from __future__ import annotations

from datetime import date, datetime, timezone

from app.schemas.lead import ContactInsight, LeadCandidate, WeeklyLeadExport
from app.services.operations.commercial_validation import CommercialValidationService


def test_segment_classification_prefers_horeca_then_festival() -> None:
    service = CommercialValidationService()

    horeca_lead = LeadCandidate(
        event_name="Restaurant Week Launch",
        event_type="business event",
        niche="horeca events",
    )
    festival_lead = LeadCandidate(
        event_name="Summer Festival",
        event_type="festival",
        niche="festival & entertainment",
    )
    business_lead = LeadCandidate(
        event_name="Retail Summit",
        event_type="summit",
        niche="zakelijke events",
    )

    assert service._segment_for_lead(horeca_lead) == "horeca-events"
    assert service._segment_for_lead(festival_lead) == "festivals"
    assert service._segment_for_lead(business_lead) == "zakelijke events"


def test_build_report_counts_named_contacts_usable_mails_and_showcase(tmp_path, monkeypatch) -> None:
    service = CommercialValidationService()
    export_path = tmp_path / "weekly_leads_live_structured.json"
    payload = WeeklyLeadExport(
        generated_at=datetime.now(timezone.utc),
        lead_batch_name="weekly_leads_live",
        leads=[
            LeadCandidate(
                event_name="Content Conference 2026",
                event_type="conference",
                niche="zakelijke events",
                organization_name="Jaarbeurs",
                organization_website="https://jaarbeurs.nl",
                city="Utrecht",
                event_date=date(2026, 6, 18),
                source_name="jaarbeurs",
                fit_score=74,
                validation_status="review",
                draft_email_subject="Video-idee voor Content Conference 2026",
                draft_email_body="Hallo Elsje",
                primary_contact=ContactInsight(
                    full_name="Elsje van Vuuren",
                    role="Event Manager",
                    email="elsje.van.vuuren@jaarbeurs.nl",
                ),
            ),
            LeadCandidate(
                event_name="Food Festival Utrecht",
                event_type="festival",
                niche="horeca events",
                organization_name="Food Collective",
                organization_website="https://foodfest.example",
                city="Utrecht",
                event_date=date(2026, 7, 20),
                source_name="evenementen_nl",
                fit_score=68,
                validation_status="review",
                draft_email_subject="Video-idee voor Food Festival Utrecht",
                draft_email_body="Hallo team",
                fallback_contact=ContactInsight(
                    full_name=None,
                    role="Marketing",
                    email="marketing@foodfest.example",
                ),
            ),
        ],
    )
    export_path.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
    monkeypatch.setattr(service, "find_latest_live_export", lambda: export_path)

    report = service.build_report()

    assert report.total_leads == 2
    assert report.official_site_count == 2
    assert report.named_contact_count == 1
    assert report.usable_mail_count == 2
    assert report.draft_count == 2
    assert report.strongest_segment in {"zakelijke events", "horeca-events"}
    assert len(report.showcase_leads) == 2


def test_write_outputs_creates_handover_package(tmp_path, monkeypatch) -> None:
    service = CommercialValidationService()
    export_path = tmp_path / "weekly_leads_live_structured.json"
    payload = WeeklyLeadExport(
        generated_at=datetime.now(timezone.utc),
        lead_batch_name="weekly_leads_live",
        leads=[
            LeadCandidate(
                event_name="Retail Summit",
                event_type="summit",
                niche="zakelijke events",
                organization_name="Summit Org",
                organization_website="https://summit.example",
                source_name="festivalinfo",
                validation_status="review",
                draft_email_subject="Video-idee voor Retail Summit",
                draft_email_body="Hallo team",
                fallback_contact=ContactInsight(
                    role="Marketing",
                    email="marketing@summit.example",
                ),
            )
        ],
    )
    export_path.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
    monkeypatch.setattr(service, "find_latest_live_export", lambda: export_path)

    report = service.build_report()

    from app.services.operations import commercial_validation as validation_module

    monkeypatch.setattr(validation_module, "EXPORTS_DIR", tmp_path)
    monkeypatch.setattr(validation_module, "HANDOVER_DIR", tmp_path / "handover")
    monkeypatch.setattr(validation_module, "DISCOVERY_REPORT_PATH", tmp_path / "discovery_source_report_live.json")
    monkeypatch.setattr(validation_module, "LLM_FALLBACK_LOG_PATH", tmp_path / "live_llm_fallback_log.jsonl")
    (tmp_path / "discovery_source_report_live.json").write_text("[]", encoding="utf-8")
    (tmp_path / "live_llm_fallback_log.jsonl").write_text('{"reason":"timeout"}\n', encoding="utf-8")

    outputs = service.write_outputs(report)

    assert outputs["handover_dir"].exists()
    assert outputs["handover_manifest"].exists()
    assert outputs["handover_readme"].exists()
    assert outputs["handover_metrics_csv"].exists()
