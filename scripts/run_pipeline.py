"""Run the demo-mode MVP pipeline end to end."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.paths import DEMO_EVENTS_PATH
from app.db.session import SessionLocal, init_db
from app.schemas.discovery import DiscoveredEvent
from app.schemas.lead import LeadCandidate
from app.schemas.pipeline import PipelineRunRequest
from app.services.contacts.service import ContactIntelligenceService
from app.services.discovery.service import DiscoveryService
from app.services.discovery.normalizer import EventNormalizer
from app.services.exports.service import ExportService
from app.services.learning.service import LearningSignalService
from app.services.outreach.service import OutreachCopyService, OutreachStrategyService
from app.services.pipeline import LeadPipelineService
from app.services.research.service import ResearchService
from app.services.scoring.service import ScoringService
from app.services.sending.service import SendingPreparationService
from app.services.tracking.service import ReplyTrackingService


def main() -> None:
    """Run de pipeline in demo- of live-mode."""
    load_dotenv()
    os.environ.setdefault("APP_MODE", "demo")
    configure_logging()
    settings = get_settings()
    if settings.app_mode == "live":
        _run_live_pipeline()
        return

    events = _load_demo_events(DEMO_EVENTS_PATH)
    normalizer = EventNormalizer()
    research = ResearchService()
    scoring = ScoringService()
    contacts = ContactIntelligenceService()
    strategy = OutreachStrategyService()
    copy = OutreachCopyService()
    sending = SendingPreparationService()
    tracking = ReplyTrackingService()
    learning = LearningSignalService()
    export_service = ExportService()
    init_db()
    db = SessionLocal()

    _announce("Event Outreach Intelligence Platform starten (demo-modus)")
    _announce("Lokale fixturedata en mock-antwoorden worden gebruikt")
    _announce("Research Agent uitvoeren")

    leads = [normalizer.normalize(event) for event in events]
    leads = [research.enrich_event_context(lead) for lead in leads]

    _announce("Event Discovery Agent uitvoeren")
    leads = [lead for lead in leads if lead.event_date is not None]

    _announce("Event Qualification Agent uitvoeren")
    leads = [scoring.score_lead(lead) for lead in leads]

    _announce("Contact Intelligence Agent uitvoeren")
    leads = [contacts.find_contacts(lead) for lead in leads]

    _announce("Outreach Strategy Agent uitvoeren")
    leads = [strategy.build_strategy(lead) for lead in leads]

    _announce("Outreach Copy Agent uitvoeren")
    leads = [copy.generate_copy(lead) for lead in leads]

    _announce("QA Agent uitvoeren")
    leads = [_apply_demo_qa(lead) for lead in leads]

    _announce("Sending Agent uitvoeren")
    for lead in leads:
        prepared = sending.prepare_send(lead)
        lead.send_status = prepared.status
        lead.send_channel = prepared.channel
        lead.send_recipient = prepared.recipient
        lead.send_notes = prepared.notes

    _announce("Reply Tracker Agent uitvoeren")
    for lead in leads:
        if lead.send_status in {"ready", "review"}:
            event = tracking.build_monitoring_event(lead.event_name, lead.send_recipient, lead.send_channel or "email")
            lead.tracking_status = "monitoring_ready"
            lead.latest_tracking_event = event.event_type
        else:
            lead.tracking_status = "blocked"
            lead.latest_tracking_event = None

    _announce("Learning Agent uitvoeren")
    for lead in leads:
        events = []
        if lead.latest_tracking_event:
            events.append(tracking.build_monitoring_event(lead.event_name, lead.send_recipient, lead.send_channel or "email"))
        summary = learning.summarize(events)
        lead.learning_summary = str(summary["next_step"])

    leads = sorted(leads, key=lambda item: (-item.fit_score, item.event_name.lower()))

    try:
        payload, export_paths = export_service.export_weekly_leads("weekly_leads", leads)
        from app.services.persistence import PipelinePersistenceService

        PipelinePersistenceService(db).persist_batch(leads)
    finally:
        db.close()
    _announce("Export voltooid")
    _announce(f"CSV geëxporteerd naar {export_paths['csv'].as_posix()}")
    _announce(f"JSON geëxporteerd naar {export_paths['json'].as_posix()}")
    print(payload.model_dump_json(indent=2))


def _load_demo_events(path: Path) -> list[DiscoveredEvent]:
    """Load demo events from JSON."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return [DiscoveredEvent.model_validate(item) for item in data]


def _apply_demo_qa(lead: LeadCandidate) -> LeadCandidate:
    """Apply lightweight demo QA without LangGraph orchestration."""
    warnings: list[str] = []
    if lead.primary_contact is None:
        warnings.append("Geen verifieerbaar primair contact geselecteerd.")
    if lead.primary_contact and lead.primary_contact.is_generic_inbox:
        warnings.append("Primair contact is een generieke mailbox.")
    if lead.primary_contact and not (
        lead.primary_contact.email or lead.primary_contact.linkedin_url or lead.primary_contact.phone
    ):
        warnings.append("Primair contact mist een bruikbaar outreachkanaal.")
    if not lead.reasoning_summary:
        warnings.append("Reasoning summary ontbreekt.")
    lead.validation_warnings = warnings
    lead.validation_status = "passed" if not warnings else "review"
    lead.retry_recommendation = bool(warnings)
    lead.qa_summary = "Lead is door de demo-QA gekomen." if not warnings else "Demo-QA heeft issues gemarkeerd."
    return lead


def _announce(message: str) -> None:
    """Print a terminal-friendly status line for demo runs."""
    print(message)


def _run_live_pipeline() -> None:
    """Run de live pipeline met echte discovery-bronnen."""
    _announce("Event Outreach Intelligence Platform starten (live-modus)")
    _announce("Echte eventbronnen worden gebruikt voor discovery")
    init_db()
    DiscoveryService().refresh_live_source_report(include_benelux=False)
    discovery_prompt = os.getenv("DISCOVERY_PROMPT") or None
    if discovery_prompt:
        _announce(f"Discovery-prompt actief: {discovery_prompt}")
    request = PipelineRunRequest(
        batch_name="weekly_leads_live",
        use_demo_source=False,
        include_benelux=False,
        max_leads=25,
        discovery_prompt=discovery_prompt,
    )
    db = SessionLocal()
    try:
        response = LeadPipelineService.build(db=db).run(request)
    finally:
        db.close()
    _announce("Live pipeline voltooid")
    _announce(f"CSV geëxporteerd naar {response.export_path}")
    print(response.payload.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
