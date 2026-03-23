"""Toon een compact bronrapport voor live discovery."""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.paths import DISCOVERY_REPORT_PATH
from app.core.logging import configure_logging
from app.services.discovery.service import DiscoveryService


def main() -> None:
    """Print per bron een overzicht van live discovery-resultaten."""
    load_dotenv()
    configure_logging()
    service = DiscoveryService()
    reports = service.refresh_live_source_report(include_benelux=False)

    print("Discovery bronrapport")
    print(f"Cachebestand: {DISCOVERY_REPORT_PATH.as_posix()}")
    for report in reports:
        print(f"- {report.source_name}")
        print(f"  status: {report.status}")
        print(f"  ruw: {report.raw_count}")
        print(f"  na filters: {report.filtered_count}")
        print(f"  geldig: {report.valid_count}")
        if report.sample_event_names:
            print(f"  voorbeelden: {', '.join(report.sample_event_names)}")
        if report.notes:
            print(f"  notitie: {report.notes}")


if __name__ == "__main__":
    main()
