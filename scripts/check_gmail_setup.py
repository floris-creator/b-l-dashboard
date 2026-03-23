"""Controleer of de Gmail-config klaar is voor live verzending en reply-tracking."""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.services.sending.service import SendingPreparationService


def main() -> None:
    """Voer een Gmail preflight uit op basis van de huidige .env-config."""
    load_dotenv()
    configure_logging()
    settings = get_settings()
    service = SendingPreparationService()
    result = service.run_gmail_preflight(test_connections=settings.gmail_test_connections)

    print("Gmail preflight")
    print(f"Gmail actief: {'ja' if settings.gmail_enabled else 'nee'}")
    print(f"Auto-send actief: {'ja' if settings.gmail_auto_send else 'nee'}")
    print(f"Reply-tracking actief: {'ja' if settings.gmail_track_replies else 'nee'}")
    print(f"SMTP host: {settings.gmail_smtp_host}:{settings.gmail_smtp_port}")
    print(f"IMAP host: {settings.gmail_imap_host}:{settings.gmail_imap_port}")
    print(f"Verzendklaar: {'ja' if result.ready_for_send else 'nee'}")
    print(f"Tracking-klaar: {'ja' if result.ready_for_reply_tracking else 'nee'}")
    print(f"Verbindingstest uitgevoerd: {'ja' if result.tested_connections else 'nee'}")

    for warning in result.warnings:
        print(f"Waarschuwing: {warning}")
    for error in result.errors:
        print(f"Fout: {error}")

    if result.errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
