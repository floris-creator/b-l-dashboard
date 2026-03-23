"""Tests voor live discovery bronparsers."""

import json
from datetime import date
from typing import Optional

import app.services.discovery.service as discovery_module
from app.schemas.discovery import DiscoveredEvent
from app.services.discovery.service import DiscoveryService
from app.services.discovery.sources.live_sources import (
    AhoySource,
    BrabanthallenSource,
    BredaAgendaSource,
    DenHaagAgendaSource,
    EvenementenNLOpenAgendaSource,
    EindhovenAgendaSource,
    EventbriteSource,
    EventsNLSource,
    FestivalInfoSource,
    GroningenAgendaSource,
    IamsterdamAgendaSource,
    IndebuurtAgendaSource,
    MaastrichtAgendaSource,
    MeetupSource,
    UtrechtAgendaSource,
    UitagendaRotterdamSource,
)
from app.services.discovery.sources.business_sources import EventplannerAgencyBusinessSource, EventplannerVenueBusinessSource


def test_festivalinfo_jsonld_festival_wordt_herkend() -> None:
    """Festival-achtige JSON-LD types moeten als eventbron herkend worden."""
    source = FestivalInfoSource()

    payload = {
        "@context": "https://schema.org",
        "@type": "Festival",
        "name": "Filthy Folk Festival",
        "startDate": "2026-06-21",
    }

    event = source._find_event_object(payload)

    assert event["name"] == "Filthy Folk Festival"


def test_eventbrite_listing_jsonld_wordt_direct_geparsed(monkeypatch) -> None:
    """Eventbrite moet events direct uit itemListElement kunnen halen."""
    source = EventbriteSource()
    html = """
    <html>
      <body>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "itemListElement": [
            {
              "@type": "ListItem",
              "item": {
                "name": "AI Marketing Event Amsterdam",
                "startDate": "2026-06-12",
                "endDate": "2026-06-12",
                "url": "https://www.eventbrite.com/e/ai-marketing-event-amsterdam",
                "description": "Congres voor marketeers in Amsterdam.",
                "location": {
                  "@type": "Place",
                  "name": "RAI",
                  "address": {
                    "addressLocality": "Amsterdam",
                    "addressCountry": "Nederland"
                  }
                },
                "organizer": {
                  "@type": "Organization",
                  "name": "Eventbrite Org",
                  "url": "https://eventbrite.org"
                }
              }
            }
          ]
        }
        </script>
      </body>
    </html>
    """
    monkeypatch.setattr(source, "_fetch_html", lambda *_args, **_kwargs: html)

    events = source.fetch_events()

    assert len(events) == 1
    assert events[0].name == "AI Marketing Event Amsterdam"
    assert events[0].city == "Amsterdam"
    assert events[0].source_name == "eventbrite"


def test_meetup_listing_jsonld_wordt_direct_geparsed(monkeypatch) -> None:
    """Meetup moet listing-events direct uit JSON-LD kunnen halen."""
    source = MeetupSource()
    html = """
    <html>
      <body>
        <script type="application/ld+json">
        [
          {
            "@context": "https://schema.org",
            "@type": "Event",
            "name": "Tech & Startup Networking",
            "startDate": "2026-06-20T18:00:00+02:00",
            "endDate": "2026-06-20T21:00:00+02:00",
            "url": "https://www.meetup.com/startups/events/123",
            "description": "Netwerkavond voor startups in Amsterdam.",
            "location": {
              "@type": "Place",
              "name": "Startup Village",
              "address": {
                "addressLocality": "Amsterdam",
                "addressCountry": "Nederland"
              }
            },
            "organizer": {
              "@type": "Organization",
              "name": "Meetup Group"
            }
          }
        ]
        </script>
      </body>
    </html>
    """
    monkeypatch.setattr(source, "_fetch_html", lambda *_args, **_kwargs: html)

    events = source.fetch_events()

    assert len(events) == 1
    assert events[0].name == "Tech & Startup Networking"
    assert events[0].city == "Amsterdam"
    assert events[0].source_name == "meetup"


def test_eventbrite_heeft_bredere_listing_dekking() -> None:
    """Eventbrite discovery moet meerdere steden en seizoensingangen meenemen."""
    source = EventbriteSource()

    assert any("rotterdam" in url for url in source.listing_urls)
    assert any("utrecht" in url for url in source.listing_urls)
    assert any("den-haag" in url for url in source.listing_urls)
    assert any(keyword in " ".join(source.listing_urls) for keyword in ["pasen", "paaspop", "festival", "summer"])
    assert any(keyword in " ".join(source.listing_urls) for keyword in ["investment", "proef", "corporate", "award"])


def test_meetup_heeft_bredere_listing_dekking() -> None:
    """Meetup discovery moet meerdere locaties en zoekintenties meenemen."""
    source = MeetupSource()

    assert any("nl--Rotterdam" in url for url in source.listing_urls)
    assert any("nl--Utrecht" in url for url in source.listing_urls)
    assert any("nl--Den-Haag" in url for url in source.listing_urls)
    assert any(keyword in " ".join(source.listing_urls) for keyword in ["festival", "networking", "business"])
    assert any(keyword in " ".join(source.listing_urls) for keyword in ["startup", "retail", "horeca", "beauty"])


def test_festivalinfo_detail_kort_dutch_datumformaat_wordt_geparsed(monkeypatch) -> None:
    """Festivalinfo detailpagina's met korte NL datumnotatie moeten in-horizon data kunnen opleveren."""
    source = FestivalInfoSource()
    html = """
    <html>
      <head>
        <meta name="description" content="Borrelfestival in Arnhem." />
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Festival",
          "name": "TAPT Festival Arnhem",
          "description": "Borrelfestival in Arnhem."
        }
        </script>
      </head>
      <body>
        <h1>TAPT Festival Arnhem 2026</h1>
        <div>Festival</div>
        <div>TAPT Festival Arnhem 2026</div>
        <div>vr 12 jun</div>
        <div>Arnhem, Nederland</div>
      </body>
    </html>
    """
    monkeypatch.setattr(source, "_fetch_html", lambda *_args, **_kwargs: html)

    event = source._extract_event_from_detail("https://www.festivalinfo.nl/festival/35881/TAPT-Festival-Arnhem/2026/")

    assert event is not None
    assert event.date.isoformat() == "2026-06-12"
    assert event.city == "Arnhem"
    assert event.country == "Nederland"


def test_festivalinfo_detail_pakt_officiele_website_van_detailpagina(monkeypatch) -> None:
    """Festivalinfo detailpagina's moeten een expliciete externe festivalsite kunnen pakken."""
    source = FestivalInfoSource()
    html = """
    <html>
      <body>
        <h1>Festival TREK Utrecht 2026</h1>
        <div>vr 12 jun</div>
        <div>Utrecht, Nederland</div>
        <a href="https://www.festivaltrek.nl/utrecht/" title="Officiële website">Website</a>
      </body>
    </html>
    """
    monkeypatch.setattr(source, "_fetch_html", lambda *_args, **_kwargs: html)

    event = source._extract_event_from_detail("https://www.festivalinfo.nl/festival/35773/Festival-TREK-Utrecht/2026/")

    assert event is not None
    assert event.organizer_website == "https://www.festivaltrek.nl/utrecht/"


def test_festivalinfo_detail_pakt_niet_blind_eerste_externe_link(monkeypatch) -> None:
    """Een willekeurige externe venue-link mag niet automatisch als festivalsite gelden."""
    source = FestivalInfoSource()
    html = """
    <html>
      <body>
        <h1>Festival TREK Utrecht 2026</h1>
        <div>vr 12 jun</div>
        <div>Utrecht, Nederland</div>
        <a href="https://www.jaarbeurs.nl/">Venue</a>
      </body>
    </html>
    """
    monkeypatch.setattr(source, "_fetch_html", lambda *_args, **_kwargs: html)
    monkeypatch.setattr(
        EvenementenNLOpenAgendaSource,
        "_search_official_website",
        lambda self, name, city, detail_url: "https://www.festivaltrek.nl/utrecht/",
    )

    event = source._extract_event_from_detail("https://www.festivalinfo.nl/festival/35773/Festival-TREK-Utrecht/2026/")

    assert event is not None
    assert event.organizer_website == "https://www.festivaltrek.nl/utrecht/"


def test_festivalinfo_listing_wordt_direct_geparsed_zonder_detailrequests() -> None:
    """Festivalinfo moet listingregels direct kunnen lezen om rate limiting te vermijden."""
    source = FestivalInfoSource()
    html = """
    <section class="twelvecol overflow relative">
      <section class="festival_agenda_date absolute">
        <span>VR</span>
        <span class="festival_dag">12</span>
        <span>JUN</span>
      </section>
      <a href="/festival/35773/Festival-TREK-Utrecht/2026/">
        <section class="festival_rows_info">
          <div class="td_1 last"><strong>Festival TREK Utrecht</strong></div>
          <div class="td_2 last">Utrecht,<br/>Nederland</div>
        </section>
      </a>
    </section>
    """

    events = source._extract_events_from_listing("https://festivalinfo.nl/festivals/", html)

    assert len(events) == 1
    assert events[0].name == "Festival TREK Utrecht"
    assert events[0].date.isoformat() == "2026-06-12"
    assert events[0].city == "Utrecht"
    assert events[0].country == "Nederland"


def test_eventsnl_detail_location_and_range_wordt_geparsed(monkeypatch) -> None:
    """Events.nl detailpagina's moeten locatie en datumrange uit zichtbare blokken halen."""
    source = EventsNLSource()
    html = """
    <html>
      <head>
        <meta name="description" content="Foodfestival in Amsterdam." />
      </head>
      <body>
        <div>Home</div>
        <div>Evenementenkalender</div>
        <div>Festival</div>
        <h1>Bite of Amsterdam</h1>
        <div>Amsterdam - Amstelpark</div>
        <div>19 t/m 21 juni 2026</div>
      </body>
    </html>
    """
    monkeypatch.setattr(source, "_fetch_html", lambda *_args, **_kwargs: html)

    event = source._extract_event_from_detail("https://www.events.nl/evenementenkalender/bite-amsterdam")

    assert event is not None
    assert event.date.isoformat() == "2026-06-19"
    assert event.end_date.isoformat() == "2026-06-21"
    assert event.city == "Amsterdam"
    assert event.country == "Nederland"


def test_eventsnl_locatie_met_postcode_geeft_juiste_stad() -> None:
    """Adresregels met postcode moeten nog steeds de echte stad teruggeven."""
    source = EventsNLSource()

    city, location_name = source._parse_events_nl_location(
        "Manta Beach, Strand Noord 57B, 2586 ZZ, Scheveningen"
    )

    assert city == "Scheveningen"
    assert location_name == "Manta Beach, Strand Noord 57B, 2586 ZZ, Scheveningen"


def test_evenementennl_listing_urls_worden_uit_searchresults_gehaald() -> None:
    """evenementen.nl moet eventdetailpagina's uit searchresults kunnen halen."""
    source = EvenementenNLOpenAgendaSource()
    html = """
    <html>
      <body>
        <a href="/events/werkspoor-festival-utrecht-8830">Werkspoor Festival</a>
        <a href="/events/elfia-utrecht-1282">Elfia</a>
        <a href="/organizers/utrecht-marketing">Organisator</a>
      </body>
    </html>
    """

    urls = source._extract_listing_urls(
        "https://evenementen.nl/searchresults?location=Utrecht&type=festivals",
        html,
    )

    assert "https://evenementen.nl/events/werkspoor-festival-utrecht-8830" in urls
    assert "https://evenementen.nl/events/elfia-utrecht-1282" in urls
    assert all("/events/" in url for url in urls)


def test_evenementennl_heeft_bredere_filterdekkking_op_stad_type_en_searchstring() -> None:
    """evenementen.nl moet meerdere relevante steden en zoektermen gericht kunnen aanroepen."""
    source = EvenementenNLOpenAgendaSource()
    joined = " ".join(source.listing_urls)

    assert "location=Nederland" in joined
    assert "location=Utrecht" in joined
    assert "location=Amersfoort" in joined
    assert "location=Amsterdam" in joined
    assert "location=Den%20Haag" in joined or "location=Den+Haag" in joined
    assert "location=Leiden" in joined
    assert "location=Haarlem" in joined
    assert "location=Leeuwarden" in joined
    assert "type=festivals" in joined
    assert "type=business-events" in joined
    assert "type=beurzen" in joined
    assert "type=congressen" in joined
    assert "type=muziek-events" in joined
    assert "type=horeca" in joined
    assert "type=events" in joined
    assert "type=&events=3" in joined
    assert "searchstring=festival" in joined
    assert "searchstring=congres" in joined
    assert "searchstring=zakelijk" in joined
    assert "searchstring=horeca" in joined
    assert "searchstring=bedrijfsevent" in joined
    assert "searchstring=bedrijfsevenement" in joined
    assert "searchstring=food+festival" in joined
    assert "searchstring=vakbeurs" in joined
    assert "searchstring=bedrijfsfeest" in joined
    assert "searchstring=festival+agenda" in joined
    assert "searchstring=klantendag" in joined
    assert "page=2" in joined
    assert "page=3" in joined
    assert "page=15" in joined
    assert "page=25" in joined
    assert "page=30" in joined
    assert source.max_detail_urls >= 1200


def test_evenementennl_detail_geeft_officiele_website_door() -> None:
    """evenementen.nl moet een expliciete 'Naar website'-link als officiële site herkennen."""
    source = EvenementenNLOpenAgendaSource()
    html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Festival",
          "name": "Festival TREK Utrecht",
          "startDate": "2026-06-19"
        }
        </script>
      </head>
      <body>
        <h1>Festival TREK Utrecht</h1>
        <a href="https://foodfestivalutrecht.nl" aria-label="Naar website">Website</a>
        <div>Locatie Werkspoorkathedraal</div>
        <div>Vr 19 jun t/m Zo 21 jun</div>
      </body>
    </html>
    """
    source._fetch_html = lambda *_args, **_kwargs: html  # type: ignore[method-assign]

    event = source._extract_event_from_detail("https://evenementen.nl/events/festival-trek-utrecht-8830")

    assert event is not None
    assert event.organizer_website == "https://foodfestivalutrecht.nl"


def test_evenementennl_search_prefers_brand_like_official_domain() -> None:
    """Zoekresultaten moeten de merkachtige officiële site verkiezen boven ticket- of agendaresultaten."""
    source = EvenementenNLOpenAgendaSource()
    html = """
    <html>
      <body>
        <a href="https://tickets.example.com/rewire-2026">Tickets</a>
        <a href="https://rewirefestival.nl">Officiële website</a>
        <a href="https://agenda.example.com/rewire-festival-den-haag">Agenda</a>
      </body>
    </html>
    """

    website = source._extract_search_result_website(
        html,
        detail_url="https://evenementen.nl/events/rewire-2026-123",
        name="Rewire 2026",
        city="Den Haag",
    )

    assert website == "https://rewirefestival.nl"


def test_evenementennl_detail_zoekt_officiele_website_als_die_ontbreekt(monkeypatch) -> None:
    """Wanneer evenementen.nl geen website toont, moet de bron zelf een officiële site kunnen zoeken."""
    source = EvenementenNLOpenAgendaSource()
    html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Festival",
          "name": "Lowlands",
          "startDate": "2026-08-21",
          "description": "Groot festival in Biddinghuizen."
        }
        </script>
      </head>
      <body>
        <h1>Lowlands</h1>
        <div>Biddinghuizen - Evenemententerrein Walibi</div>
      </body>
    </html>
    """
    monkeypatch.setattr(source, "_fetch_html", lambda *_args, **_kwargs: html)
    monkeypatch.setattr(
        source,
        "_search_official_website",
        lambda **_kwargs: "https://lowlands.nl",
    )

    event = source._extract_event_from_detail("https://evenementen.nl/events/lowlands-999")

    assert event is not None
    assert event.organizer_website == "https://lowlands.nl"


def test_ahoy_listing_wordt_direct_geparsed() -> None:
    """Ahoy listingpagina's moeten eventkaarten direct kunnen omzetten naar leads."""
    source = AhoySource()
    html = """
    <div class="agenda-card">
      <a href="/events/paaspop-rotterdam">Paaspop Rotterdam Warm-up</a>
      <div>Festival</div>
      <div>Woensdag 18.03</div>
    </div>
    """

    events = source._extract_events_from_listing("https://www.ahoy.nl/agenda", html)

    assert len(events) == 1
    assert events[0].name == "Paaspop Rotterdam Warm-up"
    assert events[0].city == "Rotterdam"
    assert events[0].source_name == "rotterdam_ahoy"


def test_brabanthallen_listing_wordt_direct_geparsed() -> None:
    """Brabanthallen agenda-items moeten zonder detailcrawl naar events worden omgezet."""
    source = BrabanthallenSource()
    html = """
    <div class="agenda-item">
      <a href="/agenda/proef-brabant">Proef Brabant</a>
      <div>Publieksevenement</div>
      <div>12 maart 2026 t/m 15 maart 2026</div>
    </div>
    """

    events = source._extract_events_from_listing("https://www.brabanthallen.nl/agenda/", html)

    assert len(events) == 1
    assert events[0].name == "Proef Brabant"
    assert events[0].city == "'s-Hertogenbosch"
    assert events[0].date.isoformat() == "2026-03-12"
    assert events[0].end_date.isoformat() == "2026-03-15"


def test_venue_sources_zijn_onderdeel_van_live_discovery() -> None:
    """De venue-agenda's moeten nu onderdeel zijn van de actieve bronset."""
    ahoy = AhoySource()
    brabanthallen = BrabanthallenSource()
    eventplanner_venues = EventplannerVenueBusinessSource()
    eventplanner_agencies = EventplannerAgencyBusinessSource()

    assert any("ahoy.nl/agenda" in url for url in ahoy.listing_urls)
    assert any("brabanthallen.nl/agenda" in url for url in brabanthallen.listing_urls)
    assert any("evenementenlocatie" in url for url in eventplanner_venues.listing_urls)
    assert any("evenementenbureau" in url for url in eventplanner_agencies.listing_urls)


def test_city_marketing_sources_zijn_onderdeel_van_live_discovery() -> None:
    """City marketing agenda's moeten nu ook in de bronset zitten."""
    iamsterdam = IamsterdamAgendaSource()
    denhaag = DenHaagAgendaSource()
    utrecht = UtrechtAgendaSource()
    eindhoven = EindhovenAgendaSource()
    groningen = GroningenAgendaSource()
    breda = BredaAgendaSource()
    maastricht = MaastrichtAgendaSource()
    indebuurt = IndebuurtAgendaSource()

    assert any("iamsterdam.com" in url for url in iamsterdam.listing_urls)
    assert any("denhaag.com" in url for url in denhaag.listing_urls)
    assert any("uitagendautrecht.nl" in url for url in utrecht.listing_urls)
    assert any("thisiseindhoven.com" in url for url in eindhoven.listing_urls)
    assert any("visitgroningen.nl" in url for url in groningen.listing_urls)
    assert any("explorebreda.com" in url for url in breda.listing_urls)
    assert any("visitmaastricht.com" in url for url in maastricht.listing_urls)
    assert any("/denhaag/agenda/" in url for url in indebuurt.listing_urls)
    assert any("/groningen/agenda/" in url for url in indebuurt.listing_urls)


def test_uitagenda_rotterdam_detail_wordt_geparsed() -> None:
    """Uitagenda Rotterdam detailpagina's moeten eventdata opleveren."""
    source = UitagendaRotterdamSource()
    html = """
    <html>
      <head>
        <meta property="og:title" content="Rotterdam Street Food Festival" />
        <meta name="description" content="Food festival in Rotterdam." />
      </head>
      <body>
        <h1>Rotterdam Street Food Festival</h1>
        <div>Locatie Schouwburgplein</div>
        <div>Za 27 jun t/m Zo 28 jun</div>
      </body>
    </html>
    """
    monkeypatch = None
    source._fetch_html = lambda *_args, **_kwargs: html  # type: ignore[method-assign]

    event = source._extract_event_from_detail("https://www.uitagendarotterdam.nl/agenda/rotterdam-street-food-festival/")

    assert event is not None
    assert event.name == "Rotterdam Street Food Festival"
    assert event.city == "Rotterdam"
    assert event.source_name == "uitagenda_rotterdam"


def test_indebuurt_detail_wordt_geparsed() -> None:
    """indebuurt detailpagina's moeten lokale eventdata opleveren."""
    source = IndebuurtAgendaSource()
    html = """
    <html>
      <head>
        <meta property="og:title" content="Proef Amersfoort" />
        <meta name="description" content="Food festival in Amersfoort." />
      </head>
      <body>
        <h1>Proef Amersfoort</h1>
        <div>Locatie De Nieuwe Stad</div>
        <div>Do 12 jun t/m Zo 15 jun</div>
      </body>
    </html>
    """
    source._fetch_html = lambda *_args, **_kwargs: html  # type: ignore[method-assign]

    event = source._extract_event_from_detail("https://indebuurt.nl/amersfoort/agenda/proef-amersfoort~120119/")

    assert event is not None
    assert event.name == "Proef Amersfoort"
    assert event.city == "Amersfoort"
    assert event.source_name == "indebuurt_agenda"


def test_eventsnl_locatie_met_adres_links_en_venue_rechts_wordt_goed_gesplitst() -> None:
    """Wanneer Events.nl eerst het adres en daarna de venue toont, moet de stad correct blijven."""
    source = EventsNLSource()

    city, location_name = source._parse_events_nl_location(
        "Strand Noord 57B, 2586 ZZ, Scheveningen - Manta Beach"
    )

    assert city == "Scheveningen"
    assert location_name == "Manta Beach"


def test_discovery_source_report_geeft_per_bron_status_en_aantallen() -> None:
    """Het live bronrapport moet ruwe en geldige aantallen per bron laten zien."""

    class _FakeSource:
        def __init__(
            self,
            source_name: str,
            events: list[DiscoveredEvent],
            last_fetch_errors: Optional[list[dict[str, str]]] = None,
        ) -> None:
            self.source_name = source_name
            self._events = events
            self.last_fetch_errors = last_fetch_errors or []

        def fetch_events(self) -> list[DiscoveredEvent]:
            return self._events

    service = DiscoveryService()
    service._build_live_sources = lambda: [  # type: ignore[method-assign]
        _FakeSource(
            "sterke_bron",
            [
                DiscoveredEvent(
                    name="B2B Expo Nederland",
                    date=date(2026, 6, 18),
                    location="Utrecht, Nederland",
                    city="Utrecht",
                    country="Nederland",
                    source_name="sterke_bron",
                )
            ],
        ),
        _FakeSource("lege_bron", []),
        _FakeSource("foute_bron", [], last_fetch_errors=[{"url": "https://bron.example", "error": "timeout"}]),
    ]

    report = service.build_live_source_report(include_benelux=True)

    assert len(report) == 3
    assert report[0].source_name == "sterke_bron"
    assert report[0].status == "actief"
    assert report[0].valid_count == 1
    assert report[1].source_name == "lege_bron"
    assert report[1].status == "geen_resultaten"
    assert report[2].source_name == "foute_bron"
    assert report[2].status == "fetch_fouten"
    assert report[2].fetch_error_count == 1


def test_discovery_source_report_neemt_outcome_metrics_mee(tmp_path) -> None:
    """Bronrapport moet ook officiële sites, named contacts, drafts en bruikbare output kunnen tonen."""
    import app.services.discovery.service as discovery_module

    original_exports_dir = discovery_module.EXPORTS_DIR
    discovery_module.EXPORTS_DIR = tmp_path
    try:
        (tmp_path / "weekly_leads_live_structured.json").write_text(
            json.dumps(
                {
                    "leads": [
                        {
                            "event_name": "Content Conference",
                            "source_name": "sterke_bron",
                            "organization_website": "https://content.example",
                            "primary_contact": {
                                "full_name": "Elsje van Vuuren",
                                "email": "elsje@content.example",
                            },
                            "draft_email_body": "Hallo Elsje",
                        },
                        {
                            "event_name": "Expo Launch",
                            "source_name": "sterke_bron",
                            "organization_website": "https://expo.example",
                            "fallback_contact": {
                                "email": "info@expo.example",
                            },
                            "draft_email_body": "Hallo",
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )

        class _FakeSource:
            source_name = "sterke_bron"
            last_fetch_errors = []

            def fetch_events(self) -> list[DiscoveredEvent]:
                return [
                    DiscoveredEvent(
                        name="Content Conference",
                        date=date(2026, 6, 18),
                        location="Utrecht, Nederland",
                        city="Utrecht",
                        country="Nederland",
                        source_name="sterke_bron",
                    )
                ]

        service = DiscoveryService()
        service._build_live_sources = lambda: [_FakeSource()]  # type: ignore[method-assign]
        report = service.build_live_source_report(include_benelux=True)

        assert report[0].official_site_count == 2
        assert report[0].named_contact_count == 1
        assert report[0].usable_mail_count == 1
        assert report[0].draft_count == 2
        assert report[0].usable_count == 1
        assert report[0].default_enabled is True
    finally:
        discovery_module.EXPORTS_DIR = original_exports_dir


def test_discovery_source_report_kan_worden_gecached_en_teruggelezen(tmp_path) -> None:
    """Een opgebouwd bronrapport moet persistent opgeslagen en herladen kunnen worden."""
    import app.services.discovery.service as discovery_module

    original_path = discovery_module.DISCOVERY_REPORT_PATH
    discovery_module.DISCOVERY_REPORT_PATH = tmp_path / "discovery_source_report_live.json"
    try:
        service = DiscoveryService()
        payload = [
            DiscoveredEvent(
                name="Retail Innovation Summit",
                date=date(2026, 7, 10),
                location="Amsterdam, Nederland",
                city="Amsterdam",
                country="Nederland",
                source_name="cache_bron",
            )
        ]

        class _FakeSource:
            source_name = "cache_bron"

            def fetch_events(self) -> list[DiscoveredEvent]:
                return payload

        service._build_live_sources = lambda: [_FakeSource()]  # type: ignore[method-assign]
        built = service.refresh_live_source_report(include_benelux=True)
        loaded = service.load_cached_source_report()

        assert built[0].source_name == "cache_bron"
        assert loaded[0].source_name == "cache_bron"
        assert loaded[0].valid_count == 1
    finally:
        discovery_module.DISCOVERY_REPORT_PATH = original_path


def test_source_quality_bonus_beloont_bruikbare_bronnen(tmp_path) -> None:
    """Bronnen met officiële sites, naamcontacten en bruikbare drafts moeten extra prioriteit krijgen."""
    import app.services.discovery.service as discovery_module

    original_exports_dir = discovery_module.EXPORTS_DIR
    discovery_module.EXPORTS_DIR = tmp_path
    try:
        structured_export = tmp_path / "weekly_leads_live_structured.json"
        structured_export.write_text(
            json.dumps(
                {
                    "leads": [
                        {
                            "source_name": "sterke_bron",
                            "organization_website": "https://expo.example",
                            "primary_contact": {
                                "full_name": "Nina Bakker",
                                "email": "nina.bakker@expo.example",
                            },
                            "draft_email_body": "Hallo",
                        },
                        {
                            "source_name": "sterke_bron",
                            "organization_website": "https://expo.example",
                            "primary_contact": {
                                "full_name": "Sanne Jansen",
                                "email": "sanne.jansen@expo.example",
                            },
                            "draft_email_body": "Hallo",
                        },
                        {
                            "source_name": "sterke_bron",
                            "organization_website": "https://expo.example",
                            "fallback_contact": {
                                "email": "info@expo.example",
                            },
                            "draft_email_body": "Hallo",
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )

        service = DiscoveryService()

        assert service._source_quality_bonus("sterke_bron") >= 4
        assert service._source_quality_bonus("zwakke_bron") == 0
    finally:
        discovery_module.EXPORTS_DIR = original_exports_dir


def test_source_quality_bonus_straft_hoogvolume_bron_zonder_official_of_bruikbare_output(tmp_path) -> None:
    """Een bron met veel volume maar nul officiële sites en nul bruikbare leads moet lager worden gewogen."""
    original_exports_dir = discovery_module.EXPORTS_DIR
    original_report_path = discovery_module.DISCOVERY_REPORT_PATH
    discovery_module.EXPORTS_DIR = tmp_path
    discovery_module.DISCOVERY_REPORT_PATH = tmp_path / "discovery_source_report_live.json"
    try:
        (tmp_path / "weekly_leads_live_structured.json").write_text(
            json.dumps(
                {
                    "lead_batch_name": "weekly_leads_live",
                    "leads": [
                        {
                            "source_name": "zwakke_hoogvolume_bron",
                            "organization_website": None,
                            "primary_contact": None,
                            "fallback_contact": None,
                            "draft_email_body": None,
                        }
                        for _ in range(12)
                    ]
                }
            ),
            encoding="utf-8",
        )
        (tmp_path / "discovery_source_report_live.json").write_text(
            json.dumps(
                [
                    {
                        "source_name": "zwakke_hoogvolume_bron",
                        "status": "actief",
                        "raw_count": 20,
                        "filtered_count": 15,
                        "valid_count": 12,
                        "fetch_error_count": 0,
                        "official_site_count": 0,
                        "named_contact_count": 0,
                        "draft_count": 0,
                        "usable_count": 0,
                        "sample_event_names": [],
                        "notes": None,
                    }
                ]
            ),
            encoding="utf-8",
        )

        service = DiscoveryService()

        assert service._source_quality_bonus("zwakke_hoogvolume_bron") < 0
    finally:
        discovery_module.EXPORTS_DIR = original_exports_dir
        discovery_module.DISCOVERY_REPORT_PATH = original_report_path


def test_live_html_source_fetch_html_retryt_en_cached(monkeypatch) -> None:
    """Live HTML sources moeten retries doen en succesvolle resultaten cachen."""
    source = EventbriteSource()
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

    import app.services.discovery.sources.live_sources as live_module
    import requests

    monkeypatch.setattr(live_module.requests, "get", fake_get)

    assert source._fetch_html("https://example.com") == "<html>ok</html>"
    assert source._fetch_html("https://example.com") == "<html>ok</html>"
    assert calls["count"] == 2


def test_default_live_sources_zijn_event_first_zonder_city_agendas_of_meetup(tmp_path, monkeypatch) -> None:
    """Standaard discovery moet landelijk event-first zijn zonder city agenda's, Eventbrite en Meetup."""
    monkeypatch.setattr(discovery_module, "EXPORTS_DIR", tmp_path)
    monkeypatch.setattr(discovery_module, "DISCOVERY_REPORT_PATH", tmp_path / "discovery_source_report_live.json")
    service = DiscoveryService()

    source_names = [source.source_name for source in service._build_live_sources()]

    assert "evenementen_nl" in source_names
    assert "festivalinfo" in source_names
    assert "events_nl" not in source_names
    assert "eventplanner_venues" not in source_names
    assert "eventplanner_agencies" not in source_names
    assert "eventplanner_suppliers" not in source_names
    assert "eventbrite" not in source_names
    assert "meetup" not in source_names
    assert "uitagenda_rotterdam" not in source_names
    assert "indebuurt_agenda" not in source_names
    assert "iamsterdam_agenda" not in source_names
    assert "denhaag_agenda" not in source_names
    assert "utrecht_agenda" not in source_names
    assert "eindhoven_agenda" not in source_names
    assert "groningen_agenda" not in source_names
    assert "breda_agenda" not in source_names
    assert "maastricht_agenda" not in source_names


def test_zwakke_agenda_bronnen_worden_optioneel_bij_recente_fetchfouten(tmp_path, monkeypatch) -> None:
    """Breedtebronnen met fetchfouten en nul opbrengst horen niet standaard actief te blijven."""
    export_path = tmp_path / "weekly_leads_live_structured.json"
    export_path.write_text(json.dumps({"leads": []}), encoding="utf-8")
    report_path = tmp_path / "discovery_source_report_live.json"
    report_path.write_text(
        json.dumps(
            [
                {
                    "source_name": "evenementen_nl",
                    "status": "fetch_fouten",
                    "raw_count": 0,
                    "filtered_count": 0,
                    "valid_count": 0,
                    "fetch_error_count": 2,
                    "official_site_count": 0,
                    "named_contact_count": 0,
                    "usable_mail_count": 0,
                    "draft_count": 0,
                    "usable_count": 0,
                    "sample_event_names": [],
                    "notes": None,
                },
                {
                    "source_name": "festivalinfo",
                    "status": "fetch_fouten",
                    "raw_count": 0,
                    "filtered_count": 0,
                    "valid_count": 0,
                    "fetch_error_count": 2,
                    "official_site_count": 0,
                    "named_contact_count": 0,
                    "usable_mail_count": 0,
                    "draft_count": 0,
                    "usable_count": 0,
                    "sample_event_names": [],
                    "notes": None,
                },
            ]
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(discovery_module, "EXPORTS_DIR", tmp_path)
    monkeypatch.setattr(discovery_module, "DISCOVERY_REPORT_PATH", report_path)

    service = DiscoveryService()

    default_source_names = [source.source_name for source in service._build_live_sources()]
    broad_source_names = [
        source.source_name
        for source in service._build_live_sources(discovery_prompt="breed landelijk alle evenementen")
    ]

    assert "evenementen_nl" not in default_source_names
    assert "festivalinfo" not in default_source_names
    assert "evenementen_nl" in broad_source_names
    assert "festivalinfo" in broad_source_names
