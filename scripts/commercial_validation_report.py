"""Genereer een verkoopklaar validatierapport op basis van de nieuwste live export."""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.logging import configure_logging
from app.services.operations.commercial_validation import CommercialValidationService


def main() -> None:
    """Bouw een commercieel validatierapport en schrijf verkoopbestanden weg."""
    load_dotenv()
    configure_logging()
    service = CommercialValidationService()
    report = service.build_report()
    outputs = service.write_outputs(report)

    print("Commerciële validatie")
    print(f"Live export: {report.export_name}")
    print(f"Totaal leads: {report.total_leads}")
    print(f"Officiële sites: {report.official_site_count}")
    print(f"Named contacts: {report.named_contact_count}")
    print(f"Bruikbare mails: {report.usable_mail_count}")
    print(f"Conceptmails: {report.draft_count}")
    print(f"Sterkste segment: {report.strongest_segment or 'nog niet duidelijk'}")
    print("Bestanden:")
    for label, path in outputs.items():
        print(f"- {label}: {path.as_posix()}")


if __name__ == "__main__":
    main()
