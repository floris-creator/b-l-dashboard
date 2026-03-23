"""Synchroniseer Gmail-replies terug naar de live export."""

from __future__ import annotations

import json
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
from app.services.sending.service import SendingPreparationService
from app.services.tracking.service import ReplyTrackingService


def main() -> None:
    """Werk replystatussen bij voor verzonden live leads."""
    load_dotenv()
    configure_logging()
    init_db()
    settings = get_settings()
    structured_export_path = _find_latest_structured_live_export()
    if structured_export_path is None:
        raise SystemExit("Geen gestructureerde live export gevonden. Draai eerst de live pipeline.")

    payload = WeeklyLeadExport.model_validate_json(structured_export_path.read_text(encoding="utf-8"))
    preflight = SendingPreparationService().run_gmail_preflight(test_connections=settings.gmail_test_connections)
    tracking_service = ReplyTrackingService()
    export_service = ExportService()

    print("Reply-sync starten")
    print(f"Live export: {structured_export_path.name}")
    print(f"Gmail reply-tracking actief: {'ja' if settings.gmail_track_replies else 'nee'}")
    print(f"Gmail tracking-klaar: {'ja' if preflight.ready_for_reply_tracking else 'nee'}")
    if preflight.tested_connections:
        print("Gmail verbindingstest uitgevoerd")
    for warning in preflight.warnings:
        print(f"Waarschuwing: {warning}")
    for error in preflight.errors:
        print(f"Fout: {error}")

    if settings.gmail_track_replies and not preflight.ready_for_reply_tracking:
        raise SystemExit("Reply-sync gestopt: Gmail reply-tracking staat aan, maar de Gmail preflight is niet geslaagd.")

    synced: list[dict[str, object]] = []
    for lead in payload.leads:
        if lead.send_status != "sent" or lead.send_channel != "email" or not lead.send_message_id:
            continue
        event = tracking_service.check_gmail_reply(lead.event_name, lead.send_recipient, lead.send_message_id)
        if event is None:
            continue
        lead.tracking_status = "reply_ontvangen"
        lead.latest_tracking_event = event.event_type
        lead.latest_reply_excerpt = str(event.metadata.get("reply_excerpt", "")) or None
        synced.append(
            {
                "Naam": lead.event_name,
                "Send recipient": lead.send_recipient,
                "Tracking status": lead.tracking_status,
                "Latest tracking event": lead.latest_tracking_event,
                "Latest reply excerpt": lead.latest_reply_excerpt,
            }
        )

    export_service.export_weekly_leads(payload.lead_batch_name, payload.leads)
    with SessionLocal() as db:
        PipelinePersistenceService(db).sync_operational_statuses(payload.leads)
    output_path = EXPORTS_DIR / "reply_sync_results.json"
    output_path.write_text(json.dumps(synced, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Reply-sync voltooid: {len(synced)} reply(s) bijgewerkt")
    print(f"Resultaten opgeslagen in {output_path.as_posix()}")


def _find_latest_structured_live_export() -> Path | None:
    """Zoek de nieuwste gestructureerde live export."""
    files = sorted(EXPORTS_DIR.glob("*live*_structured.json"), key=lambda item: item.stat().st_mtime, reverse=True)
    return files[0] if files else None


if __name__ == "__main__":
    main()
