"""Trackingservice voor replies en engagement, met optionele Gmail-monitoring."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import email
import imaplib
from typing import Optional

from app.core.config import get_settings


@dataclass
class ReplyTrackingEvent:
    """Eenvoudige representatie van een reply- of click-event."""

    lead_name: str
    event_type: str
    timestamp: datetime
    metadata: dict[str, object]


class ReplyTrackingService:
    """Houdt reply- en engagementevents bij voor latere optimalisatie."""

    def build_monitoring_event(self, lead_name: str, recipient: Optional[str], channel: str) -> ReplyTrackingEvent:
        """Maak een tracking-event voor een lead die klaarstaat voor monitoring."""
        return ReplyTrackingEvent(
            lead_name=lead_name,
            event_type="monitoring_ready",
            timestamp=datetime.now(timezone.utc),
            metadata={"recipient": recipient, "channel": channel},
        )

    def build_open_event(self, lead_name: str, recipient: Optional[str]) -> ReplyTrackingEvent:
        """Maak een tracking-event voor een geopende mail of profielview."""
        return ReplyTrackingEvent(
            lead_name=lead_name,
            event_type="opened",
            timestamp=datetime.now(timezone.utc),
            metadata={"recipient": recipient},
        )

    def build_reply_event(self, lead_name: str, reply_excerpt: str) -> ReplyTrackingEvent:
        """Maak een tracking-event voor een reply."""
        return ReplyTrackingEvent(
            lead_name=lead_name,
            event_type="replied",
            timestamp=datetime.now(timezone.utc),
            metadata={"reply_excerpt": reply_excerpt[:240]},
        )

    def check_gmail_reply(
        self,
        lead_name: str,
        recipient: Optional[str],
        message_id: Optional[str],
    ) -> Optional[ReplyTrackingEvent]:
        """Check Gmail IMAP for a reply to a sent message."""
        settings = get_settings()
        if not settings.gmail_enabled or not settings.gmail_track_replies:
            return None
        if not settings.gmail_address or not settings.gmail_app_password:
            return None
        try:
            return self._check_reply_via_imap(lead_name, recipient, message_id)
        except Exception:
            return None

    def _check_reply_via_imap(
        self,
        lead_name: str,
        recipient: Optional[str],
        message_id: Optional[str],
    ) -> Optional[ReplyTrackingEvent]:
        """Search Gmail inbox for a reply matching the outbound message."""
        settings = get_settings()
        with imaplib.IMAP4_SSL(settings.gmail_imap_host, settings.gmail_imap_port) as mail:
            mail.login(settings.gmail_address, settings.gmail_app_password)
            mail.select("INBOX")
            search_terms = ["ALL"]
            if recipient:
                search_terms.extend(["FROM", f'"{recipient}"'])
            status, data = mail.search(None, *search_terms)
            if status != "OK" or not data or not data[0]:
                return None
            message_ids = data[0].split()
            for item in reversed(message_ids[-25:]):
                fetch_status, payload = mail.fetch(item, "(RFC822)")
                if fetch_status != "OK" or not payload:
                    continue
                raw_bytes = payload[0][1]
                message = email.message_from_bytes(raw_bytes)
                references = message.get("References", "")
                in_reply_to = message.get("In-Reply-To", "")
                if message_id and message_id not in references and message_id not in in_reply_to:
                    continue
                excerpt = self._extract_excerpt(message)
                event = self.build_reply_event(lead_name, excerpt)
                event.metadata.update(
                    {
                        "sender": message.get("From"),
                        "subject": message.get("Subject"),
                    }
                )
                return event
        return None

    def _extract_excerpt(self, message) -> str:
        """Extract a short text excerpt from an email message."""
        if message.is_multipart():
            for part in message.walk():
                if part.get_content_type() == "text/plain":
                    payload = part.get_payload(decode=True) or b""
                    return payload.decode(errors="ignore").strip()[:240]
        payload = message.get_payload(decode=True) or b""
        return payload.decode(errors="ignore").strip()[:240]
