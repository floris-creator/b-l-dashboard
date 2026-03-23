"""Tests voor persistente opslag en deduplicatie."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models.contact_candidate import ContactCandidate
from app.models.event import Event
from app.models.lead import Lead
from app.models.outreach_draft import OutreachDraft
from app.schemas.lead import ContactInsight, LeadCandidate
from app.services.persistence import PipelinePersistenceService


def test_persist_batch_dedupliceert_bestaande_records() -> None:
    """Een tweede persist-run mag geen dubbele events, contacten of drafts maken."""
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, future=True)

    lead = LeadCandidate(
        event_name="Content Conference 2026",
        event_type="conference",
        lead_type="event lead",
        organization_name="Jaarbeurs",
        organization_website="https://www.jaarbeurs.nl",
        event_date=date.today() + timedelta(days=120),
        city="Utrecht",
        country="Nederland",
        fit_score=84,
        priority="HIGH",
        validation_status="passed",
        send_status="ready",
        primary_contact=ContactInsight(
            full_name="Elsje Van Vuuren",
            role="Marketing Manager",
            email="elsje.van.vuuren@jaarbeurs.nl",
            confidence_score=0.92,
            relevance_score=0.95,
        ),
        contacts=[
            ContactInsight(
                full_name="Elsje Van Vuuren",
                role="Marketing Manager",
                email="elsje.van.vuuren@jaarbeurs.nl",
                confidence_score=0.92,
                relevance_score=0.95,
            )
        ],
        draft_email_subject="Idee voor eventvideo",
        draft_email_body="Hallo Elsje,",
    )

    with session_factory() as db:
        service = PipelinePersistenceService(db)
        service.persist_batch([lead])
        service.persist_batch([lead])

        assert db.scalar(select(func.count()).select_from(Event)) == 1
        assert db.scalar(select(func.count()).select_from(Lead)) == 1
        assert db.scalar(select(func.count()).select_from(ContactCandidate)) == 1
        assert db.scalar(select(func.count()).select_from(OutreachDraft)) == 1

        event = db.scalar(select(Event))
        contact = db.scalar(select(ContactCandidate))
        draft = db.scalar(select(OutreachDraft))

        assert event is not None and event.workflow_status == "Beoordeeld"
        assert contact is not None and contact.workflow_status == "Nieuw"
        assert draft is not None and draft.workflow_status == "Klaar om te versturen"


def test_persist_batch_kiest_persoonlijk_emailcontact_voor_draft() -> None:
    """Een draft moet aan het beste persoonlijke e-mailcontact hangen, niet blind aan het eerste contact."""
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, future=True)

    lead = LeadCandidate(
        event_name="Proef Amersfoort",
        event_type="festival",
        lead_type="event lead",
        organization_name="Proef Amersfoort",
        organization_website="https://www.proefamersfoort.nl",
        event_date=date.today() + timedelta(days=90),
        city="Amersfoort",
        country="Nederland",
        fit_score=86,
        priority="HIGH",
        validation_status="passed",
        send_status="ready",
        primary_contact=ContactInsight(
            full_name="Nina Bakker",
            role="Communications Manager",
            email="nina.bakker@proefamersfoort.nl",
            confidence_score=0.91,
            relevance_score=0.96,
        ),
        contacts=[
            ContactInsight(
                full_name="Algemene inbox",
                role="General contact",
                email="info@proefamersfoort.nl",
                confidence_score=0.7,
                relevance_score=0.5,
                is_generic_inbox=True,
            ),
            ContactInsight(
                full_name="Nina Bakker",
                role="Communications Manager",
                email="nina.bakker@proefamersfoort.nl",
                confidence_score=0.91,
                relevance_score=0.96,
            ),
        ],
        draft_email_subject="Idee voor aftermovie",
        draft_email_body="Hey Nina,",
    )

    with session_factory() as db:
        service = PipelinePersistenceService(db)
        service.persist_batch([lead])

        draft = db.scalar(select(OutreachDraft))
        contact = db.scalar(select(ContactCandidate).where(ContactCandidate.id == draft.contact_id))

        assert draft is not None
        assert contact is not None
        assert contact.email == "nina.bakker@proefamersfoort.nl"
