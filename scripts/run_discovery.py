"""Run the event discovery module and print normalized results."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.services.discovery.service import DiscoveryService


def main() -> None:
    """Run discovery and print the resulting events."""
    service = DiscoveryService()
    if service.settings.app_mode == "live":
        service.refresh_live_source_report(include_benelux=False)
    events = service.discover_events(include_benelux=False)
    print(f"Discovered {len(events)} events")
    for event in events:
        print(event.model_dump_json())


if __name__ == "__main__":
    main()
