"""Commercial validation helpers for sales demos and handover exports."""

from __future__ import annotations

import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from app.core.paths import DISCOVERY_REPORT_PATH, EXPORTS_DIR, HANDOVER_DIR, LLM_FALLBACK_LOG_PATH
from app.schemas.commercial_validation import (
    CommercialValidationReport,
    EventTypeValidationSummary,
    ShowcaseLead,
)
from app.schemas.lead import ContactInsight, LeadCandidate, WeeklyLeadExport


class CommercialValidationService:
    """Builds sales-ready validation reports from the latest live export."""

    SEGMENT_LABELS = ("festivals", "zakelijke events", "horeca-events")

    def find_latest_live_export(self) -> Path | None:
        """Find the latest structured live export."""
        files = sorted(EXPORTS_DIR.glob("*live*_structured.json"), key=lambda item: item.stat().st_mtime, reverse=True)
        return files[0] if files else None

    def load_latest_live_export(self) -> tuple[Path, WeeklyLeadExport] | None:
        """Load the latest structured live export payload."""
        export_path = self.find_latest_live_export()
        if export_path is None:
            return None
        payload = WeeklyLeadExport.model_validate_json(export_path.read_text(encoding="utf-8"))
        return export_path, payload

    def build_report(self) -> CommercialValidationReport:
        """Summarize live output in a commercially honest, sales-ready report."""
        loaded = self.load_latest_live_export()
        if loaded is None:
            raise FileNotFoundError("Geen live structured export gevonden.")

        export_path, payload = loaded
        leads = payload.leads
        segment_summaries = [self._build_segment_summary(segment, leads) for segment in self.SEGMENT_LABELS]
        strongest_segment = self._strongest_segment(segment_summaries)
        showcase_leads = self._build_showcase(leads)

        official_site_count = sum(1 for lead in leads if lead.organization_website)
        named_contact_count = sum(1 for lead in leads if self._has_named_contact(lead))
        usable_mail_count = sum(1 for lead in leads if self._has_usable_mail(lead))
        draft_count = sum(1 for lead in leads if self._has_draft(lead))
        review_or_better_count = sum(1 for lead in leads if lead.validation_status in {"passed", "review"})

        report = CommercialValidationReport(
            generated_at=datetime.now(timezone.utc),
            export_name=export_path.name,
            total_leads=len(leads),
            official_site_count=official_site_count,
            named_contact_count=named_contact_count,
            usable_mail_count=usable_mail_count,
            draft_count=draft_count,
            review_or_better_count=review_or_better_count,
            strongest_segment=strongest_segment,
            segment_summaries=segment_summaries,
            showcase_leads=showcase_leads,
            validated_claims=self._validated_claims(segment_summaries, len(leads), official_site_count, usable_mail_count, draft_count),
            claim_cautions=self._claim_cautions(segment_summaries, review_or_better_count),
        )
        return report

    def write_outputs(self, report: CommercialValidationReport) -> dict[str, Path]:
        """Write JSON, Markdown, showcase exports and sales claims to the exports directory."""
        EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
        report_json = EXPORTS_DIR / "commercial_validation_live.json"
        report_md = EXPORTS_DIR / "commercial_validation_live.md"
        showcase_json = EXPORTS_DIR / "demo_showcase_live.json"
        showcase_csv = EXPORTS_DIR / "demo_showcase_live.csv"
        claims_md = EXPORTS_DIR / "sales_claims_live.md"

        report_json.write_text(report.model_dump_json(indent=2), encoding="utf-8")
        report_md.write_text(self._report_markdown(report), encoding="utf-8")

        showcase_rows = [lead.model_dump() for lead in report.showcase_leads]
        showcase_json.write_text(json.dumps(showcase_rows, indent=2, ensure_ascii=False), encoding="utf-8")
        pd.DataFrame(showcase_rows).to_csv(showcase_csv, index=False)
        claims_md.write_text(self._claims_markdown(report), encoding="utf-8")

        handover_paths = self._write_handover_package(
            report=report,
            source_paths=[report_json, report_md, showcase_json, showcase_csv, claims_md],
        )

        output_paths = {
            "report_json": report_json,
            "report_md": report_md,
            "showcase_json": showcase_json,
            "showcase_csv": showcase_csv,
            "claims_md": claims_md,
        }
        output_paths.update(handover_paths)
        return output_paths

    def _build_segment_summary(self, segment: str, leads: list[LeadCandidate]) -> EventTypeValidationSummary:
        segment_leads = [lead for lead in leads if self._segment_for_lead(lead) == segment]
        ranked_examples = sorted(segment_leads, key=self._showcase_score, reverse=True)[:3]
        return EventTypeValidationSummary(
            segment=segment,
            total_leads=len(segment_leads),
            official_site_count=sum(1 for lead in segment_leads if lead.organization_website),
            named_contact_count=sum(1 for lead in segment_leads if self._has_named_contact(lead)),
            usable_mail_count=sum(1 for lead in segment_leads if self._has_usable_mail(lead)),
            draft_count=sum(1 for lead in segment_leads if self._has_draft(lead)),
            review_or_better_count=sum(1 for lead in segment_leads if lead.validation_status in {"passed", "review"}),
            strong_examples=[lead.event_name for lead in ranked_examples],
        )

    def _strongest_segment(self, summaries: list[EventTypeValidationSummary]) -> str | None:
        if not summaries:
            return None
        ordered = sorted(
            summaries,
            key=lambda summary: (
                summary.usable_mail_count,
                summary.named_contact_count,
                summary.official_site_count,
                summary.total_leads,
            ),
            reverse=True,
        )
        return ordered[0].segment if ordered and ordered[0].total_leads else None

    def _build_showcase(self, leads: list[LeadCandidate]) -> list[ShowcaseLead]:
        best = sorted(leads, key=self._showcase_score, reverse=True)[:12]
        showcase: list[ShowcaseLead] = []
        for lead in best:
            contact = self._best_contact(lead)
            showcase.append(
                ShowcaseLead(
                    event_name=lead.event_name,
                    organization_name=lead.organization_name,
                    segment=self._segment_for_lead(lead),
                    city=lead.city,
                    event_date=lead.event_date.isoformat() if lead.event_date else None,
                    source_name=lead.source_name,
                    website=lead.organization_website,
                    contact_name=contact.full_name if contact else None,
                    contact_role=contact.role if contact else None,
                    contact_email=contact.email if contact else None,
                    draft_subject=lead.draft_email_subject or lead.outreach_subject,
                    validation_status=lead.validation_status,
                    fit_score=float(lead.fit_score or 0.0),
                )
            )
        return showcase

    def _showcase_score(self, lead: LeadCandidate) -> tuple:
        return (
            1 if self._has_named_contact(lead) else 0,
            1 if self._has_usable_mail(lead) else 0,
            1 if lead.organization_website else 0,
            1 if self._has_draft(lead) else 0,
            1 if lead.validation_status == "passed" else 0,
            1 if lead.validation_status == "review" else 0,
            float(lead.fit_score or 0.0),
        )

    def _segment_for_lead(self, lead: LeadCandidate) -> str:
        haystack = " ".join(
            part
            for part in [
                lead.niche or "",
                lead.event_type or "",
                lead.event_classification or "",
                lead.organization_name or "",
                lead.summary or "",
                lead.research_summary or "",
            ]
            if part
        ).lower()
        if any(token in haystack for token in ("horeca", "restaurant", "food festival", "bar", "cafe", "culinair", "hospitality")):
            return "horeca-events"
        if any(token in haystack for token in ("festival", "concert", "party", "dance")):
            return "festivals"
        return "zakelijke events"

    def _best_contact(self, lead: LeadCandidate) -> ContactInsight | None:
        return lead.primary_contact or lead.secondary_contact or lead.fallback_contact

    def _is_generic_email(self, email: str | None) -> bool:
        if not email:
            return False
        return email.lower().startswith(
            (
                "info@",
                "contact@",
                "hello@",
                "sales@",
                "office@",
                "admin@",
                "support@",
                "booking@",
                "bookings@",
                "reservations@",
                "reserveringen@",
            )
        )

    def _has_named_contact(self, lead: LeadCandidate) -> bool:
        contact = self._best_contact(lead)
        return bool(contact and contact.full_name and contact.email and not self._is_generic_email(contact.email))

    def _has_usable_mail(self, lead: LeadCandidate) -> bool:
        contact = self._best_contact(lead)
        if not contact or not contact.email:
            return False
        return bool(contact.full_name or not self._is_generic_email(contact.email))

    def _has_draft(self, lead: LeadCandidate) -> bool:
        return bool((lead.draft_email_body or lead.outreach_draft or "").strip())

    def _validated_claims(
        self,
        summaries: list[EventTypeValidationSummary],
        total_leads: int,
        official_site_count: int,
        usable_mail_count: int,
        draft_count: int,
    ) -> list[str]:
        claims = [
            f"De huidige live export levert {total_leads} beoordeelde eventkansen op uit de actieve standaardbronnen.",
            f"Bij {official_site_count} leads is een officiële website vastgelegd en bij {usable_mail_count} leads is een bruikbare mail aanwezig.",
            f"Er staan momenteel {draft_count} conceptmails klaar in de live export.",
        ]
        best = self._strongest_segment(summaries)
        if best:
            claims.append(f"Op basis van de huidige live output werkt de pipeline commercieel het sterkst voor {best}.")
        for summary in summaries:
            if summary.total_leads and summary.usable_mail_count:
                claims.append(
                    f"Voor {summary.segment} zijn nu {summary.total_leads} leads gevonden, waarvan {summary.usable_mail_count} met bruikbare mail."
                )
        return claims

    def _claim_cautions(self, summaries: list[EventTypeValidationSummary], review_or_better_count: int) -> list[str]:
        cautions = [
            "Niet claimen dat het systeem altijd een persoonlijke mail vindt; de uitkomst blijft afhankelijk van publieke websites.",
            "Niet claimen dat elke lead direct verkoopklaar is; de live export bevat nog reviewgevallen.",
            f"Van de huidige batch staan {review_or_better_count} leads op review of beter, maar niet elke lead is al verzendklaar.",
        ]
        weak_segments = [summary.segment for summary in summaries if summary.total_leads and summary.usable_mail_count == 0]
        if weak_segments:
            cautions.append(
                "Voor "
                + ", ".join(weak_segments)
                + " is de huidige contactopbrengst nog zwakker; verkoop dit dus als slim discovery- en researchsysteem, niet als gegarandeerde contactdatabase."
            )
        return cautions

    def _report_markdown(self, report: CommercialValidationReport) -> str:
        lines = [
            "# Commerciële validatie",
            "",
            f"Gegenereerd: {report.generated_at.isoformat()}",
            f"Live export: {report.export_name}",
            "",
            "## Samenvatting",
            "",
            f"- Totaal leads: {report.total_leads}",
            f"- Officiële sites: {report.official_site_count}",
            f"- Named contacts: {report.named_contact_count}",
            f"- Bruikbare mails: {report.usable_mail_count}",
            f"- Conceptmails: {report.draft_count}",
            f"- Review of beter: {report.review_or_better_count}",
            f"- Sterkste segment: {report.strongest_segment or 'nog niet duidelijk'}",
            "",
            "## Per eventtype",
            "",
        ]
        for summary in report.segment_summaries:
            lines.extend(
                [
                    f"### {summary.segment}",
                    f"- Leads: {summary.total_leads}",
                    f"- Officiële sites: {summary.official_site_count}",
                    f"- Named contacts: {summary.named_contact_count}",
                    f"- Bruikbare mails: {summary.usable_mail_count}",
                    f"- Conceptmails: {summary.draft_count}",
                    f"- Review of beter: {summary.review_or_better_count}",
                    f"- Sterke voorbeelden: {', '.join(summary.strong_examples) if summary.strong_examples else 'geen'}",
                    "",
                ]
            )
        return "\n".join(lines).strip() + "\n"

    def _claims_markdown(self, report: CommercialValidationReport) -> str:
        lines = [
            "# Verkooptekst en claims",
            "",
            "## Aantoonbaar",
            "",
        ]
        lines.extend([f"- {claim}" for claim in report.validated_claims])
        lines.extend(
            [
                "",
                "## Niet te hard claimen",
                "",
            ]
        )
        lines.extend([f"- {warning}" for warning in report.claim_cautions])
        return "\n".join(lines).strip() + "\n"

    def _write_handover_package(self, *, report: CommercialValidationReport, source_paths: list[Path]) -> dict[str, Path]:
        """Bundle all commercial outputs into one clean handover folder."""
        handover_root = HANDOVER_DIR / "latest"
        handover_root.mkdir(parents=True, exist_ok=True)

        copied_files: dict[str, str] = {}
        for path in source_paths:
            target = handover_root / path.name
            shutil.copy2(path, target)
            copied_files[path.stem] = target.name

        if DISCOVERY_REPORT_PATH.exists():
            target = handover_root / DISCOVERY_REPORT_PATH.name
            shutil.copy2(DISCOVERY_REPORT_PATH, target)
            copied_files["bronrapport"] = target.name

        if LLM_FALLBACK_LOG_PATH.exists():
            target = handover_root / LLM_FALLBACK_LOG_PATH.name
            shutil.copy2(LLM_FALLBACK_LOG_PATH, target)
            copied_files["llm_fallback_log"] = target.name

        readme_path = handover_root / "README.md"
        readme_path.write_text(self._handover_readme(report, copied_files), encoding="utf-8")

        manifest_path = handover_root / "handover_manifest_live.json"
        manifest = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "export_name": report.export_name,
            "files": copied_files,
            "summary": {
                "total_leads": report.total_leads,
                "official_site_count": report.official_site_count,
                "named_contact_count": report.named_contact_count,
                "usable_mail_count": report.usable_mail_count,
                "draft_count": report.draft_count,
                "strongest_segment": report.strongest_segment,
            },
        }
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

        metrics_csv_path = handover_root / "showcase_kerncijfers.csv"
        with metrics_csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Metriek", "Waarde"])
            writer.writerow(["Totaal leads", report.total_leads])
            writer.writerow(["Officiële sites", report.official_site_count])
            writer.writerow(["Named contacts", report.named_contact_count])
            writer.writerow(["Bruikbare mails", report.usable_mail_count])
            writer.writerow(["Conceptmails", report.draft_count])
            writer.writerow(["Sterkste segment", report.strongest_segment or "onbekend"])

        return {
            "handover_dir": handover_root,
            "handover_manifest": manifest_path,
            "handover_readme": readme_path,
            "handover_metrics_csv": metrics_csv_path,
        }

    def _handover_readme(self, report: CommercialValidationReport, copied_files: dict[str, str]) -> str:
        """Provide a compact handover guide for demos and sales talks."""
        lines = [
            "# Overdrachtsmap",
            "",
            "Deze map bundelt de actuele demo- en salesbestanden van de laatste live run.",
            "",
            "## Samenvatting",
            "",
            f"- Live export: `{report.export_name}`",
            f"- Totaal leads: `{report.total_leads}`",
            f"- Officiële sites: `{report.official_site_count}`",
            f"- Named contacts: `{report.named_contact_count}`",
            f"- Bruikbare mails: `{report.usable_mail_count}`",
            f"- Conceptmails: `{report.draft_count}`",
            f"- Sterkste segment: `{report.strongest_segment or 'onbekend'}`",
            "",
            "## Bestanden",
            "",
        ]
        for _, filename in sorted(copied_files.items()):
            lines.append(f"- `{filename}`")
        lines.extend(
            [
                "",
                "## Gebruik in een demo",
                "",
                "- Start met `demo_showcase_live.*` om de sterkste voorbeelden te tonen.",
                "- Gebruik daarna `commercial_validation_live.*` om de claims te onderbouwen.",
                "- Gebruik `sales_claims_live.md` alleen binnen de grenzen van wat aantoonbaar werkt.",
                "- Gebruik het bronrapport om uit te leggen welke bronnen structureel de beste output geven.",
            ]
        )
        return "\n".join(lines).strip() + "\n"
