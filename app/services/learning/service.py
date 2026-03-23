"""Voorbereidende learningservice voor outbound optimalisatie."""

from __future__ import annotations

from collections import Counter

from app.services.tracking.service import ReplyTrackingEvent


class LearningSignalService:
    """Vat tracking-signalen samen tot bruikbare optimalisatie-aanwijzingen."""

    def summarize(self, events: list[ReplyTrackingEvent]) -> dict[str, object]:
        """Bouw een eenvoudige samenvatting van reply- en open-signalen."""
        counts = Counter(event.event_type for event in events)
        total = len(events)
        reply_rate = round(counts.get("replied", 0) / total, 3) if total else 0.0
        return {
            "total_events": total,
            "opens": counts.get("opened", 0),
            "replies": counts.get("replied", 0),
            "reply_rate_hint": reply_rate,
            "quality_signal": "sterk" if reply_rate >= 0.2 else ("gemiddeld" if reply_rate >= 0.05 else "laag"),
            "next_step": (
                "Verfijn onderwerpregels en CTA's op basis van reply-signalen."
                if counts.get("replied", 0)
                else "Verzamel eerst meer open- en replydata voor betrouwbare optimalisatie."
            ),
        }

    def apply_feedback(self, summary: dict[str, object], feedback_labels: list[str]) -> dict[str, object]:
        """Verwerk menselijke feedback tot een concreter next-step signaal."""
        labels = {label.strip().lower() for label in feedback_labels if label}
        updated = dict(summary)
        updated["feedback_labels"] = sorted(labels)
        updated["positive_feedback_count"] = sum(
            1 for label in labels if label in {"goed", "mail goed", "goed contact"}
        )
        updated["negative_feedback_count"] = sum(
            1 for label in labels if label in {"slecht", "niet relevant", "contact fout", "algemeen adres", "mail herschrijven", "te generiek"}
        )
        if "contact fout" in labels or "algemeen adres" in labels:
            updated["next_step"] = "Verbeter contactselectie en geef naamgebonden marketingcontacten prioriteit."
        elif "mail herschrijven" in labels or "te generiek" in labels:
            updated["next_step"] = "Herschrijf outreach met scherpere personalisatie, concretere observaties en een duidelijkere CTA."
        elif "niet relevant" in labels or "slecht" in labels:
            updated["next_step"] = "Verlaag prioriteit voor vergelijkbare leads en verscherp niche- en relevance-filters."
        elif "goed" in labels or "mail goed" in labels or "goed contact" in labels:
            updated["next_step"] = "Gebruik deze keuze als positief referentiepunt voor vergelijkbare leads."
        return updated
