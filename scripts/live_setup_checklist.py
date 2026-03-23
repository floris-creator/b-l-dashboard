"""Print een praktische checklist om live modus voor B&L Productions af te ronden."""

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
    """Toon welke live setup-stappen al klaar zijn en welke nog openstaan."""
    load_dotenv()
    configure_logging()
    checklist = OperationsService().build_live_setup_checklist()

    print("Live setup checklist")
    print(f"Modus: {checklist.app_mode}")
    print(f"Afgerond: {checklist.completed_count}")
    print(f"Open: {checklist.remaining_count}")

    for item in checklist.items:
        icon = "DONE" if item.status == "done" else "TODO"
        print(f"[{icon}] {item.title}")
        print(f"  Detail: {item.detail}")
        if item.action:
            print(f"  Actie: {item.action}")

    if checklist.remaining_count:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
