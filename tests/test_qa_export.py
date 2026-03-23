"""Tests for QA validation and export output."""

from datetime import date, timedelta

from app.agents.qa_agent import QAAgent
from app.schemas.lead import ContactInsight, LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.services.exports.service import ExportService


def test_qa_agent_flags_generic_primary_contact() -> None:
    """QA should flag generic inboxes and request a retry."""
    lead = LeadCandidate(
        event_name="Summit Connect",
        event_type="summit",
        event_date=date.today() + timedelta(weeks=6),
        fit_score=82,
        priority="HIGH",
        reasoning_summary="HIGH priority event with sponsor demand.",
        primary_contact=ContactInsight(
            full_name="Team Inbox",
            role="General contact",
            email="info@summitconnect.example",
            is_generic_inbox=True,
        ),
        fallback_contact=ContactInsight(
            full_name=None,
            role="General contact",
            email="info@summitconnect.example",
            is_generic_inbox=True,
            notes="Only contact found on website.",
        ),
        draft_email_body="Short email",
        draft_linkedin_message="Short linkedin",
    )
    state = PipelineState(leads=[lead.model_dump()], current_lead_index=0)

    result = QAAgent().run(state).state
    validated = LeadCandidate.model_validate(result.leads[0])

    assert validated.validation_status in {"review", "failed"}
    assert validated.retry_recommendation is True
    assert any("generieke mailbox" in warning.lower() for warning in validated.validation_warnings)


def test_qa_agent_flags_missing_outreach_channel() -> None:
    """QA should not pass a primary contact without any usable direct channel."""
    lead = LeadCandidate(
        event_name="Expo Future",
        event_type="beurs",
        event_date=date.today() + timedelta(weeks=7),
        fit_score=80,
        priority="HIGH",
        reasoning_summary="HIGH prioriteit event met sponsorpotentieel.",
        primary_contact=ContactInsight(
            full_name="Sanne Jansen",
            role="Head of Marketing",
            confidence_score=0.7,
        ),
        draft_email_body="Korte mail",
        draft_linkedin_message="Kort bericht",
    )
    state = PipelineState(leads=[lead.model_dump()], current_lead_index=0)

    result = QAAgent().run(state).state
    validated = LeadCandidate.model_validate(result.leads[0])

    assert validated.validation_status in {"review", "failed"}
    assert validated.retry_recommendation is True
    assert any("outreachkanaal" in warning.lower() for warning in validated.validation_warnings)


def test_qa_agent_flags_generic_outreach_copy() -> None:
    """QA should mark generic outreach drafts for another copy pass."""
    lead = LeadCandidate(
        event_name="Retail Future Live",
        event_type="congress",
        event_date=date.today() + timedelta(weeks=6),
        organization_name="Retail Future",
        fit_score=82,
        priority="HIGH",
        reasoning_summary="HIGH prioriteit event met sponsorpotentieel.",
        primary_contact=ContactInsight(
            full_name="Sanne Jansen",
            role="Marketing Manager",
            email="sanne@retailfuture.example",
            confidence_score=0.8,
            source_confirmations=2,
        ),
        draft_email_body="Hallo, wij maken video's voor bedrijven. Laat maar weten.",
        draft_linkedin_message="Hallo, wij helpen met video.",
    )
    state = PipelineState(leads=[lead.model_dump()], current_lead_index=0)

    result = QAAgent().run(state).state
    validated = LeadCandidate.model_validate(result.leads[0])

    assert validated.validation_status in {"review", "failed"}
    assert validated.retry_recommendation is True
    assert any("te generiek" in warning.lower() for warning in validated.validation_warnings)


def test_export_service_writes_csv_and_json(tmp_path) -> None:
    """Export service should write both CSV and JSON with required columns."""
    service = ExportService()
    lead = LeadCandidate(
        event_name="Retail Vision Summit",
        event_type="congress",
        event_date=date.today() + timedelta(weeks=6),
        estimated_attendance=1200,
        organization_name="Retail Leaders",
        fit_score=81,
        priority="HIGH",
        lead_temperature="hot",
        recommended_outreach_date=date.today() + timedelta(days=3),
        draft_email_subject="Video idea for Retail Vision Summit",
        primary_contact=ContactInsight(
            full_name="Sanne Jansen",
            role="Head of Marketing",
            email="sanne@retailleaders.example",
            linkedin_url="https://linkedin.com/in/sanne-jansen",
        ),
    )

    from app.core.config import get_settings

    settings = get_settings()
    previous_export_dir = settings.export_dir
    settings.export_dir = tmp_path
    try:
        payload, paths = service.export_weekly_leads(
            "qa-export-test",
            [lead],
            workflow_trace=[{"agent": "Discovery", "status": "completed", "lead_count": 1}],
        )
    finally:
        settings.export_dir = previous_export_dir

    assert payload.lead_batch_name == "qa-export-test"
    assert paths["csv"].exists()
    assert paths["json"].exists()
    assert paths["sales_csv"].exists()
    assert paths["sales_json"].exists()
    csv_content = paths["csv"].read_text(encoding="utf-8")
    json_content = paths["json"].read_text(encoding="utf-8")
    sales_csv_content = paths["sales_csv"].read_text(encoding="utf-8")
    structured_json_content = paths["structured_json"].read_text(encoding="utf-8")
    assert "Naam" in csv_content
    assert "Lead type" in csv_content
    assert "Service fit" in csv_content
    assert "Draft email subject" in csv_content
    assert "Retail Vision Summit" in json_content
    assert "Verzendklaar" in sales_csv_content
    assert "Opvolgstatus" in sales_csv_content
    assert len(payload.workflow_trace) == 1
    assert "workflow_trace" in structured_json_content
