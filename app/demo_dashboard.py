"""Strak en gebruiksvriendelijk werkdashboard voor events, contacten en outreach."""

from __future__ import annotations

import base64
import json
from datetime import date
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.paths import EXPORTS_DIR
from app.db.session import SessionLocal, init_db
from app.models.contact_candidate import ContactCandidate
from app.models.event import Event
from app.models.outreach_draft import OutreachDraft
from app.repositories.contact_candidate import ContactCandidateRepository
from app.repositories.event import EventRepository
from app.repositories.outreach_draft import OutreachDraftRepository
from app.schemas.lead import ContactInsight, LeadCandidate
from app.schemas.discovery import DiscoverySourceReport
from app.schemas.pipeline import PipelineRunRequest
from app.services.discovery.service import DiscoveryService
from app.services.feedback.service import FeedbackService
from app.services.outreach.service import OutreachCopyService, OutreachStrategyService
from app.services.pipeline import LeadPipelineService
from app.services.persistence import PipelinePersistenceService
from app.services.sending.service import SendPreparationResult, SendingPreparationService

EVENT_STATUS_OPTIONS = ["Nieuw", "Beoordeeld", "Gemaild", "Follow-up", "Afgerond"]
CONTACT_STATUS_OPTIONS = ["Nieuw", "Beoordeeld", "Gemaild", "Follow-up", "Afgerond"]
EMAIL_STATUS_OPTIONS = ["Niet verstuurd", "Klaar om te versturen", "Verstuurd", "Follow-up nodig", "Afgevinkt"]
EVENT_FEEDBACK_OPTIONS = ["goed", "slecht", "niet relevant"]
CONTACT_FEEDBACK_OPTIONS = ["goed contact", "contact fout", "algemeen adres"]
EMAIL_FEEDBACK_OPTIONS = ["mail goed", "mail herschrijven", "te generiek"]
CONTACT_ACTIONABLE_OPTIONS = ["Alles", "Alleen benaderbare contacten"]
EMAIL_ACTION_OPTIONS = ["Alles", "Actie nodig", "Klaar om te versturen", "Verstuurd"]


class _DeterministicLLMGateway:
    """Use fallback copy only while hydrating CRM data from exports."""

    def generate_text(self, messages, fallback: str) -> str:  # pragma: no cover - trivial adapter
        return fallback


def _canonical_email_body(contact_name: str, event_name: str) -> str:
    """Vaste B&L-conceptmail voor dashboardweergave en handmatig verzenden."""
    name = (contact_name or "").strip() or "[Naam]"
    event = (event_name or "").strip() or "jullie event"
    return (
        f"Hey {name},\n\n"
        "Mijn naam is Lodewijk van B&L Productions. Samen met mijn collega Bas werk ik aan de tofste projecten op het gebied van professionele videomarketing voor organisaties en bedrijven.\n\n"
        "Wij maken hoogwaardige aftermovies en promotievideo's voor festivals.\n"
        "Ons doel is om de sfeer, energie en beleving van een event zo vast te leggen dat het niet voelt als een registratie, maar als een film — iets dat mensen opnieuw laat beleven hoe het was om daar te zijn.\n\n"
        "Wat ons onderscheidt:\n"
        "• High-end kwaliteit met professionele cinema gear, inclusief CINE- en FPV-drones\n"
        "• Een flexibele en zelfstandige werkwijze, waardoor we moeiteloos aansluiten op jullie team\n"
        "• Alles in eigen huis (crew, apparatuur en postproductie), dus snel schakelen zonder ruis\n"
        "• Een sterke prijs-kwaliteitverhouding, zonder concessies op het eindresultaat\n\n"
        "Voorbeelden van ons werk zijn te vinden op onze website en Instagram:\n"
        "https://bnlproductions.nl/\n"
        "https://www.instagram.com/bnl_productions/\n\n"
        f"Het lijkt me tof om eens kort te bellen of een kop koffie te doen om te kijken hoe we {event} dit jaar op een next-level manier kunnen vastleggen.\n\n"
        "Wanneer zou het jullie uitkomen om hier even over te sparren?\n\n"
        "Met vriendelijke groet,\n"
        "Lodewijk Spijker\n"
        "B&L Productions\n"
        "0657411860"
    )


def _brand_header_markup() -> str:
    """Render een vaste brand-header met correct geschaald logo."""
    assets_dir = Path(__file__).resolve().parent / "assets"
    logo_png_path = assets_dir / "logo.png"
    logo_block = ""
    if logo_png_path.exists():
        encoded = base64.b64encode(logo_png_path.read_bytes()).decode("ascii")
        logo_block = (
            '<div class="bl-brand-logo-wrap">'
            f'<img class="bl-brand-logo" src="data:image/png;base64,{encoded}" alt="B&L Productions logo" />'
            "</div>"
        )
    return (
        '<div class="bl-brand-header">'
        f'{logo_block}'
        '<div class="bl-brand-copy">'
        '<h1>Evenementen voor B&amp;L</h1>'
        "</div>"
        "</div>"
    )


def main() -> None:
    """Render het minimale CRM-dashboard."""
    st.set_page_config(page_title="B&L lead workflow", layout="wide")
    _apply_styles()
    init_db()
    _seed_database_from_exports_if_needed()
    _normalize_dashboard_records()

    refresh_token = st.session_state.get("refresh_token", 0)
    events_df, contacts_df, emails_df = _load_dashboard_frames(refresh_token)
    st.markdown(_brand_header_markup(), unsafe_allow_html=True)
    _render_toolbar(events_df, contacts_df, emails_df)
    _render_events_section(events_df)


def _render_toolbar(events_df: pd.DataFrame, contacts_df: pd.DataFrame, emails_df: pd.DataFrame) -> None:
    """Render alleen de scanactie."""
    action_col, _info_col = st.columns([0.22, 0.78], gap="large")
    with action_col:
        if st.button("Nieuwe scan", use_container_width=True):
            _run_pipeline()
    st.divider()


def _render_events_section(dataframe: pd.DataFrame) -> None:
    """Render overzicht en statusbeheer voor evenementen."""
    if dataframe.empty:
        st.info("Er zijn nog geen opgeslagen evenementen. Start eerst een nieuwe scan.")
        return

    favorite_ids = set(st.session_state.get("favorite_event_ids", []))

    with st.container(border=True):
        st.markdown("**Filters**")
        col1, col2, col3, col4 = st.columns([1.8, 1.05, 1.0, 1.0])
        with col1:
            search = st.text_input("Zoeken", key="events_search", placeholder="Event of organisatie")
        with col2:
            event_type = st.selectbox(
                "Type evenement",
                ["Alles"] + sorted(value for value in dataframe["Evenementtype"].dropna().unique() if value),
                key="events_type",
            )
        with col3:
            contact_filter = st.selectbox(
                "Contact",
                ["Alles", "Persoonlijk contact", "Met e-mailadres", "Alleen favorietenlijst"],
                key="events_contact_filter",
            )
        with col4:
            status_filter = st.selectbox("Volgstatus", ["Alles", "Nieuw", "Gemaild", "Follow-up", "Afgerond"], key="events_status_filter")

        col5, col6 = st.columns([1.0, 1.0])
        with col5:
            min_date = (
                dataframe["Datum_sort"].dropna().min()
                if "Datum_sort" in dataframe and not dataframe["Datum_sort"].dropna().empty
                else None
            )
            start_date = st.date_input("Vanaf datum", value=min_date, key="events_start_date") if min_date else None
        with col6:
            max_date = (
                dataframe["Datum_sort"].dropna().max()
                if "Datum_sort" in dataframe and not dataframe["Datum_sort"].dropna().empty
                else None
            )
            end_date = st.date_input("Tot datum", value=max_date, key="events_end_date") if max_date else None

    filtered = dataframe.copy()
    if search:
        mask = filtered["Event naam"].str.contains(search, case=False, na=False) | filtered["Organisatie"].str.contains(
            search, case=False, na=False
        )
        filtered = filtered[mask]
    if event_type != "Alles":
        filtered = filtered[filtered["Evenementtype"] == event_type]
    if contact_filter == "Persoonlijk contact":
        filtered = filtered[filtered["Contactniveau"].isin(["Sterk", "Bruikbaar"])]
    elif contact_filter == "Met e-mailadres":
        filtered = filtered[filtered["E-mailadres"].astype(str).str.strip() != ""]
    elif contact_filter == "Alleen favorietenlijst":
        filtered = filtered[filtered["event_id"].isin(favorite_ids)]
    if status_filter != "Alles":
        filtered = filtered[filtered["Status"] == status_filter]
    if start_date:
        filtered = filtered[filtered["Datum_sort"].isna() | (filtered["Datum_sort"] >= start_date)]
    if end_date:
        filtered = filtered[filtered["Datum_sort"].isna() | (filtered["Datum_sort"] <= end_date)]

    filtered["Heeft contact"] = filtered["E-mailadres"].astype(str).str.strip() != ""
    filtered["Heeft contactpersoon"] = filtered["Contactpersoon"].astype(str).str.strip() != ""
    filtered["Heeft concept"] = filtered["Mailstatus"].astype(str).ne("Nog geen concept")
    filtered = filtered.sort_values(
        by=["Heeft contact", "Heeft contactpersoon", "Heeft concept", "Datum_sort", "Event naam"],
        ascending=[False, False, False, True, True],
        na_position="last",
    )
    if filtered.empty:
        st.info("Er zijn geen evenementen die passen bij deze filters.")
        return

    st.caption(f"{len(filtered.index)} evenementen in beeld")
    selected_id = int(st.session_state.get("selected_event_id", filtered["event_id"].iloc[0]))
    if selected_id not in filtered["event_id"].tolist():
        selected_id = int(filtered["event_id"].iloc[0])
        st.session_state["selected_event_id"] = selected_id

    event_table_with_id = filtered[
        [
            "event_id",
            "Event naam",
            "Datum",
            "Locatie",
            "Organisatie",
            "Contactpersoon",
            "E-mailadres",
            "Evenementtype",
            "Reviewstatus",
            "Gemaild",
        ]
    ].rename(columns={"Locatie": "Plaats"}).fillna("")
    event_table_with_id = event_table_with_id.reset_index(drop=True)
    event_table_with_id.insert(0, "Bekijk", event_table_with_id["event_id"].eq(selected_id))
    event_table_with_id.insert(1, "Shortlist", event_table_with_id["event_id"].isin(favorite_ids))
    display_table = event_table_with_id[
        [
            "Bekijk",
            "Shortlist",
            "Event naam",
            "Datum",
            "Plaats",
            "Organisatie",
            "Contactpersoon",
            "E-mailadres",
            "Evenementtype",
            "Reviewstatus",
            "Gemaild",
        ]
    ]
    edited_table = st.data_editor(
        display_table,
        use_container_width=True,
        hide_index=True,
        height=460,
        key="events_table_editor",
        disabled=[
            "Event naam",
            "Datum",
            "Plaats",
            "Organisatie",
            "Contactpersoon",
            "E-mailadres",
            "Evenementtype",
            "Gemaild",
        ],
        column_config={
            "Bekijk": st.column_config.CheckboxColumn("Bekijk", width="small"),
            "Shortlist": st.column_config.CheckboxColumn("Favoriet", width="small"),
            "Event naam": st.column_config.TextColumn("Event naam", width="large"),
            "Datum": st.column_config.TextColumn("Datum", width="small"),
            "Plaats": st.column_config.TextColumn("Plaats", width="medium"),
            "Organisatie": st.column_config.TextColumn("Organisatie", width="large"),
            "Contactpersoon": st.column_config.TextColumn("Contactpersoon", width="medium"),
            "E-mailadres": st.column_config.TextColumn("E-mailadres", width="medium"),
            "Evenementtype": st.column_config.TextColumn("Type", width="small"),
            "Reviewstatus": st.column_config.TextColumn("Beoordeling", width="small"),
            "Gemaild": st.column_config.TextColumn("Gemaild", width="small"),
        },
    )
    selected_rows = edited_table.index[edited_table["Bekijk"] == True].tolist()  # noqa: E712
    if selected_rows:
        selected_row_index = selected_rows[-1]
        selected_id = int(event_table_with_id.iloc[selected_row_index]["event_id"])
        st.session_state["selected_event_id"] = selected_id
    updated_favorite_ids = [
        int(event_table_with_id.iloc[row_index]["event_id"])
        for row_index in edited_table.index[edited_table["Shortlist"] == True].tolist()  # noqa: E712
    ]
    st.session_state["favorite_event_ids"] = updated_favorite_ids
    favorite_rows = filtered[filtered["event_id"].isin(updated_favorite_ids)]

    if favorite_rows.empty:
        st.caption("Favorietenlijst: nog geen evenementen geselecteerd.")
    else:
        st.markdown("**Favorietenlijst**")
        shortlist_table = favorite_rows[["Event naam", "Datum", "Organisatie", "Contactpersoon", "E-mailadres"]].reset_index(drop=True)
        st.dataframe(
            shortlist_table,
            use_container_width=True,
            hide_index=True,
            height=min(240, 48 + (len(shortlist_table.index) * 35)),
            column_config={
                "Event naam": st.column_config.TextColumn("Event naam", width="large"),
                "Datum": st.column_config.TextColumn("Datum", width="small"),
                "Organisatie": st.column_config.TextColumn("Organisatie", width="medium"),
                "Contactpersoon": st.column_config.TextColumn("Contactpersoon", width="medium"),
                "E-mailadres": st.column_config.TextColumn("E-mailadres", width="medium"),
            },
        )

    top_rows = filtered.sort_values(
        by=["Topkansscore", "Heeft contact", "Heeft contactpersoon", "Datum_sort"],
        ascending=[False, False, False, True],
        na_position="last",
    ).head(8)
    if not top_rows.empty:
        st.markdown("**Topkansen**")
        top_table = top_rows[
            ["Event naam", "Datum", "Organisatie", "Contactpersoon", "E-mailadres", "Reviewstatus"]
        ].reset_index(drop=True)
        st.dataframe(
            top_table,
            use_container_width=True,
            hide_index=True,
            height=min(320, 48 + (len(top_table.index) * 35)),
            column_config={
                "Event naam": st.column_config.TextColumn("Event naam", width="large"),
                "Datum": st.column_config.TextColumn("Datum", width="small"),
                "Organisatie": st.column_config.TextColumn("Organisatie", width="medium"),
                "Contactpersoon": st.column_config.TextColumn("Contactpersoon", width="medium"),
                "E-mailadres": st.column_config.TextColumn("E-mailadres", width="medium"),
                "Reviewstatus": st.column_config.TextColumn("Beoordeling", width="small"),
            },
        )

    row = filtered[filtered["event_id"] == selected_id].iloc[0]
    with st.container(border=True):
        st.markdown("#### Geselecteerd evenement")
        st.markdown(f'<div class="bl-event-title">{row["Event naam"]}</div>', unsafe_allow_html=True)
        meta_col, contact_col = st.columns([1.2, 1.0], gap="large")
        with meta_col:
            detail_left, detail_right = st.columns(2, gap="large")
            with detail_left:
                st.write(f"Datum: {row['Datum'] or '-'}")
                st.write(f"Plaats: {row['Locatie'] or '-'}")
                st.write(f"Type: {row['Evenementtype'] or '-'}")
            with detail_right:
                st.write(f"Organisatie: {row['Organisatie'] or '-'}")
                st.write(f"Doelgroep: {row['Doelgroep'] or '-'}")
                st.write(f"Status: {row['Status'] or '-'}")
                st.write(f"Beoordeling: {row['Reviewstatus'] or '-'}")
            st.markdown("**Korte samenvatting**")
            st.write(row["Wat is het"] or "Nog geen omschrijving beschikbaar.")
            st.markdown("**Aanpak voor B&L**")
            st.write(row["Filmidee"] or "Interessant voor eventvideo, social clips en promotionele content.")
        with contact_col:
            st.markdown("**Contact en opvolging**")
            st.write(f"Contactpersoon: {row['Contactpersoon'] or 'Nog niet gevonden'}")
            if row["E-mailadres"]:
                st.markdown(f"E-mailadres: [{row['E-mailadres']}](mailto:{row['E-mailadres']})")
            else:
                st.write("E-mailadres: nog niet gevonden")
            st.write(f"Contactkwaliteit: {row['Contactniveau'] or '-'}")
            st.write(f"Topkansscore: {int(row['Topkansscore']) if pd.notna(row['Topkansscore']) else 0}")
            st.write(f"Onderwerp: {row['Mailonderwerp'] or '-'}")
            if row["Bron"]:
                st.markdown(f"[Website openen]({row['Bron']})")
            gekozen_status = st.selectbox(
                "Volgstatus",
                options=["Nieuw", "Gemaild", "Follow-up", "Afgerond"],
                index=["Nieuw", "Gemaild", "Follow-up", "Afgerond"].index(
                    row["Status"] if row["Status"] in {"Nieuw", "Gemaild", "Follow-up", "Afgerond"} else "Nieuw"
                ),
                key=f"event_status::{selected_id}",
            )
            if st.button("Opslaan", key=f"event_gemaild_save::{selected_id}", use_container_width=True):
                _update_event_status(selected_id, gekozen_status)

        with st.expander("Conceptmail", expanded=True):
            mail_body = row["E-mailinhoud"] or ""
            if mail_body:
                _render_mail_preview_block(mail_body)
                _render_copy_mail_button(mail_body, key=f"copy_event_mail::{selected_id}")
            else:
                st.info("Voor dit evenement is nog geen conceptmail opgeslagen.")


def _render_contacts_section(dataframe: pd.DataFrame) -> None:
    """Render overzicht en statusbeheer voor contactpersonen."""
    if dataframe.empty:
        st.info("Er zijn nog geen opgeslagen contactpersonen.")
        return

    col1, col2 = st.columns([1.8, 1])
    with col1:
        search = st.text_input("Zoeken", key="contacts_search", placeholder="Naam, organisatie of e-mail")
    with col2:
        actionable_filter = st.selectbox("Filter", CONTACT_ACTIONABLE_OPTIONS, key="contacts_actionable")

    filtered = dataframe.copy()
    if search:
        mask = (
            filtered["Event naam"].str.contains(search, case=False, na=False)
            | filtered["Organisatie"].str.contains(search, case=False, na=False)
            | filtered["Naam contactpersoon"].str.contains(search, case=False, na=False)
            | filtered["E-mailadres"].str.contains(search, case=False, na=False)
        )
        filtered = filtered[mask]
    if actionable_filter == "Alleen benaderbare contacten":
        filtered = filtered[filtered["Benaderbaar"] == True]  # noqa: E712
    filtered = filtered.sort_values(
        by=["Benaderbaar", "Primair", "Confidence score", "Event naam"],
        ascending=[False, False, False, True],
        na_position="last",
    )

    contact_table = filtered[
        [
            "Event naam",
            "Naam contactpersoon",
            "Functie",
            "E-mailadres",
            "Contactniveau",
            "Confidence",
        ]
    ].rename(columns={"Confidence": "Kwaliteit contact"}).fillna("")
    st.dataframe(
        contact_table.reset_index(drop=True),
        use_container_width=True,
        hide_index=True,
        height=440,
        column_config={
            "Event naam": st.column_config.TextColumn("Event naam", width="large"),
            "Naam contactpersoon": st.column_config.TextColumn("Contactpersoon", width="medium"),
            "Functie": st.column_config.TextColumn("Functie", width="medium"),
            "E-mailadres": st.column_config.TextColumn("E-mailadres", width="medium"),
            "Contactniveau": st.column_config.TextColumn("Contactniveau", width="small"),
            "Kwaliteit contact": st.column_config.TextColumn("Kwaliteit contact", width="small"),
        },
    )

    selected_id = _record_selector(filtered, "contact_id", "Kies contact", "contacts_record")
    if selected_id is None:
        return

    row = filtered[filtered["contact_id"] == selected_id].iloc[0]
    with st.container(border=True):
        st.markdown("#### Geselecteerd contact")
        st.write(f"**{row['Naam contactpersoon'] or '-'}**")
        st.write(f"Event: {row['Event naam'] or '-'}")
        st.write(f"Organisatie: {row['Organisatie'] or '-'}")
        st.write(f"Functie: {row['Functie'] or '-'}")
        if row["E-mailadres"]:
            st.markdown(f"E-mail: [{row['E-mailadres']}](mailto:{row['E-mailadres']})")
        else:
            st.write("E-mail: -")
        if row["LinkedIn"]:
            st.markdown(f"[LinkedIn openen]({row['LinkedIn']})")
        st.write(f"Contactniveau: {row['Contactniveau']}")
        st.write(f"Kwaliteit contact: {row['Confidence']}")
        st.caption("Kwaliteit contact betekent hoe betrouwbaar dit contact waarschijnlijk is op basis van naam, functie, domein en broncontrole.")


def _render_emails_section(dataframe: pd.DataFrame) -> None:
    """Render overzicht en statusbeheer voor outreach e-mails."""
    if dataframe.empty:
        st.info("Er zijn nog geen opgeslagen outreach e-mails.")
        return

    col1, col2 = st.columns([1.8, 1])
    with col1:
        search = st.text_input("Zoeken", key="emails_search", placeholder="Event, contactpersoon of onderwerp")
    with col2:
        status = st.selectbox("Filter", EMAIL_ACTION_OPTIONS, key="emails_status")

    filtered = dataframe.copy()
    if search:
        mask = (
            filtered["Event naam"].str.contains(search, case=False, na=False)
            | filtered["Contactpersoon"].str.contains(search, case=False, na=False)
            | filtered["Onderwerp"].str.contains(search, case=False, na=False)
        )
        filtered = filtered[mask]
    if status == "Actie nodig":
        filtered = filtered[filtered["Status"].isin(["Niet verstuurd", "Klaar om te versturen", "Follow-up nodig"])]
    elif status != "Alles":
        filtered = filtered[filtered["Status"] == status]
    status_priority = {
        "Klaar om te versturen": 0,
        "Follow-up nodig": 1,
        "Niet verstuurd": 2,
        "Verstuurd": 3,
        "Afgevinkt": 4,
    }
    filtered["status_priority"] = filtered["Status"].map(status_priority).fillna(99)
    filtered = filtered.sort_values(
        by=["status_priority", "Event naam", "Contactpersoon"],
        ascending=[True, True, True],
        na_position="last",
    )

    email_table = filtered[["Event naam", "Contactpersoon", "E-mailadres", "Onderwerp"]].fillna("")
    st.dataframe(
        email_table.reset_index(drop=True),
        use_container_width=True,
        hide_index=True,
        height=440,
        column_config={
            "Event naam": st.column_config.TextColumn("Event naam", width="large"),
            "Contactpersoon": st.column_config.TextColumn("Contactpersoon", width="medium"),
            "E-mailadres": st.column_config.TextColumn("E-mailadres", width="medium"),
            "Onderwerp": st.column_config.TextColumn("Onderwerp", width="large"),
        },
    )

    selected_id = _record_selector(filtered, "draft_id", "Kies e-mail", "emails_record")
    if selected_id is None:
        return

    row = filtered[filtered["draft_id"] == selected_id].iloc[0]
    with st.container(border=True):
        st.markdown("#### Geselecteerde e-mail")
        st.write(f"**{row['Onderwerp'] or '-'}**")
        st.write(f"Event: {row['Event naam'] or '-'}")
        st.write(f"Contact: {row['Contactpersoon'] or '-'}")
        if row["E-mailadres"]:
            st.markdown(f"E-mail: [{row['E-mailadres']}](mailto:{row['E-mailadres']})")
        else:
            st.write("E-mail: -")
        _render_mail_preview_block(row["E-mailinhoud"] or "")
        _render_copy_mail_button(row["E-mailinhoud"] or "", key=f"copy_draft_mail::{selected_id}")


@st.cache_data(ttl=30, show_spinner=False)
def _load_dashboard_frames(_refresh_token: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load alle dashboardsecties uit opgeslagen database-records."""
    settings = get_settings()
    with SessionLocal() as db:
        events = list(
            db.scalars(
                select(Event)
                .options(
                    selectinload(Event.lead),
                    selectinload(Event.contact_candidates),
                    selectinload(Event.outreach_drafts),
                )
                .order_by(Event.start_date.asc().nulls_last(), Event.created_at.desc())
            )
        )
        if settings.app_mode == "live":
            events = [event for event in events if not _is_demo_event(event)]
        contacts = list(
            db.scalars(
                select(ContactCandidate)
                .options(selectinload(ContactCandidate.event))
                .order_by(
                    ContactCandidate.is_primary.desc(),
                    ContactCandidate.relevance_score.desc(),
                    ContactCandidate.id.desc(),
                )
            )
        )
        if settings.app_mode == "live":
            contacts = [contact for contact in contacts if not _is_demo_contact(contact)]
        drafts = list(
            db.scalars(
                select(OutreachDraft)
                .options(
                    selectinload(OutreachDraft.event),
                    selectinload(OutreachDraft.contact),
                )
                .order_by(OutreachDraft.created_at.desc())
            )
        )
        if settings.app_mode == "live":
            drafts = [draft for draft in drafts if not _is_demo_draft(draft)]

    today = date.today()
    event_rows = []
    for event in events:
        if event.start_date and event.start_date < today:
            continue
        if not _is_sales_relevant_event(event):
            continue
        best_contact = _select_best_event_contact(event.contact_candidates)
        best_draft = _select_best_event_draft(event.outreach_drafts, best_contact.id if best_contact else None)
        display_email = (best_contact.email if best_contact and best_contact.email else "") or _dashboard_fallback_email(
            event.organizer_website,
            event.source_url,
        )
        display_contact_name = _display_contact_name(best_contact.full_name if best_contact else None, display_email)
        canonical_mail = _canonical_email_body(display_contact_name, event.name or "")
        event_rows.append(
            {
                "event_id": event.id,
                "Event naam": event.name,
                "Datum": _format_display_date(event.start_date),
                "Datum_sort": event.start_date,
                "Locatie": event.location or "",
                "Nabijheid": _format_proximity(event.distance_km, event.proximity_label),
                "Evenementtype": _format_event_type_label(event.type),
                "Doelgroep": _classify_audience(event.type, event.description),
                "Organisatie": event.organizer_name or "",
                "Contactpersoon": display_contact_name,
                "E-mailadres": display_email,
                "Mailstatus": best_draft.workflow_status if best_draft else "Concept voorbereid",
                "Mailonderwerp": best_draft.subject if best_draft else f"Video-idee voor {event.name}",
                "E-mailinhoud": canonical_mail,
                "Mailpreview": _truncate_text(canonical_mail, 180),
                "Contactniveau": _contact_quality_tier(best_contact.full_name if best_contact else display_contact_name, display_email, best_contact.confidence_score if best_contact else 0.0),
                "Wat is het": _describe_event(event),
                "Filmidee": _film_idea(event),
                "Aantal bezoekers": event.estimated_attendance,
                "Status": event.workflow_status or "Nieuw",
                "Reviewstatus": _event_review_status(best_contact, best_draft),
                "Gemaild": "Ja" if (event.workflow_status or "Nieuw") in {"Gemaild", "Follow-up", "Afgerond"} else "Nee",
                "Bron": _select_public_source(event.organizer_website, event.source_url),
                "Topkansscore": _top_chance_score(event, best_contact, best_draft),
            }
        )
    events_df = pd.DataFrame(event_rows)
    if not events_df.empty:
        events_df = (
            events_df.sort_values(by=["Datum_sort", "Event naam"], ascending=[True, True], na_position="last")
            .drop_duplicates(subset=["Event naam", "Datum", "Locatie", "Organisatie"], keep="first")
            .reset_index(drop=True)
        )

    contact_rows = []
    for contact in contacts:
        if contact.event and not _is_sales_relevant_event(contact.event):
            continue
        display_email = contact.email or _dashboard_fallback_email(
            contact.event.organizer_website if contact.event else None,
            contact.event.source_url if contact.event else None,
        )
        contact_rows.append(
            {
                "contact_id": contact.id,
                "Event naam": contact.event.name if contact.event else "",
                "Organisatie": contact.event.organizer_name if contact.event else contact.company or "",
                "Naam contactpersoon": _display_contact_name(contact.full_name, display_email),
                "Functie": contact.role or "",
                "E-mailadres": display_email,
                "LinkedIn": contact.linkedin_url or "",
                "Confidence score": round(contact.confidence_score or 0.0, 2),
                "Confidence": _format_confidence(contact.confidence_score or 0.0),
                "Contactniveau": _contact_quality_tier(contact.full_name, contact.email, contact.confidence_score or 0.0),
                "Status": contact.workflow_status or "Nieuw",
                "Primair": bool(contact.is_primary),
                "Benaderbaar": bool(display_email or contact.linkedin_url),
                "Persoonlijke e-mail": bool(display_email and not _is_generic_email(display_email)),
                "Sales-relevant": bool(display_email and _is_sales_relevant_email(display_email)),
                "Heeft naam": bool(contact.full_name),
                "Named contact": bool(contact.full_name),
                "Display-worthy": _is_display_worthy_contact(contact.full_name, display_email),
                "Verification notes": contact.verification_notes or "",
            }
        )
    contacts_df = pd.DataFrame(contact_rows)
    if not contacts_df.empty:
        contacts_df["Fallback zichtbaar"] = contacts_df["E-mailadres"].map(_is_domain_matched_generic_email)
        contacts_df = (
            contacts_df.sort_values(
                by=[
                    "Sales-relevant",
                    "Named contact",
                    "Fallback zichtbaar",
                    "Persoonlijke e-mail",
                    "Heeft naam",
                    "Benaderbaar",
                    "Primair",
                    "Confidence score",
                    "Naam contactpersoon",
                ],
                ascending=[False, False, False, False, False, False, False, False, True],
                na_position="last",
            )
            .drop_duplicates(subset=["Event naam", "Organisatie"], keep="first")
            .reset_index(drop=True)
        )
        contacts_df = contacts_df[
            contacts_df["E-mailadres"].map(_is_valid_display_email)
            & (
                (contacts_df["E-mailadres"].map(_is_sales_relevant_email) & contacts_df["Display-worthy"])
                | contacts_df["Fallback zichtbaar"]
            )
        ].reset_index(drop=True)

    email_rows = []
    for draft in drafts:
        if draft.event and not _is_sales_relevant_event(draft.event):
            continue
        display_email = (
            draft.contact.email if draft.contact and draft.contact.email else _dashboard_fallback_email(
                draft.event.organizer_website if draft.event else None,
                draft.event.source_url if draft.event else None,
            )
        )
        contact_name = _display_contact_name(draft.contact.full_name if draft.contact else None, display_email)
        canonical_mail = _canonical_email_body(contact_name, draft.event.name if draft.event else "")
        email_rows.append(
            {
                "draft_id": draft.id,
                "Event naam": draft.event.name if draft.event else "",
                "Contactpersoon": contact_name,
                "E-mailadres": display_email,
                "Onderwerp": draft.subject or "",
                "E-mailinhoud": canonical_mail,
                "Preview": _truncate_text(canonical_mail, 140),
                "Status": draft.workflow_status or "Niet verstuurd",
                "Display-worthy": _is_display_worthy_contact(
                    draft.contact.full_name if draft.contact else None,
                    draft.contact.email if draft.contact else None,
                ),
            }
        )
    emails_df = pd.DataFrame(email_rows)
    if not emails_df.empty:
        emails_df["Fallback zichtbaar"] = emails_df["E-mailadres"].map(_is_domain_matched_generic_email)
        emails_df = (
            emails_df.sort_values(by=["Status", "Event naam"], ascending=[True, True], na_position="last")
            .drop_duplicates(subset=["Event naam", "E-mailadres", "Onderwerp"], keep="first")
            .reset_index(drop=True)
        )
        emails_df = emails_df[
            emails_df["E-mailadres"].map(_is_valid_display_email)
            & (
                (emails_df["E-mailadres"].map(_is_sales_relevant_email) & emails_df["Display-worthy"])
                | emails_df["Fallback zichtbaar"]
            )
        ].reset_index(drop=True)

    return (events_df, contacts_df, emails_df)


def _record_selector(dataframe: pd.DataFrame, id_column: str, label: str, key: str) -> int | None:
    """Render een compacte selector voor statusupdates."""
    if dataframe.empty:
        return None
    options = dataframe[id_column].tolist()
    labels = {
        row[id_column]: " · ".join(
            part
            for part in [
                str(row.get("Event naam") or "").strip(),
                str(row.get("Naam contactpersoon") or row.get("Contactpersoon") or "").strip(),
                str(row.get("Onderwerp") or "").strip(),
            ]
            if part
        )
        for _, row in dataframe.iterrows()
    }
    return st.selectbox(label, options=options, format_func=lambda item: labels.get(item, str(item)), key=key)


def _truncate_text(value: str, limit: int) -> str:
    """Toon een nette preview zonder hele lappen tekst in de tabel."""
    value = " ".join((value or "").split())
    if len(value) <= limit:
        return value
    return f"{value[: limit - 1].rstrip()}…"


def _format_display_date(value: date | None) -> str:
    """Toon datums compact en leesbaar in de tabellen."""
    if value is None:
        return ""
    return value.strftime("%d-%m-%Y")


def _clean_email_text(value: str | None) -> str:
    """Maak mailtekst rustiger leesbaar zonder bullets of streepjeslijsten."""
    if not value:
        return ""
    cleaned_lines: list[str] = []
    for raw_line in str(value).splitlines():
        line = raw_line.strip()
        if not line:
            cleaned_lines.append("")
            continue
        while line.startswith(("•", "-", "*")):
            line = line[1:].strip()
        cleaned_lines.append(line)
    text = "\n".join(cleaned_lines)
    text = text.replace("\n\n\n", "\n\n")
    return text.strip()


def _render_mail_preview_block(value: str) -> None:
    """Toon conceptmails leesbaar zonder bewerkbaar invoerveld."""
    safe_value = (value or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe_value = safe_value.replace("\n", "<br>")
    st.markdown(
        f'<div class="bl-mail-preview">{safe_value}</div>',
        unsafe_allow_html=True,
    )


def _render_copy_mail_button(value: str, key: str) -> None:
    """Render een client-side knop om de volledige conceptmail te kopieren."""
    button_id = f"copy-btn-{key}".replace(":", "-")
    message_id = f"copy-msg-{key}".replace(":", "-")
    payload = json.dumps(value or "")
    components.html(
        f"""
        <div style="margin: 0 0 0.5rem 0;">
          <button
            id="{button_id}"
            style="width: 100%; height: 42px; min-height: 42px; border: 1px solid #2f5f96; background: #1b4f8c; color: #d8e6f8; border-radius: 10px; padding: 0 0.9rem; font-size: 0.94rem; font-weight: 600; line-height: 1.2; box-shadow: 0 6px 20px rgba(2, 10, 24, 0.35); cursor: pointer;"
            onclick='navigator.clipboard.writeText({payload}).then(function(){{document.getElementById("{message_id}").innerText="Mail gekopieerd";}})'
          >
            Kopieer mail
          </button>
          <div id="{message_id}" style="font-size: 0.85rem; color: #9fb8d8; margin-top: 0.35rem;"></div>
        </div>
        """,
        height=62,
    )


def _event_selector_label(dataframe: pd.DataFrame, event_id: int) -> str:
    """Gebruik een compacte, scanbare eventlabel voor de selector."""
    row = dataframe[dataframe["event_id"] == event_id]
    if row.empty:
        return str(event_id)
    event = row.iloc[0]
    parts = [str(event.get("Event naam") or "").strip(), str(event.get("Datum") or "").strip(), str(event.get("Organisatie") or "").strip()]
    return " · ".join(part for part in parts if part)


def _format_event_type_label(event_type: str | None) -> str:
    """Vertaal ruwe eventtypes naar een net label voor het dashboard."""
    value = (event_type or "").strip()
    if not value:
        return "Onbekend"
    normalized = value.lower()
    labels = {
        "corporate event": "Corporate event",
        "trade show": "Beurs",
        "business event": "Zakelijk event",
        "festival": "Festival",
        "product launch": "Productlancering",
        "congress": "Congres",
        "summit": "Summit",
        "conference": "Conferentie",
        "networking event": "Netwerkevent",
        "venue": "Eventlocatie",
    }
    return labels.get(normalized, value[:1].upper() + value[1:])


def _describe_event(event: Event) -> str:
    """Geef in één compact blok weer wat dit evenement inhoudt."""
    event_type = _format_event_type_label(event.type)
    location = event.location or "nog onbekende locatie"
    organizer = event.organizer_name or "de organisatie"
    if event_type == "Festival":
        return f"Festival van {organizer} in {location}, waarschijnlijk gericht op publiek, sfeer en promotionele zichtbaarheid."
    if event_type in {"Congres", "Conferentie", "Summit", "Beurs", "Corporate event", "Zakelijk event"}:
        return f"{event_type} van {organizer} in {location}, met zakelijke zichtbaarheid en kansen voor recap- en promotiecontent."
    return f"{event_type} van {organizer} in {location}, met kansen voor video, fotografie en social content."


def _film_idea(event: Event) -> str:
    """Geef een praktisch filmidee terug voor B&L."""
    event_type = (event.type or "").lower()
    if any(token in event_type for token in ("festival", "concert", "party")):
        return (
            "Sterke kans voor een aftermovie, korte social clips tijdens het event en promotionele recap-content voor de volgende editie."
        )
    if any(token in event_type for token in ("congress", "conference", "summit", "beurs", "trade")):
        return (
            "Sterke kans voor sfeerbeelden, sprekerscontent, bezoekersquotes en een compacte recapvideo voor promotie en opvolging."
        )
    return "Waarschijnlijk interessant voor eventvideo, fotografie en social clips die de zichtbaarheid van deze organisatie versterken."


def _display_contact_name(full_name: str | None, email: str | None) -> str:
    """Toon altijd een bruikbare Nederlandse contactlabel."""
    if full_name:
        return full_name
    if not email:
        return ""
    local_part = email.split("@", 1)[0].lower()
    mapping = {
        "management": "Managementteam",
        "directie": "Directie",
        "marketing": "Marketingteam",
        "media": "Mediateam",
        "press": "Perscontact",
        "events": "Eventteam",
        "event": "Eventteam",
        "partners": "Partnerteam",
        "partnerships": "Partnerteam",
        "zakelijk": "Zakelijk team",
        "business": "Zakelijk team",
        "sales": "Commercieel team",
        "contact": "Algemeen team",
        "info": "Algemeen team",
    }
    return mapping.get(local_part, "Managementteam")


def _dashboard_fallback_email(organizer_website: str | None, source_url: str | None) -> str:
    """Gok geen fallbackmail; toon alleen expliciet gevonden adressen."""
    return ""


def _domain_from_url(value: str | None) -> str | None:
    """Haal een net domein uit een URL."""
    if not value:
        return None
    candidate = str(value).replace("https://", "").replace("http://", "").split("/", 1)[0].strip().lower()
    candidate = candidate.replace("www.", "")
    if not candidate or "." not in candidate:
        return None
    return candidate


def _clean_film_idea_text(value: str) -> str:
    """Haal technische score-uitleg uit filmidee-tekst zodat alleen bruikbare salescopy overblijft."""
    text = " ".join((value or "").split())
    stop_markers = [
        "Score-opbouw:",
        "Gedetecteerde signalen:",
        "Bron:",
        "Timing:",
    ]
    for marker in stop_markers:
        if marker in text:
            text = text.split(marker, 1)[0].strip()
    return _truncate_text(text, 220)


def _select_best_event_contact(contacts: list[ContactCandidate]) -> ContactCandidate | None:
    """Kies per event eerst een sterke persoonlijke mail, anders een nette fallback."""
    if not contacts:
        return None
    preferred_candidates = [
        contact
        for contact in contacts
        if contact.email
        and _is_valid_display_email(contact.email)
        and _is_sales_relevant_email(contact.email)
        and _is_display_worthy_contact(contact.full_name, contact.email)
    ]
    if preferred_candidates:
        preferred_candidates.sort(
            key=lambda contact: (
                1 if _is_display_worthy_contact(contact.full_name, contact.email) else 0,
                1 if _is_sales_relevant_email(contact.email) else 0,
                1 if not _is_generic_email(contact.email) else 0,
                1 if bool(contact.full_name) else 0,
                1 if contact.is_primary else 0,
                contact.relevance_score or 0.0,
                contact.confidence_score or 0.0,
            ),
            reverse=True,
        )
        return preferred_candidates[0]

    fallback_candidates = [
        contact
        for contact in contacts
        if contact.email and _is_valid_display_email(contact.email) and _is_domain_matched_generic_email(contact.email)
    ]
    if not fallback_candidates:
        return None
    fallback_candidates.sort(
        key=lambda contact: (
            1 if bool(contact.full_name) else 0,
            1 if contact.is_primary else 0,
            contact.relevance_score or 0.0,
            contact.confidence_score or 0.0,
        ),
        reverse=True,
    )
    return fallback_candidates[0]


def _select_public_source(organizer_website: str | None, source_url: str | None) -> str:
    """Prefer a valid official website and hide broken relative source paths."""
    if _is_absolute_url(organizer_website):
        return str(organizer_website)
    if _is_absolute_url(source_url):
        return str(source_url)
    return ""


def _select_best_event_draft(drafts: list[OutreachDraft], preferred_contact_id: int | None) -> OutreachDraft | None:
    """Kies het meest relevante concept, bij voorkeur gekoppeld aan het beste contact."""
    if not drafts:
        return None
    if preferred_contact_id is not None:
        for draft in drafts:
            if draft.contact_id == preferred_contact_id:
                return draft
    ranked = sorted(
        drafts,
        key=lambda draft: (
            1 if draft.contact and _is_sales_relevant_email(draft.contact.email) else 0,
            1 if draft.contact and not _is_generic_email(draft.contact.email) else 0,
            1 if draft.contact and bool(draft.contact.full_name) else 0,
            draft.created_at,
        ),
        reverse=True,
    )
    return ranked[0]


def _is_generic_email(email: str | None) -> bool:
    """Herken generieke inboxen voor voorkeursselectie in de UI."""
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


def _is_sales_relevant_email(email: str | None) -> bool:
    """Keep only outreach-worthy mailboxes near the top of the UI."""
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
        "facturen",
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


def _is_valid_display_email(email: str | None) -> bool:
    """Hide malformed or clearly broken e-mail addresses from the UI."""
    if not email or "@" not in email:
        return False
    local_part, domain = email.split("@", 1)
    return bool(local_part and domain and "." in domain and "/" not in domain and " " not in domain)


def _is_display_worthy_contact(full_name: str | None, email: str | None) -> bool:
    """Keep only contacts that are believable enough for a client-facing CRM."""
    if not email or not _is_valid_display_email(email):
        return False
    if full_name:
        return True
    local_part = email.split("@", 1)[0].lower()
    if any(sep in local_part for sep in (".", "_", "-")):
        return True
    allowed_shared = {"events", "event", "marketing", "media", "press", "partnerships", "partners", "comms"}
    if local_part in allowed_shared:
        return True
    return False


def _is_domain_matched_generic_email(email: str | None) -> bool:
    """Allow only clean general inboxes as a visible fallback when no better e-mail exists."""
    if not email or not _is_valid_display_email(email):
        return False
    local_part = email.split("@", 1)[0].lower()
    return local_part in {
        "management",
        "directie",
        "info",
        "contact",
        "hello",
        "events",
        "event",
        "marketing",
        "zakelijk",
        "business",
        "sales",
        "media",
        "press",
        "partners",
        "partnerships",
    }


def _is_absolute_url(value: str | None) -> bool:
    """Return whether a source can be opened directly in the browser."""
    return bool(value and str(value).startswith(("http://", "https://")))


def _format_proximity(distance_km: float | None, label: str | None) -> str:
    """Formatteer afstand vriendelijk voor de UI."""
    if distance_km is not None and label:
        return f"{float(distance_km):.0f} km · {label}"
    if distance_km is not None:
        return f"{float(distance_km):.0f} km"
    return label or ""


def _format_confidence(value: float) -> str:
    """Toon confidence als eenvoudig percentage."""
    return f"{round(float(value or 0.0) * 100):.0f}%"


def _contact_quality_tier(full_name: str | None, email: str | None, confidence: float) -> str:
    """Show a compact internal quality tier for contact usefulness."""
    if full_name and email and _is_valid_display_email(email) and not _is_generic_email(email) and confidence >= 0.7:
        return "Sterk"
    if email and _is_valid_display_email(email) and not _is_generic_email(email):
        return "Bruikbaar"
    if email and _is_domain_matched_generic_email(email):
        return "Fallback"
    if full_name:
        return "Twijfelachtig"
    return "Onvoldoende"


def _event_review_status(contact: ContactCandidate | None, draft: OutreachDraft | None) -> str:
    """Translate internal contact and draft quality into a simple review label."""
    if draft and draft.workflow_status == "Verstuurd":
        return "Verstuurd"
    if contact and contact.email and contact.full_name and not _is_generic_email(contact.email):
        return "Sterk"
    if (contact and contact.email) or (draft and draft.message):
        return "Nadere check"
    return "Handmatig bekijken"


def _top_chance_score(event: Event, contact: ContactCandidate | None, draft: OutreachDraft | None) -> float:
    """Score events for a client-friendly shortlist ranking."""
    score = 0.0
    if event.organizer_website:
        score += 20
    if contact and contact.email and _is_valid_display_email(contact.email):
        score += 25
        if not _is_generic_email(contact.email):
            score += 20
    if contact and contact.full_name:
        score += 15
    if draft and draft.message:
        score += 15
    if draft and draft.workflow_status in {"Klaar om te versturen", "Verstuurd"}:
        score += 10
    if event.lead and event.lead.lead_score:
        score += min(float(event.lead.lead_score), 20.0)
    return round(score, 1)


def _load_source_quality_report() -> list[DiscoverySourceReport]:
    """Load cached source quality reports for a compact operations view."""
    try:
        return DiscoveryService().get_live_source_report(include_benelux=False, prefer_cached=True)
    except Exception:
        return []


def _render_scan_summary() -> None:
    """Toon alleen compacte informatie over de laatste scan en bronkwaliteit."""
    summary = st.session_state.get("last_scan_summary", {})
    col1, col2, col3 = st.columns(3)
    col1.metric("Nieuwe evenementen", int(summary.get("nieuwe_evenementen", 0)))
    col2.metric("Nieuwe contacten", int(summary.get("nieuwe_contacten", 0)))
    col3.metric("Nieuwe conceptmails", int(summary.get("nieuwe_mails", 0)))
    _render_source_quality_summary()


def _style_event_table(dataframe: pd.DataFrame):
    """Geef evenementen een rustige statusstijl."""
    return dataframe.style.map(_status_style, subset=["Status"])


def _style_contact_table(dataframe: pd.DataFrame):
    """Geef contactstatus en confidence een rustige stijl."""
    styler = dataframe.style.map(_status_style, subset=["Status"])
    return styler


def _style_email_table(dataframe: pd.DataFrame):
    """Geef mailstatus een rustige stijl."""
    return dataframe.style.map(_status_style, subset=["Status"])


def _status_style(value: str) -> str:
    """Eenvoudige kleurcodering voor statusvelden."""
    palette = {
        "Nieuw": "background-color: #dff9ff; color: #021b35;",
        "Beoordeeld": "background-color: #dbeafe; color: #021b35;",
        "Gemaild": "background-color: #dff9ff; color: #021b35;",
        "Follow-up": "background-color: #fff3e4; color: #c96a08;",
        "Afgerond": "background-color: #edf7ff; color: #021b35;",
        "Niet verstuurd": "background-color: #eff6ff; color: #47627d;",
        "Klaar om te versturen": "background-color: #dff9ff; color: #021b35;",
        "Verstuurd": "background-color: #dff9ff; color: #021b35;",
        "Follow-up nodig": "background-color: #fff3e4; color: #c96a08;",
        "Afgevinkt": "background-color: #edf7ff; color: #021b35;",
    }
    return palette.get(str(value), "")


def _run_pipeline() -> None:
    """Start een nieuwe scan en persist de resultaten in de database."""
    settings = get_settings()
    request = PipelineRunRequest(
        batch_name="weekly_leads_live" if settings.app_mode == "live" else "weekly_leads",
        use_demo_source=settings.app_mode != "live",
        include_benelux=False,
        max_leads=25,
        discovery_prompt=None,
    )
    with st.spinner("Nieuwe leads worden opgehaald en opgeslagen..."):
        with SessionLocal() as db:
            response = LeadPipelineService.build(db=db).run(request)
    st.session_state["last_scan_summary"] = {
        "nieuwe_evenementen": len(response.persisted_events),
        "nieuwe_mails": len(response.persisted_outreach_drafts),
    }
    _refresh_dashboard()
    st.success("Nieuwe scan voltooid.")


def _update_event_status(event_id: int, status: str) -> None:
    """Persist a changed event status."""
    with SessionLocal() as db:
        EventRepository(db).update_status(event_id, status)
        db.commit()
    _refresh_dashboard()
    st.success("Eventstatus opgeslagen.")


def _update_contact_status(contact_id: int, status: str) -> None:
    """Persist a changed contact status."""
    with SessionLocal() as db:
        ContactCandidateRepository(db).update_status(contact_id, status)
        db.commit()
    _refresh_dashboard()
    st.success("Contactstatus opgeslagen.")


def _update_email_status(draft_id: int, status: str) -> None:
    """Persist a changed email status."""
    with SessionLocal() as db:
        OutreachDraftRepository(db).update_status(draft_id, status)
        db.commit()
    _refresh_dashboard()
    st.success("E-mailstatus opgeslagen.")


def _send_event_email(event_id: int) -> None:
    """Verzend direct de beste verzendklare e-mail voor een geselecteerd evenement."""
    with SessionLocal() as db:
        event = db.scalar(
            select(Event)
            .options(
                selectinload(Event.contact_candidates),
                selectinload(Event.outreach_drafts).selectinload(OutreachDraft.contact),
            )
            .where(Event.id == event_id)
        )
        if event is None:
            st.error("Het evenement kon niet meer worden gevonden.")
            return

        best_contact = _select_best_event_contact(event.contact_candidates)
        best_draft = _select_best_event_draft(event.outreach_drafts, best_contact.id if best_contact else None)
        recipient = (best_contact.email if best_contact and best_contact.email else "") or _dashboard_fallback_email(
            event.organizer_website,
            event.source_url,
        )
        subject = best_draft.subject if best_draft and best_draft.subject else f"Video-idee voor {event.name}"
        body = _canonical_email_body(
            _display_contact_name(best_contact.full_name if best_contact else None, recipient),
            event.name or "",
        )

        if not recipient:
            st.error("Er is nog geen bruikbaar e-mailadres om direct naar te verzenden.")
            return
        if not best_draft or best_draft.workflow_status != "Klaar om te versturen":
            st.error("Deze e-mail is nog niet verzendklaar.")
            return

        display_name = _display_contact_name(best_contact.full_name if best_contact else None, recipient)
        lead = LeadCandidate(
            event_name=event.name,
            event_type=event.type or "business event",
            organization_name=event.organizer_name,
            organization_website=event.organizer_website,
            city=event.location,
            event_date=event.start_date,
            source_url=event.source_url,
            draft_email_subject=subject,
            draft_email_body=body,
            primary_contact=ContactInsight(
                full_name=display_name,
                role=best_contact.role if best_contact else None,
                company=event.organizer_name,
                email=recipient,
                linkedin_url=best_contact.linkedin_url if best_contact else None,
                confidence_label="high",
                confidence_score=best_contact.confidence_score if best_contact else 0.75,
            ),
            validation_status="passed",
        )

        result = SendingPreparationService().send_via_gmail(
            lead,
            SendPreparationResult(
                lead_name=event.name,
                channel="email",
                recipient=recipient,
                status="ready",
                notes="Direct verzonden vanuit dashboard.",
                prepared_at=datetime.now(timezone.utc),
                provider="gmail",
            ),
        )
        if result.status != "sent":
            st.error(result.notes)
            return

        EventRepository(db).update_status(event.id, "Gemaild")
        if best_contact:
            ContactCandidateRepository(db).update_status(best_contact.id, "Gemaild")
        if best_draft:
            OutreachDraftRepository(db).update_status(best_draft.id, "Verstuurd")
        db.commit()

    _refresh_dashboard()
    st.success(f"E-mail verzonden naar {recipient}.")


def _refresh_dashboard() -> None:
    """Invalidate cached dashboard data and reload."""
    st.cache_data.clear()
    st.session_state["refresh_token"] = st.session_state.get("refresh_token", 0) + 1
    st.rerun()


def _render_feedback_form(
    *,
    entity_type: str,
    record_id: int,
    event_name: str,
    organization_name: str | None,
    options: list[str],
    heading: str,
    contact_name: str | None = None,
    email: str | None = None,
) -> None:
    """Render een compacte feedbackmodule per geselecteerd record."""
    if heading:
        st.markdown(f"#### {heading}")
    service = FeedbackService()
    existing = service.get_feedback_for_record(
        entity_type=entity_type,
        record_id=record_id,
        event_name=event_name,
        contact_name=contact_name,
    )
    current_label = existing.label if existing and existing.label in options else options[0]
    current_notes = existing.notes if existing else ""

    col1, col2 = st.columns([1, 1.5])
    with col1:
        label = st.selectbox(
            "Beoordeling",
            options,
            index=options.index(current_label),
            key=f"feedback_label::{entity_type}::{record_id}",
        )
    with col2:
        notes = st.text_input(
            "Notitie",
            value=current_notes,
            key=f"feedback_notes::{entity_type}::{record_id}",
            placeholder="Waarom is dit goed of niet goed?",
        )
    if st.button("Feedback opslaan", key=f"feedback_save::{entity_type}::{record_id}", use_container_width=True):
        service.save_feedback(
            entity_type=entity_type,
            record_id=record_id,
            event_name=event_name,
            organization_name=organization_name,
            contact_name=contact_name,
            email=email,
            label=label,
            notes=notes,
        )
        st.success("Feedback opgeslagen.")
        _refresh_dashboard()


def _seed_database_from_exports_if_needed() -> None:
    """Backfill the database from the most recent non-empty export when needed."""
    settings = get_settings()
    with SessionLocal() as db:
        has_events = db.scalar(select(Event.id).limit(1)) is not None
        has_contacts = db.scalar(select(ContactCandidate.id).limit(1)) is not None
        has_drafts = db.scalar(select(OutreachDraft.id).limit(1)) is not None

        should_backfill = not has_events
        if settings.app_mode == "live" and has_events and (not has_contacts or not has_drafts):
            should_backfill = True
        if not should_backfill:
            return

        export_path = _latest_non_empty_structured_export(settings.app_mode)
        if export_path is None:
            return

        payload = json.loads(export_path.read_text(encoding="utf-8"))
        leads = [LeadCandidate.model_validate(item) for item in payload.get("leads", [])]
        if settings.app_mode == "live":
            leads = [lead for lead in leads if not _is_demo_lead(lead)]
        if not leads:
            return
        leads = _ensure_outreach_ready(leads)
        PipelinePersistenceService(db).persist_batch(leads)


def _normalize_dashboard_records() -> None:
    """Keep CRM records tidy so stale weak primaries do not dominate the UI."""
    with SessionLocal() as db:
        events = list(
            db.scalars(
                select(Event)
                .options(
                    selectinload(Event.contact_candidates),
                    selectinload(Event.outreach_drafts).selectinload(OutreachDraft.contact),
                )
            )
        )
        changed = False
        for event in events:
            if event.organizer_website and _looks_like_non_official_website(event.organizer_website):
                event.organizer_website = None
                changed = True

            trusted_contacts = [
                contact
                for contact in event.contact_candidates
                if contact.email and _is_valid_display_email(contact.email)
            ]
            trusted_contacts.sort(
                key=lambda contact: (
                    1 if _is_sales_relevant_email(contact.email) else 0,
                    1 if not _is_generic_email(contact.email) else 0,
                    1 if bool(contact.full_name) else 0,
                    contact.relevance_score or 0.0,
                    contact.confidence_score or 0.0,
                ),
                reverse=True,
            )
            primary_id = trusted_contacts[0].id if trusted_contacts else None
            for contact in event.contact_candidates:
                should_be_primary = bool(primary_id and contact.id == primary_id)
                if contact.is_primary != should_be_primary:
                    contact.is_primary = should_be_primary
                    changed = True

            for draft in list(event.outreach_drafts):
                draft_email = draft.contact.email if draft.contact else None
                invalid_email = not _is_valid_display_email(draft_email)
                weak_email = bool(draft_email) and not _is_sales_relevant_email(draft_email)
                not_preferred = primary_id is not None and draft.contact_id != primary_id
                if (invalid_email or weak_email or not_preferred) and draft.workflow_status not in {"Verstuurd", "Afgevinkt"}:
                    db.delete(draft)
                    changed = True

        if changed:
            db.commit()


def _looks_like_non_official_website(url: str | None) -> bool:
    """Hide social/profile links as primary event websites in the CRM."""
    if not url:
        return False
    lowered = str(url).lower()
    blocked = ("linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com", "youtube.com", "tiktok.com")
    return any(token in lowered for token in blocked)


def _ensure_outreach_ready(leads: list[LeadCandidate]) -> list[LeadCandidate]:
    """Generate missing outreach strategy/copy for imported live leads.

    Live exports can contain valid events and contacts while draft fields are still
    empty. For the CRM view we want every benaderbaar contact to have a draft ready.
    """
    strategy_service = OutreachStrategyService()
    copy_service = OutreachCopyService(llm_gateway=_DeterministicLLMGateway())
    enriched: list[LeadCandidate] = []

    for lead in leads:
        if lead.primary_contact is None and lead.contacts:
            lead.primary_contact = lead.contacts[0]

        needs_strategy = (
            lead.outreach_angle is None
            or lead.priority is None
            or lead.lead_temperature in {None, "", "cold"} and bool(lead.event_date)
        )
        if needs_strategy:
            lead = strategy_service.build_strategy(lead)

        has_draft_target = bool(
            (lead.primary_contact and lead.primary_contact.email)
            or (lead.secondary_contact and lead.secondary_contact.email)
            or (lead.fallback_contact and lead.fallback_contact.email)
        )
        if has_draft_target and not (lead.draft_email_subject and lead.draft_email_body):
            lead = copy_service.generate_copy(lead)

        enriched.append(lead)

    return enriched


def _latest_non_empty_structured_export(app_mode: str) -> Path | None:
    """Return the newest structured export that still contains leads for the active mode."""
    pattern = "*live*_structured.json" if app_mode == "live" else "*_structured.json"
    files = sorted(EXPORTS_DIR.glob(pattern), key=lambda item: item.stat().st_mtime, reverse=True)
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict) and payload.get("leads"):
            return path
    return None


def _contains_demo_marker(*values: object) -> bool:
    """Detect demo/test/example markers in urls, names and e-mails."""
    markers = (
        "example.com",
        ".example",
        "data/demo_sources",
        "demo_json",
        "demo_html",
        "launchpad mobility expo",
        "corporate impact day",
        "enterprise ai summit",
        "benelux commerce festival",
    )
    haystack = " ".join(str(value or "").lower() for value in values)
    return any(marker in haystack for marker in markers)


def _is_demo_event(event: Event) -> bool:
    """Return whether an event record is clearly seeded from demo/test data."""
    return _contains_demo_marker(
        event.name,
        event.source_url,
        event.organizer_name,
        event.organizer_website,
        event.description,
    )


def _is_demo_contact(contact: ContactCandidate) -> bool:
    """Return whether a contact belongs to demo/test data."""
    event = contact.event
    return _contains_demo_marker(
        contact.full_name,
        contact.email,
        contact.linkedin_url,
        contact.company,
        event.name if event else None,
        event.source_url if event else None,
    )


def _is_demo_draft(draft: OutreachDraft) -> bool:
    """Return whether a draft belongs to demo/test data."""
    event = draft.event
    contact = draft.contact
    return _contains_demo_marker(
        draft.subject,
        draft.message,
        event.name if event else None,
        event.source_url if event else None,
        contact.email if contact else None,
    )


def _is_demo_lead(lead: LeadCandidate) -> bool:
    """Return whether a structured export lead is clearly demo/test seeded."""
    return _contains_demo_marker(
        lead.event_name,
        lead.source_url,
        lead.source_name,
        lead.organization_name,
        lead.organization_website,
    )


def _classify_audience(event_type: str | None, description: str | None) -> str:
    """Map diverse eventtypes naar een simpele B2B/B2C-label."""
    value = f"{event_type or ''} {description or ''}".lower()
    b2b_keywords = ["congres", "summit", "conference", "expo", "vakbeurs", "trade", "business", "corporate"]
    b2c_keywords = ["festival", "concert", "comic con", "consumer", "fan", "publiek"]
    if any(keyword in value for keyword in b2b_keywords):
        return "B2B"
    if any(keyword in value for keyword in b2c_keywords):
        return "B2C"
    return "Onbekend"


def _is_sales_relevant_event(event: Event) -> bool:
    """Hide obvious theatre/museum programme items that are not logical B&L targets."""
    haystack = " ".join(
        [
            str(event.name or ""),
            str(event.type or ""),
            str(event.organizer_name or ""),
            str(event.description or ""),
            str(event.location or ""),
        ]
    ).lower()
    strong_event_signals = (
        "festival",
        "congres",
        "conference",
        "summit",
        "expo",
        "beurs",
        "launch",
        "opening",
        "showcase",
        "forum",
        "party",
        "network",
        "netwerk",
        "awards",
        "gala",
        "food festival",
    )
    soft_positive_signals = (
        "horeca",
        "zakelijk",
        "business",
        "corporate",
    )
    negative_signals = (
        "theater",
        "theatre",
        "voorstelling",
        "museum",
        "bibliotheek",
        "library",
        "literatuurmuseum",
        "kinderboekenmuseum",
        "cultuurhuis",
        "tentoonstelling",
        "expositie",
        "exhibition",
        "opera",
        "ballet",
        "musical",
        "curated by",
        "movie",
        "movies",
        "permanent collection",
        "play and learning exhibition",
        "market",
        "markt",
        "farmers market",
        "rommelmarkt",
        "vlooienmarkt",
        "weekmarkt",
    )
    has_negative = any(token in haystack for token in negative_signals)
    has_strong_event = any(token in haystack for token in strong_event_signals)
    has_soft_positive = any(token in haystack for token in soft_positive_signals)
    if has_negative and not has_strong_event:
        return False
    if not has_strong_event and not has_soft_positive:
        return False
    return True


def _apply_styles() -> None:
    """Apply B&L dark brand styling."""
    st.markdown(
        """
        <style>
        html, body, [data-testid="stAppViewContainer"], [data-testid="stHeader"] {
            background: #061326 !important;
        }
        body {
            margin: 0 !important;
        }
        .stApp {
            background: linear-gradient(180deg, #061326 0%, #071a31 38%, #0a2342 100%);
            color: #e6edf7;
        }
        [data-testid="stToolbar"] {
            visibility: hidden;
            height: 0;
        }
        .block-container {
            padding-top: 1.45rem;
            padding-bottom: 2rem;
            max-width: 1720px;
        }
        .bl-brand-header {
            display: flex;
            align-items: center;
            gap: 12px;
            margin: 0 0 10px 0;
            padding: 4px 6px 8px 6px;
        }
        .stButton {
            margin-bottom: 0.5rem;
        }
        .bl-brand-logo-wrap {
            width: 104px;
            height: 104px;
            display: flex;
            align-items: center;
            justify-content: center;
            flex: 0 0 104px;
            overflow: hidden;
        }
        .bl-brand-logo {
            width: 136px;
            height: 88px;
            object-fit: contain;
            object-position: center center;
            filter: none;
            margin: 0;
        }
        .bl-brand-copy h1 {
            margin: 0;
            font-size: 2.05rem;
            line-height: 1.15;
            color: #f4f8ff;
            letter-spacing: -0.01em;
        }
        .bl-brand-copy p {
            margin: 6px 0 0 0;
            color: #9fb8d8;
            font-size: 0.92rem;
        }
        h1, h2, h3 {
            color: #f3f8ff;
        }
        p, label, .stCaption {
            color: #b4c7df;
        }
        .stButton > button {
            border-radius: 10px !important;
            height: 42px !important;
            min-height: 42px !important;
            font-weight: 600 !important;
            font-size: 0.94rem !important;
            line-height: 1.2 !important;
            padding: 0 0.9rem !important;
            border: 1px solid #2f5f96 !important;
            background: #1b4f8c !important;
            color: #d8e6f8 !important;
            box-shadow: 0 6px 20px rgba(2, 10, 24, 0.35) !important;
            opacity: 1 !important;
        }
        .stButton > button * {
            color: #d8e6f8 !important;
        }
        .stButton > button:disabled,
        .stButton > button[disabled] {
            opacity: 1 !important;
            border: 1px solid #2f5f96 !important;
            background: #1b4f8c !important;
            color: #d8e6f8 !important;
            -webkit-text-fill-color: #d8e6f8 !important;
            cursor: not-allowed !important;
        }
        .stButton > button:disabled *,
        .stButton > button[disabled] * {
            color: #d8e6f8 !important;
            -webkit-text-fill-color: #d8e6f8 !important;
        }
        .stButton > button[kind="primary"] {
            background: #1b4f8c !important;
            color: #d8e6f8 !important;
            border-color: #2f5f96 !important;
        }
        [data-testid="stDataFrame"] {
            border: 1px solid #1d3a5f;
            border-radius: 10px;
            overflow: hidden;
            background: rgba(8, 30, 56, 0.92);
        }
        [data-testid="stDataEditor"] {
            border: 1px solid #1d3a5f;
            border-radius: 10px;
            overflow: hidden;
            background: rgba(8, 30, 56, 0.96);
        }
        [data-testid="stDateInput"] input,
        [data-testid="stTextInput"] input,
        [data-testid="stSelectbox"] div[data-baseweb="select"] > div {
            background: rgba(7, 29, 53, 0.96) !important;
            color: #e8f1ff !important;
            border: 1px solid #2e4c75 !important;
        }
        [data-testid="stSelectbox"] svg {
            fill: #b7cae2 !important;
        }
        [data-testid="stVerticalBlock"] [data-testid="stContainer"] {
            border-radius: 10px;
            border: 1px solid rgba(45, 84, 128, 0.48);
            background: rgba(7, 28, 52, 0.72);
        }
        div[data-testid="stTextArea"] textarea {
            background: rgba(8, 32, 60, 0.95) !important;
            color: #e8f1ff !important;
            border: 1px solid #2e4c75 !important;
            border-radius: 8px !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
