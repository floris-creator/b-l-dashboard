"""Persistence service that maps pipeline results to database records."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.contact_candidate import ContactCandidate
from app.models.event import Event
from app.models.outreach_draft import OutreachDraft
from app.repositories.contact_candidate import ContactCandidateRepository
from app.repositories.event import EventRepository
from app.repositories.lead import LeadRepository
from app.repositories.outreach_draft import OutreachDraftRepository
from app.schemas.contact_candidate import ContactCandidateCreate, ContactCandidateRead
from app.schemas.event_record import EventCreate, EventRead
from app.schemas.lead import LeadCandidate
from app.schemas.lead_record import LeadCreate, LeadRead
from app.schemas.outreach_draft import OutreachDraftCreate, OutreachDraftRead


class PipelinePersistenceService:
    """Persists processed lead candidates into normalized database records."""

    NON_OFFICIAL_WEBSITE_DOMAINS = {
        "linkedin.com",
        "facebook.com",
        "instagram.com",
        "x.com",
        "twitter.com",
        "youtube.com",
        "tiktok.com",
    }

    def __init__(self, db: Session) -> None:
        self.db = db
        self.events = EventRepository(db)
        self.leads = LeadRepository(db)
        self.contacts = ContactCandidateRepository(db)
        self.outreach_drafts = OutreachDraftRepository(db)

    def persist_batch(
        self, lead_candidates: list[LeadCandidate]
    ) -> tuple[list[EventRead], list[LeadRead], list[ContactCandidateRead], list[OutreachDraftRead]]:
        """Persist a processed batch and return created records."""
        created_events: list[EventRead] = []
        created_leads: list[LeadRead] = []
        created_contacts: list[ContactCandidateRead] = []
        created_drafts: list[OutreachDraftRead] = []

        for candidate in lead_candidates:
            event = self.events.upsert(self._to_event_create(candidate))
            created_events.append(EventRead.model_validate(event))

            lead = self.leads.upsert(self._to_lead_create(event.id, candidate))
            created_leads.append(LeadRead.model_validate(lead))

            persisted_contacts = []
            contact_candidates = self._collect_contact_candidates(candidate)
            for index, contact in enumerate(contact_candidates):
                persisted = self.contacts.upsert(
                    ContactCandidateCreate(
                        event_id=event.id,
                        full_name=contact.full_name,
                        role=contact.role,
                        company=contact.company or candidate.organization_name,
                        email=contact.email,
                        phone=contact.phone,
                        linkedin_url=contact.linkedin_url,
                        source_url=contact.source or candidate.detail_source_path or candidate.source_url,
                        source_type=contact.source_type or "pipeline_enrichment",
                        confidence_score=contact.confidence_score or self._map_confidence(contact.confidence_label),
                        relevance_score=contact.relevance_score or (0.95 if index == 0 else 0.75),
                        verification_notes=contact.verification_notes or contact.notes,
                        is_primary=bool(
                            candidate.primary_contact
                            and contact.email == candidate.primary_contact.email
                            and contact.role == candidate.primary_contact.role
                        ),
                        workflow_status="Nieuw",
                    )
                )
                persisted_contacts.append(persisted)
                created_contacts.append(ContactCandidateRead.model_validate(persisted))

            primary_contact = self._select_best_persisted_contact(candidate, persisted_contacts)
            if candidate.draft_email_body or candidate.outreach_draft:
                draft = self.outreach_drafts.upsert(
                    OutreachDraftCreate(
                        event_id=event.id,
                        contact_id=primary_contact.id if primary_contact else None,
                        channel="email",
                        subject=candidate.draft_email_subject or candidate.outreach_subject,
                        message=candidate.draft_email_body or candidate.outreach_draft or "",
                        personalization_points=", ".join(candidate.personalization_points)
                        if candidate.personalization_points
                        else candidate.outreach_angle,
                        workflow_status=self._draft_status(candidate.send_status),
                    )
                )
                created_drafts.append(OutreachDraftRead.model_validate(draft))

            self._synchronize_event_records(event.id, primary_contact.id if primary_contact else None)

        self.db.commit()
        return created_events, created_leads, created_contacts, created_drafts

    def _collect_contact_candidates(self, candidate: LeadCandidate) -> list:
        """Merge ranked contacts with primary/secondary/fallback contacts from exports.

        Live structured exports can contain a strong ``primary_contact`` while the
        generic ``contacts`` list is empty. In that case we still want a persisted
        contact and draft target in the local CRM.
        """
        merged_contacts = []
        seen_keys: set[tuple[Optional[str], Optional[str], Optional[str]]] = set()

        for contact in [
            *(candidate.contacts or []),
            candidate.primary_contact,
            candidate.secondary_contact,
            candidate.fallback_contact,
        ]:
            if contact is None:
                continue
            identity = (
                (contact.email or "").strip().lower() or None,
                (contact.linkedin_url or "").strip().lower() or None,
                (contact.full_name or "").strip().lower() or None,
            )
            if identity in seen_keys:
                continue
            seen_keys.add(identity)
            merged_contacts.append(contact)

        return merged_contacts

    def _select_best_persisted_contact(
        self,
        candidate: LeadCandidate,
        persisted_contacts: list[ContactCandidate],
    ) -> Optional[ContactCandidate]:
        """Choose the best persisted e-mail contact instead of blindly taking the first record."""
        if not persisted_contacts:
            return None

        preferred_targets = [
            contact
            for contact in [candidate.primary_contact, candidate.secondary_contact, candidate.fallback_contact]
            if contact and contact.email
        ]
        for target in preferred_targets:
            for persisted in persisted_contacts:
                if target.email and persisted.email == target.email:
                    return persisted

        email_contacts = [contact for contact in persisted_contacts if contact.email]
        if email_contacts:
            email_contacts.sort(
                key=lambda contact: (
                    1 if self._is_sales_relevant_email(contact.email) else 0,
                    1 if not self._is_generic_email(contact.email) else 0,
                    1 if bool(contact.full_name) else 0,
                    1 if contact.is_primary else 0,
                    contact.relevance_score or 0.0,
                    contact.confidence_score or 0.0,
                ),
                reverse=True,
            )
            return email_contacts[0]
        return None

    def _synchronize_event_records(self, event_id: int, preferred_contact_id: Optional[int]) -> None:
        """Keep one trusted primary contact and one active draft per event.

        Older weak drafts and stale primary flags make the CRM feel noisy. For an
        unpublished local system it is better to keep the event state tidy and let
        weaker contacts stay as secondary records instead of dominating the UI.
        """
        contacts = list(
            self.db.scalars(
                select(ContactCandidate).where(ContactCandidate.event_id == event_id).order_by(ContactCandidate.id.desc())
            )
        )
        for contact in contacts:
            contact.is_primary = bool(preferred_contact_id and contact.id == preferred_contact_id)

        if preferred_contact_id is None:
            return

        drafts = list(
            self.db.scalars(
                select(OutreachDraft).where(
                    OutreachDraft.event_id == event_id,
                    OutreachDraft.channel == "email",
                )
            )
        )
        for draft in drafts:
            if draft.contact_id == preferred_contact_id:
                continue
            if draft.workflow_status in {"Verstuurd", "Afgevinkt"}:
                continue
            self.db.execute(delete(OutreachDraft).where(OutreachDraft.id == draft.id))

    def sync_operational_statuses(self, lead_candidates: list[LeadCandidate]) -> None:
        """Synchroniseer verzend- en opvolgstatus terug naar opgeslagen records."""
        for candidate in lead_candidates:
            event = self.events.find_existing(
                name=candidate.event_name,
                start_date=candidate.event_date,
                organizer_name=candidate.organization_name,
                source_url=candidate.source_url,
            )
            if event is None:
                continue

            event.workflow_status = self._event_status_from_operations(candidate, event.workflow_status)

            contact = self._find_matching_contact(event.id, candidate)
            if contact is not None:
                contact.workflow_status = self._contact_status_from_operations(candidate, contact.workflow_status)

            draft = self._find_matching_draft(event.id, contact.id if contact else None)
            if draft is not None:
                draft.workflow_status = self._draft_status_from_operations(candidate, draft.workflow_status)

        self.db.commit()

    def _to_event_create(self, candidate: LeadCandidate) -> EventCreate:
        """Map a lead candidate to an event create schema."""
        return EventCreate(
            name=candidate.event_name,
            type=candidate.event_type,
            start_date=candidate.event_date,
            end_date=candidate.event_date,
            location=", ".join(part for part in [candidate.city, candidate.country] if part) or None,
            latitude=candidate.location_latitude,
            longitude=candidate.location_longitude,
            distance_km=candidate.distance_km,
            proximity_label=candidate.proximity_label,
            organizer_name=candidate.organization_name,
            organizer_website=self._clean_organizer_website(candidate.organization_website),
            source_url=candidate.source_url,
            estimated_attendance=candidate.estimated_attendance,
            description=candidate.summary,
            ticket_price=candidate.ticket_price,
            has_sponsors=candidate.has_sponsors,
            has_previous_video=candidate.has_previous_video,
            marketing_signal=", ".join(candidate.marketing_signals) if candidate.marketing_signals else None,
            estimated_budget_tier=candidate.budget_tier or self._budget_tier(candidate.fit_score),
            workflow_status=self._event_status(candidate),
        )

    def _to_lead_create(self, event_id: int, candidate: LeadCandidate) -> LeadCreate:
        """Map a lead candidate to a lead create schema."""
        return LeadCreate(
            event_id=event_id,
            lead_score=candidate.fit_score,
            priority=candidate.priority or self._priority(candidate.fit_score),
            lead_temperature=candidate.lead_temperature,
            days_until_event=candidate.days_until_event,
            weeks_until_event=candidate.weeks_until_event,
            recommended_outreach_date=candidate.recommended_outreach_date,
            is_in_outreach_window=candidate.is_in_outreach_window,
            reasoning_summary=candidate.reasoning_summary or candidate.qualification_notes,
        )

    def _budget_tier(self, score: float) -> str:
        """Infer a rough budget tier from fit score."""
        if score >= 80:
            return "high"
        if score >= 60:
            return "medium"
        return "low"

    def _priority(self, score: float) -> str:
        """Infer lead priority from score."""
        if score >= 80:
            return "high"
        if score >= 60:
            return "medium"
        return "low"

    def _map_confidence(self, confidence_label: str) -> float:
        """Map qualitative confidence labels to scores."""
        mapping = {"high": 0.95, "medium": 0.7, "low": 0.45}
        return mapping.get(confidence_label, 0.4)

    def _clean_organizer_website(self, website: Optional[str]) -> Optional[str]:
        """Keep only plausible official organizer websites on the event record."""
        if not website:
            return None
        normalized = website.strip()
        if "://" not in normalized:
            normalized = f"https://{normalized}"
        from urllib.parse import urlparse

        parsed = urlparse(normalized)
        domain = (parsed.netloc or parsed.path).lower().replace("www.", "").strip()
        if not domain or "/" in domain or "." not in domain or " " in domain:
            return None
        if any(domain == item or domain.endswith("." + item) for item in self.NON_OFFICIAL_WEBSITE_DOMAINS):
            return None
        return normalized

    def _is_generic_email(self, email: Optional[str]) -> bool:
        """Detect obvious generic inboxes for persisted contact selection."""
        if not email:
            return False
        normalized = email.lower()
        prefixes = (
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
        return normalized.startswith(prefixes)

    def _is_sales_relevant_email(self, email: Optional[str]) -> bool:
        """Prefer real outreach-worthy inboxes over operational addresses."""
        if not email:
            return False
        local_part = email.split("@", 1)[0].lower()
        blocked_tokens = (
            "apply",
            "jobs",
            "career",
            "vacature",
            "vriend",
            "friend",
            "recept",
            "service",
            "factuur",
            "invoice",
            "billing",
            "accounts",
            "finance",
            "privacy",
            "legal",
            "webmaster",
            "noreply",
            "no-reply",
        )
        return not any(token in local_part for token in blocked_tokens)

    def _event_status(self, candidate: LeadCandidate) -> str:
        """Infer a default event workflow status without overwriting later manual updates."""
        if candidate.send_status == "sent":
            return "Gemaild"
        if candidate.validation_status == "passed":
            return "Beoordeeld"
        return "Nieuw"

    def _draft_status(self, send_status: Optional[str]) -> str:
        """Map technical send status to a human workflow status."""
        mapping = {
            "ready": "Klaar om te versturen",
            "sent": "Verstuurd",
            "review": "Niet verstuurd",
            "blocked": "Niet verstuurd",
            "pending": "Niet verstuurd",
        }
        return mapping.get(send_status or "pending", "Niet verstuurd")

    def _event_status_from_operations(self, candidate: LeadCandidate, current_status: str) -> str:
        """Map send and tracking state to the event workflow status."""
        if current_status == "Afgerond":
            return current_status
        if candidate.tracking_status == "reply_ontvangen":
            return "Follow-up"
        if candidate.send_status == "sent":
            return "Gemaild"
        if candidate.validation_status == "passed":
            return "Beoordeeld"
        return current_status or "Nieuw"

    def _contact_status_from_operations(self, candidate: LeadCandidate, current_status: str) -> str:
        """Map operational state to a contact workflow status."""
        if current_status == "Afgerond":
            return current_status
        if candidate.tracking_status == "reply_ontvangen":
            return "Follow-up"
        if candidate.send_status == "sent":
            return "Gemaild"
        if candidate.primary_contact and (candidate.primary_contact.email or candidate.primary_contact.linkedin_url):
            return "Beoordeeld"
        return current_status or "Nieuw"

    def _draft_status_from_operations(self, candidate: LeadCandidate, current_status: str) -> str:
        """Map operational send state to the outreach workflow status."""
        if current_status == "Afgevinkt":
            return current_status
        if candidate.tracking_status == "reply_ontvangen":
            return "Follow-up nodig"
        if candidate.send_status == "sent":
            return "Verstuurd"
        if candidate.send_status == "ready":
            return "Klaar om te versturen"
        return current_status or "Niet verstuurd"

    def _find_matching_contact(self, event_id: int, candidate: LeadCandidate) -> Optional[ContactCandidate]:
        """Find the most relevant persisted contact for a lead."""
        primary = candidate.primary_contact or candidate.secondary_contact or candidate.fallback_contact
        if primary is None:
            return None
        if primary.email:
            contact = self.db.scalar(
                select(ContactCandidate).where(
                    ContactCandidate.event_id == event_id,
                    ContactCandidate.email == primary.email,
                )
            )
            if contact is not None:
                return contact
        if primary.linkedin_url:
            contact = self.db.scalar(
                select(ContactCandidate).where(
                    ContactCandidate.event_id == event_id,
                    ContactCandidate.linkedin_url == primary.linkedin_url,
                )
            )
            if contact is not None:
                return contact
        if primary.full_name:
            return self.db.scalar(
                select(ContactCandidate).where(
                    ContactCandidate.event_id == event_id,
                    ContactCandidate.full_name == primary.full_name,
                )
            )
        return None

    def _find_matching_draft(self, event_id: int, contact_id: Optional[int]) -> Optional[OutreachDraft]:
        """Find the persisted email draft for the event/contact combination."""
        query = select(OutreachDraft).where(OutreachDraft.event_id == event_id, OutreachDraft.channel == "email")
        if contact_id is not None:
            query = query.where(OutreachDraft.contact_id == contact_id)
        return self.db.scalar(query.order_by(OutreachDraft.id.desc()))

    def _bool_signal(self, text: Optional[str], keyword: str) -> bool:
        """Check whether a text contains a keyword."""
        return bool(text and keyword.lower() in text.lower())
