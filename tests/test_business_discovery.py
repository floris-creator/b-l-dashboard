"""Tests for non-event business lead discovery and normalization."""

import json
from datetime import date, timedelta

import app.services.discovery.service as discovery_module
from app.schemas.discovery import DiscoveredEvent
from app.services.discovery.normalizer import EventNormalizer
from app.services.discovery.service import DiscoveryService
from app.services.discovery.sources.business_sources import (
    DeOndernemerNewsSignalSource,
    EventplannerAgencyBusinessSource,
    EventplannerSupplierBusinessSource,
    EventplannerVenueBusinessSource,
    FundaMakelaarBusinessSource,
    GooglePlacesBusinessSource,
    HorecaNewsSignalSource,
    IndebuurtGuideBusinessSource,
    IndustryNewsSignalSource,
    LocatiesVenueBusinessSource,
    MarketingTribuneNewsSignalSource,
    MKBServicedeskNewsSignalSource,
    OfficialOrganizerBusinessSource,
    OfficialVenueBusinessSource,
    RetailNewsSignalSource,
    TelefoongidsMarketingBusinessSource,
    TheForkBusinessSource,
    TreatwellBusinessSource,
    VastgoedNewsSignalSource,
)
from app.demo_dashboard import _is_sales_relevant_event
from app.models.event import Event


def test_treatwell_business_listing_wordt_geparsed() -> None:
    """Beauty listing cards moeten business leads opleveren."""
    source = TreatwellBusinessSource()
    html = """
    <div data-business-card data-city="Amsterdam" data-country="Nederland" data-website="https://glowclinic.nl">
      <div data-business-name>Glow Clinic Amsterdam</div>
      <div data-business-summary>Kliniek met actieve socials en premium uitstraling.</div>
    </div>
    """

    leads = source._extract_businesses("https://www.treatwell.nl/salons/plaats-amsterdam/", html)

    assert len(leads) == 1
    assert leads[0].lead_type == "business lead"
    assert leads[0].niche == "beauty & wellness"
    assert leads[0].organizer_website == "https://glowclinic.nl"


def test_thefork_listing_met_externe_site_wordt_geparsed() -> None:
    """Horeca listings moeten een externe bedrijfswebsite kunnen meenemen."""
    source = TheForkBusinessSource()
    html = """
    <div data-business-card data-city="Amsterdam" data-country="Nederland">
      <div class="business-name">Canal House Bistro</div>
      <div class="business-summary">Restaurant met sterke sfeer en zichtbare contentkans.</div>
      <a href="https://canalhousebistro.nl">Website</a>
    </div>
    """

    leads = source._extract_businesses("https://www.thefork.nl/restaurants/amsterdam-c415144", html)

    assert len(leads) == 1
    assert leads[0].organizer_website == "https://canalhousebistro.nl"
    assert leads[0].lead_type == "business lead"


def test_business_lead_normalisatie_gebruikt_juiste_velden() -> None:
    """Business leads moeten als business lead in de pipeline terechtkomen."""
    normalizer = EventNormalizer()
    business = DiscoveredEvent(
        name="Glow Clinic Amsterdam",
        lead_type="business lead",
        event_type="beauty content opportunity",
        organizer="Glow Clinic Amsterdam",
        organizer_website="https://glowclinic.nl",
        location="Amsterdam, Nederland",
        city="Amsterdam",
        country="Nederland",
        source_name="treatwell_beauty",
        niche="beauty & wellness",
    )

    lead = normalizer.normalize(business)

    assert lead.lead_type == "business lead"
    assert lead.organization_name == "Glow Clinic Amsterdam"
    assert "content- of brandingkansen" in (lead.discovery_reason or "")
    assert lead.niche == "beauty & wellness"


def test_discovery_service_valideert_business_leads_zonder_eventdatum() -> None:
    """Business leads mogen zonder eventdatum toch geldig zijn."""
    service = DiscoveryService()
    business = DiscoveredEvent(
        name="Canal House Bistro",
        lead_type="business lead",
        event_type="horeca content opportunity",
        organizer="Canal House Bistro",
        organizer_website="https://canalhousebistro.nl",
        location="Amsterdam, Nederland",
    )

    assert service._is_valid_candidate(business) is True


def test_discovery_prompt_kan_filteren_op_weeknummer() -> None:
    """Een discovery-prompt met weeknummer moet de eventselectie kunnen sturen."""
    service = DiscoveryService()
    week_13_date = date.today() + timedelta(days=21)
    andere_week_date = date.today() + timedelta(days=35)
    target_week = week_13_date.isocalendar().week
    week_13_event = DiscoveredEvent(
        name="Proef Amersfoort 2026",
        event_type="festival",
        date=week_13_date,
        location="Amersfoort, Nederland",
        city="Amersfoort",
        country="Nederland",
        description="Food festival met sponsors en social contentkans.",
    )
    andere_week = DiscoveredEvent(
        name="Retail Summit Nederland",
        event_type="conference",
        date=andere_week_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Zakelijke summit voor retail leaders.",
    )

    events = service._finalize_events(
        [week_13_event, andere_week],
        include_benelux=True,
        discovery_prompt=f"zoek evenementen in week {target_week} die van belang kunnen zijn voor B&L",
    )

    assert [event.name for event in events] == ["Proef Amersfoort 2026"]


def test_discovery_prompt_filtert_bnl_relevante_events_strenger() -> None:
    """B&L-relevantie in de prompt moet leisure-achtige events wegduwen."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=28)
    target_week = target_date.isocalendar().week
    relevant = DiscoveredEvent(
        name="Rotterdam Investment Week 2026",
        event_type="business event",
        date=target_date,
        location="Rotterdam, Nederland",
        city="Rotterdam",
        country="Nederland",
        description="Zakelijk event met partners, netwerkprogramma en sponsors.",
    )
    zwak = DiscoveredEvent(
        name="Rondvaart Den Haag",
        event_type="business event",
        date=target_date,
        location="Den Haag, Nederland",
        city="Den Haag",
        country="Nederland",
        description="Dagelijkse tour door de stad per boot.",
    )

    events = service._finalize_events(
        [relevant, zwak],
        include_benelux=True,
        discovery_prompt=f"zoek B&L relevante evenementen voor week {target_week}",
    )

    assert [event.name for event in events] == ["Rotterdam Investment Week 2026"]


def test_discovery_filter_werpt_zwakke_activiteiten_urls_uit() -> None:
    """Leisure-achtige activiteitenlinks moeten niet te makkelijk door de discovery komen."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=24)
    zwak = DiscoveredEvent(
        name="Food and Drink Tour Utrecht",
        event_type="business event",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        source_url="https://www.evenementen.nl/activiteiten-utrecht/food-and-drink-tour",
        description="Vrije tijd activiteit met een culinaire stadswandeling.",
    )
    sterk = DiscoveredEvent(
        name="Festival TREK Utrecht",
        event_type="festival",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        source_url="https://www.evenementen.nl/events/festival-trek-utrecht-2026",
        description="Food festival met sponsors, ticketing en veel bezoekers.",
    )

    assert service._is_valid_candidate(zwak) is False
    assert service._is_valid_candidate(sterk) is True


def test_discovery_filter_werpt_marktachtige_leisure_events_uit() -> None:
    """Algemene markten en farmers markets mogen geen standaard B&L-kans zijn."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=32)
    zwak = DiscoveredEvent(
        name="Farmers Market Den Haag",
        event_type="business event",
        date=target_date,
        location="Den Haag, Nederland",
        city="Den Haag",
        country="Nederland",
        description="Wekelijkse markt met lokale kraampjes en gratis toegang.",
        source_url="https://evenementen.nl/events/farmers-market-den-haag-123",
    )
    sterk = DiscoveredEvent(
        name="TAPT Festival Utrecht",
        event_type="festival",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Food festival met sponsors, ticketing en veel videowaarde.",
        source_url="https://evenementen.nl/events/tapt-festival-utrecht-2026",
    )

    assert service._is_valid_candidate(zwak) is False
    assert service._is_valid_candidate(sterk) is True


def test_discovery_filter_werpt_aggregator_event_zonder_official_of_koopsignalen_uit() -> None:
    """Aggregator-events zonder officiële site of duidelijke commerciële intentie mogen niet door de hoofdselectie glippen."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=40)
    zwak = DiscoveredEvent(
        name="Community Spring Gathering",
        event_type="business event",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Ontmoeting voor buurtbewoners met lokaal programma.",
        source_url="https://evenementen.nl/events/community-spring-gathering-2026",
        source_name="evenementen_nl",
    )
    sterk = DiscoveredEvent(
        name="HR Tech Europe 2026",
        event_type="conference",
        date=target_date,
        location="Amsterdam, Nederland",
        city="Amsterdam",
        country="Nederland",
        description="Conference met ticketing, exhibitors en sponsors.",
        source_url="https://evenementen.nl/events/hr-tech-europe-2026",
        source_name="evenementen_nl",
    )

    assert service._is_valid_candidate(zwak) is False
    assert service._is_valid_candidate(sterk) is True


def test_discovery_filter_laat_aggregator_event_met_sterke_venue_context_door() -> None:
    """Een aggregator-event met sterke venue-context mag blijven staan als het duidelijk commercieel inzetbaar is."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=45)
    event = DiscoveredEvent(
        name="Festival der Liebe",
        event_type="festival",
        date=target_date,
        location="Rotterdam, Nederland",
        city="Rotterdam",
        country="Nederland",
        organizer="Rotterdam Ahoy",
        description="Festival in Rotterdam Ahoy met line-up, tickets en sponsors.",
        source_url="https://evenementen.nl/events/festival-der-liebe-2026",
        source_name="evenementen_nl",
    )

    assert service._is_valid_candidate(event) is True


def test_discovery_filter_werpt_festivalinfo_event_zonder_officiele_site_of_koopsignalen_uit() -> None:
    """Festivalinfo mag alleen blijven als er echte organisatorische of commerciële bewijzen zijn."""
    service = DiscoveryService()
    event = DiscoveredEvent(
        name="Voorjaarsfestival in het Park",
        date=date.today().replace(year=date.today().year + 1),
        location="Eindhoven, Nederland",
        city="Eindhoven",
        country="Nederland",
        event_type="festival",
        description="Kleinschalig festival in het park.",
        organizer=None,
        organizer_website=None,
        source_url="https://www.festivalinfo.nl/festival/123/voorjaarsfestival/2026/",
        source_name="festivalinfo",
    )

    assert service._is_valid_candidate(event) is False


def test_eventplanner_bron_wordt_overgeslagen_bij_herhaalde_fetchfouten(tmp_path, monkeypatch) -> None:
    """Chronisch zwakke Eventplanner-bronnen horen niet standaard actief te blijven."""
    export_path = tmp_path / "weekly_leads_live_structured.json"
    export_path.write_text(json.dumps({"leads": []}), encoding="utf-8")
    report_path = tmp_path / "discovery_source_report_live.json"
    report_path.write_text(
        json.dumps(
            [
                {
                    "source_name": "eventplanner_venues",
                    "valid_count": 0,
                    "fetch_error_count": 4,
                    "official_site_count": 0,
                    "named_contact_count": 0,
                    "draft_count": 0,
                    "usable_count": 0,
                }
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(discovery_module, "EXPORTS_DIR", tmp_path)
    monkeypatch.setattr(discovery_module, "DISCOVERY_REPORT_PATH", report_path)

    service = DiscoveryService()
    source_names = [source.source_name for source in service._build_live_sources()]

    assert "eventplanner_venues" not in source_names


def test_dashboard_filter_werpt_bibliotheekachtige_events_uit() -> None:
    """Culturele instellingen zoals bibliotheken en literatuurmusea mogen geen standaard B&L-lead zijn."""
    event = Event(
        name="Annie M.G. Schmidt's Bold and Brassy Kids",
        type="business event",
        organizer_name="Literatuurmuseum / Kinderboekenmuseum",
        description="Programma in het museum voor publiek en families.",
        location="Den Haag, Nederland",
    )

    assert _is_sales_relevant_event(event) is False


def test_discovery_filter_werpt_te_kort_dag_event_uit() -> None:
    """Events die te snel plaatsvinden moeten niet standaard door de discovery heen komen."""
    service = DiscoveryService()
    te_snel = DiscoveredEvent(
        name="Business Networking Breakfast",
        event_type="business event",
        date=date.today() + timedelta(days=5),
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Zakelijk netwerkevent voor lokale ondernemers.",
    )

    assert service._is_valid_candidate(te_snel) is False


def test_discovery_filter_werpt_cleanup_en_wandelachtige_events_uit() -> None:
    """Community cleanup-achtige events en wandelingen mogen geen B&L-kans zijn."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=30)
    cleanup = DiscoveredEvent(
        name="Free Beach Clean & Workout",
        event_type="business event",
        date=target_date,
        location="Den Haag, Nederland",
        city="Den Haag",
        country="Nederland",
        description="Vrijwillige cleanup en workout op het strand.",
        source_url="https://denhaag.com/en/calendar/excursions/walking-tours/free-beach-clean",
        organizer="Zwarte Pad",
    )
    wandeling = DiscoveredEvent(
        name="Stadswandeling door Utrecht",
        event_type="business event",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Excursie en walking tour door de binnenstad.",
        source_url="https://evenementen.nl/events/stadswandeling-utrecht-123",
    )

    assert service._is_valid_candidate(cleanup) is False
    assert service._is_valid_candidate(wandeling) is False


def test_discovery_filter_werpt_niet_commerciele_culturele_organisaties_uit() -> None:
    """Bibliotheken en museale organisaties mogen niet door business-signalen heen lekken."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=45)
    bibliotheek_event = DiscoveredEvent(
        name="Open avond digitale geletterdheid",
        event_type="business event",
        date=target_date,
        location="Amsterdam, Nederland",
        city="Amsterdam",
        country="Nederland",
        description="Netwerkavond en programma in de bibliotheek.",
        organizer="Openbare Bibliotheek Amsterdam",
        organizer_website="https://oba.nl",
        source_name="evenementen_nl",
    )

    assert service._is_valid_candidate(bibliotheek_event) is False


def test_discovery_filter_laat_alleen_horeca_of_zakelijke_events_met_koopintentie_door() -> None:
    """Ambigue business/horeca events moeten koop- of promotiesignalen hebben."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=40)
    zwak = DiscoveredEvent(
        name="Restaurant open avond",
        event_type="business event",
        date=target_date,
        location="Leiden, Nederland",
        city="Leiden",
        country="Nederland",
        description="Informele avond in het restaurant.",
        organizer="Brasserie aan de Gracht",
        source_name="evenementen_nl",
    )
    sterk = DiscoveredEvent(
        name="Hospitality Innovation Summit",
        event_type="business event",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Zakelijk horeca-event met registratie, partners en bezoekersprogramma.",
        organizer="Hospitality Leaders NL",
        source_name="evenementen_nl",
    )

    assert service._is_valid_candidate(zwak) is False
    assert service._is_valid_candidate(sterk) is True


def test_discovery_sorteert_voorkeur_voor_festival_horeca_en_zakelijk() -> None:
    """Festivals, horeca-events en zakelijke events moeten hoger eindigen dan zwakkere varianten."""
    service = DiscoveryService()
    festival = DiscoveredEvent(
        name="Food Festival Utrecht",
        event_type="festival",
        date=date.today() + timedelta(days=35),
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Food festival met veel bezoekers en sponsorkansen.",
        organizer_website="https://foodfestivalutrecht.nl",
    )
    zakelijk = DiscoveredEvent(
        name="Retail Leadership Summit",
        event_type="conference",
        date=date.today() + timedelta(days=40),
        location="Amsterdam, Nederland",
        city="Amsterdam",
        country="Nederland",
        description="Zakelijk event voor retailleiders en partners.",
    )
    zwakker = DiscoveredEvent(
        name="Open Atelier Route",
        event_type="business event",
        date=date.today() + timedelta(days=38),
        location="Leiden, Nederland",
        city="Leiden",
        country="Nederland",
        description="Lokale route langs ateliers.",
    )

    events = service._finalize_events([zwakker, zakelijk, festival], include_benelux=True)

    assert [event.name for event in events[:2]] == ["Food Festival Utrecht", "Retail Leadership Summit"]


def test_event_horizon_is_niet_meer_beperkt_tot_pas_drie_maanden() -> None:
    """Nabije events zoals seizoens- of paasleads moeten binnen de horizon kunnen vallen."""
    normalizer = EventNormalizer()
    event = DiscoveredEvent(
        name="Paaspop 2026",
        event_type="festival",
        date=date.today() + timedelta(days=20),
        location="Schijndel, Nederland",
        city="Schijndel",
        country="Nederland",
    )

    assert normalizer.is_within_horizon(event) is True


def test_target_geografie_is_verbreden_naar_regionale_nederlandse_steden() -> None:
    """Regionale eventsteden zoals Schijndel en Amersfoort moeten niet buiten scope vallen."""
    normalizer = EventNormalizer()

    paaspop = DiscoveredEvent(
        name="Paaspop 2026",
        event_type="festival",
        date=date.today() + timedelta(days=20),
        location="Schijndel, Nederland",
        city="Schijndel",
        country="Nederland",
    )
    proef = DiscoveredEvent(
        name="Proef Amersfoort",
        event_type="festival",
        date=date.today() + timedelta(days=45),
        location="Amersfoort, Nederland",
        city="Amersfoort",
        country="Nederland",
    )

    assert normalizer.is_target_geography(paaspop) is True
    assert normalizer.is_target_geography(proef) is True


def test_treatwell_is_verbreden_naar_meer_steden() -> None:
    """Beauty business discovery moet meerdere Nederlandse steden afdekken."""
    source = TreatwellBusinessSource()

    joined = " ".join(source.listing_urls)

    assert "plaats-den-haag" in joined
    assert "plaats-amersfoort" in joined
    assert "plaats-zwolle" in joined


def test_thefork_is_verbreden_naar_meer_steden() -> None:
    """Horeca discovery moet meerdere grote en regionale steden meenemen."""
    source = TheForkBusinessSource()

    joined = " ".join(source.listing_urls)

    assert "den-haag" in joined
    assert "maastricht" in joined
    assert "groningen" in joined


def test_funda_is_verbreden_naar_regionale_steden() -> None:
    """Vastgoeddiscovery moet ook regionale makelaarssteden meenemen."""
    source = FundaMakelaarBusinessSource()

    joined = " ".join(source.listing_urls)

    assert "amersfoort" in joined
    assert "nijmegen" in joined
    assert "groningen" in joined


def test_funda_makelaars_listing_wordt_geparsed() -> None:
    """Vastgoedkantoren uit Funda moeten als business leads binnenkomen."""
    source = FundaMakelaarBusinessSource()
    html = """
    <div class="search-result">
      <a href="/makelaar/amsterdam/12345/keizer-makelaars/">Keizer Makelaars</a>
    </div>
    """

    leads = source._extract_businesses("https://www.funda.nl/makelaars/amsterdam/", html)

    assert len(leads) == 1
    assert leads[0].lead_type == "business lead"
    assert leads[0].niche == "vastgoed & projectontwikkeling"
    assert leads[0].source_name == "funda_makelaars"


def test_locaties_venue_listing_wordt_geparsed() -> None:
    """Eventlocaties uit locaties.nl moeten als business leads binnenkomen."""
    source = LocatiesVenueBusinessSource()
    html = """
    <div>
      <h3>Fort bij Vechten</h3>
      <div>Plaats Bunnik</div>
      <div>Capaciteit 500 personen</div>
    </div>
    """

    leads = source._extract_businesses("https://www.locaties.nl/landing/zaal-huren-voor-je-verjaardag-in-bunnik", html)

    assert len(leads) == 1
    assert leads[0].lead_type == "business lead"
    assert leads[0].niche == "eventlocaties & venues"
    assert leads[0].source_name == "locaties_venues"


def test_official_venues_bron_geeft_eerstehands_venue_kansen() -> None:
    """Officiële venuebron moet stabiele, eerstehands venue-leads opleveren."""
    source = OfficialVenueBusinessSource()

    leads = source.fetch_events()

    assert any(lead.name == "DeFabrique" for lead in leads)
    assert any(lead.organizer_website == "https://www.nbccongrescentrum.nl" for lead in leads)
    assert all(lead.source_name == "official_venues" for lead in leads)
    assert all(lead.lead_type == "business lead" for lead in leads)


def test_official_organizers_bron_geeft_eerstehands_eventorganizers() -> None:
    """Officiële organizerbron moet stabiele, eerstehands eventorganisatoren opleveren."""
    source = OfficialOrganizerBusinessSource()

    leads = source.fetch_events()

    assert any(lead.name == "XSAGA" for lead in leads)
    assert any(lead.organizer_website == "https://www.eventsummit.nl" for lead in leads)
    assert any("festival" in (lead.niche or "").lower() for lead in leads)
    assert all(lead.source_name == "official_organizers" for lead in leads)
    assert all(lead.lead_type == "business lead" for lead in leads)


def test_indebuurt_gids_detail_wordt_business_lead() -> None:
    """Lokale bedrijven uit indebuurt gidsen moeten als business lead binnenkomen."""
    source = IndebuurtGuideBusinessSource()
    html = """
    <html>
      <body>
        <h1>House of Glow</h1>
        <p>Beauty hotspot in Utrecht met actieve socials en treatments.</p>
        <a href="https://houseofglow.nl">Website</a>
      </body>
    </html>
    """

    lead = source._extract_business_from_detail(
        "https://indebuurt.nl/utrecht/gids/house-of-glow~120119/",
        html,
        "Utrecht",
    )

    assert lead is not None
    assert lead.lead_type == "business lead"
    assert lead.niche == "beauty & wellness"
    assert lead.organizer_website == "https://houseofglow.nl"
    assert lead.source_name == "indebuurt_gids"


def test_eventplanner_agency_detail_wordt_business_lead() -> None:
    """Eventbureaus uit Eventplanner moeten als business lead binnenkomen."""
    source = EventplannerAgencyBusinessSource()
    html = """
    <html>
      <body>
        <h1>Brandwise Events</h1>
        <p>1017 AB Amsterdam, Nederland</p>
        <a href="https://brandwise-events.nl">Website</a>
      </body>
    </html>
    """

    lead = source._extract_business_from_detail(
        "https://www.eventplanner.nl/bedrijven/12345_brandwise-events.html",
        html,
    )

    assert lead is not None
    assert lead.lead_type == "business lead"
    assert lead.niche == "event agencies & corporate events"
    assert lead.organizer_website == "https://brandwise-events.nl"
    assert lead.source_name == "eventplanner_agencies"


def test_eventplanner_detail_herkent_officiele_website_via_label_en_schema() -> None:
    """Eventplanner detail moet een echte websiteknop en schema-url als officiële site herkennen."""
    source = EventplannerAgencyBusinessSource()
    html = """
    <html>
      <head>
        <script type="application/ld+json">
          {
            "@context": "https://schema.org",
            "@type": "Organization",
            "url": "https://brandwise-events.nl"
          }
        </script>
      </head>
      <body>
        <h1>Brandwise Events</h1>
        <p>1017 AB Amsterdam, Nederland</p>
        <a href="https://brandwise-events.nl" aria-label="Naar website">Bekijk site</a>
      </body>
    </html>
    """

    lead = source._extract_business_from_detail(
        "https://www.eventplanner.nl/bedrijven/12345_brandwise-events.html",
        html,
    )

    assert lead is not None
    assert lead.organizer_website == "https://brandwise-events.nl"


def test_eventplanner_zoekt_officiele_website_via_searchfallback(monkeypatch) -> None:
    """Als Eventplanner geen website toont, moet een zoekfallback de officiële site kunnen vinden."""
    source = EventplannerAgencyBusinessSource()
    html = """
    <html>
      <body>
        <h1>Brandwise Events</h1>
        <p>1017 AB Amsterdam, Nederland</p>
      </body>
    </html>
    """
    monkeypatch.setattr(
        source,
        "_search_official_website",
        lambda **_kwargs: "https://brandwise-events.nl",
    )

    lead = source._extract_business_from_detail(
        "https://www.eventplanner.nl/bedrijven/12345_brandwise-events.html",
        html,
    )

    assert lead is not None
    assert lead.organizer_website == "https://brandwise-events.nl"


def test_eventplanner_extra_categories_zijn_geactiveerd() -> None:
    """Eventplanner venues en leveranciers moeten ook als bronset beschikbaar zijn."""
    venue_source = EventplannerVenueBusinessSource()
    supplier_source = EventplannerSupplierBusinessSource()
    agency_source = EventplannerAgencyBusinessSource()

    assert any("evenementenlocatie" in url for url in venue_source.listing_urls)
    assert any("congrescentrum" in url for url in venue_source.listing_urls)
    assert any("beurslocatie" in url for url in venue_source.listing_urls)
    assert any("congresbureau" in url for url in agency_source.listing_urls)
    assert any("k430_congrescentrum" in url for url in venue_source.listing_urls)
    assert any("k6007_congresbureau" in url for url in agency_source.listing_urls)
    assert any("catering" in url or "techniek" in url for url in supplier_source.listing_urls)


def test_discovery_geeft_venue_en_organizer_bronnen_meer_prioriteit_dan_agenda_sites() -> None:
    """Venue- en organizerbronnen moeten hoger eindigen dan pure agenda-instroom."""
    service = DiscoveryService()
    target_date = date.today() + timedelta(days=35)
    agenda_event = DiscoveredEvent(
        name="Business Experience Day Agenda",
        event_type="business event",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Zakelijk event met partners en bezoekers.",
        source_name="evenementen_nl",
    )
    venue_event = DiscoveredEvent(
        name="Business Experience Day Venue",
        event_type="business event",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Zakelijk event met partners en bezoekers.",
        source_name="eventplanner_venues",
        organizer_website="https://venue-example.nl",
    )
    organizer_event = DiscoveredEvent(
        name="Business Experience Day Organizer",
        event_type="business event",
        date=target_date,
        location="Utrecht, Nederland",
        city="Utrecht",
        country="Nederland",
        description="Zakelijk event met partners en bezoekers.",
        source_name="official_organizers",
        organizer_website="https://organizer-example.nl",
    )

    events = service._finalize_events([agenda_event, venue_event, organizer_event], include_benelux=True)

    assert events[0].source_name in {"eventplanner_venues", "official_organizers"}
    assert events[1].source_name in {"eventplanner_venues", "official_organizers"}
    assert events[-1].source_name == "evenementen_nl"


def test_discovery_event_first_bronset_bevat_officiele_organizers_voor_agenda_sites(tmp_path, monkeypatch) -> None:
    """Officiële organizers horen in de eerste event-first bronlaag vóór agenda-sites te staan."""
    monkeypatch.setattr(discovery_module, "EXPORTS_DIR", tmp_path)
    monkeypatch.setattr(discovery_module, "DISCOVERY_REPORT_PATH", tmp_path / "discovery_source_report_live.json")
    service = DiscoveryService()

    source_names = [source.source_name for source in service._build_live_sources()]

    assert "official_organizers" in source_names
    assert source_names.index("official_organizers") < source_names.index("evenementen_nl")


def test_business_expansion_bronnen_zijn_standaard_niet_actief_bij_event_discovery() -> None:
    """Funda, Treatwell en Telefoongids horen niet standaard in event-first discovery mee te draaien."""
    service = DiscoveryService()

    source_names = [source.source_name for source in service._build_live_sources()]

    assert "funda_makelaars" not in source_names
    assert "treatwell_beauty" not in source_names
    assert "telefoongids_marketing" not in source_names


def test_business_expansion_bronnen_komen_terug_bij_business_zoekprompt() -> None:
    """Bij expliciete business-zoekopdrachten moeten bredere bedrijvengidsen weer actief worden."""
    service = DiscoveryService()

    source_names = [source.source_name for source in service._build_live_sources("zoek lokale bedrijven en vastgoed leads")]

    assert "funda_makelaars" in source_names
    assert "treatwell_beauty" in source_names
    assert "telefoongids_marketing" in source_names


def test_telefoongids_listing_wordt_business_lead() -> None:
    """Lokale bedrijvengids-resultaten moeten als business lead binnenkomen."""
    source = TelefoongidsMarketingBusinessSource()
    html = """
    <article>
      <a href="/bedrijven/amsterdam/123456/bright-marketing-studio/">Bright Marketing Studio</a>
      <div>Marketingbureau voor retail, hospitality en events in Amsterdam.</div>
      <a href="https://brightmarketingstudio.nl">Website</a>
    </article>
    """

    leads = source._extract_businesses("https://www.detelefoongids.nl/zoeken/marketingbureau/amsterdam/", html)

    assert len(leads) == 1
    assert leads[0].source_name == "telefoongids_marketing"
    assert leads[0].lead_type == "business lead"
    assert leads[0].organizer_website == "https://brightmarketingstudio.nl"
    assert leads[0].city == "Amsterdam"


def test_extra_ondernemers_en_marketingnieuwsbronnen_zijn_geactiveerd() -> None:
    """Ondernemers- en marketingnieuws moeten extra business-signalen opleveren."""
    ondernemer = DeOndernemerNewsSignalSource()
    mkb = MKBServicedeskNewsSignalSource()
    marketing = MarketingTribuneNewsSignalSource()

    assert any("deondernemer.nl" in url for url in ondernemer.listing_urls)
    assert any("mkbservicedesk.nl" in url for url in mkb.listing_urls)
    assert any("marketingtribune.nl" in url for url in marketing.listing_urls)


def test_google_places_result_wordt_business_lead(monkeypatch) -> None:
    """Google Places resultaten moeten als lokale business leads kunnen binnenkomen."""
    source = GooglePlacesBusinessSource()
    monkeypatch.setattr(source.location_service, "_base_coordinates", lambda: (52.1561, 5.3878))
    monkeypatch.setattr(source, "_search_places", lambda *_args, **_kwargs: [
        {
            "name": "Flint Theater",
            "place_id": "place-123",
            "vicinity": "Coninckstraat 60, Amersfoort",
            "geometry": {"location": {"lat": 52.155, "lng": 5.387}},
            "types": ["performing_arts_theater", "event_venue"],
        }
    ])
    monkeypatch.setattr(source, "_place_details", lambda _place_id: {
        "website": "https://flint.nl",
        "url": "https://maps.google.com/?cid=123",
        "formatted_phone_number": "+31 33 123 4567",
        "editorial_summary": {"overview": "Theater en eventlocatie in Amersfoort."},
    })
    source.settings.google_maps_enabled = True
    source.settings.google_maps_api_key = "test-key"

    leads = source.fetch_events()

    assert len(leads) >= 1
    assert leads[0].source_name == "google_places_local"
    assert leads[0].lead_type == "business lead"
    assert leads[0].organizer_website == "https://flint.nl"
    assert leads[0].city == "Amersfoort"


def test_industry_news_signal_wordt_business_lead() -> None:
    """Nieuws over lanceringen en openingen moet als business lead binnenkomen."""
    source = IndustryNewsSignalSource()
    html = """
    <html>
      <body>
        <h1>Brandwise Events lanceert nieuwe website</h1>
        <p>Amsterdam, Nederland</p>
        <a href="https://brandwise-events.nl">Website</a>
      </body>
    </html>
    """

    lead = source._extract_signal_from_detail(
        "https://www.eventplanner.nl/nieuws/12345_brandwise-events-lanceert-nieuwe-website.html",
        html,
    )

    assert lead is not None
    assert lead.lead_type == "business lead"
    assert lead.organizer == "Brandwise Events"
    assert lead.organizer_website == "https://brandwise-events.nl"
    assert lead.source_name == "industry_news_signals"


def test_business_source_fetch_html_retryt_en_cached(monkeypatch) -> None:
    """Business sources moeten retries doen en een succesvolle fetch cachen."""
    source = TelefoongidsMarketingBusinessSource()
    calls = {"count": 0}

    class _Response:
        text = "<html>ok</html>"

        def raise_for_status(self) -> None:
            return None

    def fake_get(*_args, **_kwargs):
        calls["count"] += 1
        if calls["count"] < 2:
            raise requests.RequestException("tijdelijke fout")
        return _Response()

    import app.services.discovery.sources.business_sources as business_module
    import requests

    monkeypatch.setattr(business_module.requests, "get", fake_get)

    assert source._fetch_html("https://example.com") == "<html>ok</html>"
    assert source._fetch_html("https://example.com") == "<html>ok</html>"
    assert calls["count"] == 2


def test_sector_news_sources_hebben_relevante_listing_urls() -> None:
    """Retail-, horeca- en vastgoednieuws moeten als extra signaallaag gekoppeld zijn."""
    retail = RetailNewsSignalSource()
    horeca = HorecaNewsSignalSource()
    vastgoed = VastgoedNewsSignalSource()

    assert any("retailtrends" in url or "distrifood" in url for url in retail.listing_urls)
    assert any("missethoreca" in url or "entree" in url for url in horeca.listing_urls)
    assert any("vastgoedmarkt" in url or "propertynl" in url for url in vastgoed.listing_urls)
