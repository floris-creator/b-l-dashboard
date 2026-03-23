"""Operationele helpers voor Gmail-status en salesqueue."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from app.core.config import get_settings
from app.core.paths import EXPORTS_DIR
from app.schemas.operations import (
    LiveReadinessResponse,
    OperationsReportResponse,
    LiveSetupChecklistResponse,
    QueueLeadRead,
    QueueRunResponse,
    QueueRunResult,
    QueueSnapshotResponse,
    ReplySyncResponse,
    SetupChecklistItem,
)
from app.schemas.lead import WeeklyLeadExport
from app.services.exports.service import ExportService
from app.services.review.service import ReviewQueueService
from app.services.sending.service import SendingPreparationService
from app.services.tracking.service import ReplyTrackingService


class OperationsService:
    """Bouwt compacte operationele snapshots uit de nieuwste live export."""

    def __init__(
        self,
        review_service: ReviewQueueService | None = None,
        sending_service: SendingPreparationService | None = None,
        tracking_service: ReplyTrackingService | None = None,
        export_service: ExportService | None = None,
    ) -> None:
        self.review_service = review_service or ReviewQueueService()
        self.sending_service = sending_service or SendingPreparationService()
        self.tracking_service = tracking_service or ReplyTrackingService()
        self.export_service = export_service or ExportService()

    def find_latest_structured_live_export(self) -> Path | None:
        """Zoek de nieuwste gestructureerde live export."""
        files = sorted(EXPORTS_DIR.glob("*live*_structured.json"), key=lambda item: item.stat().st_mtime, reverse=True)
        return files[0] if files else None

    def build_queue_snapshot(self) -> QueueSnapshotResponse:
        """Maak een operationele snapshot op basis van de nieuwste live export."""
        export_path = self.find_latest_structured_live_export()
        if export_path is None:
            return QueueSnapshotResponse(
                export_name=None,
                total_leads=0,
                send_ready_count=0,
                sent_count=0,
                reply_count=0,
                review_count=0,
                leads=[],
            )

        payload = WeeklyLeadExport.model_validate_json(export_path.read_text(encoding="utf-8"))
        decisions = self.review_service.load_decisions()
        queue_leads: list[QueueLeadRead] = []

        for lead in payload.leads:
            key = self.review_service.build_key_for_lead(lead)
            decision = decisions.get(key)
            review_status = decision.decision if decision else "pending"
            send_ready = (
                review_status == "approved"
                and lead.validation_status == "passed"
                and lead.send_status in {"ready", "sent"}
            )
            primary = lead.primary_contact or lead.secondary_contact or lead.fallback_contact
            queue_leads.append(
                QueueLeadRead(
                    event_name=lead.event_name,
                    organization_name=lead.organization_name,
                    priority=lead.priority,
                    review_status=review_status,
                    qa_status=lead.validation_status,
                    send_status=lead.send_status,
                    tracking_status=lead.tracking_status,
                    send_ready=send_ready,
                    contact_name=primary.full_name if primary else None,
                    contact_email=primary.email if primary else None,
                    follow_up_status=lead.follow_up_status,
                    next_action=lead.next_action,
                    follow_up_due_date=lead.follow_up_due_date,
                    latest_reply_excerpt=lead.latest_reply_excerpt,
                )
            )

        return QueueSnapshotResponse(
            export_name=export_path.name,
            total_leads=len(queue_leads),
            send_ready_count=sum(1 for lead in queue_leads if lead.send_ready),
            sent_count=sum(1 for lead in queue_leads if lead.send_status == "sent"),
            reply_count=sum(1 for lead in queue_leads if lead.tracking_status == "reply_ontvangen"),
            review_count=sum(1 for lead in queue_leads if lead.qa_status == "review" or lead.review_status != "approved"),
            leads=queue_leads,
        )

    def build_live_readiness(self) -> LiveReadinessResponse:
        """Geef een compacte live readiness-check voor operations en dashboard."""
        settings = get_settings()
        queue = self.build_queue_snapshot()
        preflight = self.sending_service.run_gmail_preflight(test_connections=False)

        blockers: list[str] = []
        warnings: list[str] = list(preflight.warnings)

        if settings.app_mode != "live":
            blockers.append("APP_MODE staat niet op live.")
        if not queue.export_name:
            blockers.append("Er is nog geen live export beschikbaar.")
        if queue.total_leads == 0:
            blockers.append("De laatste live export bevat geen leads.")
        if queue.send_ready_count == 0:
            warnings.append("Er staan momenteel geen goedgekeurde leads verzendklaar.")
        if settings.gmail_auto_send and not preflight.ready_for_send:
            blockers.append("Gmail auto-send staat aan, maar Gmail is nog niet verzendklaar.")
        if settings.gmail_track_replies and not preflight.ready_for_reply_tracking:
            blockers.append("Gmail reply-tracking staat aan, maar tracking is nog niet klaar.")

        blockers.extend(preflight.errors)

        return LiveReadinessResponse(
            app_mode=settings.app_mode,
            export_name=queue.export_name,
            live_export_available=queue.export_name is not None,
            total_leads=queue.total_leads,
            approved_send_ready_count=queue.send_ready_count,
            sent_count=queue.sent_count,
            reply_count=queue.reply_count,
            review_count=queue.review_count,
            gmail_address=settings.gmail_address,
            gmail_ready_for_send=preflight.ready_for_send,
            gmail_ready_for_reply_tracking=preflight.ready_for_reply_tracking,
            ready_for_live_operations=not blockers,
            blockers=blockers,
            warnings=warnings,
        )

    def build_live_setup_checklist(self) -> LiveSetupChecklistResponse:
        """Maak een concrete checklist om live operations af te ronden."""
        settings = get_settings()
        readiness = self.build_live_readiness()
        items: list[SetupChecklistItem] = []

        items.append(
            SetupChecklistItem(
                key="app_mode_live",
                title="Zet de app in live modus",
                status="done" if settings.app_mode == "live" else "todo",
                detail=f"Huidige modus: {settings.app_mode}.",
                action="Zet APP_MODE=live in .env of gebruik APP_MODE=live bij je run-commando.",
            )
        )
        items.append(
            SetupChecklistItem(
                key="live_export",
                title="Genereer een live export",
                status="done" if readiness.live_export_available and readiness.total_leads > 0 else "todo",
                detail=(
                    f"Laatste export: {readiness.export_name or 'geen'} "
                    f"met {readiness.total_leads} lead(s)."
                ),
                action="Draai APP_MODE=live PYTHONPATH=. .venv/bin/python scripts/run_pipeline.py.",
            )
        )
        items.append(
            SetupChecklistItem(
                key="review_queue",
                title="Keur live leads handmatig goed",
                status="done" if readiness.approved_send_ready_count > 0 else "todo",
                detail=f"{readiness.approved_send_ready_count} lead(s) staan nu goedgekeurd en verzendklaar.",
                action="Open het Streamlit-dashboard en zet bruikbare leads op approved.",
            )
        )
        items.append(
            SetupChecklistItem(
                key="gmail_enabled",
                title="Schakel Gmail verzending in",
                status="done" if settings.gmail_enabled else "todo",
                detail=f"GMAIL_ENABLED staat nu op {'true' if settings.gmail_enabled else 'false'}.",
                action="Zet GMAIL_ENABLED=true in .env als je echte verzending wilt gebruiken.",
            )
        )
        items.append(
            SetupChecklistItem(
                key="gmail_address",
                title="Vul het Gmail-adres in",
                status="done" if bool(settings.gmail_address) else "todo",
                detail=f"Huidig adres: {settings.gmail_address or 'niet ingesteld'}.",
                action="Zet GMAIL_ADDRESS op het gekozen B&L verzendadres in .env.",
            )
        )
        items.append(
            SetupChecklistItem(
                key="gmail_app_password",
                title="Vul een Gmail app-wachtwoord in",
                status="done" if bool(settings.gmail_app_password) else "todo",
                detail="App-wachtwoord is nodig voor SMTP en IMAP.",
                action="Genereer een Gmail app-wachtwoord en zet het in GMAIL_APP_PASSWORD.",
            )
        )
        items.append(
            SetupChecklistItem(
                key="gmail_preflight",
                title="Controleer Gmail preflight",
                status=(
                    "done"
                    if settings.gmail_enabled and readiness.gmail_ready_for_send
                    else "todo"
                ),
                detail=(
                    "Gmail is verzendklaar."
                    if readiness.gmail_ready_for_send
                    else "Gmail is nog niet verzendklaar volgens de preflight."
                ),
                action="Draai APP_MODE=live PYTHONPATH=. .venv/bin/python scripts/check_gmail_setup.py.",
            )
        )
        items.append(
            SetupChecklistItem(
                key="reply_tracking",
                title="Activeer reply-tracking",
                status=(
                    "done"
                    if settings.gmail_track_replies and readiness.gmail_ready_for_reply_tracking
                    else "todo"
                ),
                detail=(
                    "Reply-tracking is klaar."
                    if readiness.gmail_ready_for_reply_tracking
                    else "Reply-tracking is nog niet actief of niet gereed."
                ),
                action="Zet GMAIL_TRACK_REPLIES=true en draai daarna scripts/sync_replies.py.",
            )
        )

        completed_count = sum(1 for item in items if item.status == "done")
        return LiveSetupChecklistResponse(
            app_mode=settings.app_mode,
            items=items,
            completed_count=completed_count,
            remaining_count=len(items) - completed_count,
        )

    def build_operations_report(self) -> OperationsReportResponse:
        """Combineer readiness, checklist en queue in één operationeel rapport."""
        return OperationsReportResponse(
            generated_at=datetime.now(),
            readiness=self.build_live_readiness(),
            checklist=self.build_live_setup_checklist(),
            queue=self.build_queue_snapshot(),
        )

    def process_send_queue(self) -> QueueRunResponse:
        """Verwerk goedgekeurde live leads uit de nieuwste export."""
        export_path = self.find_latest_structured_live_export()
        if export_path is None:
            return QueueRunResponse(export_name=None, processed_count=0, results=[])

        payload = WeeklyLeadExport.model_validate_json(export_path.read_text(encoding="utf-8"))
        decisions = self.review_service.load_decisions()
        settings = get_settings()
        remaining_slots = self._remaining_daily_slots(payload, settings.gmail_daily_cap)
        processed: list[QueueRunResult] = []

        for lead in payload.leads:
            if lead.send_status == "sent":
                continue
            decision = decisions.get(self.review_service.build_key_for_lead(lead))
            if decision is None or decision.decision != "approved":
                continue
            if lead.validation_status != "passed":
                continue
            if remaining_slots <= 0:
                lead.send_status = "review"
                lead.send_notes = "Daglimiet bereikt; lead blijft klaarstaan voor een volgende verzendronde."
                processed.append(
                    QueueRunResult(
                        event_name=lead.event_name,
                        organization_name=lead.organization_name,
                        review_status=decision.decision,
                        send_status=lead.send_status,
                        send_recipient=lead.send_recipient,
                        send_provider=lead.send_provider,
                        sent_at=lead.sent_at,
                        tracking_status=lead.tracking_status,
                        latest_tracking_event=lead.latest_tracking_event,
                        latest_reply_excerpt=lead.latest_reply_excerpt,
                    )
                )
                continue

            prepared = self.sending_service.prepare_send(lead, daily_cap=settings.gmail_daily_cap)
            if prepared.status == "sent":
                lead.send_status = prepared.status
                lead.send_channel = prepared.channel
                lead.send_recipient = prepared.recipient
                lead.send_notes = prepared.notes
                lead.send_provider = prepared.provider
                lead.send_message_id = prepared.message_id
                lead.sent_at = prepared.sent_at
                reply_event = self.tracking_service.check_gmail_reply(lead.event_name, prepared.recipient, prepared.message_id)
                if reply_event is None:
                    monitor_event = self.tracking_service.build_monitoring_event(
                        lead.event_name,
                        prepared.recipient,
                        prepared.channel,
                    )
                    lead.tracking_status = "monitoring_ready"
                    lead.latest_tracking_event = monitor_event.event_type
                else:
                    lead.tracking_status = "reply_ontvangen"
                    lead.latest_tracking_event = reply_event.event_type
                    lead.latest_reply_excerpt = str(reply_event.metadata.get("reply_excerpt", "")) or None
                remaining_slots -= 1
            else:
                lead.send_status = prepared.status
                lead.send_channel = prepared.channel
                lead.send_recipient = prepared.recipient
                lead.send_notes = prepared.notes
                lead.send_provider = prepared.provider
                lead.send_message_id = prepared.message_id
                lead.sent_at = prepared.sent_at

            processed.append(
                QueueRunResult(
                    event_name=lead.event_name,
                    organization_name=lead.organization_name,
                    review_status=decision.decision,
                    send_status=lead.send_status,
                    send_recipient=lead.send_recipient,
                    send_provider=lead.send_provider,
                    sent_at=lead.sent_at,
                    tracking_status=lead.tracking_status,
                    latest_tracking_event=lead.latest_tracking_event,
                    latest_reply_excerpt=lead.latest_reply_excerpt,
                )
            )

        self.export_service.export_weekly_leads(payload.lead_batch_name, payload.leads)
        return QueueRunResponse(export_name=export_path.name, processed_count=len(processed), results=processed)

    def sync_replies(self) -> ReplySyncResponse:
        """Synchroniseer replies terug in de nieuwste live export."""
        export_path = self.find_latest_structured_live_export()
        if export_path is None:
            return ReplySyncResponse(export_name=None, synced_count=0, results=[])

        payload = WeeklyLeadExport.model_validate_json(export_path.read_text(encoding="utf-8"))
        synced: list[QueueRunResult] = []
        for lead in payload.leads:
            if lead.send_status != "sent" or lead.send_channel != "email" or not lead.send_message_id:
                continue
            event = self.tracking_service.check_gmail_reply(lead.event_name, lead.send_recipient, lead.send_message_id)
            if event is None:
                continue
            lead.tracking_status = "reply_ontvangen"
            lead.latest_tracking_event = event.event_type
            lead.latest_reply_excerpt = str(event.metadata.get("reply_excerpt", "")) or None
            synced.append(
                QueueRunResult(
                    event_name=lead.event_name,
                    organization_name=lead.organization_name,
                    send_status=lead.send_status,
                    send_recipient=lead.send_recipient,
                    send_provider=lead.send_provider,
                    sent_at=lead.sent_at,
                    tracking_status=lead.tracking_status,
                    latest_tracking_event=lead.latest_tracking_event,
                    latest_reply_excerpt=lead.latest_reply_excerpt,
                )
            )

        self.export_service.export_weekly_leads(payload.lead_batch_name, payload.leads)
        return ReplySyncResponse(export_name=export_path.name, synced_count=len(synced), results=synced)

    def _remaining_daily_slots(self, payload: WeeklyLeadExport, daily_cap: int) -> int:
        """Bereken hoeveel Gmail-verzendingen vandaag nog beschikbaar zijn."""
        sent_today = 0
        today = datetime.now().date()
        for lead in payload.leads:
            if lead.send_status != "sent" or not lead.sent_at:
                continue
            if lead.sent_at.date() == today:
                sent_today += 1
        return max(0, daily_cap - sent_today)
