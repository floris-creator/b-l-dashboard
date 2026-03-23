"""Tests for sending, tracking and learning preparation."""

from datetime import date, datetime, timedelta, timezone

from app.agents.reply_tracker_agent import ReplyTrackerAgent
from app.core.config import get_settings
from app.schemas.lead import ContactInsight, LeadCandidate
from app.schemas.pipeline_state import PipelineState
from app.schemas.lead import WeeklyLeadExport
from scripts.process_send_queue import _remaining_daily_slots
from app.services.learning.service import LearningSignalService
from app.services.sending.service import SendingPreparationService
from app.services.tracking.service import ReplyTrackingEvent, ReplyTrackingService


def test_sending_preparation_marks_passed_lead_as_ready(monkeypatch) -> None:
    """A passed lead with a direct email should become send-ready."""
    monkeypatch.setenv("GMAIL_ENABLED", "false")
    monkeypatch.setenv("GMAIL_AUTO_SEND", "false")
    get_settings.cache_clear()
    lead = LeadCandidate(
        event_name="Retail Vision Summit",
        event_type="congress",
        event_date=date.today() + timedelta(weeks=6),
        validation_status="passed",
        primary_contact=ContactInsight(
            full_name="Sanne Jansen",
            role="Head of Marketing",
            email="sanne@retailleaders.example",
        ),
    )

    result = SendingPreparationService().prepare_send(lead)

    assert result.status == "ready"
    assert result.channel == "email"
    assert result.recipient == "sanne@retailleaders.example"
    get_settings.cache_clear()


def test_tracking_and_learning_build_operational_signals() -> None:
    """Tracking and learning services should produce usable operational summaries."""
    tracking = ReplyTrackingService()
    learning = LearningSignalService()

    events = [
        tracking.build_monitoring_event("Retail Vision Summit", "sanne@retailleaders.example", "email"),
        tracking.build_open_event("Retail Vision Summit", "sanne@retailleaders.example"),
        tracking.build_reply_event("Retail Vision Summit", "Laten we volgende week bellen."),
    ]

    summary = learning.summarize(events)

    assert summary["total_events"] == 3
    assert summary["opens"] == 1
    assert summary["replies"] == 1
    assert "CTA" in summary["next_step"] or "replydata" in summary["next_step"]


def test_gmail_send_marks_lead_as_sent(monkeypatch) -> None:
    """Gmail auto-send should write provider metadata when configured."""
    monkeypatch.setenv("GMAIL_ENABLED", "true")
    monkeypatch.setenv("GMAIL_AUTO_SEND", "true")
    monkeypatch.setenv("GMAIL_ADDRESS", "hello@bnlproductions.nl")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "app-password")
    get_settings.cache_clear()

    def fake_send(_self, _message) -> None:
        return None

    monkeypatch.setattr(SendingPreparationService, "_send_email_message", fake_send)

    lead = LeadCandidate(
        event_name="Launch Experience",
        event_type="product launch",
        event_date=date.today() + timedelta(weeks=5),
        validation_status="passed",
        draft_email_subject="Korte vraag over jullie contentaanpak",
        draft_email_body="We zien een duidelijke kans voor sterkere eventcontent.",
        primary_contact=ContactInsight(
            full_name="Noor Bakker",
            role="Marketing Manager",
            email="noor@launchx.nl",
        ),
    )

    result = SendingPreparationService().prepare_send(lead)

    assert result.status == "sent"
    assert result.provider == "gmail"
    assert result.message_id is not None
    assert result.sent_at is not None
    get_settings.cache_clear()


def test_gmail_preflight_detects_missing_credentials(monkeypatch) -> None:
    """Preflight moet duidelijke fouten geven als Gmail actief is zonder credentials."""
    monkeypatch.setenv("GMAIL_ENABLED", "true")
    monkeypatch.setenv("GMAIL_AUTO_SEND", "true")
    monkeypatch.setenv("GMAIL_ADDRESS", "")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "")
    get_settings.cache_clear()

    result = SendingPreparationService().run_gmail_preflight()

    assert result.ready_for_send is False
    assert any("GMAIL_ADDRESS" in error for error in result.errors)
    assert any("GMAIL_APP_PASSWORD" in error for error in result.errors)
    get_settings.cache_clear()


def test_gmail_preflight_can_run_connection_checks(monkeypatch) -> None:
    """Preflight moet connection checks kunnen uitvoeren zonder echte mail te versturen."""
    monkeypatch.setenv("GMAIL_ENABLED", "true")
    monkeypatch.setenv("GMAIL_AUTO_SEND", "true")
    monkeypatch.setenv("GMAIL_TRACK_REPLIES", "true")
    monkeypatch.setenv("GMAIL_ADDRESS", "hello@bnlproductions.nl")
    monkeypatch.setenv("GMAIL_APP_PASSWORD", "app-password")
    get_settings.cache_clear()

    service = SendingPreparationService()
    monkeypatch.setattr(service, "_test_smtp_connection", lambda: None)
    monkeypatch.setattr(service, "_test_imap_connection", lambda: None)

    result = service.run_gmail_preflight(test_connections=True)

    assert result.ready_for_send is True
    assert result.ready_for_reply_tracking is True
    assert result.tested_connections is True
    get_settings.cache_clear()


def test_reply_tracker_marks_reply_received(monkeypatch) -> None:
    """The reply tracker should promote a sent mail to reply received when Gmail monitoring finds a response."""
    lead = LeadCandidate(
        event_name="Retail Vision Summit",
        event_type="congress",
        send_status="sent",
        send_channel="email",
        send_recipient="sanne@retailleaders.example",
        send_message_id="<message@bnlproductions.local>",
    )
    state = PipelineState(leads=[lead.model_dump()], current_lead_index=0, reply_logs=[])

    def fake_check(_lead_name: str, _recipient: str, _message_id: str) -> ReplyTrackingEvent:
        return ReplyTrackingEvent(
            lead_name="Retail Vision Summit",
            event_type="replied",
            timestamp=datetime.now(timezone.utc),
            metadata={"reply_excerpt": "Laten we volgende week bellen."},
        )

    service = ReplyTrackingService()
    monkeypatch.setattr(service, "check_gmail_reply", fake_check)

    result = ReplyTrackerAgent(service).run(state)
    updated = LeadCandidate.model_validate(result.state.leads[0])

    assert updated.tracking_status == "reply_ontvangen"
    assert updated.latest_tracking_event == "replied"
    assert updated.latest_reply_excerpt == "Laten we volgende week bellen."


def test_daily_send_cap_counts_already_sent_leads() -> None:
    """The send queue should respect already sent leads from today."""
    sent_lead = LeadCandidate(
        event_name="Vandaag Verzonden",
        event_type="congress",
        send_status="sent",
        sent_at=datetime.now(timezone.utc),
    )
    pending_lead = LeadCandidate(
        event_name="Nog Te Versturen",
        event_type="congress",
        send_status="ready",
    )
    payload = WeeklyLeadExport(
        generated_at=datetime.now(timezone.utc),
        lead_batch_name="weekly_leads_live",
        leads=[sent_lead, pending_lead],
    )

    remaining = _remaining_daily_slots(payload, daily_cap=3)

    assert remaining == 2


def test_learning_agent_sets_follow_up_for_send_ready_lead() -> None:
    """Learninglaag moet een concrete opvolgstap zetten voor verzendklare leads."""
    lead = LeadCandidate(
        event_name="Retail Vision Summit",
        event_type="congress",
        send_status="ready",
        validation_status="passed",
        primary_contact=ContactInsight(
            full_name="Sanne Jansen",
            role="Head of Marketing",
            email="sanne@retailleaders.example",
        ),
    )
    state = PipelineState(leads=[lead.model_dump()], current_lead_index=0, reply_logs=[])

    from app.agents.learning_agent import LearningAgent

    result = LearningAgent(LearningSignalService()).run(state)
    updated = LeadCandidate.model_validate(result.state.leads[0])

    assert updated.follow_up_status == "klaar_voor_verzending"
    assert updated.next_action is not None
    assert "verzendqueue" in updated.next_action.lower()


def test_learning_agent_sets_follow_up_for_reply() -> None:
    """Replies moeten direct op follow-up worden gezet."""
    lead = LeadCandidate(
        event_name="Retail Vision Summit",
        event_type="congress",
        send_status="sent",
        tracking_status="reply_ontvangen",
        validation_status="passed",
        send_recipient="sanne@retailleaders.example",
    )
    state = PipelineState(
        leads=[lead.model_dump()],
        current_lead_index=0,
        reply_logs=[
            {
                "lead_name": "Retail Vision Summit",
                "event_type": "replied",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "metadata": {"reply_excerpt": "Laten we bellen."},
            }
        ],
    )

    from app.agents.learning_agent import LearningAgent

    result = LearningAgent(LearningSignalService()).run(state)
    updated = LeadCandidate.model_validate(result.state.leads[0])

    assert updated.follow_up_status == "reply_opvolgen"
    assert updated.next_action is not None
    assert "reageer" in updated.next_action.lower()
