"""Toon een compacte live readiness-check voor B&L Productions."""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.logging import configure_logging
from app.services.operations.service import OperationsService


def main() -> None:
    """Print een compacte readiness-check voor live draaien, verzenden en opvolgen."""
    load_dotenv()
    configure_logging()
    readiness = OperationsService().build_live_readiness()

    print("Live readiness rapport")
    print(f"Modus: {readiness.app_mode}")
    print(f"Live export beschikbaar: {'ja' if readiness.live_export_available else 'nee'}")
    print(f"Laatste export: {readiness.export_name or 'geen'}")
    print(f"Totaal leads: {readiness.total_leads}")
    print(f"Goedgekeurd en verzendklaar: {readiness.approved_send_ready_count}")
    print(f"Verzonden: {readiness.sent_count}")
    print(f"Replies: {readiness.reply_count}")
    print(f"Review nodig: {readiness.review_count}")
    print(f"Gmail adres: {readiness.gmail_address or 'niet ingesteld'}")
    print(f"Gmail verzendklaar: {'ja' if readiness.gmail_ready_for_send else 'nee'}")
    print(f"Gmail tracking-klaar: {'ja' if readiness.gmail_ready_for_reply_tracking else 'nee'}")
    print(f"Klaar voor live operations: {'ja' if readiness.ready_for_live_operations else 'nee'}")

    for warning in readiness.warnings:
        print(f"Waarschuwing: {warning}")
    for blocker in readiness.blockers:
        print(f"Blokkade: {blocker}")

    if readiness.blockers:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
