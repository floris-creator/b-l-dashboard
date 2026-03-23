"""Bepaal concrete salesopvolging voor live leads."""

from __future__ import annotations

from datetime import date, timedelta

from app.schemas.lead import LeadCandidate


class FollowUpService:
    """Zet lead- en verzendstatus om naar concrete opvolgacties."""

    def determine(self, lead: LeadCandidate, today: date | None = None) -> dict[str, object]:
        """Bepaal opvolgstatus, volgende stap en opvolgdatum voor een lead."""
        current_day = today or date.today()

        if lead.validation_status in {"failed", "review"} or lead.send_status in {"blocked", "review"}:
            return {
                "follow_up_status": "handmatige_review",
                "next_action": "Controleer lead, contactkwaliteit en verzendkanaal handmatig voordat je outreach doet.",
                "follow_up_due_date": current_day,
            }

        if lead.send_status == "ready":
            return {
                "follow_up_status": "klaar_voor_verzending",
                "next_action": "Lead is goedgekeurd en kan nu via de verzendqueue worden verstuurd.",
                "follow_up_due_date": current_day,
            }

        if lead.send_status == "sent" and lead.tracking_status == "reply_ontvangen":
            return {
                "follow_up_status": "reply_opvolgen",
                "next_action": "Er is een reply ontvangen. Reageer vandaag nog persoonlijk en plan een vervolggesprek in.",
                "follow_up_due_date": current_day,
            }

        if lead.send_status == "sent":
            return {
                "follow_up_status": "monitoren",
                "next_action": "Controleer binnen 2 dagen op een reply of plan een follow-up touchpoint.",
                "follow_up_due_date": current_day + timedelta(days=2),
            }

        if lead.primary_contact or lead.secondary_contact:
            return {
                "follow_up_status": "contact_klaar",
                "next_action": "Lead heeft een bruikbaar contact. Rond review af en zet de lead klaar voor verzending.",
                "follow_up_due_date": current_day,
            }

        return {
            "follow_up_status": "onderzoek_nodig",
            "next_action": "Werk eerst contactresearch of leadverrijking bij voordat je deze lead oppakt.",
            "follow_up_due_date": current_day + timedelta(days=1),
        }
