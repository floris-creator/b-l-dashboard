"""Verzendservice voor outbound e-mails met optionele Gmail-koppeling."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
import imaplib
import smtplib
from typing import Optional
import uuid

from app.core.config import get_settings
from app.schemas.lead import LeadCandidate


@dataclass
class SendPreparationResult:
    """Beschrijft de actuele verzendstatus van een lead."""

    lead_name: str
    channel: str
    recipient: Optional[str]
    status: str
    notes: str
    prepared_at: datetime
    provider: Optional[str] = None
    message_id: Optional[str] = None
    sent_at: Optional[datetime] = None


@dataclass
class GmailPreflightResult:
    """Beschrijft of Gmail praktisch inzetbaar is voor verzenden en tracking."""

    enabled: bool
    ready_for_send: bool
    ready_for_reply_tracking: bool
    tested_connections: bool
    errors: list[str]
    warnings: list[str]


class SendingPreparationService:
    """Bouwt een veilige verzendvoorbereiding en kan optioneel direct via Gmail versturen."""

    def run_gmail_preflight(self, test_connections: bool = False) -> GmailPreflightResult:
        """Controleer of Gmail-config en optionele verbindingen bruikbaar zijn."""
        settings = get_settings()
        errors: list[str] = []
        warnings: list[str] = []

        if not settings.gmail_enabled:
            warnings.append("Gmail staat uit; verzending blijft handmatig of in review.")
            return GmailPreflightResult(
                enabled=False,
                ready_for_send=False,
                ready_for_reply_tracking=False,
                tested_connections=False,
                errors=errors,
                warnings=warnings,
            )

        if not settings.gmail_address:
            errors.append("GMAIL_ADDRESS ontbreekt.")
        if not settings.gmail_app_password:
            errors.append("GMAIL_APP_PASSWORD ontbreekt.")

        ready_for_send = not errors
        ready_for_reply_tracking = not errors and settings.gmail_track_replies

        if settings.gmail_auto_send and not ready_for_send:
            errors.append("Gmail auto-send staat aan, maar de verplichte Gmail-config is niet compleet.")
        if settings.gmail_track_replies and not ready_for_reply_tracking:
            errors.append("Gmail reply-tracking staat aan, maar de verplichte Gmail-config is niet compleet.")

        tested = False
        if test_connections and ready_for_send:
            tested = True
            smtp_error = self._test_smtp_connection()
            if smtp_error:
                errors.append(smtp_error)
                ready_for_send = False
            if settings.gmail_track_replies:
                imap_error = self._test_imap_connection()
                if imap_error:
                    errors.append(imap_error)
                    ready_for_reply_tracking = False

        return GmailPreflightResult(
            enabled=True,
            ready_for_send=ready_for_send,
            ready_for_reply_tracking=ready_for_reply_tracking,
            tested_connections=tested,
            errors=errors,
            warnings=warnings,
        )

    def prepare_send(self, lead: LeadCandidate, daily_cap: int = 20) -> SendPreparationResult:
        """Bepaal of een lead klaar is voor latere outbound-verzending."""
        recipient = None
        if lead.primary_contact and lead.primary_contact.email:
            recipient = lead.primary_contact.email
        elif lead.primary_contact and lead.primary_contact.linkedin_url:
            recipient = lead.primary_contact.linkedin_url
        elif lead.secondary_contact and lead.secondary_contact.email:
            recipient = lead.secondary_contact.email

        settings = get_settings()

        if not recipient:
            status = "blocked"
            notes = "Geen direct kanaal beschikbaar; handmatige verificatie nodig voor verzending."
        elif lead.validation_status != "passed":
            status = "review"
            notes = "Lead heeft nog QA-review nodig voordat automatische verzending verantwoord is."
        else:
            status = "ready"
            notes = f"Lead is voorbereid voor outbound binnen een dagcap van {daily_cap} berichten."

        channel = "email" if recipient and "@" in recipient else "linkedin"
        result = SendPreparationResult(
            lead_name=lead.event_name,
            channel=channel,
            recipient=recipient,
            status=status,
            notes=notes,
            prepared_at=datetime.now(timezone.utc),
        )
        if channel == "email":
            result.provider = "gmail" if settings.gmail_enabled else "manual"

        if (
            channel == "email"
            and result.status == "ready"
            and recipient
            and settings.gmail_enabled
            and settings.gmail_auto_send
        ):
            return self.send_via_gmail(lead, result)

        if channel == "email" and settings.gmail_enabled and not settings.gmail_auto_send and result.status == "ready":
            result.notes = "Gmail is gekoppeld. Lead staat klaar om na review of handmatige bevestiging te verzenden."
        return result

    def send_via_gmail(self, lead: LeadCandidate, result: SendPreparationResult) -> SendPreparationResult:
        """Send an email via Gmail SMTP when configured."""
        settings = get_settings()
        if not settings.gmail_address or not settings.gmail_app_password:
            result.status = "review"
            result.provider = "gmail"
            result.notes = "Gmail is ingeschakeld, maar adres of app-wachtwoord ontbreekt."
            return result

        message = EmailMessage()
        message_id = f"<{uuid.uuid4()}@bnlproductions.local>"
        message["Subject"] = lead.draft_email_subject or lead.outreach_subject or f"Opvolging voor {lead.event_name}"
        message["From"] = f"{settings.gmail_from_name} <{settings.gmail_address}>"
        message["To"] = result.recipient
        message["Message-ID"] = message_id
        message.set_content(lead.draft_email_body or lead.outreach_draft or "")

        try:
            self._send_email_message(message)
            result.status = "sent"
            result.provider = "gmail"
            result.message_id = message_id
            result.sent_at = datetime.now(timezone.utc)
            result.notes = f"Gmail-verzending uitgevoerd naar {result.recipient}."
            return result
        except Exception as exc:
            result.status = "review"
            result.provider = "gmail"
            result.notes = f"Gmail-verzending mislukt: {exc}"
            return result

    def _send_email_message(self, message: EmailMessage) -> None:
        """Send a MIME email via Gmail SMTP."""
        settings = get_settings()
        if settings.gmail_smtp_port == 465:
            with smtplib.SMTP_SSL(settings.gmail_smtp_host, settings.gmail_smtp_port) as smtp:
                smtp.login(settings.gmail_address, settings.gmail_app_password)
                smtp.send_message(message)
            return

        with smtplib.SMTP(settings.gmail_smtp_host, settings.gmail_smtp_port) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.ehlo()
            smtp.login(settings.gmail_address, settings.gmail_app_password)
            smtp.send_message(message)

    def _test_smtp_connection(self) -> Optional[str]:
        """Controleer of SMTP-login werkt zonder een echte mail te versturen."""
        settings = get_settings()
        try:
            if settings.gmail_smtp_port == 465:
                with smtplib.SMTP_SSL(settings.gmail_smtp_host, settings.gmail_smtp_port) as smtp:
                    smtp.login(settings.gmail_address, settings.gmail_app_password)
                return None
            with smtplib.SMTP(settings.gmail_smtp_host, settings.gmail_smtp_port) as smtp:
                smtp.ehlo()
                smtp.starttls()
                smtp.ehlo()
                smtp.login(settings.gmail_address, settings.gmail_app_password)
            return None
        except Exception as exc:
            return f"SMTP-check mislukt: {exc}"

    def _test_imap_connection(self) -> Optional[str]:
        """Controleer of IMAP-login werkt voor reply-tracking."""
        settings = get_settings()
        try:
            with imaplib.IMAP4_SSL(settings.gmail_imap_host, settings.gmail_imap_port) as mail:
                mail.login(settings.gmail_address, settings.gmail_app_password)
                mail.select("INBOX")
            return None
        except Exception as exc:
            return f"IMAP-check mislukt: {exc}"
