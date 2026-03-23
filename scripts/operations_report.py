"""Toon één gecombineerd operations-rapport voor B&L Productions."""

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
    """Print een compact operations-overzicht voor live gebruik."""
    load_dotenv()
    configure_logging()
    report = OperationsService().build_operations_report()

    print("Operations rapport")
    print(f"Gegenereerd: {report.generated_at.isoformat()}")
    print(f"Modus: {report.readiness.app_mode}")
    print(f"Live operations gereed: {'ja' if report.readiness.ready_for_live_operations else 'nee'}")
    print(f"Laatste export: {report.readiness.export_name or 'geen'}")
    print(f"Totaal leads: {report.queue.total_leads}")
    print(f"Verzendklaar: {report.queue.send_ready_count}")
    print(f"Verzonden: {report.queue.sent_count}")
    print(f"Replies: {report.queue.reply_count}")
    print(f"Checklist afgerond: {report.checklist.completed_count}")
    print(f"Checklist open: {report.checklist.remaining_count}")

    for blocker in report.readiness.blockers:
        print(f"Blokkade: {blocker}")
    for warning in report.readiness.warnings:
        print(f"Waarschuwing: {warning}")


if __name__ == "__main__":
    main()
