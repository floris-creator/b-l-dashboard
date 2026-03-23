"""Verwerk de live verzendqueue voor goedgekeurde leads."""

from __future__ import annotations

import json
from datetime import datetime
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.paths import EXPORTS_DIR
from app.db.session import SessionLocal, init_db
from app.schemas.lead import WeeklyLeadExport
from app.services.exports.service import ExportService
from app.services.persistence import PipelinePersistenceService
from app.services.review.service import ReviewQueueService
from app.services.sending.service import SendingPreparationService
from app.services.tracking.service import ReplyTrackingService


def main() -> None:
    """Verzend alleen goedgekeurde live leads via de operationele queue."""
    load_dotenv()
    configure_logging()
    init_db()
    settings = get_settings()
    structured_export_path = _find_latest_structured_live_export()
    if structured_export_path is None:
        raise SystemExit("Geen gestructureerde live export gevonden. Draai eerst de live pipeline.")

    payload = WeeklyLeadExport.model_validate_json(structured_export_path.read_text(encoding="utf-8"))
    review_service = ReviewQueueService()
    decisions = review_service.load_decisions()
    sending_service = SendingPreparationService()
    tracking_service = ReplyTrackingService()
    export_service = ExportService()
    preflight = sending_service.run_gmail_preflight(test_connections=settings.gmail_test_connections)

    print("Verzendqueue starten")
    print(f"Live export: {structured_export_path.name}")
    print(f"Gmail actief: {'ja' if settings.gmail_enabled else 'nee'}")
    print(f"Gmail verzendklaar: {'ja' if preflight.ready_for_send else 'nee'}")
    if preflight.tested_connections:
        print("Gmail verbindingstest uitgevoerd")
    for warning in preflight.warnings:
        print(f"Waarschuwing: {warning}")
    for error in preflight.errors:
        print(f"Fout: {error}")

    if settings.gmail_enabled and settings.gmail_auto_send and not preflight.ready_for_send:
        raise SystemExit("Verzendqueue gestopt: Gmail auto-send staat aan, maar de Gmail preflight is niet geslaagd.")

    remaining_slots = _remaining_daily_slots(payload, settings.gmail_daily_cap)
    print(f"Beschikbare Gmail-slots vandaag: {remaining_slots}")

    processed: list[dict[str, object]] = []
    for lead in payload.leads:
        if lead.send_status == "sent":
            continue
        lead_key = review_service.build_key_for_lead(lead)
        decision = decisions.get(lead_key)
        if decision is None or decision.decision != "approved":
            continue
        if lead.validation_status != "passed":
            continue
        if remaining_slots <= 0:
            lead.send_status = "review"
            lead.send_notes = "Daglimiet bereikt; lead blijft klaarstaan voor een volgende verzendronde."
            processed.append(
                {
                    "Naam": lead.event_name,
                    "Organisatie": lead.organization_name,
                    "Review status": decision.decision,
                    "Send status": lead.send_status,
                    "Send recipient": lead.send_recipient,
                    "Send provider": lead.send_provider,
                    "Sent at": lead.sent_at.isoformat() if lead.sent_at else None,
                    "Tracking status": lead.tracking_status,
                    "Latest tracking event": lead.latest_tracking_event,
                    "Latest reply excerpt": lead.latest_reply_excerpt,
                }
            )
            continue

        prepared = sending_service.prepare_send(lead, daily_cap=settings.gmail_daily_cap)
        tracking_status = "blocked"
        latest_event = None
        reply_excerpt = None
        if prepared.status == "sent":
            lead.send_status = prepared.status
            lead.send_channel = prepared.channel
            lead.send_recipient = prepared.recipient
            lead.send_notes = prepared.notes
            lead.send_provider = prepared.provider
            lead.send_message_id = prepared.message_id
            lead.sent_at = prepared.sent_at
            reply_event = tracking_service.check_gmail_reply(lead.event_name, prepared.recipient, prepared.message_id)
            if reply_event is None:
                monitor_event = tracking_service.build_monitoring_event(
                    lead.event_name,
                    prepared.recipient,
                    prepared.channel,
                )
                tracking_status = "monitoring_ready"
                latest_event = monitor_event.event_type
            else:
                tracking_status = "reply_ontvangen"
                latest_event = reply_event.event_type
                reply_excerpt = str(reply_event.metadata.get("reply_excerpt", "")) or None
            remaining_slots -= 1
        else:
            lead.send_status = prepared.status
            lead.send_channel = prepared.channel
            lead.send_recipient = prepared.recipient
            lead.send_notes = prepared.notes
            lead.send_provider = prepared.provider
            lead.send_message_id = prepared.message_id
            lead.sent_at = prepared.sent_at

        lead.tracking_status = tracking_status if prepared.status == "sent" else lead.tracking_status
        lead.latest_tracking_event = latest_event if prepared.status == "sent" else lead.latest_tracking_event
        lead.latest_reply_excerpt = reply_excerpt if prepared.status == "sent" else lead.latest_reply_excerpt
        processed.append(
            {
                "Naam": lead.event_name,
                "Organisatie": lead.organization_name,
                "Review status": decision.decision,
                "Send status": lead.send_status,
                "Send recipient": lead.send_recipient,
                "Send provider": lead.send_provider,
                "Sent at": lead.sent_at.isoformat() if lead.sent_at else None,
                "Tracking status": lead.tracking_status,
                "Latest tracking event": lead.latest_tracking_event,
                "Latest reply excerpt": lead.latest_reply_excerpt,
            }
        )

    export_service.export_weekly_leads(payload.lead_batch_name, payload.leads)
    with SessionLocal() as db:
        PipelinePersistenceService(db).sync_operational_statuses(payload.leads)
    output_path = EXPORTS_DIR / "send_queue_results.json"
    output_path.write_text(json.dumps(processed, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Verzendqueue voltooid: {len(processed)} lead(s) verwerkt")
    print(f"Resultaten opgeslagen in {output_path.as_posix()}")


def _find_latest_structured_live_export() -> Path | None:
    """Zoek de nieuwste gestructureerde live export."""
    files = sorted(EXPORTS_DIR.glob("*live*_structured.json"), key=lambda item: item.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _remaining_daily_slots(payload: WeeklyLeadExport, daily_cap: int) -> int:
    """Bereken hoeveel Gmail-verzendingen vandaag nog beschikbaar zijn."""
    sent_today = 0
    today = datetime.now().date()
    for lead in payload.leads:
        if lead.send_status != "sent" or not lead.sent_at:
            continue
        if lead.sent_at.date() == today:
            sent_today += 1
    return max(0, daily_cap - sent_today)


if __name__ == "__main__":
    main()
