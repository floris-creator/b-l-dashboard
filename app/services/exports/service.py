"""Export weekly lead lists to files."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.core.config import get_settings
from app.core.logging import get_logger
from app.schemas.lead import LeadCandidate, WeeklyLeadExport


class ExportService:
    """Exports lead batches to CSV and JSON files."""

    def __init__(self) -> None:
        self.logger = get_logger(self.__class__.__name__)

    def export_weekly_leads(
        self,
        batch_name: str,
        leads: list[LeadCandidate],
        workflow_trace: list[dict[str, object]] | None = None,
    ) -> tuple[WeeklyLeadExport, dict[str, Path]]:
        """Write a lead batch to disk and return the payload and export paths."""
        payload = WeeklyLeadExport(
            generated_at=datetime.now(timezone.utc),
            lead_batch_name=batch_name,
            leads=leads,
            workflow_trace=workflow_trace or [],
        )

        export_dir = get_settings().export_dir
        export_dir.mkdir(parents=True, exist_ok=True)
        csv_path = export_dir / f"{batch_name}.csv"
        json_path = export_dir / f"{batch_name}.json"
        structured_json_path = export_dir / f"{batch_name}_structured.json"
        sales_csv_path = export_dir / f"{batch_name}_sales_followup.csv"
        sales_json_path = export_dir / f"{batch_name}_sales_followup.json"

        dataframe = pd.DataFrame([self._export_row(lead) for lead in leads])
        dataframe.to_csv(csv_path, index=False)
        dataframe.to_json(json_path, orient="records", indent=2, force_ascii=False)
        structured_json_path.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
        sales_rows = [self._sales_followup_row(lead) for lead in leads]
        sales_dataframe = pd.DataFrame(sales_rows)
        if not sales_dataframe.empty:
            sales_dataframe = sales_dataframe.sort_values(
                by=["Verzendklaar", "Review status", "Lead score", "Naam"],
                ascending=[False, True, False, True],
                na_position="last",
            )
        sales_dataframe.to_csv(sales_csv_path, index=False)
        sales_dataframe.to_json(sales_json_path, orient="records", indent=2, force_ascii=False)
        self.logger.info(
            "export_completed",
            extra={
                "batch_name": batch_name,
                "lead_count": len(leads),
                "csv_path": csv_path.as_posix(),
                "json_path": json_path.as_posix(),
                "structured_json_path": structured_json_path.as_posix(),
                "sales_csv_path": sales_csv_path.as_posix(),
                "sales_json_path": sales_json_path.as_posix(),
                "workflow_trace_count": len(payload.workflow_trace),
            },
        )

        return payload, {
            "csv": csv_path,
            "json": json_path,
            "structured_json": structured_json_path,
            "sales_csv": sales_csv_path,
            "sales_json": sales_json_path,
        }

    def _export_row(self, lead: LeadCandidate) -> dict[str, object]:
        """Build a single export row with the required fields."""
        primary = lead.primary_contact or lead.secondary_contact or lead.fallback_contact
        return {
            "Naam": lead.event_name,
            "Lead type": lead.lead_type,
            "Niche": lead.niche,
            "Datum": lead.event_date.isoformat() if lead.event_date else None,
            "Type": lead.event_type,
            "Bezoekers": lead.estimated_attendance,
            "Organisatie": lead.organization_name,
            "Website": lead.organization_website,
            "Afstand km": lead.distance_km,
            "Nabijheid": lead.proximity_label,
            "Contactpersoon": primary.full_name if primary else None,
            "Functie": primary.role if primary else None,
            "Email": primary.email if primary else None,
            "LinkedIn": primary.linkedin_url if primary else None,
            "Confidence score": primary.confidence_score if primary else None,
            "Relevance score": primary.relevance_score if primary else None,
            "Lead score": lead.fit_score,
            "Prioriteit": lead.priority,
            "Lead temperature": lead.lead_temperature,
            "Service fit": lead.service_fit,
            "Aanbevolen outreach datum": (
                lead.recommended_outreach_date.isoformat() if lead.recommended_outreach_date else None
            ),
            "Research summary": lead.research_summary,
            "Opportunity summary": lead.opportunity_summary,
            "Draft email subject": lead.draft_email_subject or lead.outreach_subject,
            "Draft email body": lead.draft_email_body or lead.outreach_draft,
            "Draft linkedin message": lead.draft_linkedin_message,
            "Reasoning summary": lead.reasoning_summary,
            "QA status": lead.validation_status,
            "Validation warnings": " | ".join(lead.validation_warnings),
            "Send status": lead.send_status,
            "Send channel": lead.send_channel,
            "Send recipient": lead.send_recipient,
            "Send provider": lead.send_provider,
            "Send notes": lead.send_notes,
            "Send message id": lead.send_message_id,
            "Sent at": lead.sent_at.isoformat() if lead.sent_at else None,
            "Tracking status": lead.tracking_status,
            "Latest tracking event": lead.latest_tracking_event,
            "Latest reply excerpt": lead.latest_reply_excerpt,
            "Learning summary": lead.learning_summary,
            "Opvolgstatus": lead.follow_up_status,
            "Volgende stap": lead.next_action,
            "Opvolgdatum": lead.follow_up_due_date.isoformat() if lead.follow_up_due_date else None,
        }

    def _sales_followup_row(self, lead: LeadCandidate) -> dict[str, object]:
        """Build a compact row specifically for sales opvolging."""
        primary = lead.primary_contact or lead.secondary_contact or lead.fallback_contact
        review_status = "approved" if lead.validation_status == "passed" and lead.send_status in {"ready", "sent"} else "pending"
        send_ready = "ja" if lead.validation_status == "passed" and lead.send_status in {"ready", "sent"} else "nee"
        return {
            "Naam": lead.event_name,
            "Organisatie": lead.organization_name,
            "Lead type": lead.lead_type,
            "Niche": lead.niche,
            "Type": lead.event_type,
            "Datum": lead.event_date.isoformat() if lead.event_date else None,
            "Afstand km": lead.distance_km,
            "Nabijheid": lead.proximity_label,
            "Contactpersoon": primary.full_name if primary else None,
            "Functie": primary.role if primary else None,
            "Email": primary.email if primary else None,
            "LinkedIn": primary.linkedin_url if primary else None,
            "Lead score": lead.fit_score,
            "Prioriteit": lead.priority,
            "Lead temperature": lead.lead_temperature,
            "Service fit": lead.service_fit,
            "Research summary": lead.research_summary,
            "Opportunity summary": lead.opportunity_summary,
            "Reasoning summary": lead.reasoning_summary,
            "Draft email subject": lead.draft_email_subject or lead.outreach_subject,
            "Draft email body": lead.draft_email_body or lead.outreach_draft,
            "QA status": lead.validation_status,
            "Validation warnings": " | ".join(lead.validation_warnings),
            "Review status": review_status,
            "Verzendklaar": send_ready,
            "Send status": lead.send_status,
            "Tracking status": lead.tracking_status,
            "Opvolgstatus": lead.follow_up_status,
            "Volgende stap": lead.next_action,
            "Opvolgdatum": lead.follow_up_due_date.isoformat() if lead.follow_up_due_date else None,
        }
